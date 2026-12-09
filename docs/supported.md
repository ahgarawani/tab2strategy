# What the tool supports so far

This is the list of what the tool can rebuild on its own today: the rules that turn Tableau measures into Mosaic metrics, and the recipes that rebuild charts and dashboards. Anything not listed becomes a review item for a person.

- **✓ Checked in Strategy**: Done in a real Strategy environment, and the numbers matched the warehouse.
- **○ Preview only**: The tool shows it in a plan preview, but a run cannot do it yet. It needs a one-time check in Strategy first.
- **◇ Operator translation**: A person's translation of this exact calculation. Its SQL reproduced values read from Tableau, but no checked model in this project uses it yet.
- **△ Provisional translation**: A translation with no values from Tableau behind it, made to finish one migration. Models use it, but it is not a permanent rule until values read from Tableau confirm it.

The same list is on the TUI's **Supported** tab and from `./migrate supported`. Both also show how often your own checked models and dashboards use each item.

This page is generated from [`stc_migration/interfaces/supported.py`](../stc_migration/interfaces/supported.py). After changing that list, run `./migrate supported --markdown > docs/supported.md`; a test fails while they differ. Tests also fail if a rule or recipe in the code is missing from the list. To add one, see [Support a new calculation](how-to/support-a-new-calculation.md) and [Add a chart type](how-to/add-a-chart-type.md).

## Mosaic, new model

Rules used when the tool creates a Mosaic model for a warehouse table and turns the workbook's measures into its metrics.

| What | In Tableau | In Strategy | Needs | Status |
| --- | --- | --- | --- | --- |
| **Count of values** (`count`) | `COUNT([ticket_id])` | `NullToZero(Count<Distinct=False>([src_ticket_id]@ID))` | A column of numbers, text or dates. Empty values are not counted. | ✓ Checked in Strategy |
| **Count of different values** (`count_distinct`) | `COUNTD([account_id])` | `NullToZero(Count<Distinct=True>([src_account_id]@ID))` | A text or whole-number column. | ✓ Checked in Strategy |
| **Total or average** (`sum_average`) | `SUM([billed_amount]) or AVG([minutes_down])` | `Sum([src_billed_amount]@ID) or Avg([src_minutes_down]@ID)` | A number column. | ✓ Checked in Strategy |
| **A column a sheet aggregates by itself** (`sheet_aggregate`) | `Qty Ordered on a sheet, shown as SUM(Qty Ordered); CNTD(Planner Name)` | A metric named as Tableau shows it, by the rules above: Sum([src_qty_ordered]@ID) | SUM, AVG, COUNT or COUNTD of a column that a sheet of the workbook shows. MIN and MAX are not covered yet. | ○ Preview only |
| **One total divided by another** (`sum_ratio`) | `SUM([collected_amount])/SUM([billed_amount])` | `Sum([src_collected_amount]@ID) / Sum([src_billed_amount]@ID)` | Two number columns. Where the second total is zero there is no value. | ✓ Checked in Strategy |
| **One total minus another** (`sum_difference`) | `SUM([billed_amount])-SUM([collected_amount])` | `Sum([src_billed_amount]@ID) - Sum([src_collected_amount]@ID)` | Two number columns. | ✓ Checked in Strategy |
| **A total divided by a fixed number** (`sum_scaled`) | `SUM([minutes_down])/60.0` | `Sum([src_minutes_down]@ID) / 60.0` | A number column and a positive number, such as 60 for minutes to hours. | ✓ Checked in Strategy |
| **Rows with one value: count or share** (`conditional_rows`) | `SUM(IF [state] = "Open" THEN 1 ELSE 0 END) or AVG(IF … THEN 1 ELSE 0 END)` | `Sum(Case([src_state]@ID = "Open", 1, 0))` | A text column compared with one fixed value. SUM counts the rows; AVG gives their share. | ✓ Checked in Strategy |

Code: `stc_migration/adapters/strategy/onboarded_metrics.py (rule_name, lower)`

## Mosaic, add to a model

Rules used when a dashboard needs a metric that an existing Mosaic model does not have yet; the tool adds it to that model. Text columns only.

| What | In Tableau | In Strategy | Needs | Status |
| --- | --- | --- | --- | --- |
| **Count of values** (`nonnull_count`) | `COUNT([request_id])` | `NullToZero(Count<Distinct=False>([src_request_id]@ID))` | A text column. | ✓ Checked in Strategy |
| **Count of different values** (`distinct_nonnull_count`) | `COUNTD([agency])` | `NullToZero(Count<Distinct=True>([src_agency]@ID))` | A text column. | ✓ Checked in Strategy |
| **Share of rows with one value** (`conditional_row_rate`) | `AVG(IF [status] = "Closed" THEN 1 ELSE 0 END)` | `Avg(Case([src_status]@ID = "Closed", 1, 0))` | A text column compared with one fixed value. | ✓ Checked in Strategy |
| **How many values repeat** (`repeat_records`) | `COUNT([request_id]) - COUNTD([request_id])` | `NullToZero(Count<Distinct=False>(…)) - NullToZero(Count<Distinct=True>(…))` | The same text column on both sides. | ✓ Checked in Strategy |

Code: `stc_migration/adapters/strategy/mosaic_extension.py (compile_metric)`

## Mosaic, preview

Rules the tool can plan, shown in a plan preview, but cannot add to a model in a run yet.

