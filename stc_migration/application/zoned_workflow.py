"""Plan and execute zoned dashboard migrations using retained evidence."""

from pathlib import Path
import shutil

from stc_migration.domain.errors import PipelineError

STEPS = (
    (
        "bind",
        "Verify the existing Mosaic table and the saved definitions of the metrics used on this page.",
    ),
    ("create", "Create a private native Strategy dashboard bound directly to that model."),
    (
        "visuals",
        "Author the native visuals at the Tableau positions and derive calendar-month axes.",
    ),
    ("headers", "Add the Tableau title and subtitle at their original positions."),
    ("actions", "Wire the source chart selection to the other visuals."),
    ("numbers", "Apply supported numeric and percent formats."),
    ("colors", "Apply explicit RGB colors to bars, lines and areas."),
    (
        "values",
        "Compare saved metric IDs and values against PostgreSQL, including each filter selection.",
    ),
    (
        "acceptance",
        "Reopen the page, measure types and layout, click the filter, and verify clearing it.",
    ),
    (
        "inventory",
        "Refresh the Strategy inventory so the TUI can show the saved dashboard and its verification state.",
    ),
)

STAGE_SECONDS = dict(
    zip((key for key, _ in STEPS), (8, 10, 70, 24, 26, 25, 28, 45, 30, 12), strict=True)
)


def plan_objects(preview, candidate, template_id):
    charts = preview["charts"]
    metric_ids = {chart["metric_id"] for chart in charts}
    columns = {
        chart["attribute"]["id"]: chart["attribute"] for chart in charts if chart["attribute"]
    }
    month_fields = sorted(
        {chart["attribute"]["name"] for chart in charts if chart["grain"] == "month"}
    )
    checks = [
        "Confirm the live table binding and each referenced Mosaic metric definition.",
        "Read back the saved visual types and metric IDs. Compare values with PostgreSQL.",
    ]
    if preview.get("qualification_scope") == "worksheet_only":
        checks.append("Reopen the standalone visual and verify it fills the canvas.")
    else:
        checks.extend(
            (
                "Measure the reopened chart positions and sizes against the Tableau zones.",
                "Click and clear the source selection and verify the resulting values.",
            )
        )
    return {
        "reuse": {
            "mosaic_model_id": preview["model_id"],
            "physical_table": candidate["table"],
            "mosaic_model_name": candidate["reference"].get("name"),
            "logical_table_id": candidate["state"]["table_id"],
            "dashboard_template_id": template_id,
            "attributes": [
                {"name": column["name"], "id": key, "column": column["column"]}
                for key, column in columns.items()
            ],
            "metrics": [
                {
                    "name": metric["name"],
                    "id": metric["id"],
                    "tableau_formula": metric["source_formula"],
                }
                for metric in candidate["state"]["metrics"]
                if metric["id"] in metric_ids
            ],
        },
        "create": {
            "destination": "My Dashboards",
            "dashboards": 1,
            "visuals": len(charts),
            "text_boxes": [
                "".join(run["text"] for run in block["runs"]) for block in preview["text"]
            ],
            "derived_attributes": [
                {"name": field + " (Month)", "source": field} for field in month_fields
            ],
            "filters": len(preview["filters"]),
            "mosaic_models": 0,
            "mosaic_metrics": 0,
            "reports": 0,
        },
        "checks": checks,
    }


def folder_for(pipeline, name):
    pipeline.folder(name)
    return pipeline.root / "outputs/zoned_runs" / name


