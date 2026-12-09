---
name: t2s-import-workbook-data
description: Bring the data packaged inside a Tableau .twbx (its .hyper extracts) into a PostgreSQL database of its own on the local Docker warehouse, write a workbook copy that reads it, and connect it to Strategy Cloud through SDS. Use when someone wants to migrate their own .twbx, or a workbook is refused because it is built on an extract. Not for workbooks that already read PostgreSQL.
---

# Import a workbook's packaged data

The migration pipeline only reads PostgreSQL tables. A `.twbx` built on an extract carries its data as `.hyper` files. This skill copies that data into a database of its own, so that Tableau Desktop, the pipeline and Strategy Cloud (through the SDS agent) all read the same rows.

Almost all of it is deterministic code: `./migrate import-extract`. Your job is to run it in order, read its output, and handle what it reports.

## Before you start

- Read `AGENTS.md` (safety rules). `--apply` writes to the local Docker warehouse; `--datasource` **writes to Strategy**. Ask the user before each.
- `./migrate doctor` must show the warehouse running. If the extract reader is missing, run `./dev setup`.
- Put the `.twbx` in `inputs/`. Never commit it, its data or anything under `outputs/`.

## Steps

0. **Check what is done.** `outputs/warehouse/databases.json` lists imported databases. The commands skip finished work on their own: `--apply` on the same workbook reports "Already imported … skipped" (and rewrites only a missing copy), `--datasource` skips an existing datasource. If the workbook changed since its import, `--apply` stops: ask before `--replace`.

1. **Preview** (reads only the workbook):
   ```bash
   ./migrate import-extract --source "inputs/NAME.twbx"
   ```
   It lists the database (`wb_<name>`), each table (`extract_data.<table>`) with its row count, every column with its new plain name and PostgreSQL type, and the copy it will write: `inputs/NAME (PostgreSQL).twbx`. Show the user this summary.

2. **Check the preview** for what the tool cannot decide alone:
   - `! It joins its tables`: the extract has several related tables. Each is imported, but the pipeline reads one table per data source. Tell the user, and use the `t2s-model-schema-in-mosaic` skill afterwards for the relationships.
   - `holds geography values, copied as text`: maps are not migrated; note it.
   - Both extract layouts are handled: an extract that is the connection itself, and a classic extract of another source (Excel, a file, a database) stored beside it; the copy then reads one PostgreSQL table in place of the original source. Fields the workbook hides are not in the extract, and the model skips them.
   - A type the import cannot copy stops the preview. Report the column and type; do not edit the code to skip it without the user's agreement.
   - Name clashes are resolved with `_2`, `_3`. Mention them.

3. **Import** (local warehouse only; ask first):
   ```bash
   ./migrate import-extract --source "inputs/NAME.twbx" --apply
   ```
   Every table must show ✓: the copy has the same rows and the same number of values per column as the extract. A ✗ names the columns that differ: stop and report them. `The workbook copy reads …` must show ✓.
   If the database already exists from an earlier import, the command says so; `--replace` drops and reloads it (ask first: it deletes that database).

4. **Connect Strategy** (**writes to Strategy**; ask first, naming the Strategy host and project from `./migrate doctor --live`):
   ```bash
   ./migrate import-extract --source "inputs/NAME.twbx" --datasource
   ```
   It creates, or reuses, a datasource named `T2S_<database>_SDS` that reaches the new database through the existing SDS agent. It needs `STRATEGY_SDS_AGENT_ID` and `STRATEGY_SDS_AGENT_NAME` (Settings tab; `docs/sds-setup.md`). Creating a datasource uses no quota the project knows of, but it is a visible object in the user's Strategy project.

5. **Continue with the copy.** From now on, use `inputs/NAME (PostgreSQL).twbx`, never the original: every command on the copy switches to its database and datasource automatically (`outputs/warehouse/databases.json`).
   ```bash
   ./migrate models --source "inputs/NAME (PostgreSQL).twbx"
   ```

## What to tell the user

- Where the data is (database, tables, rows) and that it stays on their machine.
- That the copy keeps every field's original name as its caption, so Tableau Desktop shows the same names; the columns underneath have plain names.
- To open the copy in Tableau Desktop it connects to `localhost`, port `PGHOST_PORT`, as `poc_tableau_ro` with `TABLEAU_READER_PASSWORD` from `.env`. This is also how Tableau's own numbers are captured later (`t2s-capture-tableau-readings`).
- Differences between the extract and PostgreSQL that can change numbers: text comparisons in Tableau extracts are often case-insensitive, PostgreSQL's are not; an extract may have been filtered or aggregated when it was made, and the copy holds exactly what the extract holds.

## When you are done

Record in the migration report (see `t2s-migrate-workbook`): this step is **deterministic** (no agent judgment), with the database, tables, row counts and datasource ID.