| What | In Tableau | In Strategy | Needs | Status |
| --- | --- | --- | --- | --- |
| **Average hours between two times** (`avg_hour_boundaries_v1`) | `AVG(DATEDIFF('hour', [opened_at], [resolved_at]))` | Planned as SQL on whole hours; not yet added to a model. | Two date-and-time columns. | ○ Preview only |
| **Share done within an hour limit** (`fraction_within_hour_limit_v1`) | `AVG(IF NOT ISNULL([resolved_at]) THEN IF DATEDIFF('hour', [opened_at], [resolved_at]) <= [Parameters].[Target hours] THEN 1 ELSE 0 END END)` | Planned as SQL with the parameter's chosen value; not yet added to a model. | Two date-and-time columns and a whole-number list parameter. | ○ Preview only |

Code: `stc_migration/domain/metric_rules.py (hour_metric_reference)`

## Mosaic, operator translations

Translations people recorded for one exact calculation each, with ./migrate translate. They are shared in rules/metric_translations.json and listed by ./migrate translations. A model created with one is checked against the warehouse like any other. They are not listed on this page, because each project has its own; see the **Supported** tab or `./migrate translations`, and [Translate a calculation yourself](operations.md#translate-a-calculation-yourself).

## Chart

Recipes for rebuilding one Tableau chart as a Strategy visualization on the Mosaic model. Every chart needs: one mark type, no sorting, and a measure that is a metric in the Mosaic model.

| What | In Tableau | In Strategy | Needs | Status |
| --- | --- | --- | --- | --- |
| **Single number** (`kpi`) | Text or automatic mark, the measure on Text, nothing on Rows or Columns. | A KPI visualization. | The measure is a Mosaic metric. | ✓ Checked in Strategy |
| **Table** (`grid`) | Text mark, a category on Rows, the measure on Text. | A grid with one row per category. | A text category from the same table. | ✓ Checked in Strategy |
| **Bar chart (horizontal)** (`horizontal_bar`) | Bar mark, a category on Rows, the measure on Columns; or Tableau's automatic mark for that shelf layout, with the same measure on Color or Label. | A horizontal bar chart; the measure on Label shows value labels. | A text category from the same table. | ✓ Checked in Strategy |
| **Bar chart** (`vertical_bar`) | Bar mark, a category on Columns, the measure on Rows. | A vertical bar chart. | A text category from the same table. | ✓ Checked in Strategy |
| **A calculated copy of a column** (`column_copy`) | A calculated field that is just another column, e.g. Customer = [destination], used as a chart's category. | The chart groups by the column itself. | The formula names exactly one column of the same table. | ○ Preview only |
| **Months of a date-and-time column** (`month_from_timestamp`) | MONTH(Record Date) on an axis, where Record Date has a time of day. | The editor's Create Time Attributes > Month on that column; months are compared with DATE_TRUNC('month') in the warehouse. | A partial plan (--partial); full plans still ask for a one-time check. | ○ Preview only |
| **The latest mark highlighted** (`last_mark_highlight`) | LAST()=0 on Color, which colours the latest bar or point differently. | Not drawn: every mark has the chart's colour. Listed as a difference. | The calculation is exactly LAST()=0. | ○ Preview only |
| **Line chart** (`line`) | Line mark, a date by month on one axis, the measure on the other. | A line chart by month. | A date column shown by month. | ✓ Checked in Strategy |
| **Area chart** (`area`) | Area mark, a date by month on one axis, the measure on the other. | An area chart by month. | A date column shown by month. | ✓ Checked in Strategy |
| **Pie chart** (`pie`) | Pie mark, a category on Color, the measure on Angle (size). | A pie chart. | A text category from the same table. | ✓ Checked in Strategy |

Code: `stc_migration/adapters/translation/zoned_dashboard.py (chart_shape)`

## Dashboard

Recipes for the dashboard around the charts.

| What | In Tableau | In Strategy | Needs | Status |
| --- | --- | --- | --- | --- |
| **Charts in their places** (`fixed_layout`) | A fixed-size dashboard. | A dashboard from the blank template, each chart at its Tableau position and size. | A fixed dashboard size, one data source, and STRATEGY_DASHBOARD_TEMPLATE_ID set. | ✓ Checked in Strategy |
| **Click a chart to filter the others** (`click_filter`) | A filter action that runs on select and clears to show all values. | Selecting a category filters the other charts; clearing it shows everything. | The clicked chart shows a text category (bar, pie or table). | ✓ Checked in Strategy |
| **A selection saved in the workbook** (`saved_selection`) | The workbook was saved with one category selected for the filter action. | The dashboard opens with the same category selected. | The clicked chart is a horizontal bar, and every filtered chart agrees on the value. | ✓ Checked in Strategy |
| **Every chart filters the others** (`dashboard_filter`) | A filter action whose source is the whole dashboard, minus the sheets it excludes. | Each chart with a category or month filters every other chart; KPIs filter nothing. | Runs on select, clears to show all values, and no selection saved in the workbook. | ○ Preview only |
| **A sheet that keeps some values** (`kept_members`) | A filter on one column keeping listed values, e.g. Shipment Type = "Customer". | A filter on that visualization only (Edit Filter > In List). | A text column of the same table, and values chosen from a list. | ○ Preview only |
| **Part of a dashboard** (`partial_plan`) | A dashboard with sheets or objects no recipe covers yet: maps, images, buttons. | ./migrate plan-zoned --partial builds what recipes cover and lists the rest, with the reason, as left out. | At least one chart filter between the charts it builds. | ○ Preview only |
| **Parameter control** (`parameter_control`) | A parameter control on the dashboard. | A selector that sets the parameter's value. | A whole-number list parameter. | ○ Preview only |

Code: `stc_migration/adapters/translation/zoned_dashboard.py (compile_zones)`
