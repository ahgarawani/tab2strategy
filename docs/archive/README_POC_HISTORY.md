> Historical README preserved during repository initialization. Links have been adjusted for the archive. Use the root README and docs/README.md for current instructions.

# STC Representative Migration POC — real Tableau + real Strategy + independent PostgreSQL

**Unified CLI:** use bare `./migrate` for the tabbed TUI, or `plan → inspect → run`:

```bash
./migrate plan --source inputs/demo/my_mosaic_lab.twb --name my-lab --tableau-export outputs/training/tableau_exports/requests.tsv
./migrate inspect my-lab ir --pager
./migrate run my-lab
./migrate status my-lab
```

Plan is offline; run writes to genuine Strategy. `resume`, `validate`, `runs`,
`artifacts`, inventory/review commands, color output and ANSI-free `--json` are
documented in [CLI_GUIDE.md](../CLI_GUIDE.md). The operating-guide exercise now
uses this interface rather than individual scripts. The new orchestrator has
passed a real model-reuse, dashboard-authoring, resume and reconciliation run.

**Active demo:** two curated Tableau workbooks under `inputs/demo`, two retained
Strategy dashboards, and one POC Mosaic model consumed by the Requests bar.
Older POC dashboards/models have been retired; historical source files and evidence
remain for audit. The [operating guide](../FRAMEWORK_OPERATING_GUIDE.md) now makes
Mosaic creation, publication, reconciliation and visual consumption mandatory in
the exercise. [Education and real IR walkthrough](../training/EDUCATION_AND_IR_WALKTHROUGH.md)
maps relevant courses to the code and explains actual model/visual definitions.
Chart type, values and explicit blue match; full visual identity remains open.

**Migration control CLI:** run `./migrate sync`, `./migrate status`,
`./migrate list --kind dashboard`, and `./migrate reviews`. The
[operating guide](../FRAMEWORK_OPERATING_GUIDE.md) explains source extraction,
real Mosaic construction, review decisions/JSON overlays and visual-parity gates.
The 2026-11-15 Desktop run loaded twelve additional source workbooks and exported
their initial views; complete workbook/visual/interaction equivalence remains open.

**Focused course manual:** [PDF](../study/FOCUSED_STRATEGY_COURSE.pdf) and
[editable Word](../study/FOCUSED_STRATEGY_COURSE.docx) consolidate the requested
41 courses, emphasize data preparation, include guided practice and index 288
original exercises. Demo tools and verification boundaries are highlighted;
mobile development is excluded. The selected original exercise resources are
prepared by `tools/training/prepare_focused_course_resources.py` without executing them.

**Stress testing:** [departmental estate](STRESS_ESTATE.md) adds four
seed-derived workbook candidates, rule-based visual instructions, independent
raw-row reconciliation and a human-review queue. These new source candidates
require real Tableau execution before source-equivalence claims.
The 2026-11-14 target run verified **eight genuine Strategy dashboards / twenty
native visuals**; four unsupported dashboards were rejected. See the
local execution report and dashboard links (`outputs/stress_estate/REPORT.md`).

**Presenting the demo:** start with the [presenter study guide](../training/DEMO_STUDY_GUIDE.md),
then use its manual labs, courseware page map and presentation runbook. A printable
[study pack](../study/PRESENTER_STUDY_PACK.pdf) and
[quick reference](../study/QUICK_REFERENCE.pdf) accompany the notes.
The [course exercise workbook](../study/COURSE_EXERCISES.md) incorporates the
supplied exercise ZIP, with prepared files, page references, checked totals and
an adapted read-only Python notebook. Prepare it locally with
`.venv/bin/python tools/training/prepare_course_exercises.py`.

**Status:** The selected NYC311 Resolution dashboard has been migrated into two genuine Strategy horizontal bar charts through Python scripts, with numerical checks against SQL and saved genuine Tableau exports. Chart authoring uses an explicit deterministic headless UI fallback; the visual path uses report-local SQL projections. Direct Mosaic-backed visual migration, pixel-perfect formatting and general estate migration remain unfinished. See [the reproducible two-chart demo](TWO_CHART_DEMO.md).

**API qualification update (2026-11-14):** native two-bar template cloning now works
without a browser, with persistence and exact result preservation. Two separate
native grids reuse one Mosaic metric and match SQL at different grains. Arbitrary
chart construction and template field rebinding remain unqualified. See
[results and proposed alternatives](API_AUTHORING_QUALIFICATION.md).

