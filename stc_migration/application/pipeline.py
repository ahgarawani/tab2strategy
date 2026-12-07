"""Plan and execute durable migration stages through the configured ports."""

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import shutil

from stc_migration.application.ports import MigrationPorts
from stc_migration.domain.errors import PipelineError
from stc_migration.domain.formulas import AGGREGATE, IDENTIFIER

# Every stage a run can have, with the title and description the console shows.
# The route decides which of them a run uses (see MigrationPipeline.plan).
STAGES = {
    "extract": (
        "Extract workbook",
        "Read Tableau definitions and generate the canonical IR; local files only.",
    ),
    "model": (
        "Verify Mosaic model",
        "Verify the existing table binding and reuse the qualified Mosaic model.",
    ),
    "model-check": (
        "Reconcile Mosaic",
        "Query the model and compare it with PostgreSQL and supplied Tableau references.",
    ),
    "dashboard": (
        "Create target dashboard",
        "Create persistent report/dashboard objects with explicit source bindings.",
    ),
    "visual": (
        "Author native chart(s)",
        "Use the headless Library editor, then save and reopen the result.",
    ),
    "dashboard-check": (
        "Reconcile saved charts",
        "Verify persisted metric bindings and compare actual chart values with references.",
    ),
}


class MigrationPipeline:
    """The migration workflow for named runs: plan, configure, run and resume.

    Each run lives in its own folder, outputs/runs/<name>/, which holds a copy of
    the workbook, the plans, the pinned reference files and run.json, the journal
    of stage outcomes. Everything outside this process (reading workbooks, talking to
    Strategy, starting stage workers, writing files) goes through `ports`, so the
    workflow can be tested offline with stand-ins.
    """

    def __init__(self, root, console, ports: MigrationPorts, runner=None):
        self.root = Path(root).resolve()
        self.console = console
        self.ports = ports
        self.store = ports.store
        self.runner = runner or self.execute
        self.runs = self.root / "outputs/runs"

    def path(self, value):
        """Turn a path typed by the user into an absolute path inside the workspace."""
        p = Path(value).expanduser()
        return (self.root / p).resolve() if not p.is_absolute() else p.resolve()

    def folder(self, name):
        """Return the folder of the run called `name`, after checking the name is safe
        to use as a folder name.
        """
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
            raise PipelineError("Run names use 1–64 letters, digits, underscores or hyphens.")
        return self.runs / name

    def load(self, name):
        """Return (folder, spec, state) for an existing run.

        spec.json is the frozen plan (source copy, route, dashboard, pinned
        references); run.json is the live state. A rejected plan has run.json but no
        spec.json, and cannot be loaded for execution.
        """
        folder = self.folder(name)
        if not (folder / "run.json").exists():
            raise PipelineError(f"Unknown run {name!r}. Use ./migrate runs to list available runs.")
        if not (folder / "spec.json").exists():
            raise PipelineError(
                "This source plan was rejected. Inspect its IR/exceptions and create a new named plan after correcting the source."
            )
        return folder, self.store.read(folder / "spec.json"), self.state(name)

    def state(self, name):
        """Read run.json and add what is known about the saved Strategy objects:
        whether they were retired, and their IDs and Library link.
        """
        folder = self.folder(name)
        if not (folder / "run.json").exists():
            raise PipelineError(f"Unknown run {name!r}. Use ./migrate runs to list available runs.")
        state = self.store.read(folder / "run.json")
        state["target_lifecycle"] = self.lifecycle(folder)
        state["target"] = self.target_details(folder)
        return state

    def target_details(self, folder):
        """Collect the Strategy object IDs this run created (model, dashboard, report)
        from its stage journals, plus a Library link when it can be built.
        """
        details = {}
        for path, keys in [
            (folder / "model/deployment.json", ["model_id"]),
            (folder / "dashboard/dashboard.json", ["dashboard_id", "report_id", "library_url"]),
        ]:
            if path.exists():
                data = self.store.read(path)
                details.update({k: data[k] for k in keys if data.get(k)})
        values = self.ports.credentials(self.root)
        if "library_url" not in details and re.fullmatch(
            r"[A-Fa-f0-9]{32}", details.get("dashboard_id", "")
        ):
            try:
                details["library_url"] = (
                    self.ports.library_base(values["STRATEGY_LIBRARY_URL"])
                    + "/app/"
                    + values["STRATEGY_PROJECT_ID"]
                    + "/"
                    + details["dashboard_id"]
                )
            except (ValueError, KeyError):
                pass
        return details

    def lifecycle(self, folder):
        """Report whether the run's Strategy objects were deleted by the cleanup tool.

        The cleanup tool records deletions in outputs/cleanup/retirement_results.json.
        A retired run is kept as evidence but can no longer be resumed.
        """
        ledger = self.root / "outputs/cleanup/retirement_results.json"
        retired = {
            e["id"]
            for e in (self.store.read(ledger).get("events", []) if ledger.exists() else [])
            if e.get("deleted")
        }
        for path, key in [
            (folder / "model/deployment.json", "model_id"),
            (folder / "dashboard/dashboard.json", "dashboard_id"),
        ]:
            if path.exists() and self.store.read(path).get(key) in retired:
                return "retired"
        return "retained_evidence_only"

    def summaries(self):
        """Return the run.json of every run, for `./migrate runs`."""
        return [
            {**self.store.read(p), "target_lifecycle": self.lifecycle(p.parent)}
            for p in sorted(self.runs.glob("*/run.json"))
        ]

    def plan(
        self,
        source,
        name,
        dashboard=None,
        worksheet=None,
        route="mosaic",
        validation=None,
        tableau_export=None,
        target_name=None,
        preserve_colors=False,
        publish=True,
    ):
        """Create a new named run from a workbook, entirely offline.

        Copies the workbook into the run folder, extracts its definitions (the IR),
        picks the dashboard, compiles the route's model and dashboard previews and,
        when references are supplied, pins them. The result is status `ready`
        (references accepted) or `needs_reference`. If anything is unsupported the
        run is kept with status `needs_review` and the reason, and the error is
        raised so the console can show it.

        Routes: "mosaic" reuses an existing published Mosaic model, "sql" builds the
        dashboard on report SQL without a model, "mixed" extends an existing model
        from a whole-dashboard profile.
        """
        if route not in ("mosaic", "sql", "mixed"):
            raise PipelineError("Choose mosaic, sql, or mixed.")
        source = self.path(source)
        if not source.is_file() or source.suffix.lower() not in (".twb", ".twbx"):
            raise PipelineError("Select an existing native .twb or .twbx workbook.")
        folder = self.folder(name)
        with self.store.locked(folder):
            if (folder / "run.json").exists():
                raise PipelineError(
                    f"Run {name!r} already exists. Use resume, or select a new --name for a new source revision."
                )
            # Keep rejected planning attempts visible instead of labeling them migrated.
            source_copy = folder / "source" / ("workbook" + source.suffix.lower())
            source_copy.parent.mkdir(exist_ok=True)
            shutil.copyfile(source, source_copy)
            state = {
                "name": name,
                "status": "planning",
                "created_at": self.store.now(),
                "updated_at": self.store.now(),
                "route": route,
                "source": str(source),
                "source_sha256": self.store.digest(source_copy),
                "full_migration_verified": False,
                "stages": [],
            }
            self.store.write(folder / "run.json", state)
            try:
                self.ports.extract(source_copy, folder / "extraction", "PG_STC_POC")
                ir = self.store.read(folder / "extraction/workbook_ir.json")
                state["source_file_sha256"] = state["source_sha256"]
                state["source_sha256"] = ir["source_sha256"]
                dashboards = [d["name"] for d in ir["dashboards"]]
                if dashboard is None and len(dashboards) == 1:
                    dashboard = dashboards[0]
                if dashboard not in dashboards:
                    raise PipelineError("Choose --dashboard from: " + ", ".join(dashboards))
                state["dashboard"] = dashboard
                effective_name = target_name or f"{dashboard} - {name}"
                if (
                    not effective_name.strip()
                    or len(effective_name) > 240
                    or any(c in effective_name for c in '\\"[]')
                    or any(ord(c) < 32 for c in effective_name)
                ):
                    raise PipelineError(
                        "Set --target-name to a nonempty name of at most 240 characters without backslash, double quote or square brackets."
                    )
                if route == "mixed":
                    if not validation or worksheet or preserve_colors:
                        raise PipelineError(
                            "Mixed dashboards require a mixed validation profile and the whole dashboard."
                        )
                    semantic, visual = self.ports.preview_mixed(
                        self, source_copy, ir, dashboard, effective_name, self.path(validation)
                    )
                    self.store.write(
                        folder / "planning/model-plan.json",
                        {"preview_only": True, "plan": semantic},
                    )
                else:
                    visual, semantic, worksheet = self.ports.preview_dashboard(
                        source_copy, dashboard, route, effective_name, worksheet
                    )
                    if semantic is not None:
                        self.store.write(
                            folder / "planning/model-plan.json",
                            {
                                "preview_only": True,
                                "target_bindings_resolved": False,
                                "plan": semantic,
                            },
                        )
                self.store.write(
                    folder / "planning/visual-plan.json",
                    {"preview_only": True, "target_bindings_resolved": False, "plan": visual},
                )
                if preserve_colors:
                    from stc_migration.domain.visual_presentation import requirements

                    presentation = requirements(visual, ir)
                    if any(c["mark_color"] is None for c in presentation["charts"]):
                        raise PipelineError(
                            "Explicit source mark colors are missing. Set them in Tableau or omit --preserve-colors; no replacement palette was guessed."
                        )
                    self.store.write(folder / "planning/presentation-plan.json", presentation)
                if validation and tableau_export:
                    raise PipelineError("Choose --validation or --tableau-export, not both.")
                spec = {
                    "schema_version": 1,
                    "name": name,
                    "source_original": str(source),
                    "source_snapshot": str(source_copy),
                    "source_sha256": ir["source_sha256"],
                    "source_file_sha256": self.store.digest(source_copy),
                    "route": route,
                    "dashboard": dashboard,
                    "worksheet": worksheet,
                    "target_name": effective_name,
                    "preserve_colors": preserve_colors,
                    "publish_to_library": publish,
                    "validation": None,
                    "validation_sha256": None,
                    "validation_inputs": [],
                }
                if route == "mixed":
                    self.ports.attach_mixed_profile(self, folder, spec, self.path(validation))
                elif validation:
                    self.attach_profile(folder, spec, self.path(validation))
                elif tableau_export:
                    self.make_profile(folder, spec, ir, visual, self.path(tableau_export))
                if spec["validation"]:
                    self.verify_inputs(spec)
                stages = (
                    ["extract", "model", "model-check", "dashboard", "visual", "dashboard-check"]
                    if route in ("mosaic", "mixed")
                    else ["extract", "dashboard", "visual", "dashboard-check"]
                )
                state.update(
                    status="ready" if spec["validation"] else "needs_reference",
                    dashboard=dashboard,
                    target_name=spec["target_name"],
                    stages=[
                        {
                            "key": k,
                            "title": STAGES[k][0],
                            "description": STAGES[k][1],
                            "status": "succeeded" if k == "extract" else "pending",
                        }
                        for k in stages
                    ],
                )
                if route == "mixed":
                    stage = next(stage for stage in state["stages"] if stage["key"] == "model")
                    stage.update(
                        title="Extend existing Mosaic model",
                        description="Bind existing metric IDs and apply the approved additive changeset.",
                    )
                self.store.write(folder / "spec.json", spec)
            except Exception as error:
                state.update(status="needs_review", error=self.console.redact(str(error)))
                self.store.write(folder / "run.json", state)
                raise
            state["updated_at"] = self.store.now()
            self.store.write(folder / "run.json", state)
            return state

    def attach_profile(self, folder, spec, profile):
        """Pin a validation profile and every file it names to this run.

        The reference SQL and each Tableau export are copied into source/ and their
        SHA-256 digests recorded in the spec, so later checks compare against
        exactly the files that were approved, even if the originals change.
        A profile without a genuine Tableau export is refused: warehouse-only
        checks would not prove the dashboard matches what Tableau showed.
        """
        if not profile.is_file():
            raise PipelineError("Validation profile not found: " + str(profile))
        content = self.store.read(profile)
        if not content.get("tableau_exports"):
            raise PipelineError(
                "Provide genuine Tableau export references; warehouse-only checks do not qualify this pipeline."
            )
        # Preserve the profile and each supplied reference at its exact revision.
        inputs = []
        for i, entry in enumerate(content["tableau_exports"].values()):
            original = self.path(entry["path"])
            if not original.is_file():
                raise PipelineError(
                    f"Tableau reference missing: {original}. Export the worksheet before running."
                )
            target = folder / "source" / f"tableau_reference_{i}.tsv"
            shutil.copyfile(original, target)
            entry["path"] = str(target)
            inputs.append(
                {
                    "original": str(original),
                    "snapshot": str(target),
                    "sha256": self.store.digest(target),
                }
            )
        sql_path = self.path(content["reference_sql_file"])
        if not sql_path.is_file():
            raise PipelineError("Reference SQL file is missing.")
        sql_copy = folder / "source/reference.sql"
        shutil.copyfile(sql_path, sql_copy)
        content["reference_sql_file"] = str(sql_copy)
        inputs.append(
            {
                "original": str(sql_path),
                "snapshot": str(sql_copy),
                "sha256": self.store.digest(sql_copy),
            }
        )
        target = folder / "source/validation.json"
        self.store.write(target, content)
        spec.update(
            validation=str(target),
            validation_sha256=self.store.digest(target),
            validation_inputs=inputs,
        )
        spec["validation_profile_original"] = {
            "path": str(profile),
            "sha256": self.store.digest(profile),
        }

    def make_profile(self, folder, spec, ir, visual, export):
        """Build a validation profile from a Tableau crosstab export alone.

        Only for the simplest case: the Mosaic route with one COUNT metric. The
        export must have a header and two columns (group, value) with unique,
        non-blank keys and numeric values. The matching reference SQL is generated
        from the workbook's table and grouping column, then the profile is pinned
        with `attach_profile`.
        """
        if spec["route"] != "mosaic" or len(visual["metrics"]) != 1:
            raise PipelineError(
                "--tableau-export is for the single-COUNT Mosaic exercise; use --validation for other profiles."
            )
        metric = visual["metrics"][0]
        match = AGGREGATE.fullmatch(metric["source_formula"].strip())
        if not match or match[1].upper() != "COUNT":
            raise PipelineError("Automatic reference creation supports direct COUNT only.")
        if not export.is_file():
            raise PipelineError(
                "Tableau export not found. Use Worksheet > Copy > Crosstab and save a tab-separated UTF-8 file."
            )
        with export.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream, delimiter="\t"))
        rows = [r for r in rows if r]
        if len(rows) < 2 or any(len(r) != 2 for r in rows):
            raise PipelineError(
                "Expected a two-column Tableau crosstab with a header and data rows."
            )
        keys = [key for key, _ in rows[1:]]
        if any(not key.strip() for key in keys):
            raise PipelineError(
                "Blank Tableau grouping key requires review of NULL versus empty-string identity."
            )
        if len(set(keys)) != len(keys):
            raise PipelineError(
                "Duplicate Tableau grouping keys require review of the worksheet grain."
            )
        try:
            for row in rows[1:]:
                Decimal(row[1].replace(",", ""))
        except InvalidOperation:
            raise PipelineError(
                "The crosstab measure must be numeric; remove totals/currency formatting or supply a reviewed validation profile."
            ) from None
        namespace, table = ir["sources"][0]["table"].split(".")
        key = visual["attribute"]["column"]
        counted = match[2]
        if not all(IDENTIFIER.fullmatch(v) for v in (namespace, table, key, counted)):
            raise PipelineError("Physical identifiers require a reviewed profile.")
        sql_path = folder / "planning/reference.sql"
        sql_path.write_text(
            f'SELECT "{key}", COUNT("{counted}") AS requests FROM "{namespace}"."{table}" GROUP BY "{key}";\n'
        )
        profile = {
            "source_table": namespace + "." + table,
            "group_column": key,
            "filter_context": "All rows; non-distinct non-NULL key COUNT; no filters",
            "reference_sql_file": str(sql_path),
            "reference_sql_statement_index": 0,
            "metric_columns": {metric["name"]: "requests"},
            "absolute_tolerances": {"requests": "0"},
            "tableau_exports": {"requests": {"path": str(export), "header": rows[0]}},
        }
        path = folder / "planning/generated-validation.json"
        self.store.write(path, profile)
        self.attach_profile(folder, spec, path)

    def configure(self, name, validation=None, tableau_export=None):
        """Attach references to a planned run that is waiting for them.

        Allowed only before any Strategy stage has started, so that evidence always
        refers to the inputs that were pinned when the run began.
        """
        folder, spec, state = self.load(name)
        if spec["route"] == "mixed":
            raise PipelineError(
                "Mixed plan includes its model binding and pinned references. Use a new named plan for a different profile."
            )
        with self.store.locked(folder):
            if any(s["status"] != "pending" for s in state["stages"] if s["key"] != "extract"):
                raise PipelineError(
                    "Reference changes after deployment starts need a new run; existing evidence must retain its original inputs."
                )
            if validation and tableau_export:
                raise PipelineError("Choose one reference input.")
            if validation:
                self.attach_profile(folder, spec, self.path(validation))
            elif tableau_export:
                ir = self.store.read(folder / "extraction/workbook_ir.json")
                visual = self.store.read(folder / "planning/visual-plan.json")["plan"]
                self.make_profile(folder, spec, ir, visual, self.path(tableau_export))
            else:
                raise PipelineError("Supply --validation or --tableau-export.")
            self.verify_inputs(spec)
            state.update(status="ready", updated_at=self.store.now())
            self.store.write(folder / "spec.json", spec)
            self.store.write(folder / "run.json", state)
            return state

    def verify_inputs(self, spec):
        """Check that the workbook and every pinned reference are unchanged and fit
        the planned visual; raise PipelineError otherwise.

        Called before planning finishes and again before every execution. A changed
        file means a new run is needed, never a silent update.
        """
        for p in [spec["source_snapshot"], spec["source_original"]]:
            if not Path(p).is_file() or self.store.digest(p) != spec.get(
                "source_file_sha256", spec["source_sha256"]
            ):
                raise PipelineError(
                    "The source changed or disappeared. Create a new named plan; this run is tied to the saved source revision."
                )
        if not spec.get("validation"):
            raise PipelineError(
                "Reference required. Use ./migrate configure RUN --tableau-export FILE or --validation FILE."
            )
        if self.store.digest(spec["validation"]) != spec["validation_sha256"]:
            raise PipelineError("Validation profile snapshot changed. Create a new run.")
        for item in spec["validation_inputs"]:
            if (
                not Path(item["snapshot"]).is_file()
                or self.store.digest(item["snapshot"]) != item["sha256"]
            ):
                raise PipelineError("A reference snapshot changed. Create a new run.")
        if spec["route"] == "mixed":
            return
        profile = self.store.read(spec["validation"])
        ir = self.store.read(
            Path(spec["source_snapshot"]).parents[1] / "extraction/workbook_ir.json"
        )
        visual = self.store.read(
            Path(spec["source_snapshot"]).parents[1] / "planning/visual-plan.json"
        )["plan"]
        if (
            profile["source_table"] != ir["sources"][0]["table"]
            or profile["group_column"] != visual["attribute"]["column"]
            or set(profile["metric_columns"]) != {m["name"] for m in visual["metrics"]}
        ):
            raise PipelineError(
                "Validation profile table, grouping or metrics do not match the selected visual."
            )
        aliases = set(profile["metric_columns"].values())
        if (
            set(profile["tableau_exports"]) != aliases
            or set(profile["absolute_tolerances"]) != aliases
        ):
            raise PipelineError(
                "Every visual metric needs a Tableau reference and an explicit tolerance."
            )

    def commands(self, folder, spec):
        """Return the worker command for each stage of this run's route."""
        return self.ports.stage_commands(self.root, folder, spec)

    def reuse_model(self, folder, spec, retired):
        """Reuse one exact, qualified local provenance chain; never guess a remote ID."""
        target = folder / "model"
        if (target / "deployment.json").exists():
            return
        candidates = {}
        paths = list((self.root / "outputs/mosaic").glob("**/deployment.json"))
        paths += list(self.runs.glob("*/model/deployment.json"))
        for path in paths:
            state = self.store.read(path)
            if (
                path.parent == target
                or state.get("model_id") in retired
                or state.get("source_sha256") != spec["source_sha256"]
                or not all(
                    state.get(k)
                    for k in ("committed", "published", "query_verified", "reconciliation_passed")
                )
            ):
                continue
            if any(
                s.get("status") in ("pending", "outcome_unknown") for s in state.get("steps", [])
            ):
                continue
            prior = self.store.read(path.parent / "plan.json")
            if prior.get("serve_mode") != "in_memory":
                continue
            current = self.ports.plan_model(
                spec["source_snapshot"],
                prior["datasource_id"],
                prior["folder_id"],
                serve_mode="in_memory",
            )
            if current["plan_sha256"] == state.get("plan_sha256") == prior["plan_sha256"]:
                candidates[state["model_id"]] = path.parent
        if len(candidates) > 1:
            raise PipelineError(
                "Multiple exact qualified models exist. Resolve model provenance before deployment; no semantic identity was chosen automatically."
            )
        if candidates:
            model_id, source = next(iter(candidates.items()))
            target.mkdir(exist_ok=True)
            for artifact in source.glob("*.json"):
                shutil.copyfile(artifact, target / artifact.name)
            self.store.write(
                folder / "model-reuse.json",
                {
                    "model_id": model_id,
                    "evidence": str(source),
                    "scope": "Exact source/plan and prior qualification; deployment adapter must still verify the real target",
                },
            )
            self.console.say(
                "Reusing an exact qualified Mosaic model; the adapter will verify its real definition.",
                "info",
                progress=True,
            )

    def execute(self, command, log, progress):
        """Run one stage worker as a separate process and return its exit code."""
        return self.ports.execute(command, log, progress, cwd=self.root, redact=self.console.redact)

    def run(
        self,
        name,
        validate_only=False,
        until=None,
        *,
        only_stage=None,
        force=False,
        pause_before=(),
        observer=None,
    ):
        """Execute the run's pending stages in order, stopping at the first failure.

        Each stage runs as its own process (see `commands`); its output goes to
        logs/<stage>.log and its outcome is written to run.json straight away, so an
        interrupted or failed run can be resumed where it stopped. Stages that
        already succeeded are skipped unless `force` is set.

        Options used by the console and the debugger:
        validate_only: rerun only the two reconciliation stages against existing
            objects (the `validate` command).
        until: stop after this stage key.
        only_stage: run just this one stage (earlier stages must have succeeded).
        force: rerun a stage that succeeded; later stages are marked pending again
            and their earlier attempts kept in attempt_history.
        pause_before: stage keys to stop in front of (debugger breakpoints).
        observer: callback told about each stage event (debugger).

        The run lock prevents two commands from changing the same run at once.
        """
        folder, spec, state = self.load(name)
        with self.store.locked(folder):
            # Reload after acquiring the lock: another writer may have completed
            # between the initial lookup and acquiring this run.
            folder, spec, state = self.load(name)
            self.verify_inputs(spec)
            retired = {
                e["id"]
                for e in (
                    self.store.read(self.root / "outputs/cleanup/retirement_results.json").get(
                        "events", []
                    )
                    if (self.root / "outputs/cleanup/retirement_results.json").exists()
                    else []
                )
                if e.get("deleted")
            }
            for filename, key in [
                (folder / "model/deployment.json", "model_id"),
                (folder / "dashboard/dashboard.json", "dashboard_id"),
            ]:
                if filename.exists() and self.store.read(filename).get(key) in retired:
                    raise PipelineError(
                        "This run references a retired vendor object. Create a new run instead of reviving it."
                    )
            commands = self.commands(folder, spec)
            selected = (
                [s for s in state["stages"] if s["key"] in ("model-check", "dashboard-check")]
                if validate_only
                else state["stages"]
            )
            if only_stage:
                keys = [s["key"] for s in state["stages"]]
                if only_stage not in keys or only_stage == "extract":
                    raise PipelineError(
                        "Select an executable stage in this route; fork a new run to repeat extraction."
                    )
                predecessors = state["stages"][: keys.index(only_stage)]
                if any(s["status"] != "succeeded" for s in predecessors):
                    raise PipelineError("Earlier stages must succeed before executing this stage.")
                selected = [state["stages"][keys.index(only_stage)]]
            if until:
                keys = [s["key"] for s in selected]
                if until not in keys:
                    raise PipelineError("That stage is not part of this route.")
                selected = selected[: keys.index(until) + 1]
            if validate_only:
                for path in (
                    [folder / "model/deployment.json"]
                    if spec["route"] in ("mosaic", "mixed")
                    else []
                ) + [folder / "dashboard/dashboard.json"]:
                    if not path.exists():
                        raise PipelineError(
                            "Targets do not exist yet. Run the pipeline before validating."
                        )
                commands["dashboard-check"] = [
                    a
                    for a in commands["dashboard-check"]
                    if a not in ("--publish-to-own-library", "--publish")
                ]
            pause_request = folder / "debug/pause-request.json"
            if state["status"] == "debug_paused" and pause_request.exists():
                pause_request.unlink()
            estimates = {
                "model": 35,
                "model-check": 25,
                "dashboard": 35,
                "visual": 65,
                "dashboard-check": 40,
            }
            progress_stages = {
                s["key"]: estimates[s["key"]] for s in selected if s["key"] in estimates
            }
            progress_statuses = (
                {} if validate_only or force else {s["key"]: s["status"] for s in selected}
            )
            state.update(status="running", updated_at=self.store.now())
            self.store.write(folder / "run.json", state)
            active_stage = None
            try:
                for stage in selected:
                    if stage["key"] == "extract":
                        continue
                    if not validate_only and not force and stage["status"] == "succeeded":
                        if stage.get("exit_code", 0) != 0:
                            stage.setdefault("attempt_history", []).append(
                                {
                                    "prior_failed_exit_code": stage["exit_code"],
                                    "scope": "Prior attempt; see retained stage log",
                                }
                            )
                            stage["exit_code"] = 0
                        self.console.say(
                            "Already completed: " + stage["title"], "muted", progress=True
                        )
                        continue
                    stops = pause_before() if callable(pause_before) else pause_before
                    if stage["key"] in stops or pause_request.exists():
                        state.update(
                            status="debug_paused",
                            current_stage=stage["key"],
                            updated_at=self.store.now(),
                        )
                        self.store.write(folder / "run.json", state)
                        if observer:
                            observer("breakpoint", folder, spec, state, stage)
                        return state
                    active_stage = stage
                    if observer:
                        observer("before", folder, spec, state, stage)
                    if force:
                        # A rerun changes the provenance of every downstream gate.
                        # Preserve journals/attempts; never reset target identities.
                        after = False
                        for downstream in state["stages"]:
                            if after:
                                downstream.setdefault("attempt_history", []).append(
                                    {**downstream, "attempt_history": []}
                                )
                                downstream.update(status="pending", invalidated_by=stage["key"])
                                for field in (
                                    "started_at",
                                    "finished_at",
                                    "exit_code",
                                    "diagnostic",
                                    "log",
                                ):
                                    downstream.pop(field, None)
                            if downstream is stage:
                                after = True
                    if stage.get("started_at"):
                        stage.setdefault("attempt_history", []).append(
                            {
                                k: stage[k]
                                for k in (
                                    "status",
                                    "started_at",
                                    "finished_at",
                                    "exit_code",
                                    "diagnostic",
                                )
                                if k in stage
                            }
                        )
                    for key in ("finished_at", "exit_code", "diagnostic", "invalidated_by"):
                        stage.pop(key, None)
                    stage.update(status="running", started_at=self.store.now())
                    state.update(current_stage=stage["key"], updated_at=self.store.now())
                    self.store.write(folder / "run.json", state)
                    self.console.migration_progress(
                        progress_stages, progress_statuses, stage["key"], stage["title"]
                    )
                    self.console.say(
                        stage["title"] + " — " + stage["description"], "title", progress=True
                    )
                    if stage["key"] == "model" and spec["route"] == "mosaic":
                        self.reuse_model(folder, spec, retired)
                    log = folder / "logs" / (stage["key"] + ".log")
                    code = self.runner(
                        commands[stage["key"]],
                        log,
                        lambda msg: self.console.say(msg, "muted", progress=True),
                    )
                    if code:
                        detail = ""
                        if log.exists():
                            lines = [
                                line.strip()
                                for line in log.read_text(errors="replace").splitlines()
                                if line.strip()
                            ]
                            if lines:
                                detail = self.console.redact(lines[-1])[:800]
                        area = folder / ("model" if stage["key"] == "model" else "dashboard")
                        journal = area / (
                            "deployment.json" if stage["key"] == "model" else "dashboard.json"
                        )
                        vendor_error = area / "last_vendor_error.json"
                        if (
                            stage["key"] in ("model", "dashboard")
                            and vendor_error.exists()
                            and journal.exists()
                        ):
                            events = self.store.read(journal).get("steps", [])
                            if events and events[-1].get("http_status", 0) >= 400:
                                error = self.store.read(vendor_error)
                                messages = error.get("errors", [error])
                                detail = (
                                    self.console.redact(
                                        "; ".join(e.get("message", "") for e in messages)
                                    )[:800]
                                    or detail
                                )
                        stage.update(
                            status="failed",
                            finished_at=self.store.now(),
                            exit_code=code,
                            log=str(log),
                        )
                        state.update(status="failed", updated_at=self.store.now())
                        stage["diagnostic"] = detail
                        self.store.write(folder / "run.json", state)
                        if observer:
                            observer("failed", folder, spec, state, stage)
                        raise PipelineError(
                            f"{stage['title']} stopped (exit {code}). {detail}\nInspect: ./migrate inspect {name} logs --stage {stage['key']}. Then fix the cause and use ./migrate resume {name}."
                        )
                    stage.update(
                        status="succeeded", finished_at=self.store.now(), log=str(log), exit_code=0
                    )
                    stage.pop("diagnostic", None)
                    state["updated_at"] = self.store.now()
                    self.store.write(folder / "run.json", state)
                    if observer:
                        observer("after", folder, spec, state, stage)
                    progress_statuses[stage["key"]] = "succeeded"
                    self.console.say("Passed: " + stage["title"], "good", progress=True)
                self.console.migration_progress(progress_stages, progress_statuses)
                state.update(
                    status="succeeded"
                    if all(s["status"] == "succeeded" for s in state["stages"])
                    else "partially_validated"
                    if validate_only
                    else "awaiting_next_stage",
                    updated_at=self.store.now(),
                    current_stage=None,
                    acceptance_note="Configured stages passed. Full visual, functional and security equivalence remains a separate acceptance gate.",
                )
                state["target"] = self.target_details(folder)
                self.store.write(folder / "run.json", state)
            except KeyboardInterrupt:
                state.update(status="interrupted", updated_at=self.store.now())
                for s in state["stages"]:
                    if s["status"] == "running":
                        s["status"] = "interrupted"
                self.store.write(folder / "run.json", state)
                if observer and active_stage:
                    observer("interrupted", folder, spec, state, active_stage)
                raise PipelineError(
                    "Interrupted. Vendor outcomes may need inspection; retained adapter journals guard retries. Use resume after inspection."
                ) from None
            except Exception:
                if state["status"] == "running":
                    state.update(status="failed", updated_at=self.store.now())
                    for s in state["stages"]:
                        if s["status"] == "running":
                            s["status"] = "failed"
                    self.store.write(folder / "run.json", state)
                    if observer and active_stage:
                        observer("failed", folder, spec, state, active_stage)
                raise
            return state
