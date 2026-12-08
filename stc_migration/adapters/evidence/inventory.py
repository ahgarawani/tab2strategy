"""Read-only evidence index and durable, hash-bound human decisions.

The index is rebuilt from source files and retained journals. No vendor connections,
no LLM, and no publication/status promotion from labels alone.
"""

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from stc_migration.adapters.tableau.workbook_xml import parse_workbook
from stc_migration.domain.workbook import normalize
from stc_migration.adapters.translation.semantic_compiler import compile_workbook

# Where a live inventory refresh saves what Strategy holds. It is local to each
# workspace, so a fresh clone has none and the inventory works offline.
DEFAULT_STRATEGY_SNAPSHOT = "outputs/control/strategy-live-inventory.json"


def uid(kind, source, name):
    return kind + ":" + sha256(json.dumps([source, name], sort_keys=True).encode()).hexdigest()[:20]


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def latest_dashboard_attempts(root, sources):
    attempts = {}
    for path in (root / "outputs/runs").glob("*/run.json"):
        run = read(path)
        if not run.get("dashboard"):
            continue
        diagnostic = next(
            (
                stage.get("diagnostic")
                for stage in reversed(run.get("stages", []))
                if stage.get("diagnostic")
            ),
            None,
        )
        key = (run["source_sha256"], run["dashboard"])
        attempts[key] = max(
            attempts.get(key, ("", {})),
            (
                run.get("updated_at", ""),
                {
                    "status": run["status"],
                    "run": path.parent.name,
                    "reason": run.get("error") or diagnostic,
                    "evidence": str(path.relative_to(root)),
                },
            ),
            key=lambda pair: pair[0],
        )
    for path in (root / "outputs/workbook_runs").glob("*/result.json"):
        run = read(path)
        source_path = Path(run["source"])
        if source_path.is_relative_to(root):
            try:
                source_path = source_path.resolve()
                if source_path.is_relative_to(root) and source_path.is_file():
                    sources.setdefault(source_path, {"provenance_role": "pipeline_run"})
            except PermissionError:
                pass
        for item in run["dashboards"]:
            key = (run["source_sha256"], item["dashboard"])
            record = {**item, "workbook_run": run["name"], "evidence": str(path.relative_to(root))}
            attempts[key] = max(
                attempts.get(key, ("", {})), (run["checked_at"], record), key=lambda pair: pair[0]
            )
    return {key: record for key, (_, record) in attempts.items()}