This project deliberately does **not** ship imitation Tableau/Strategy interfaces. It supplies a standalone synthetic warehouse, three realistic migration design specifications, a Dockerized orchestration client, Tableau REST download, offline workbook XML inventory, Mosaic Studio import candidate YAML, genuine Strategy REST probing, and a numerical comparison harness.

## Target architecture

```text
                              (same source data, no copied CSV intermediary)
          REAL TABLEAU SERVER / CLOUD    REAL STRATEGY LIBRARY / MOSAIC
                 |                         |
                 | PostgreSQL connector    | PostgreSQL connector / SDS
                 +------------+------------+
                              |
                 PostgreSQL 16 warehouse
         crm | billing | planning | itops | networkops | mart
                    (separate Docker container)
                              |
            migration worker (Docker/Python)
     Tableau metadata → conservative IR + review queue
         ├ direct Mosaic REST semantic subset
         ├ SQL report → headless native chart authoring
         └ candidate Ossie YAML (import unverified)
       API results ↔ independent SQL / Tableau exports
```

**Important:** The warehouse is a separate persistent database service, not SQLite and not embedded in either BI platform. It can be deployed on another Linux host or a controlled VM without changing the model. The local Compose deployment binds port 54329 to `127.0.0.1` only. Cloud services cannot connect to localhost on your laptop. For a cloud-to-cloud test, run this database on a **secure, reachable** VM or managed PostgreSQL service with TLS, IP restrictions or approved private connectivity. Strategy MCE/MCS can use the vendor's Secure Data Service (SDS) if available and approved. Tableau Cloud can use Bridge for approved private data connectivity. Never publish an unauthenticated database port to the public Internet.

See [implementation audit and prioritized plan](../IMPLEMENTATION_STATUS.md) and [execution evidence](../../TEST_EVIDENCE.md) for current verification.

## 1. Prerequisites

- Docker Engine and Compose v2 on Windows/WSL2 or Linux.
- Real Tableau Desktop + Tableau Server or Tableau Cloud instance, Creator privileges to author/publish workbooks, and personal access token to download them.
- Real Strategy environment with appropriate modeling/report/dashboard authoring privileges and Library access. The example scripts create native reports/dashboards; optional Playwright dependencies are required for the chart-authoring fallback.
- For native Tableau Server-in-Container instead of Tableau Cloud: Tableau server RPM + official container setup tool + Tableau license and sufficient memory. **The compose file does not contain an unlicensed Tableau image.**
- If using Strategy Cloud with local PostgreSQL: approved database reachability/SDS as applicable.

## 2. Start the independent warehouse

```bash
cp .env.example .env
# Set all three strong read-only account passwords plus admin password.
chmod 644 warehouse/01_schema.sql
docker compose up -d warehouse
docker compose --profile provision run --rm provision
```

The database contains ~95k invoice-payment facts, 7k accounts, 345 monthly targets, ~9.5k IT tickets, 42k network incidents and governed aggregation views. Every record is synthetic. Values are **not STC data**.

**Connect from Tableau Desktop** (on your computer): PostgreSQL connector, `127.0.0.1:54329`, database `stc_poc`, username `poc_tableau_ro`, and the password from `.env`.

**Connect from Strategy running on the same Docker network** (if your licensed deployment supports attaching to it): host `warehouse`, port 5432, user `poc_strategy_ro`. **From a separate host or cloud:** use the real reachable hostname/approved connectivity; `warehouse` is only a Docker DNS name inside this Compose project.

Examples of the views to browse: `mart.finance_vs_target`, `mart.it_monthly`, `mart.network_daily`. The raw source systems are separate `billing`, `crm`, `planning`, `itops`, and `networkops` schemas.

## 3. Run real-database assessment and reference queries

```bash
docker compose run --rm migration
# Creates outputs/pilot_readiness.json, reference CSVs, and candidate Mosaic YAML.
```

The generated reference CSVs **come from PostgreSQL itself**, not simulated dashboards. The published Tableau/Strategy outputs must be exported independently from the real products and compared.

If you want to regenerate only candidate semantic files:

```bash
docker compose run --rm migration python -m service.cli ossie
```

## 4. Build actual Tableau dashboards (human-authored pilot)

