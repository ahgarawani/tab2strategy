# Strategy response fixture

strategy_mosaic_agency_response.json is a real REST v2 cube-instance response
from the POC live Mosaic model, captured on 2026-11-12 (Cairo date). It contains
17 public NYC311 agency groups and two source-derived metrics. It contains no
production client data, credentials or authentication cookies. Object identifiers
belong to the synthetic/public-data POC. Runtime evidence is retained under
outputs/mosaic/nyc311_resolution/validation. Used offline to check SDK parsing,
complete-result handling, exact request totals and asynchronous query handling.

The agency fixture now contains numeric metric metadata (Int64/double). The
text_metric_response fixture preserves the earlier faulty inference for diagnostic
reference. Both are genuine responses. Numeric rate values show observed ten-place
rounding; tests must not infer higher precision from the source SQL definition.

`strategy_vertical_bar_response.json`: retained 2026-11-14 from the genuine saved
STRESS CANDIDATE Commercial Finance dashboard's Invoices vertical bar, queried
through the public visualization-data endpoint. Data is synthetic warehouse billing
counts (95,000 invoices across three channels). It records a category on the column
axis, a topology unsupported by the pinned SDK cube parser. It is a real target
response, not Tableau execution evidence.

See also: [How to write a test](../../docs/how-to/write-a-test.md) · [Development guide: tests](../../docs/development.md#tests)
