# Migration report template

Write both files under `outputs/agent_runs/<workbook>-<YYYYMMDD>/`. They stay local (outputs/ is never committed).

## report.json

```json
{
  "workbook": "inputs/NAME.twbx",
  "workbook_sha256": "…",
  "date": "YYYY-MM-DD",
  "agent": "Claude Code | Codex",
  "strategy": {"host": "…", "project_id": "…"},
  "data": {"database": "wb_…", "tables": [{"name": "extract_data.x", "rows": 0}], "datasource_id": "…"},
  "items": [
    {
      "kind": "table | model | metric | dashboard | chart | control",
      "name": "…",
      "how": "deterministic | agent-assisted | not-migrated",
      "evidence": "tableau-log | tableau-desktop | warehouse-only | none",
      "detail": "what was done, or why not",
      "strategy_ids": ["…"],
      "run": "run name, if the pipeline did it"
    }
  ],
  "gains": [
    {"kind": "translation | recipe | model-spec", "id": "…", "where": "rules/metric_translations.json | branch name | outputs/mosaic_specs/…", "permanent": true, "next_time": "what the pipeline now does alone"}
  ],
  "remaining_gaps": [{"what": "…", "roadmap": "docs/roadmap.md#…"}]
}
```

`permanent` is false for provisional translations and for recipes checked only against the warehouse.

## report.md

```markdown
# Migration of NAME — DATE

Strategy: HOST, project PROJECT. Agent: AGENT.

## Summary
N of M dashboards migrated by the pipeline; K built with agent help; J not migrated.
Metrics: A by rules, B by saved translations (C provisional), D not migrated.

## Done by the deterministic pipeline
## Done with agent help
## Not migrated
## Not validated against Tableau
## What the pipeline gains for next time
| Gain | Where | Permanent | The pipeline now does alone |
## Remaining gaps
```
