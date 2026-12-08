---
name: stc-model-schema-in-mosaic
description: Reproduce a workbook database's PostgreSQL schema as a Strategy Mosaic model as closely as possible (every table, column types, keys and the relationships between tables), beyond what ./migrate models does for single tables, and record the result as a model spec the future schema-modeling module will read. Use when a workbook joins several tables, or a dashboard needs attributes and relationships the deterministic onboarding does not create.
---

# Model a database schema in Mosaic

`./migrate models` creates one Mosaic model per table, with attributes only and the metrics the rules or translations cover. It does not model several tables, relationships, keys, hierarchies or calculated attributes. Until a schema-modeling module exists (`docs/roadmap.md`, "Mosaic schema modeling"), this skill does that work with agent help and leaves a spec so the module can do it deterministically later.

**This writes to Strategy.** Ask the user before creating or changing anything, naming the Strategy host, project and datasource. Work only in their own project (`docs/own-instance.md`); models in a shared project belong to the Strategy team (decision 7, `docs/decisions.md`).

## 0. Check what exists

If `outputs/mosaic_specs/<database>/` already holds `model.json` and `created.json`, the model was (partly) built: continue from them, never build a second model for the same tables. `./migrate models --source …` shows single-table models already made, including attributes-only ones.

## 1. Read the schema exactly (read-only)

Connect as `poc_migration_ro` (password `POC_READER_PASSWORD`) to the workbook's database (`outputs/warehouse/databases.json` names it; the configured warehouse is `PGDATABASE`), and read from `information_schema` and `pg_catalog`:

- tables and columns with types and nullability;
- primary keys and unique constraints;
- foreign keys; when there are none (extract imports have none), find candidate keys: columns whose values are unique in one table (`COUNT(DISTINCT c) = COUNT(*)`) and contained in another (`NOT EXISTS` anti-join returns nothing). Present candidates to the user; never assume a join.
- the workbook's own relationships: in the `.twb`, `<relation type='join'>` clauses and object-graph relationships, with their join type and cardinality.

Write it as `outputs/mosaic_specs/<database>/schema.json`.

## 2. Plan the model

Write `outputs/mosaic_specs/<database>/model.json` before touching Strategy:

```json
{
  "database": "wb_…", "datasource_id": "…",
  "tables": [{"name": "schema.table", "attributes": [{"column": "c", "name": "src_c", "datatype": "string", "form": "ID"}]}],
  "relationships": [{"from": "schema.a.c", "to": "schema.b.c", "cardinality": "many_to_one", "evidence": "foreign key | uniqueness check | workbook join"}],
  "keys": [{"table": "schema.a", "columns": ["c"]}],
  "not_modeled": [{"what": "…", "why": "…"}]
}
```

Follow the deterministic conventions so the pipeline can find and reuse what you build: attribute names `src_<column>`, one attribute per physical column, the table bound to the exact `schema.table` on the configured datasource (the pipeline checks these bindings: `matching_models` in the code).

For a single table with no relationships, stop and use `./migrate models --apply` instead: it is deterministic.

## 3. Build it

Prefer the REST endpoints the code already uses and learn their payloads from it, rather than guessing: `stc_migration/adapters/strategy/deploy.py` (`Deployment`: model, tables, attributes, publish) and `stc_migration/adapters/workers/onboard_mosaic_table.py`. Mosaic Studio in a browser is the fallback for what the API does not cover (relationships may need it); if you use a browser, use one tab, and close it when done.

Record every Strategy object you create (ID, type, name) in `outputs/mosaic_specs/<database>/created.json` as you go, so the user can review or retire them (`stc-cleanup-plan`).

## 4. Check it

- Publish, then query each table's row count and each relationship's join through the model, and compare with the same SQL on the warehouse.
- Use `./migrate models --source …` afterwards: tables the model already binds show as "already in a checked model" only once metrics are reconciled. Add metrics with `./migrate models --apply` where the rules or translations cover them.

## Output for the future module

`schema.json` + `model.json` + `created.json` are the inputs and outputs the schema-modeling module will reproduce. In the migration report, mark this step **agent-assisted**, list what was modeled and what was not (and why), and note: "a schema-modeling module reading model.json would make this deterministic".
