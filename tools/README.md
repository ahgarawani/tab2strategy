# Operator tools

Stand-alone scripts for setting up and checking the environment around the migration tool. They are not part of the migration workflow itself. Run them from the project folder with `.venv/bin/python tools/<script>.py`. Most need the Strategy extra (`./dev setup --live`) and Strategy settings in `.env`.

**Read a script's first lines before running it.** Several have no `--help` option and act as soon as they start.

| Script | Contacts | Effect |
| --- | --- | --- |
| `validate_warehouse.py` | Local PostgreSQL | Read-only checks of the reader users' privileges. Needs the reader passwords in the environment. |
| `start_sds.sh` | Docker | Loads the pinned SDS image if needed and starts the SDS agent. See [SDS setup](../docs/sds-setup.md). |
| `verify_sds.py` | Docker, local SDS | Read-only checks of the local SDS container and its network. |
| `probe_strategy_sdk.py` | Strategy | Read-only SDK discovery. Writes a summary under `outputs/strategy_discovery/`. |
| `provision_strategy_sds.py` | Strategy | **Creates or reuses** the Strategy datasource that reaches the warehouse through SDS, and writes its ID into `.env`. |
| `strategy_warehouse_check.py` | Strategy | Checks that a workbook's table is reachable through the configured Strategy datasource (`--path WORKBOOK`). |
| `export_dashboard_pdf.py` | Strategy | Exports a saved dashboard to PDF (`--dashboard RUN_DASHBOARD_JSON --output FILE`). |
| `cleanup_demo_estate.py` | Strategy | **Deletes** the Strategy objects listed by exact ID in a reviewed plan (`--plan FILE`). Only deletes with `--commit`, and records a retirement ledger. |
