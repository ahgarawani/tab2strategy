---
name: stc-cleanup-plan
description: Draft an exact-ID retirement plan for the Strategy objects an experiment or agent-assisted migration created (dashboards, Mosaic models), for the user to review and run with tools/cleanup_demo_estate.py; never deletes anything itself. Use when the user wants to start over, tidy their project, or undo a trial migration.
---

# Draft a cleanup plan

Deleting in Strategy cannot be undone. This skill only **drafts** the plan; the user reviews it and runs the delete.

## 1. Collect what was created, by exact ID

From local records only, never by name patterns:
- Mosaic models: `outputs/mosaic/**/deployment.json` (`model_id`).
- Zoned dashboards: `outputs/zoned_runs/*/result.json` and their journals.
- Agent-built objects: `outputs/agent_runs/*/created.json`, `outputs/mosaic_specs/*/created.json`.
- Imported databases' datasources: `outputs/warehouse/databases.json` (`datasource_id`; the cleanup tool does not retire datasources: list them for the user to delete in Strategy if they want).

Ask the user which experiment to retire, and what to keep. Shared objects (the team's models, anything not in these records) are never in scope.

## 2. Write the plan

`outputs/cleanup/plan-<date>.json`, in the format `tools/cleanup_demo_estate.py` reads:

```json
{
  "keep_dashboard_ids": ["…"],
  "keep_model_ids": ["…"],
  "retire": [{"id": "…", "kind": "dashboard", "name": "…", "source": "outputs/zoned_runs/RUN/result.json"}]
}
```

Check before showing it: no ID in both `keep` and `retire`; every `retire` entry cites the local record it came from; models that retained dashboards still use are kept unless those dashboards are retired too.

## 3. Hand over

Show the plan as a table (name, kind, ID, from which record). The user runs, after reading it:

```bash
.venv/bin/python tools/cleanup_demo_estate.py --plan outputs/cleanup/plan-<date>.json            # shows the plan
.venv/bin/python tools/cleanup_demo_estate.py --plan outputs/cleanup/plan-<date>.json --commit   # deletes
```

Then suggest deleting the matching local records (the run and model folders), so the tool does not look for objects that no longer exist; ask before deleting anything.