class Control:
    def __init__(self, root, database=None):
        self.root = Path(root).resolve()
        self.database = Path(database) if database else self.root / "outputs/control/state.sqlite"
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.database)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS objects (id TEXT PRIMARY KEY, kind TEXT, parent TEXT, name TEXT, source_hash TEXT, state TEXT, payload TEXT)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS findings (id TEXT PRIMARY KEY, object_id TEXT, code TEXT, payload TEXT)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, finding_id TEXT, payload TEXT, created_at TEXT)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, created_at TEXT, kind TEXT, payload TEXT)"
        )
        self.db.commit()

    def close(self):
        self.db.close()

    def put(self, kind, parent, name, source, payload, state="inventoried"):
        identity = payload.get("source_field_id") or (
            payload.get("id") if kind == "datasource" else name
        )
        key = uid(kind, source, identity if parent is None else [parent, identity])
        data = {
            **payload,
            "id": key,
            "kind": kind,
            "name": name,
            "source_sha256": source,
            "state": state,
            "parent": parent,
        }
        self.db.execute(
            "INSERT OR REPLACE INTO objects VALUES (?,?,?,?,?,?,?)",
            (key, kind, parent, name, source, state, json.dumps(data)),
        )
        return key

    def finding(self, object_id, source, code, detail, extra=None):
        key = uid("review", source, [object_id, code, detail, extra])
        data = {
            "review_id": key,
            "object_id": object_id,
            "source_sha256": source,
            "code": code,
            "detail": detail,
            "status": "pending_human_review",
            **(extra or {}),
        }
        self.db.execute(
            "INSERT OR REPLACE INTO findings VALUES (?,?,?,?)",
            (key, object_id, code, json.dumps(data)),
        )
        return key

    def sync(self):
        # Assemble a new snapshot transactionally; historical decisions/events survive.
        with self.db:
            self.db.execute("DELETE FROM objects")
            self.db.execute("DELETE FROM findings")
            sources = {}
            retirement = read(self.root / "outputs/cleanup/retirement_results.json", {})
            retired_ids = {
                e["id"] for e in retirement.get("events", []) if e.get("deleted") is True
            }
            config = read(self.root / "config/migration_inventory.json", {})
            snapshot_path = config.get("strategy_snapshot")
            if not snapshot_path and (self.root / DEFAULT_STRATEGY_SNAPSHOT).is_file():
                snapshot_path = DEFAULT_STRATEGY_SNAPSHOT
            live = read(self.root / snapshot_path) if snapshot_path else None
            if snapshot_path and (
                not live
                or not live.get("checked_at")
                or not isinstance(live.get("dashboards"), list)
                or not isinstance(live.get("models"), list)
            ):
                raise ValueError(
                    "Configured Strategy inventory snapshot is missing or incomplete; refresh it first."
                )
            live_dashboards = {item["id"]: item for item in live["dashboards"]} if live else None
            live_models = {item["id"]: item for item in live["models"]} if live else None
            for path in sorted(self.root.glob(config.get("input_glob", "inputs/*.twb*"))):
                if path.suffix.lower() in (".twb", ".twbx"):
                    sources[path.resolve()] = {"provenance_role": "baseline_or_contract"}
            manifests = (
                [
                    (self.root / m["path"], m.get("role", "candidate"))
                    for m in config.get("manifests", [])
                ]
                if config
                else [
                    (p, "candidate")
                    for p in sorted((self.root / "outputs").glob("**/source_manifest.json"))
                ]
            )
            for manifest_path, role in manifests:
                manifest = read(manifest_path, {})
                for item in manifest.get("workbooks", []):
                    path = (manifest_path.parent / item["path"]).resolve()
                    if not path.is_relative_to(self.root):
                        continue
                    sources[path] = {**item, "provenance_role": role}
            # User-created CLI runs register their source snapshots without changing
            # the curated estate configuration or losing the original source name.
            for spec_path in (self.root / "outputs/runs").glob("*/spec.json"):
                spec = read(spec_path, {})
                original = Path(spec.get("source_original", ""))
                snapshot_name = Path(spec.get("source_snapshot") or "").name
                expected_hash = spec.get("source_file_sha256", spec.get("source_sha256"))
                local_source = spec_path.parent / "source"
                snapshot = local_source / snapshot_name
                try:
                    snapshot = snapshot.resolve()
                    if not snapshot.is_relative_to(local_source) or not snapshot.is_file():
                        continue
                    if expected_hash and sha256(snapshot.read_bytes()).hexdigest() != expected_hash:
                        continue
                except PermissionError:
                    continue
                path = snapshot
                if original.is_relative_to(self.root):
                    try:
                        original = original.resolve()
                        if (
                            original.is_relative_to(self.root)
                            and original.is_file()
                            and sha256(original.read_bytes()).hexdigest() == expected_hash
                        ):
                            path = original
                    except PermissionError:
                        pass
                if path not in sources:
                    sources[path] = {"name": original.stem, "provenance_role": "pipeline_run"}
            attempts = latest_dashboard_attempts(self.root, sources)
            # Only attestations tied to a matching source hash count as source execution.
            attestations = {}
            for path in (self.root / "outputs/source_validation").glob("**/attestation.json"):
                a = read(path, {})
                if a.get("source_sha256"):
                    attestations[a["source_sha256"]] = a
            native = read(self.root / "outputs/native_workbook_evidence.json", {})
            native_hashes = {
                v.get("sha256")
                for v in native.values()
                if str(v.get("source", "")).startswith("Genuine Tableau Desktop")
            }
            targets = {}
            models = {}
            for path in (self.root / "outputs").glob("**/dashboard_plan.json"):
                # Skip rehearsals and failed drafts without a committed ID.
                state = read(path.parent / "dashboard.json", {})
                plan = read(path, {})
                if not state.get("dashboard_id") or state.get("plan_sha256") != plan.get(
                    "plan_sha256"
                ):
                    continue
                if live_dashboards is not None and state["dashboard_id"] not in live_dashboards:
                    continue
                if state["dashboard_id"] in retired_ids:
                    continue
                targets.setdefault(
                    (plan.get("source_sha256"), plan.get("source_dashboard")), []
                ).append((path.parent, plan, state))
            model_journals = list((self.root / "outputs/mosaic").glob("**/deployment.json"))
            model_journals += list((self.root / "outputs/runs").glob("*/model/deployment.json"))
            for path in model_journals:
                value = read(path, {})
                if live_models is not None and value.get("model_id") not in live_models:
                    continue
                if value.get("model_id") in retired_ids:
                    continue
                if value.get("source_sha256") and value.get("committed"):
                    models.setdefault(value["source_sha256"], []).append(
                        {"path": str(path.relative_to(self.root)), **value}
                    )
            captions = {}
            for path, meta in sources.items():
                if not path.exists():
                    continue
                try:
                    inventory = parse_workbook(path)
                    ir = asdict(normalize(inventory))
                except Exception as e:
                    key = self.put(
                        "workbook",
                        None,
                        path.stem,
                        "unreadable:" + str(path.relative_to(self.root)),
                        {"path": str(path.relative_to(self.root))},
                        "parse_failed",
                    )
                    self.finding(key, None, "PARSE_FAILED", type(e).__name__)
                    continue
                source = ir["source_sha256"]
                proof = attestations.get(source, {})
                previous_source, unchanged_pages = None, set()
                revision = read(self.root / "outputs/source_revisions" / f"{source}.json", {})
                if revision.get("source_sha256") == source and revision.get("previous_path"):
                    previous_path = (self.root / revision["previous_path"]).resolve()
                    if previous_path.is_relative_to(self.root) and previous_path.is_file():
                        prior = parse_workbook(previous_path)["workbook_sha256"]
                        if prior == revision.get("previous_sha256"):
                            from stc_migration.adapters.translation.zoned_dashboard import (
                                page_fingerprints,
                            )

                            newer, older = page_fingerprints(path), page_fingerprints(previous_path)
                            previous_source = prior
                            unchanged_pages = {
                                name for name in newer if newer[name] == older.get(name)
                            }
                source_verified = (
                    proof.get("status") == "executed" and proof.get("exports_verified") is True
                )
                source_state = (
                    "executed_with_exports"
                    if source_verified
                    else "vendor_load_failed"
                    if proof.get("status") == "load_failed"
                    else "partially_executed"
                    if proof.get("status") == "partial_execution"
                    else "historically_authored"
                    if source in native_hashes
                    else "not_verified"
                )
                workbook_name = meta.get("name", path.stem)
                wb_data = {
                    "path": str(path.relative_to(self.root)),
                    "department": meta.get("department"),
                    "team": meta.get("team"),
                    "source_platform": source_state,
                    "provenance_role": meta.get("provenance_role", "candidate"),
                    "semantic_models": [
                        {
                            "model_id": m.get("model_id"),
                            "published": m.get("published"),
                            "query_verified": m.get("query_verified"),
                            "path": m["path"],
                        }
                        for m in models.get(source, [])
                    ],
                    "tableau_version": inventory.get("tableau_version"),
                }
                wb = self.put("workbook", None, workbook_name, source, wb_data)
                if not source_verified:
                    self.finding(
                        wb,
                        source,
                        "SOURCE_EXECUTION_REQUIRED",
                        "Execute the exact source revision and retain genuine Tableau exports",
                    )
                for source_object in ir["sources"]:
                    self.put("datasource", wb, source_object["name"], source, source_object)
                for f in ir["fields"]:
                    kind = "calculation" if f["formula"] else "field"
                    key = self.put(
                        kind, wb, f["caption"], source, {**f, "source_field_id": f["id"]}
                    )
                    if f["formula"] and meta.get("provenance_role") != "historical_candidate":
                        captions.setdefault(f["caption"].casefold(), []).append(
                            {
                                "object_id": key,
                                "source_id": f["id"],
                                "workbook_id": wb,
                                "source_sha256": source,
                                "formula": f["formula"],
                                "tables": [s["table"] for s in ir["sources"]],
                            }
                        )
                compiled, mappings, report = compile_workbook(normalize(inventory), "PG_STC_POC")
                for mapping in mappings:
                    if mapping["status"] != "candidate":
                        self.finding(
                            wb,
                            source,
                            "CALCULATION_REVIEW",
                            mapping["reason"],
                            {
                                "source_field_id": mapping["source_id"],
                                "caption": mapping["caption"],
                            },
                        )
                sheets = {
                    sheet["name"]: self.put("worksheet", wb, sheet["name"], source, sheet)
                    for sheet in inventory["worksheets"]
                }
                dashboard_states = []
                for dash in inventory["dashboards"]:
                    source_keys = [source]
                    if dash["name"] in unchanged_pages:
                        source_keys.append(previous_source)
                    matches = [
                        match
                        for key in source_keys
                        for match in targets.get((key, dash["name"]), [])
                    ]
                    attempt = next(
                        (
                            attempts[key, dash["name"]]
                            for key in source_keys
                            if (key, dash["name"]) in attempts
                        ),
                        {},
                    )
                    if attempt.get("workbook_run"):
                        wb_data["evidence"] = attempt["evidence"]
                    # Duplicate journals for one saved ID are evidence copies, not new migrations.
                    selected = {
                        state["dashboard_id"]: (folder, plan, state)
                        for folder, plan, state in matches
                    }
                    records = []
                    worksheet_states = {}
                    for folder, plan, state in selected.values():
                        target_source = plan["source_sha256"]
                        recon = read(folder / "validation/reconciliation.json", {})
                        ui = read(folder / "ui_authoring.json", {})
                        matching = (
                            recon.get("plan_sha256") == plan["plan_sha256"]
                            and recon.get("source_sha256") == target_source
                        )
                        numeric = bool(matching and recon.get("passed"))
                        source_match = bool(
                            numeric
                            and (
                                recon.get("source_tableau_equivalence_verified") is True
                                or recon.get("tableau")
                                and all(c.get("passed") for c in recon["tableau"].values())
                            )
                        )
                        parity = read(folder / "parity.json", {})
                        visual_match = (
                            parity.get("passed") is True
                            and parity.get("source_sha256") == target_source
                            and parity.get("plan_sha256") == plan["plan_sha256"]
                        )
                        worksheet_only = plan.get("qualification_scope") == "worksheet_only"
                        native = read(folder / "native-acceptance.json", {})
                        native_match = (
                            plan.get("revision") == "zoned-mosaic-v1"
                            and numeric
                            and recon.get("action_checks_passed") is True
                            and native.get("profile") == "native_types_bindings_and_layout"
                            and native.get("passed") is True
                            and native.get("source_sha256") == target_source
                            and native.get("plan_sha256") == plan["plan_sha256"]
                            and native.get("dashboard_id") == state["dashboard_id"]
                            and native.get("visuals") == len(dash["worksheets"])
                        )
                        full = (
                            not worksheet_only
                            and source_verified
                            and source_match
                            and visual_match
                            and parity.get("functional_passed") is True
                            and parity.get("security_passed") is True
                        ) or native_match
                        records.append(
                            {
                                "target_dashboard_id": state["dashboard_id"],
                                "report_id": state.get("report_id"),
                                "evidence": str(folder.relative_to(self.root)),
                                "plan_sha256": plan["plan_sha256"],
                                "semantic_binding": state.get("binding_scope", "unknown"),
                                "qualification_scope": "worksheet_only"
                                if worksheet_only
                                else "dashboard",
                                "numbers": "tableau_verified"
                                if source_match
                                else "warehouse_verified"
                                if numeric
                                else "unverified",
                                "visual_parity": "verified"
                                if visual_match or native_match
                                else "not_verified",
                                "acceptance_profile": native["profile"] if native_match else None,
                                "ui_saved_reopened": bool(
                                    native_match
                                    or ui.get("status") == "saved_and_dom_verified"
                                    and ui.get("consumption_reopened")
                                ),
                                "state": "migrated"
                                if full
                                else "target_verified_source_or_parity_pending"
                                if numeric
                                else "target_created_unverified",
                            }
                        )
                        for chart in state.get("chart_mappings", []):
                            name = chart.get("source_worksheet")
                            if name:
                                worksheet_states.setdefault(name, []).append(records[-1])
                    dashboard_records = [
                        record for record in records if record["qualification_scope"] == "dashboard"
                    ]
                    state = (
                        "migrated"
                        if any(r["state"] == "migrated" for r in dashboard_records)
                        else "target_verified_source_or_parity_pending"
                        if any(r["numbers"] != "unverified" for r in dashboard_records)
                        else "target_created_unverified"
                        if dashboard_records
                        else "not_migrated"
                    )
                    if not dashboard_records and attempt.get("status") in (
                        "failed",
                        "needs_review",
                        "needs_reference",
                        "interrupted",
                    ):
                        state = attempt["status"]
                    reason = (attempt.get("reason") if state != "migrated" else None) or {
                        "migrated": "Saved target passed the recorded acceptance gates.",
                        "target_verified_source_or_parity_pending": "Saved target numbers checked. Other acceptance gates remain open.",
                        "target_created_unverified": "A target exists and verification is incomplete.",
                        "not_migrated": "No matching saved target or workbook run was found.",
                    }.get(state, "See the retained dashboard run evidence.")
                    worksheet_results = []
                    for name in dash["worksheets"]:
                        if name not in sheets:
                            continue
                        check = worksheet_states.get(name, [])
                        if check:
                            best = next(
                                (r for r in check if r["state"] == "migrated"),
                                next((r for r in check if r["numbers"] != "unverified"), check[0]),
                            )
                            detail = (
                                "Worksheet has a verified saved chart in this dashboard."
                                if best["state"] == "migrated"
                                else "A standalone chart passed Tableau and PostgreSQL checks. Dashboard layout and interactions still require validation."
                                if best["qualification_scope"] == "worksheet_only"
                                and best["numbers"] == "tableau_verified"
                                else "Saved chart mapping found. See the target record for verification status."
                            )
                            worksheet_results.append(
                                {
                                    "id": sheets[name],
                                    "name": name,
                                    "state": best["state"],
                                    "reason": detail,
                                    "targets": check,
                                }
                            )
                        else:
                            detail = (
                                "No saved chart mapping for this worksheet in this dashboard."
                                if dashboard_records
                                else attempt.get("worksheet_reasons", {}).get(name, reason)
                            )
                            worksheet_results.append(
                                {
                                    "id": sheets[name],
                                    "name": name,
                                    "state": "not_migrated" if dashboard_records else state,
                                    "reason": detail,
                                }
                            )
                    dashboard_states.append(state)
                    key = self.put(
                        "dashboard",
                        wb,
                        dash["name"],
                        source,
                        {
                            "source_platform": source_state,
                            "provenance_role": meta.get("provenance_role", "candidate"),
                            "targets": records,
                            "worksheets": dash["worksheets"],
                            "worksheet_migrations": worksheet_results,
                            "reason": reason,
                            "last_attempt": attempt,
                        },
                        state,
                    )
                    if state in ("needs_review", "failed", "needs_reference", "interrupted"):
                        self.finding(
                            key, source, "DASHBOARD_MIGRATION_PENDING", reason, {"attempt": attempt}
                        )
                    if not any(r["visual_parity"] == "verified" for r in records):
                        self.finding(
                            key,
                            source,
                            "VISUAL_PARITY_REQUIRED",
                            "Compare genuine source and target renderings; native bar type and successful save do not prove like-for-like",
                        )
                    if not dashboard_records:
                        self.finding(
                            key,
                            source,
                            "TARGET_NOT_MIGRATED",
                            "No saved matching full dashboard deployment was found",
                        )
                wb_data["dashboard_states"] = dict(Counter(dashboard_states))
                priority = (
                    "needs_review",
                    "failed",
                    "interrupted",
                    "needs_reference",
                    "not_migrated",
                    "target_created_unverified",
                    "target_verified_source_or_parity_pending",
                    "migrated",
                )
                workbook_state = next(
                    (state for state in priority if state in dashboard_states), "inventoried"
                )
                self.put("workbook", None, workbook_name, source, wb_data, workbook_state)
            for caption, items in captions.items():
                if (
                    len({json.dumps([i["tables"], i["formula"]], sort_keys=True) for i in items})
                    > 1
                ):
                    self.finding(
                        None,
                        None,
                        "METRIC_DEFINITION_CONFLICT",
                        "Same caption has different formulas/source scopes",
                        {"caption": caption, "definitions": items},
                    )
            for source, entries in models.items():
                for model in {m["model_id"]: m for m in entries if m.get("model_id")}.values():
                    observed = (
                        live_models.get(model["model_id"]) if live_models is not None else None
                    )
                    key = self.put(
                        "mosaic_model",
                        None,
                        observed["name"] if observed else model["model_id"],
                        source,
                        {
                            "target_id": model["model_id"],
                            "evidence": model["path"],
                            "platform": "Strategy",
                            "observed_at": live["checked_at"] if observed else None,
                            "observation_scope": "Object existence only; validation flags below are retained historical evidence",
                            "published": model.get("published", False),
                            "query_verified": model.get("query_verified", False),
                        },
                        "committed_not_fully_verified"
                        if not model.get("query_verified")
                        else "query_verified",
                    )
                    for kind, objects in [
                        ("semantic_attribute", model.get("attributes", [])),
                        ("semantic_metric", model.get("metrics", [])),
                    ]:
                        for obj in objects:
                            self.put(
                                kind,
                                key,
                                obj.get("name", obj.get("id")),
                                source,
                                {
                                    "target_id": obj.get("id"),
                                    "source_field_id": obj.get("source_id"),
                                    "source_formula": obj.get("source_formula"),
                                    "target_formula": obj.get("formula"),
                                },
                                "query_verified"
                                if model.get("query_verified")
                                and model.get("reconciliation_passed")
                                else obj.get("status", "created"),
                            )
            if live:
                known_models = {o["target_id"] for o in self.objects("mosaic_model")}
                for item in live["dashboards"]:
                    self.put(
                        "strategy_dashboard",
                        None,
                        item["name"],
                        "strategy:" + item["id"],
                        {
                            "target_id": item["id"],
                            "platform": "Strategy",
                            "observed_at": live["checked_at"],
                            "observation_scope": live["scope"],
                        },
                        "observed_on_platform",
                    )
                for item in live["models"]:
                    if item["id"] not in known_models:
                        self.put(
                            "mosaic_model",
                            None,
                            item["name"],
                            "strategy:" + item["id"],
                            {
                                "target_id": item["id"],
                                "platform": "Strategy",
                                "observed_at": live["checked_at"],
                                "observation_scope": live["scope"],
                            },
                            "observed_on_platform",
                        )
            self.db.execute(
                "INSERT INTO events(created_at,kind,payload) VALUES (?,?,?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    "sync",
                    json.dumps(
                        {"objects": self.db.execute("SELECT COUNT(*) FROM objects").fetchone()[0]}
                    ),
                ),
            )
        return self.summary()

    def objects(self, kind=None, state=None):
        rows = [
            json.loads(r[0])
            for r in self.db.execute("SELECT payload FROM objects ORDER BY kind,name,id")
        ]
        return [
            r
            for r in rows
            if (not kind or r["kind"] == kind) and (not state or r["state"] == state)
        ]

    def reviews(self):
        items = [
            json.loads(row[0])
            for row in self.db.execute("SELECT payload FROM findings ORDER BY code,id")
        ]
        # Rejected plans have no executable spec. Surface their pinned reason
        # immediately, including attempts created since the last inventory sync.
        for path in sorted((self.root / "outputs/runs").glob("*/run.json")):
            run = read(path)
            if run.get("status") != "needs_review":
                continue
            reason = run.get("error") or "Inspect the saved planning evidence"
            source = run["source_sha256"]
            name = path.parent.name
            items.append(
                {
                    "review_id": uid("review", source, ["PLAN_REJECTED", name, reason]),
                    "object_id": None,
                    "source_sha256": source,
                    "code": "PLAN_REJECTED",
                    "detail": reason,
                    "status": "pending_human_review",
                    "run": name,
                    "source": run.get("source"),
                    "route": run.get("route"),
                }
            )
        for item in items:
            decisions = [
                json.loads(r[0])
                for r in self.db.execute(
                    "SELECT payload FROM decisions WHERE finding_id=? ORDER BY created_at",
                    (item["review_id"],),
                )
            ]
            item["decisions"] = decisions
            if decisions:
                item["status"] = (
                    "deferred" if decisions[-1]["action"] == "defer" else "resolved_keep_separate"
                )
        return items

    def summary(self):
        objects = self.objects()
        reviews = self.reviews()
        return {
            "scope": "Local inventory and retained evidence; not a fresh vendor probe",
            "objects_by_kind": dict(Counter(o["kind"] for o in objects)),
            "dashboards_by_state": dict(
                Counter(o["state"] for o in objects if o["kind"] == "dashboard")
            ),
            "workbooks_by_provenance": dict(
                Counter(o.get("provenance_role") for o in objects if o["kind"] == "workbook")
            ),
            "reviews_by_status": dict(Counter(r["status"] for r in reviews)),
            "review_codes": dict(Counter(r["code"] for r in reviews)),
            "database": str(self.database),
        }

    def template(self, review_id):
        item = next((r for r in self.reviews() if r["review_id"] == review_id), None)
        if not item:
            raise ValueError("Unknown review ID")
        hashes = {d["source_sha256"] for d in item.get("definitions", [])} or (
            {item["source_sha256"]} if item["source_sha256"] else set()
        )
        return {
            "schema_version": 1,
            "review_id": review_id,
            "action": "defer",
            "reviewed_by": "REPLACE_WITH_REVIEWER",
            "reason": "REPLACE_WITH_REASON",
            "source_hashes": sorted(hashes),
            "payload": {
                "target_names": {
                    d["source_id"]: "REPLACE_WITH_DISTINCT_BUSINESS_NAME"
                    for d in item.get("definitions", [])
                }
            },
        }

    def apply(self, decision):
        import re

        if decision.get("schema_version") != 1 or decision.get("action") not in (
            "defer",
            "keep_separate",
        ):
            raise ValueError(
                "Unknown decision schema/action; no arbitrary formulas or SQL are accepted"
            )
        item = next((r for r in self.reviews() if r["review_id"] == decision["review_id"]), None)
        if not item:
            raise ValueError("Review is missing/stale; sync inventory first")
        for key in ("reviewed_by", "reason"):
            if not decision.get(key) or decision[key].startswith("REPLACE_"):
                raise ValueError("Actual reviewer and reason required")
        expected = sorted(
            {d["source_sha256"] for d in item.get("definitions", [])}
            or ({item["source_sha256"]} if item["source_sha256"] else set())
        )
        if decision.get("source_hashes") != expected:
            raise ValueError("Decision source revisions differ from current finding")
        if decision["action"] == "keep_separate":
            if item["code"] != "METRIC_DEFINITION_CONFLICT":
                raise ValueError("Keep-separate applies only to metric conflicts")
            aliases = decision.get("payload", {}).get("target_names", {})
            if set(aliases) != {d["source_id"] for d in item["definitions"]}:
                raise ValueError("Every conflicting source field needs an explicit name")
            if len(set(aliases.values())) != len(aliases):
                raise ValueError("Distinct target names required")
            if any(
                not isinstance(n, str)
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,127}", n)
                or n.startswith("REPLACE_")
                for n in aliases.values()
            ):
                raise ValueError("Invalid target name")
        payload = json.dumps(decision, sort_keys=True)
        key = sha256(payload.encode()).hexdigest()
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO decisions VALUES (?,?,?,?)",
                (key, item["review_id"], payload, datetime.now(timezone.utc).isoformat()),
            )
        return {
            "decision_id": key,
            "status": "recorded",
            "changes_target": False,
            "note": "Names are compiled into an explicit overlay; deployment and parity remain separate gates",
        }

    def overlay(self):
        names = {}
        for item in self.reviews():
            if item["decisions"] and item["decisions"][-1]["action"] == "keep_separate":
                names.update(item["decisions"][-1]["payload"]["target_names"])
        return {
            "schema_version": 1,
            "target_names": names,
            "policy": "Preserve original formulas and identities; no metric consolidation or automatic publication",
        }