def plan_zoned(
    pipeline,
    source,
    dashboard,
    name,
    *,
    parse_workbook,
    model_bindings,
    compile_zones,
    worksheet=None,
    partial=False,
):
    source = pipeline.path(source)
    fingerprint = pipeline.store.digest(source)
    inventory = parse_workbook(source)
    page = next((d for d in inventory["dashboards"] if d["name"] == dashboard), None)
    if page is None:
        raise PipelineError("Dashboard name does not match this workbook.")
    if worksheet is not None and worksheet not in page["worksheets"]:
        raise PipelineError("Select a worksheet on the requested dashboard.")
    settings = pipeline.ports.credentials(pipeline.root)
    candidate = model_bindings(
        pipeline.root,
        source,
        inventory,
        page,
        settings.get("STRATEGY_WAREHOUSE_DATASOURCE_ID"),
        worksheet=worksheet,
        partial=partial,
    )
    preview = compile_zones(
        source,
        candidate["state"],
        dashboard,
        "0" * 32,
        worksheet=worksheet,
        preview_only=True,
        partial=partial,
    )
    destination = folder_for(pipeline, name)
    plan = {
        "name": name,
        "source": str(source),
        "source_file_sha256": fingerprint,
        "source_sha256": preview["source_sha256"],
        "dashboard": dashboard,
        "table": candidate["table"],
        "model_id": preview["model_id"],
        "canvas": preview["canvas"],
        "charts": preview["charts"],
        "actions": preview["filters"],
    }
    if partial:
        plan.update(partial=True, omitted=preview["omitted"])
    if qualification := preview.get("qualification"):
        if pipeline.store.digest(source) != fingerprint:
            raise PipelineError("Source workbook changed during planning.")
        review = {
            **plan,
            "status": "needs_review",
            "reason": "The proposed Mosaic metrics and dashboard controls need live qualification.",
            "qualification": qualification,
            "steps": [],
        }
        # Saved for the reviewer as review.json, not plan.json, so the run name stays
        # free for the plan made once the proposal is qualified.
        with pipeline.store.locked(destination):
            if (destination / "plan.json").exists():
                raise PipelineError(
                    "This run name already exists. Choose a new name or execute its retained plan."
                )
            pipeline.store.write(destination / "review.json", review)
        return {**review, "review_path": str(destination / "review.json")}
    if worksheet is None and (
        len(preview["filters"]) != 1
        and not (partial and preview["filters"])
        or not any(
            chart["grain"] == "total"
            and (chart["number_format"] == "n#,##0" or (partial and chart["number_format"] is None))
            for chart in preview["charts"]
        )
    ):
        raise PipelineError(
            "This route requires one chart filter and a whole-number KPI for browser verification."
        )
    steps = [
        (key, label)
        for key, label in STEPS
        if worksheet is None or key not in {"headers", "actions"}
    ]
    if worksheet is not None:
        steps = [
            (
                key,
                {
                    "values": "Compare the saved worksheet binding and values with PostgreSQL.",
                    "acceptance": "Reopen the saved worksheet visual and verify its type and layout.",
                }.get(key, label),
            )
            for key, label in steps
        ]
    with pipeline.store.locked(destination):
        if (destination / "plan.json").exists():
            raise PipelineError(
                "This run name already exists. Choose a new name or execute its retained plan."
            )
        snapshot = destination / ("source" + source.suffix.lower())
        shutil.copyfile(source, snapshot)
        if pipeline.store.digest(snapshot) != fingerprint:
            raise PipelineError("Source workbook changed during planning.")
        plan.update(
            {
                "status": "planned",
                "model_evidence": candidate["path"],
                "target_name": (worksheet or dashboard) + " - " + name,
                "objects": plan_objects(
                    preview, candidate, settings.get("STRATEGY_DASHBOARD_TEMPLATE_ID")
                ),
                "estimated_seconds": sum(STAGE_SECONDS[key] for key, _ in steps),
                "steps": [
                    {"key": key, "description": label, "estimated_seconds": STAGE_SECONDS[key]}
                    for key, label in steps
                ],
            }
        )
        if worksheet is not None:
            plan["worksheet"] = worksheet
        pipeline.store.write(destination / "model/deployment.json", candidate["state"])
        pipeline.store.write(destination / "model/plan.json", candidate["reference"])
        plan["model_snapshot_digests"] = {
            name: pipeline.store.digest(destination / "model" / name)
            for name in ("deployment.json", "plan.json")
        }
        pipeline.store.write(destination / "plan.json", plan)
    return plan


