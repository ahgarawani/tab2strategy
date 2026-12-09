# Working with an AI agent

You can use Claude Code or Codex with this repository. Both find their instructions in [AGENTS.md](../AGENTS.md) (Claude Code through [CLAUDE.md](../CLAUDE.md)) and load the repository's skills: step-by-step procedures for the work the deterministic pipeline cannot do yet.

## What agents may do, and what stays deterministic

The migration pipeline is deterministic Python: the same workbook always gives the same plan, and anything it cannot convert with certainty goes to review ([decision 1](decisions.md#1-fixed-rules-no-ai-no-guessing)). That remains the goal. Until the pipeline covers more, agent help is allowed as a **temporary exception**, on three conditions:

1. **Labelled.** Work done with agent help is reported as agent-assisted, never mixed with what the pipeline did. The whole-workbook skill writes a report that separates the two.
2. **Checked.** Numbers are compared with the warehouse and, wherever possible, with Tableau's own readings ([below](#tableaus-numbers-without-a-tableau-server)). What is not checked against Tableau is labelled so.
3. **Captured.** What the agent works out becomes something the pipeline reads: an operator translation (`rules/metric_translations.json`), a chart recipe (code and tests, on a branch), or a Mosaic model spec (`outputs/mosaic_specs/`). The next run of the pipeline then does that part alone. A translation or recipe made without Tableau readings is **provisional**: it can finish one migration, but it is not a permanent rule.

Agents ask before every write to Strategy, naming the host and project. Previews are always available and come first.

## The skills

| Skill | Purpose | Deterministic part it drives |
| --- | --- | --- |
| `stc-migrate-workbook` | Migrate a whole .twb or .twbx; report what was deterministic, agent-assisted or not migrated, and what the pipeline gains | all of the commands below |
| `stc-import-workbook-data` | Bring a .twbx's extract data into its own PostgreSQL database, reachable by Strategy through SDS | `./migrate import-extract` |
| `stc-capture-tableau-readings` | Get Tableau's own numbers without a Tableau Server | `./migrate tableau-readings` |
| `stc-translate-calculations` | Translate calculations no rule converts | `./migrate translate`, `models` |
| `stc-model-schema-in-mosaic` | Model several tables, keys and relationships in Mosaic | `./migrate models` (single tables) |
| `stc-replicate-dashboards` | Rebuild dashboards no recipe covers, then add recipes | `./migrate run-workbook --zoned` |
| `stc-diagnose-run` | Explain a failed run, read-only | `status`, `debug`, `inspect` |
| `stc-triage-reviews` | Explain review items, draft decisions | `reviews`, `review-template` |
| `stc-graduate-rules` | Turn repeated translations into built-in rules | the Mosaic rules |
| `stc-setup-instance` | Set up a clone and an own Strategy instance | `./init`, `doctor` |
| `stc-cleanup-plan` | Draft an exact-ID plan to retire an experiment's objects | `tools/cleanup_demo_estate.py` |

The skills live in `.agents/skills/` (Codex reads them there) and are copied to `.claude/skills/` (Claude Code). Edit the first, then run `.venv/bin/python tools/sync_skills.py`; a test fails while the copies differ.

Ask in plain words, for example *"migrate inputs/Sales.twbx"* or *"why did run sales-1208 fail?"*; the agent picks the skill. You can also name one: `/stc-migrate-workbook` in Claude Code, `$stc-migrate-workbook` in Codex.

## A migration with agent help

```mermaid
flowchart LR
    W["Workbook (.twbx)"] --> I["import-extract<br/>own database + SDS datasource"]
    I --> R["tableau-readings<br/>Tableau's numbers"]
    I --> M["models<br/>rules + translations"]
    M -->|"! not converted"| T["agent: translate"]
    T --> M
    M --> D["run-workbook --zoned<br/>recipes"]
    D -->|"needs review"| B["agent: build in Library,<br/>capture recipe"]
    B --> D
    R -.-> T
    R -.-> B
    D --> P["report: deterministic /<br/>agent-assisted / not migrated"]
```

## Tableau's numbers without a Tableau Server

A genuine check compares Strategy with what **Tableau** shows, not only with the warehouse. Without a Tableau Server licence, there are two ways:

- **Tableau's query log (preferred).** Open the workbook in Tableau Desktop and show each sheet once. The command reads Tableau Desktop's own `Documents/My Tableau Repository/Logs`, or copies of it in `outputs/tableau_logs/`. Tableau logs every query it sends: that SQL is Tableau's own compilation of the calculations. `./migrate tableau-readings --source WORKBOOK --save` runs those queries again, on the workbook's own extract with Tableau's engine or read-only on PostgreSQL, and checks each returns the row count Tableau logged. Table calculations and other work Tableau does after the query are not in the SQL.
- **Reading values in Tableau Desktop**, by you or by the agent with computer use. The agent warns you first, reuses an open Tableau window, opens at most one workbook, and closes only what it opened. You can refuse; the work then continues and is marked as not validated against Tableau.

The log format is Tableau's and undocumented. The reader was checked on real Tableau Desktop 2026.3 logs: all 52 queries logged for the ENERGY accelerator, and the PostgreSQL queries of the generalization workbooks, replayed with Tableau's row counts.

## Work already done is skipped

Agents and the commands both check what exists before doing it again: an imported database (same workbook), its datasource, logs already read, saved translations, models already created and runs with journals. The skills read `outputs/agent_runs/<workbook>-*/report.json` and `created.json` before building anything, and the whole-workbook report says which steps were skipped.

## Claude Code

Claude Code reads `CLAUDE.md`, which imports `AGENTS.md`, and loads skills from `.claude/skills/`. It asks before running commands that its permission settings do not allow; leave Strategy writes un-allowed so it always asks. Browser and computer-use work needs the corresponding Claude Code features enabled by you.

## Codex

Codex reads `AGENTS.md` and loads skills from `.agents/skills/`. Its commands run in a sandbox:

- `workspace-write` (default) lets it change the repository but blocks network access, so it cannot reach Strategy Cloud or the warehouse on `127.0.0.1`. To allow network access in that sandbox, add to `~/.codex/config.toml`:
  ```toml
  [sandbox_workspace_write]
  network_access = true
  ```
- Docker commands (the warehouse, SDS) may still fail inside the sandbox. Run Codex with `--ask-for-approval on-request` so it asks to run such a command outside the sandbox, and approve case by case.
- Avoid `--sandbox danger-full-access` on your own machine: it removes the sandbox entirely.

## What agents must not do

The rules in [AGENTS.md](../AGENTS.md#rules-that-always-apply) apply to both: no Strategy write without asking, no commits of data, settings or outputs, no secrets in output, no changes to your running containers.
