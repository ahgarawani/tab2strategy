"""Stage debugger: durable breakpoints, immutable evidence replay and guarded reruns.

This is an orchestration debugger, not a Python stack-frame debugger. Saved
contexts never contain environment variables or authentication material.
"""

from hashlib import sha256
import json
from pathlib import Path

from stc_migration.domain.errors import PipelineError

WRITING_STAGES = {"model", "dashboard", "visual"}


class Debugger:
    def __init__(self, pipeline, inventory):
        self.inventory = inventory
        self.pipeline = pipeline
        self.store = pipeline.ports.store
        self.console = pipeline.console

    def session(self, name):
        folder, spec, state = self.pipeline.load(name)
        path = folder / "debug/session.json"
        session = self.store.read(path) if path.exists() else {"breakpoints": []}
        return folder, spec, state, session

    def status(self, name):
        folder, spec, state, session = self.session(name)
        snapshots = [
            self.store.read(p) for p in sorted((folder / "debug/snapshots").glob("*.json"))
        ]
        next_stage = next((s["key"] for s in state["stages"] if s["status"] != "succeeded"), None)
        return self.console.redact(
            {
                "run": name,
                "status": state["status"],
                "next_stage": next_stage,
                "breakpoints": session["breakpoints"],
                "stages": state["stages"],
                "target_lifecycle": state.get("target_lifecycle"),
                "target": state.get("target", {}),
                "context": {
                    "route": spec["route"],
                    "dashboard": spec["dashboard"],
                    "worksheet": spec.get("worksheet"),
                    "source_sha256": spec["source_sha256"],
                    "validation": spec.get("validation"),
                    "publish_to_library": spec["publish_to_library"],
                },
                "snapshots": [
                    {
                        "id": s["id"],
                        "stage": s["stage"],
                        "phase": s["phase"],
                        "at": s["at"],
                        "artifact_count": len(s["artifacts"]),
                    }
                    for s in snapshots
                ],
                "scope": "Stage boundaries and saved artifacts; not live Python stack frames. Replay makes no vendor calls.",
            }
        )

    def breakpoints(self, name, stages):
        folder, spec, state, session = self.session(name)
        keys = {s["key"] for s in state["stages"]} - {"extract"}
        if not set(stages) <= keys:
            raise PipelineError(
                "Breakpoints must name executable stages in this route: " + ", ".join(sorted(keys))
            )
        with self.store.locked(folder):
            session.update(breakpoints=list(dict.fromkeys(stages)), updated_at=self.store.now())
            self.store.write(folder / "debug/session.json", session)
        return self.status(name)

    def pause(self, name):
        folder, spec, state, session = self.session(name)
        # An intent flag, separate from the locked run journal. A running stage
        # finishes normally; the next boundary observes this request.
        self.store.write(folder / "debug/pause-request.json", {"requested_at": self.store.now()})
        return {**self.status(name), "pause_requested": True}

    def checkpoint(self, name):
        folder, spec, state, session = self.session(name)
        with self.store.locked(folder):
            folder, spec, state = self.pipeline.load(name)
            stage = next(
                (s for s in state["stages"] if s["key"] == state.get("current_stage")),
                state["stages"][0],
            )
            self.capture("checkpoint", folder, spec, state, stage)
        return self.status(name)

    def capture(self, phase, folder, spec, state, stage):
        """Content-address changed evidence; manifests keep every boundary immutable."""
        debug = folder / "debug"
        previous_paths = sorted((debug / "snapshots").glob("*.json"))
        previous = self.store.read(previous_paths[-1]) if previous_paths else {"artifacts": {}}
        artifacts = {}
        # Only run-scoped files; never .env, external paths or symlink targets.
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            relative = path.relative_to(folder)
            if relative.parts[0] == "debug" or any(p.startswith(".") for p in relative.parts):
                continue
            raw = path.read_bytes()
            data = raw
            if path.suffix.lower() in (
                ".json",
                ".log",
                ".txt",
                ".sql",
                ".tsv",
                ".csv",
                ".twb",
                ".yaml",
                ".yml",
            ):
                if path.suffix.lower() == ".json":
                    data = json.dumps(self.console.redact(json.loads(raw)), indent=2).encode()
                else:
                    data = self.console.redact(raw.decode("utf-8", errors="replace")).encode()
            identity = sha256(data).hexdigest()
            blob = debug / "blobs" / identity
            if not blob.exists():
                blob.parent.mkdir(parents=True, exist_ok=True)
                blob.write_bytes(data)
            artifacts[str(relative)] = {
                "sha256": identity,
                "source_sha256": sha256(raw).hexdigest(),
                "bytes": len(data),
            }
        old = previous["artifacts"]
        changed = [p for p, a in artifacts.items() if old.get(p) != a]
        removed = [p for p in old if p not in artifacts]
        number = int(previous_paths[-1].stem) + 1 if previous_paths else 1
        manifest = self.console.redact(
            {
                "id": number,
                "at": self.store.now(),
                "phase": phase,
                "stage": stage["key"],
                "state": state,
                "context": spec,
                "artifacts": artifacts,
                "changed": changed,
                "removed": removed,
                "scope": "Redacted stage-boundary snapshot; original file hashes retained for provenance.",
            }
        )
        self.store.write(debug / "snapshots" / f"{number:06d}.json", manifest)

    def replay(self, name, stage=None, snapshot=None, object_id=None, artifact=None):
        """Read immutable history. No executable path, even for retired targets."""
        folder, spec, state, session = self.session(name)
        paths = sorted((folder / "debug/snapshots").glob("*.json"))
        snapshots = [self.store.read(p) for p in paths]
        if stage:
            if stage not in {s["key"] for s in state["stages"]}:
                raise PipelineError("Unknown stage for this run.")
            snapshots = [s for s in snapshots if s["stage"] == stage]
        if snapshot is not None:
            snapshots = [s for s in snapshots if s["id"] == snapshot]
        if not snapshots:
            return {
                "run": name,
                "snapshots": [],
                "note": "No saved boundaries for this selection. Existing runs can be inspected, but past unsaved values cannot be reconstructed.",
            }
        result = {"run": name, "snapshots": snapshots, "mode": "historical_read_only"}
        if artifact:
            manifest = snapshots[-1]
            entry = manifest["artifacts"].get(artifact)
            if not entry:
                raise PipelineError(
                    "Artifact was not present at this boundary. Select a path from its artifact manifest."
                )
            blob = folder / "debug/blobs" / entry["sha256"]
            if sha256(blob.read_bytes()).hexdigest() != entry["sha256"]:
                raise PipelineError("Saved debug evidence failed its integrity check.")
            try:
                text = blob.read_text()
                result["artifact"] = json.loads(text) if artifact.endswith(".json") else text
            except (UnicodeDecodeError, json.JSONDecodeError):
                result["artifact"] = {
                    "blob": str(blob),
                    "bytes": entry["bytes"],
                    "note": "Binary artifact; use its native viewer.",
                }
        if object_id:
            # Resolve an inventory identity to a source name; this is a selection,
            # never a semantic decision or permission to run a partial dependency graph.
            selected = object_id
            if ":" in object_id:
                engine = self.inventory(self.pipeline.root)
                try:
                    obj = next((o for o in engine.objects() if o["id"] == object_id), None)
                finally:
                    engine.close()
                if obj is not None and obj.get("source_sha256") != spec["source_sha256"]:
                    raise PipelineError(
                        "The selected object belongs to a different source revision."
                    )
                if obj is not None:
                    selected = obj["name"]

            def matches(value):
                if isinstance(value, dict):
                    direct = any(
                        str(value.get(k, "")) == selected
                        for k in (
                            "name",
                            "caption",
                            "id",
                            "source_id",
                            "source_field_id",
                            "source_name",
                            "source_worksheet",
                            "source_dashboard",
                        )
                    )
                    if direct:
                        return [value]
                    return [m for v in value.values() for m in matches(v)]
                if isinstance(value, list):
                    return [m for v in value for m in matches(v)]
                return []

            views = []
            for manifest in snapshots:
                for path, entry in manifest["artifacts"].items():
                    if not path.endswith(".json") or path in ("run.json", "spec.json"):
                        continue
                    blob = folder / "debug/blobs" / entry["sha256"]
                    data = blob.read_bytes()
                    if sha256(data).hexdigest() != entry["sha256"]:
                        raise PipelineError("Saved debug evidence failed its integrity check.")
                    found = matches(json.loads(data))
                    if found:
                        views.append({"snapshot": manifest["id"], "path": path, "matches": found})
            result["object"] = {"selector": object_id, "source_name": selected, "views": views}
        return self.console.redact(result)

    def execute(self, name, action="step", stage=None, allow_writes=False):
        folder, spec, state, session = self.session(name)
        pending = next((s for s in state["stages"] if s["status"] != "succeeded"), None)
        if action == "rerun":
            if not stage:
                raise PipelineError(
                    "Select --stage for a rerun; use fork for a fresh whole-run execution."
                )
            if stage in WRITING_STAGES and not allow_writes:
                raise PipelineError(
                    "This stage can modify real targets. Use --allow-writes after inspecting existing journals, or fork a new run."
                )
            # Check-only reruns must not add dashboards to Library.
            original_commands = self.pipeline.commands

            def commands(folder, spec):
                result = original_commands(folder, spec)
                if stage.endswith("-check"):
                    result[stage] = [
                        a
                        for a in result[stage]
                        if a not in ("--publish-to-own-library", "--publish")
                    ]
                return result

            self.pipeline.commands = commands
            try:
                self.pipeline.run(name, only_stage=stage, force=True, observer=self.capture)
            finally:
                self.pipeline.commands = original_commands
        elif action == "step":
            if pending:
                self.pipeline.run(name, only_stage=pending["key"], observer=self.capture)
        elif action == "continue":
            request = folder / "debug/pause-request.json"
            bypass = state.get("current_stage") if state["status"] == "debug_paused" else None

            # Continue consumes the current pause once; future breakpoints remain.
            def stops():
                if request.exists():
                    return [s["key"] for s in state["stages"]]
                path = folder / "debug/session.json"
                points = self.store.read(path)["breakpoints"] if path.exists() else []
                return [s for s in points if s != bypass]

            self.pipeline.run(name, pause_before=stops, observer=self.capture)
        else:
            raise PipelineError("Unknown debug execution action.")
        return self.status(name)

    def fork(self, name, new_name, dashboard=None, worksheet=None, object_id=None):
        folder, spec, state, session = self.session(name)
        if not new_name:
            raise PipelineError("Fork needs --name for the new isolated run.")
        if object_id:
            engine = self.inventory(self.pipeline.root)
            try:
                obj = next((o for o in engine.objects() if o["id"] == object_id), None)
            finally:
                engine.close()
            if not obj or obj.get("source_sha256") != spec["source_sha256"]:
                raise PipelineError("Select an inventory object from this source revision.")
            if obj["kind"] == "dashboard":
                dashboard = obj["name"]
            elif obj["kind"] == "worksheet":
                worksheet = obj["name"]
            else:
                raise PipelineError(
                    "Execution forks select dashboards or worksheets, retaining their dependencies. Use replay --object to inspect fields/metrics."
                )
        # Planning from pinned source/ref snapshots permits investigation after the
        # original workbook changes. New journals cannot revive old target IDs.
        source = spec["source_snapshot"]
        original = Path(spec["source_original"])
        if original.is_file() and self.store.digest(original) == spec.get(
            "source_file_sha256", spec["source_sha256"]
        ):
            source = original
        validation = spec.get("validation")
        if spec["route"] == "mixed" and state["status"] == "succeeded":
            profile = self.store.read(validation)
            profile["previous_extension"] = str(folder / "model")
            # The fork uses the qualified parent bindings and its pinned references.
            path = self.pipeline.folder(new_name) / "debug/fork-validation.json"
            with self.store.locked(self.pipeline.folder(new_name)):
                if (self.pipeline.folder(new_name) / "run.json").exists():
                    raise PipelineError("Choose a fresh fork run name.")
                self.store.write(path, profile)
            validation = path
        result = self.pipeline.plan(
            source,
            new_name,
            dashboard=dashboard or spec["dashboard"],
            worksheet=worksheet or spec.get("worksheet"),
            route=spec["route"],
            validation=validation,
            target_name=f"{dashboard or spec['dashboard']} - {new_name}",
            preserve_colors=spec["preserve_colors"],
            publish=spec["publish_to_library"],
        )
        self.store.write(
            self.pipeline.folder(new_name) / "debug/fork.json",
            {
                "parent_run": name,
                "created_at": self.store.now(),
                "object": object_id,
                "source_sha256": spec["source_sha256"],
                "scope": "Offline fresh plan; no vendor calls.",
            },
        )
        return result
