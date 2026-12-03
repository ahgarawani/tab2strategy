# Two horizontal bar charts: implemented demo

The selected genuine Tableau dashboard, **NYC311 Resolution**, now has a native
Strategy counterpart with two horizontal bars side by side:

1. Requests by Agency.
2. Resolution Hours by Agency, using Average Resolution Hours.

Verified cloud dashboard: `33471CA28E475A0A4A06AEA40219C956`.
Native dataset/report: `9FDA1EE5EB4010BA477296B0091AD6B6`.
Local evidence: `outputs/dashboard/nyc311_resolution_automated`.
The target is in the authenticated user's own Library. It is a genuine persisted
Strategy dashboard, not an external rendering or a simulated application.

## What the scripts do

`service/adapters/dashboard_translation.py` reads the native workbook and canonical IR,
selects the requested desktop dashboard, and derives its two worksheet zones,
titles, physical grouping, calculations and dependencies. Device-layout copies
are excluded. The adapter accepts two unfiltered bar/automatic worksheets with a
shared physical text dimension and supported aggregate expressions. Unsupported
sources, actions, filters, sorts, additional encodings, overlapping layouts and
unrecognized dependencies fail before authoring.

The duration rule is deliberately bounded to this expression family:

```text
IF [end] >= [start] THEN DATEDIFF('minute', [start], [end]) / 60.0 END
AVG([duration calculation])
```

It lowers to AVG over a row-level CASE expression. It truncates both timestamps
to minute boundaries before subtraction, retains the original timestamp guard,
and leaves NULL/invalid rows out of AVG's denominator. It does not replace this
with average elapsed seconds or turn missing durations into zero. Physical inputs
must be verified PostgreSQL `timestamp without time zone`; timezone-aware inputs
require a separate rule. PostgreSQL contract cases cover midnight/subminute
boundaries, an end before start within the same minute, NULL dates and averaging
only eligible rows.

The deployment CLI creates one Freeform SQL report with Agency, Requests and
Average Resolution Hours through public REST APIs, then saves a native dashboard.
The report queries all million rows through the existing SDS PostgreSQL datasource
and returns grouped results. Its semantic objects are report-local; **this route
does not consume the reusable Mosaic model**. The existing live Mosaic model and
its earlier validation remain separate.

`author_visual_dashboard.py` is the explicit UI fallback for chart authoring. It
runs Chromium headless in WSL, authenticates through the normal Library login,
uses the standard editor to select Horizontal Bar Chart, remove the second metric,
rename the first chart, duplicate it, replace the duplicate's measure, rename it,
verify the two titles/axes/orientations/side-by-side positions, and save. It then
reopens consumption view and captures an actual screenshot. It does not invoke or
replay private authoring HTTP calls, mutate internal client objects or use an AI
agent at runtime. The user's desktop is not controlled.

This UI automation is not a vendor-supported chart-authoring API contract. It is
version-sensitive and slower than API authoring. Selectors and readiness checks
were tested against this trial/release; other versions need verification. Two
initial replays stopped on UI readiness/verification assertions before save;
checks were corrected and the full standalone replay then succeeded. An additional
standalone rerun reused the two existing charts without duplicates, saved and
reopened consumption view successfully. Failures are explicit, not silently
relabelled as complete. Unknown partial UI states require investigation.

## Verified scope

- Fresh target was authored by the standalone script, saved and reopened.
- Public definition returns exactly two `bar_chart` visualizations with source
  worksheet names; browser DOM identifies both as Horizontal Bar Chart.
- Both actual chart result sets contain the same 17 agency keys and the planned
  semantic object IDs. Counts sum to 1,000,000.
- Requests matches independent read-only SQL and the genuine Tableau crosstab
  exactly, with absolute tolerance zero.
- Average Resolution Hours matches SQL (max absolute difference
  `4.524132870e-11`) and the genuine six-decimal Tableau export (max difference
  `4.984e-7`), within explicit absolute tolerance `1e-6` hours.
- Native Strategy PDF export and real consumption screenshot are retained.
- 57 tests pass with the local PostgreSQL contract enabled. Real bar responses
  are also tested as offline fixtures, including wrong metric IDs, unexpected
  filters/visual types and mismatched chart key sets.

This is selected-dashboard structural and numerical parity, not pixel-perfect
formatting or full workbook parity. Fonts, padding, axis tick choices and the
truncated Agency heading differ. Other sheets/dashboard, interactions, filters,
parameters, unsupported calculations, direct Mosaic dashboard consumption and
large-scale UI reliability remain outstanding. Export acquisition from Tableau
Desktop is still a manual reference-fixture step.

## Reproduce

Prerequisites: the existing ignored credentials and native workbook, the running
independent warehouse/SDS, the real Strategy trial, the saved Tableau exports,
and the optional SDK environment. The browser needs its Linux system libraries.
These commands currently run in host `.venv`; Docker packaging is pending.

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt -r service/requirements-ui.txt
.venv/bin/python -m playwright install chromium --only-shell

.venv/bin/python scripts/deploy_visual_dashboard.py \
  --path inputs/nyc311_resolution.twb --dashboard 'NYC311 Resolution' \
  --target-name 'NYC311 Resolution Automated' \
  --output outputs/dashboard/nyc311_resolution_automated --commit

.venv/bin/python scripts/author_visual_dashboard.py \
  --dashboard outputs/dashboard/nyc311_resolution_automated

.venv/bin/python scripts/reconcile_dashboard.py \
  --dashboard outputs/dashboard/nyc311_resolution_automated \
  --config config/nyc311_resolution_dashboard_validation.json --charts --publish-to-own-library

.venv/bin/python tools/operations/export_dashboard_pdf.py \
  --dashboard outputs/dashboard/nyc311_resolution_automated \
  --output outputs/dashboard/nyc311_resolution_automated/native_dashboard.pdf --overview-only

.venv/bin/python tools/qualification/report_dashboard_migration.py \
  --dashboard outputs/dashboard/nyc311_resolution_automated

RUN_POSTGRES_CONTRACT=1 .venv/bin/python -m unittest discover -s tests -v
```

Same-plan deployment reuses its journaled report/dashboard IDs. Changing the
explicit target name creates a separate deterministic plan. The browser adapter
accepts the planned starting grid or the already-completed two-chart structure;
it does not delete arbitrary existing content. Credentials are loaded from the
ignored `.env` and remain in memory during browser authentication. The final
adapter does not persist browser login state. Development auth state was removed;
no HAR or credential-bearing network trace is required.

Official references:

- [Tableau date functions](https://help.tableau.com/current/pro/desktop/en-us/functions_functions_date.htm)
- [Strategy Visualization Gallery](https://www2.strategy.com/producthelp/current/workstation/en-us/Content/viz_gallery.htm)
- [Duplicate visualizations](https://www2.strategy.com/producthelp/Current/Library/en-us/Content/Duplicating_visualizations.htm)
- [Create reports through REST](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-reports/manage-report-objects/create-a-new-report/)
- [Playwright Python](https://playwright.dev/python/)