Use `docs/training/NATIVE_DASHBOARD_RECIPES.md`. The Finance pilot is intentionally representative of STC's complex worksheets: 24-sheet target specification, multiple conceptual sources, two dashboards, LOD, running totals, parameters, drilldown, blended metric grain and subscriptions. **These sheets are design targets, not pre-created .twb files.** Build at least the 8-visualization Finance Control Tower first in Tableau Desktop, using the PostgreSQL view. Then optionally build the complex raw-table model in a second workbook to exercise joins and LOD behavior.

Publish the workbook to actual Tableau Server/Cloud. Get its workbook ID and run:

```bash
docker compose run --rm migration python -m service.cli tableau-fetch --workbook-id YOUR_REAL_TABLEAU_ID
docker compose run --rm migration python -m service.cli tableau-analyze --path /app/inputs/YOUR_DOWNLOADED_WORKBOOK.twb
```

The first command uses the genuine Tableau Server Client and PAT environment variables. It downloads the workbook without embedded extracts; this may require real network/authentication configuration. The second analyzes a file on disk. XML parsing is intentionally a limited subset.

## 5. Build and validate real Mosaic model

- Open real Strategy Library > Create New > Mosaic Model.
- Either connect to `mart.finance_vs_target` directly through your real PostgreSQL datasource, **or** import the generated `outputs/finance_collections_candidate_ossie.yaml` in Studio.
- In **Sources > Import Ossie YAML File**, map `PG_STC_POC` to the **actual** PostgreSQL datasource and `mart` namespace. Verify SQL, attribute roles, metrics and source mappings. The candidate YAML has not been live-import validated.
- Mosaic import does not recreate Tableau worksheets and dashboards. Create the Strategy dashboard using Library's editor with the same chart specifications; record its real dashboard ID.
- Verify filter order, numeric grain, read-only PostgreSQL connectivity, user identity and security. Manual approval required.

Genuine Strategy dashboard REST probe:

```bash
docker compose run --rm migration python -m service.cli strategy-probe --dashboard-id YOUR_REAL_STRATEGY_ID
```

`strategy-probe` uses `POST /api/auth/login` and `GET /api/dossiers/{id}/definition` against your real HTTPS Strategy Library API, and saves only dashboard structure. **It does not pretend that `POST /api/dossiers/instances` publishes a persisted dashboard.**

## 6. Real results parity check

Export the **same grouping, filters, date period, and named measures** to CSV from both Tableau and Strategy. Ensure column names are identical, for example `period,region,segment,collected` for a monthly collection comparison. Save files in `inputs/` and run:

```bash
docker compose run --rm migration python -m service.cli compare \
 --source /app/inputs/tableau_monthly.csv \
 --target /app/inputs/strategy_monthly.csv \
 --keys period,region,segment \
 --tolerance 0.01
```

For the warehouse reference CSVs, ensure identical columns/filters before comparing. The tool detects missing/duplicate business keys, missing fields and numeric mismatches; it exits nonzero on failure. It **cannot** compare two unrelated dashboards by merely pointing them at the same DB.

## Why this is closer to real STC work

The STC inventory assessment reports **192 unique workbooks, 699 dashboards, 5,871 sheets**, with 84 workbooks exceeding 20 sheets. The real estate contains Finance, IT, CAD Demand, CBU, EBU and Network work; sources include Teradata, sqlproxy, Oracle, Excel, SQL Server and composite connections. This POC has **three representative synthetic domains**, 63 worksheet design targets, 4 target dashboards, 29 visualization design targets, multiple read-only schemas and planned complexity exceptions. It intentionally tests complex business semantics rather than treating all sheets as equivalent. These are scenario designs, not native content already created in the vendor platforms.

## What is automated / not automated

| Step | Status |
|---|---|
| Provision independent PostgreSQL and synthetic realistic source data | Locally executed on PostgreSQL 16; see TEST_EVIDENCE.md |
| Produce business-grain SQL reference CSVs | Code implemented; executes on real PostgreSQL when deployed |
| Download genuine Tableau workbook | Tableau REST adapter implemented; requires live site and PAT |
| Inventory workbook XML | Conservative extractor from previous POC; may miss complex Tableau metadata |
| Generate candidate semantic YAML | Code implemented; **not** live import verified |
| Import/publish Mosaic model | Manual Studio step until version-specific API is verified |
| Create actual Tableau workbook/dashboards | Manual authoring prerequisite in a licensed Tableau environment |
| Automatically recreate Strategy visual layout and interactivity | **Not implemented**; needs vendor-supported authoring workflow verified |
| Query existing Strategy dashboard definition | Genuine REST adapter implemented; requires real environment |
| Compare independently exported target CSVs | Implemented and unit-tested |