def run_zoned(pipeline, name, *, check_browser, create_verified_dashboard, worker_command):
    run = folder_for(pipeline, name)
    if not (run / "plan.json").is_file():
        raise PipelineError("Create and inspect a zoned migration plan before running it.")
    with pipeline.store.locked(run):
        spec = pipeline.store.read(run / "plan.json")
        if spec.get("status") == "needs_review":
            raise PipelineError(spec["reason"])
        source = run / ("source" + Path(spec["source"]).suffix.lower())
        if pipeline.store.digest(source) != spec["source_file_sha256"]:
            raise PipelineError("The source snapshot changed after planning.")
        if any(
            pipeline.store.digest(run / "model" / filename) != signature
            for filename, signature in spec.get("model_snapshot_digests", {}).items()
        ):
            raise PipelineError("The model evidence snapshot changed after planning.")
        model = pipeline.store.read(run / "model/deployment.json")
        original = Path(spec["model_evidence"])
        out = run / "dashboard"
        journal = run / "result.json"
        state = (
            pipeline.store.read(journal)
            if journal.exists()
            else {
                "name": name,
                "dashboard": spec["dashboard"],
                "source_sha256": spec["source_sha256"],
                "steps": {},
            }
        )
        if state.get("status") == "succeeded":
            return state
        if spec.get("worksheet"):
            state["worksheet"] = spec["worksheet"]
        step_labels = {step["key"]: step["description"] for step in spec.get("steps", [])}
        state.update(status="running", reason=None)
        pipeline.store.write(journal, state)

        def progress(key):
            state["current_step"] = key
            pipeline.store.write(journal, state)
            pipeline.console.migration_progress(
                STAGE_SECONDS, state["steps"], key, step_labels.get(key, dict(STEPS).get(key))
            )

        try:
            check_browser()
            progress("bind")
            settings = pipeline.ports.credentials(pipeline.root)

            def verified():
                state["steps"]["bind"] = "succeeded"
                progress("create")

            def created(target):
                state.update(
                    dashboard_id=target["dashboard_id"],
                    evidence=str(out.relative_to(pipeline.root)),
                )
                state["steps"]["create"] = "succeeded"
                pipeline.store.write(journal, state)

            create_verified_dashboard(
                settings, source, name, spec, model, original, out, verified, created
            )

            def invoke(key, script, arguments=()):
                if state["steps"].get(key) == "succeeded":
                    return
                progress(key)
                pipeline.console.say(step_labels.get(key, dict(STEPS)[key]), progress=True)
                command = worker_command(script, "--dashboard", out, *arguments, unbuffered=True)
                if pipeline.runner(
                    command,
                    run / "logs" / (key + ".log"),
                    lambda msg: pipeline.console.say(msg, progress=True),
                ):
                    raise PipelineError(
                        f"Stage {key} stopped. See {run.relative_to(pipeline.root)}/logs/{key}.log."
                    )
                state["steps"][key] = "succeeded"
                pipeline.store.write(journal, state)

            script = "author_zoned_dashboard"
            invoke("visuals", script)
            if not spec.get("worksheet"):
                invoke("headers", script, ("--add-headers",))
                invoke("actions", script, ("--wire-actions",))
            for key, flag in (
                ("numbers", "--format-numbers"),
                ("colors", "--color-marks"),
            ):
                invoke(key, script, (flag,))
            arguments = ("--model", str(run / "model"))
            if spec.get("worksheet"):
                invoke("values", "validate_zoned_dashboard", arguments)
                invoke("acceptance", script, ("--verify-only",))
            else:
                invoke("values", "validate_zoned_dashboard", (*arguments, "--check-actions"))
                invoke("acceptance", script, ("--verify-actions",))
                if not pipeline.store.read(out / "native-acceptance.json")["passed"]:
                    raise PipelineError("Native dashboard acceptance did not pass.")
            state.update(status="succeeded", current_step=None, completed_at=pipeline.store.now())
            progress(None)
        except KeyboardInterrupt:
            state.update(status="interrupted", reason="Execution interrupted.")
            pipeline.store.write(journal, state)
            raise
        except Exception as exc:
            state.update(status="failed", reason=pipeline.console.redact(str(exc)))
        pipeline.store.write(journal, state)
        return state
