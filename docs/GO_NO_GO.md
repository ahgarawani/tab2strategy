# Go / No-go gates for a *real* end-to-end proof

| Gate | Evidence required | Without it |
|---|---|---|
| Product access | Actual Tableau site/Server and Strategy Library environments | No real product-to-product claim |
| Source network | Both Tableau and Strategy successfully query the same PostgreSQL warehouse | Only analytical mock-up |
| Native workbook | Tableau-authored and published pilot workbook `.twb`/`.twbx` | XML design spec is not a source workbook |
| Source inventory | REST pull + parse + discovered formulas/worksheets | No extraction coverage claim |
| Mosaic import | Studio imports candidate YAML and model publishes against real Postgres | YAML remains unverified candidate |
| Dashboard reconstruction | Strategy dashboard saved under a real ID and visible in Library | Cannot claim dashboard migrated |
| Numeric parity | CSV data retrieved independently for same filters/grain and compared | Source DB equality alone is not enough |
| Interaction parity | User demonstrates selectors, prompts, drilldowns and security | Numerical equality alone is not enough |
| Automation percent | Logged human time, supported-object count, denominator and exceptions | No defensible scale-up estimate |

**Warning:** `POST /api/dossiers/instances` creates an in-memory dashboard instance, not a new persisted dashboard metadata object. Treat it as a query/execution API; do not label it a dashboard publish endpoint.

Known constraints: Apache Ossie import needs source mapping; SQL dialect/function coverage and security metadata may differ; RLS requires verified end-user identity propagation. In real migration, any security/deployment changes need STC approval.