## Data and security caveats

- Do not use real STC data without explicit approval. No STC credentials are stored in the ZIP.
- Finance target goals are stored at monthly/region/segment grain, not invoice grain. Joining targets into invoices before aggregation will overcount targets.
- Customer-level FIXED LOD, Tableau table calculations, identity-based filters, custom SQL, cross-source blending, dashboard interactions and subscriptions are review-gated.
- If the Strategy Cloud test environment cannot connect to the local database, use managed/VM PostgreSQL with approved networking rather than weakening firewall/TLS settings.
- Docker secrets are in `.env` for local development only; enterprise deployment should use secrets manager and dedicated least-privilege roles.

## Source documentation

- https://help.tableau.com/current/server-linux/en-us/server-in-container.htm
- https://help.tableau.com/current/server-linux/en-us/server_hardware_min.htm
- https://help.tableau.com/current/pro/desktop/en-us/examples_postgresql.htm
- https://help.tableau.com/current/online/en-us/to_sync_local_data.htm
- https://www2.strategy.com/producthelp/Current/Mosaic/en-us/Content/mosaic_osi_import.htm
- https://www2.strategy.com/producthelp/Current/Mosaic/en-us/Content/mosaic_studio_prereqs.htm
- https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/retrieve-data-from-the-intelligence-server/workflow-retrieve-data-from-the-intelligence-server/
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/secure_data_service.htm

### Optional: genuine local Tableau Server container

Build the **real** Tableau Server image first using the vendor-provided Tableau Server in a Container Setup Tool and compatible installer on supported RHEL-based Linux; the image is not bundled. Ensure the host meets the 64 GB initial node minimum and license activation via Server ATR. Then:

```bash
mkdir -p secrets
printf '%s' 'YOUR_ADMIN_PASSWORD' > secrets/tableau_admin_password.txt
chmod 600 secrets/tableau_admin_password.txt
# Set TABLEAU_SERVER_IMAGE and TABLEAU_SERVER_LICENSE_KEY in .env.
docker compose -f docker-compose.yml -f docker-compose.tableau-server.yml \
  --profile tableau-server up -d warehouse tableau-server
```

This is an untested integration example, not a turnkey installation; follow the vendor's host-preparation and licensing instructions. Strategy is **not** supplied as an unlicensed stand-in container.

### Tests

```bash
python -m pip install -r service/requirements.txt
python -m unittest discover -s tests -v
```

### Local recovery and contract boundaries

The warehouse healthcheck requires the Finance view, since a running PostgreSQL
process alone does not establish successful initialization. Ensure the SQL file
is readable by the container PostgreSQL user before first startup. If an empty
volume has already skipped initialization, inspect it first; apply the SQL with
`psql -v ON_ERROR_STOP=1 --single-transaction` only after confirming no application
schemas exist. Do not delete an existing warehouse volume to repair initialization.

Candidates validate against a pinned upstream Apache development schema, recorded
in `service/resources/ossie/PROVENANCE.json`. This is separate from Mosaic import verification.
Rates and preaggregated averages are excluded as raw facts; validate all generated
metrics and source mappings in the exact target release before publication.

If Docker reports a missing credential helper, repair the local Docker setup or
use a temporary DOCKER_CONFIG for public image pulls. Never copy credentials into
the repository. This checkout has no Git metadata; `.gitignore` excludes `.env`,
inputs, outputs, secrets, and `.venv`, but tracked files must be checked once Git is
initialized or this directory is imported into the actual repository.

To repeat database contract checks from the project root after provisioning:

```bash
# These are the locally generated development variables in the ignored .env.
set -a
. ./.env
set +a
.venv/bin/python tools/operations/validate_warehouse.py
```

### Script-only source conversion

The source-derived compiler is now available independently of Desktop automation.
See [scripted migration scope and command](SCRIPTED_MIGRATION.md). It emits IR,
candidate semantic YAML, mappings and explicit exceptions from genuine TWB/TWBX
files. It does not yet deploy models or create Strategy dashboards. The older
`ossie` command remains a warehouse-design generator, not a source conversion.
