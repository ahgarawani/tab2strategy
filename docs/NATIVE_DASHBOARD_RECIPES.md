# Real vendor dashboard build recipes: illustrative STC complexity

These are **native-authoring instructions**. The repository does not ship fake screenshots, nonfunctional dashboards, or pre-existing authentic Tableau/Strategy workbooks. For actual test evidence, capture the published workbook and Strategy dashboard IDs and exported results.

## A. Finance: Revenue Assurance & Collections (high complexity)

**STC analogue:** Finance Government Analytics / Postpaid Activation / EBU Collections. PostgreSQL schemas mimic a three-source workflow: billing (Teradata), CRM (Oracle), targets (Excel/planning). One physical PostgreSQL warehouse, but distinct schema origins preserve joins and different grains.

1. Start Tableau Desktop. Choose **PostgreSQL** datasource and connect to `stc_poc` using `poc_tableau_ro`.
2. For the first dashboard, select `mart.finance_vs_target` and inspect available fields: `period`, `region`, `segment`, `invoices`, `billed`, `collected`, `written_off`, `target_amount`, `attainment`, `collection_rate`.
3. Create calculated fields:
   - `Collection Rate (correct) = SUM([collected]) / SUM([billed])` (handle zero denominator as appropriate).
   - `Target Attainment (correct) = SUM([collected]) / SUM([target_amount])` **only** after monthly-grain preaggregation; validate target completeness.
   - `Outstanding = SUM([billed]) - SUM([collected]) - SUM([written_off])`.
4. Create worksheets:
   - KPI cards: Total Billed, Total Collected, Collection Rate, Target Attainment.
   - Monthly billed vs collected: dual line; Month continuous; Region as color.
   - Region/segment collection rate heatmap; click region to filter the exception grid.
   - Segment mix stacked bars; budget-vs-target attainment bar; government balance trend; exception details grid.
5. Build dashboard **Collection Control Tower** with at least 8 worksheets. Add Region, Segment and Month filters. Enable Apply to all using related datasource, click-to-filter action on Region, and drill from Region to Segment.
6. Second dashboard: **Government Exposure Analysis**. Use segment Government, balance aging, headline metrics, month parameter, navigation and action filters.
7. For a deliberately hard scenario, use *raw* tables in a **separate workbook**: join `billing.invoice_payments` to `crm.accounts` on `account_id`; bring `planning.collection_targets` at month/region/segment. Before using this join, prove target duplication is not occurring. Add FIXED LOD `{ FIXED [account_id] : SUM([billed_amount]) }`, and `RUNNING_SUM(SUM([collected_amount]))` to demonstrate high-risk conversion constructs. This is the migration's *manual semantics* pilot, not an automatic conversion candidate.
8. Publish workbook to Tableau Server/Cloud and record workbook+view IDs. Export source CSVs after choosing a known date range (e.g. Jan–Jun 2026), one region/segment at a time.
9. On Strategy, create/use a real Mosaic model from `mart.finance_vs_target`, then author equivalent dashboards. Do not reuse Tableau calculated results; recompute from common PostgreSQL data with governed metrics.

**Critical acceptance tests:** numerical equality by (period,region,segment); no target multiplication; correct null/zero-denominator behavior; government filter; drill totals; row-level privileges (after separately configuring permissions).

## B. IT BAU JIRA monthly service performance (medium complexity)

Use `mart.it_monthly`. Build a dashboard with opened/resolved/open backlog KPI tiles, monthly trend by team, priority mix, system drill (raw tickets), average resolution hours, detail grid and a P1/P2 parameter. For the raw-data version, determine whether unresolved tickets should be excluded from average-resolution denominator and whether SLA is measured in calendar or business hours. Publish to Tableau; recreate in Strategy; reconcile by `(period,team,priority)`.

## C. Network availability & subscriber impact (high complexity)

Use `mart.network_daily`. Include daily downtime line, regional incident heatmap, Critical Fraction card, impacted subscribers bar, rank/Pareto of cell sites (raw incidents), severity filter and map (mapping requires external geographic reference data not bundled here). Validate `WINDOW_SUM` cumulative totals separately and flag them for human conversion. Reconcile by `(occurred_on,region)`.

## Suggested sequencing

1. Real Postgres is live + both Tableau and Strategy can query it.
2. Single Finance monthly view: create one workbook and one dashboard in both products, verify value parity.
3. Add three filters and a drill hierarchy, verify filtered parity.
4. Add raw CRM + billing join and FIXED LOD, measure translation exceptions.
5. Add targets at monthly grain, deliberately test incorrect join behavior.
6. Add IT and Network pilot workbooks, collect coverage and manual effort.

## Measurement rubric

Track per workbook: extracted sheets, calculations, source dependencies, supported/rejected expressions, candidate metric objects, actual imported/published objects, visualization types preserved, action/filter behavior, reconciliation pass rate, manual hours, errors and planned remediation. **Do not report automation percentage based only on generated YAML files.**
