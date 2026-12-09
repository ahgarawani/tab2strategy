# Notes for AI agents

This repository migrates Tableau workbooks to Strategy (MicroStrategy) Cloud: Tableau measures become Mosaic model metrics, and dashboards are rebuilt in Strategy's visualization layer, each checked against the same PostgreSQL data Tableau reads. Codex reads this file directly; Claude Code reads it through `CLAUDE.md`. People should start with [docs/agents.md](docs/agents.md).

## Rules that always apply

1. **Ask before every write to Strategy**, each time, naming the Strategy host and project (`./migrate doctor --live` shows them). These write: `./migrate run`, `resume`, `run-workbook`, `run-zoned`, `models --apply`, `import-extract --datasource`, `debug … step|continue|rerun`, the Strategy scripts in `tools/` and the workers in `tab2strategy/interfaces/commands/`. A preview is always available: run it first and show it. In the TUI, never press Enter on a plan preview without the user's go-ahead.
2. **Ask before local changes that are hard to undo**: `./init` or `./dev env` in a repository the user already uses, `import-extract --apply --replace` (drops a database), deleting anything under `outputs/`. Do not stop or change the user's running Docker containers.
3. **Never commit** `.env`, `.env.*`, `secrets/`, `inputs/`, `outputs/`, workbooks, extracts, Tableau logs or real client data. Commit only on a branch, and only when asked.
4. **Never print secrets.** `./migrate settings` hides them; a person enters one with `./migrate settings KEY --stdin`.
5. **Deterministic first.** The pipeline is deterministic Python ([migration policy](docs/migration-policy.md), binding). Use its commands for everything they cover. Agent help is a **temporary exception** for the gaps ([decision 1](docs/decisions.md#1-fixed-rules-no-ai-no-guessing)): label it as agent-assisted, check it, and capture what you learn as a translation, a recipe or a model spec so the pipeline does it alone next time.
6. **Tableau's numbers decide.** Matching the warehouse proves only that Strategy computes our SQL. Get Tableau's readings where you can (skill `t2s-capture-tableau-readings`). Anything without them is provisional: never a permanent rule.

## Find your way

| You need | Look at |
| --- | --- |
| State of the estate, runs, dashboards | `./migrate --json status`, `runs`, `progress`, `list`, `reviews` |
| What the tool converts so far | `./migrate supported`, [docs/supported.md](docs/supported.md) |
| Whether the environment works | `./migrate doctor` (`--live` reads Strategy) |
| Every command | `./migrate --help`, `./migrate COMMAND --help`; the TUI is `./migrate` |
| Concepts and vocabulary | [docs/concepts.md](docs/concepts.md), `./migrate glossary` |
| How the code is laid out | [docs/architecture.md](docs/architecture.md), [docs/code-walkthrough.md](docs/code-walkthrough.md) |
| Running a migration | [docs/operations.md](docs/operations.md) |
| What is missing, and why | [docs/roadmap.md](docs/roadmap.md), [docs/decisions.md](docs/decisions.md) |

Every command takes `--json` for machine-readable output. Settings are in `.env` (`./migrate settings`); local state is under `outputs/` (one copy per clone, never shared).

## Skills

Both Claude Code and Codex load these from the repository (`.claude/skills/` and `.agents/skills/`, kept identical by `tools/sync_skills.py`):

| Skill | Use it to |
| --- | --- |
| `t2s-migrate-workbook` | migrate a whole workbook: pipeline first, other skills for the gaps, then a report of what was deterministic, agent-assisted or not migrated |
| `t2s-import-workbook-data` | bring a .twbx's extract data into its own PostgreSQL database and connect it to Strategy |
| `t2s-capture-tableau-readings` | get Tableau's own numbers from Tableau Desktop's log, or gently from Tableau Desktop |
| `t2s-translate-calculations` | translate calculations no rule converts, as reusable operator translations |
| `t2s-model-schema-in-mosaic` | model several tables, keys and relationships in Mosaic, and record a model spec |
| `t2s-replicate-dashboards` | rebuild dashboards no recipe covers, then capture new chart recipes |
| `t2s-diagnose-run` | find out, read-only, why a run failed |
| `t2s-triage-reviews` | explain review items and draft decisions for a person |
| `t2s-graduate-rules` | turn repeated translations into built-in rules |
| `t2s-setup-instance` | set up a clone and an own Strategy instance |
| `t2s-cleanup-plan` | draft an exact-ID plan to retire objects an experiment created |

## Changing the code

- Read the [development guide](docs/development.md). Run `./dev check` (lint and tests) before proposing a change; chain checks with `&&` so a failure stops the commit.
- Docs are part of a change: update the page that describes what you changed. `docs/supported.md` is generated (`./migrate supported --markdown > docs/supported.md`).
- After editing a skill in `.agents/skills/`, run `.venv/bin/python tools/sync_skills.py`; a test fails while the two copies differ.

## Sandboxes and permissions

- **Codex** runs commands in a sandbox. Strategy calls need network access and the warehouse needs the Docker socket; both are blocked in the default `workspace-write` sandbox. See [docs/agents.md](docs/agents.md#codex) for the settings, and ask the user rather than escalating on your own.
- **Claude Code** asks before commands that are not allowed in its settings; keep it that way for every Strategy write.
- **Computer use and browsers:** reuse an existing window, open at most one, close what you opened, and warn the user before you start (skill `t2s-capture-tableau-readings`).
