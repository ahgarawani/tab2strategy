---
name: t2s-setup-instance
description: Walk a newcomer through setting up this repository and their own independent Strategy instance (warehouse, settings, sign-in, SDS connection, blank dashboard template, first models), checking each step with the tool's own checks. Use for "set me up", first runs on a fresh clone, or when ./migrate doctor is not OK.
---

# Set up a working instance

The guide is `docs/own-instance.md` (own Strategy project), or for the machine itself `docs/setup-windows.md` and `docs/setup-macos-linux.md` (also joining a team). Follow it; this skill adds the order, the checks and the questions to ask. On a machine without the tools, the bootstrap script installs them and runs `./init`: `bootstrap/windows.ps1` (from Windows PowerShell, not from inside WSL) or `bootstrap/linux-macos.sh`; run it with `--check` (`-CheckOnly` on Windows) first.

## Rules

- Ask before `./init`, `./dev env` or anything that changes `.env` in a repository the user already uses; in a fresh clone it is expected.
- Never print passwords. `./migrate settings` hides secrets; use `./migrate settings KEY --stdin` for the user to enter one.
- Strategy writes (the SDS datasource, models) need the user's go-ahead, naming host and project.

## Steps and their checks

| Step | Command | Done when |
| --- | --- | --- |
| Tools and warehouse | `./init` | it ends without errors; `./migrate doctor` shows the warehouse |
| Strategy sign-in | `./dev env --only strategy`, then `./init --live` | `./migrate doctor --live` shows *Live Strategy discovery* OK; if it lists other projects, the project ID is wrong |
| SDS agent | `docs/sds-setup.md`, `tools/start_sds.sh` | `.venv/bin/python tools/verify_sds.py` passes |
| Datasource | `.venv/bin/python tools/provision_strategy_sds.py` (writes) | `STRATEGY_WAREHOUSE_DATASOURCE_ID` is set |
| Blank template | by hand in Library: one empty Grid, no data | `STRATEGY_DASHBOARD_TEMPLATE_ID` is set |
| Workbooks | copy to `inputs/`, `./migrate sync` | they appear on the Workbooks tab |
| Data of a .twbx | `t2s-import-workbook-data` | the `(PostgreSQL)` copy exists |
| Models | `./migrate models --source …`, then `--apply` (writes) | the preview says nothing to create |

`./migrate doctor` and the TUI's Checks tab (F8) explain each failing check. Troubles: `docs/troubleshooting.md`.

## Docker

The warehouse and SDS run in Docker. If the user has no Docker access, say what is needed (`docs/setup-windows.md`) rather than working around it. Codex runs in a sandbox: Docker and Strategy need it to be allowed (`docs/agents.md`).
