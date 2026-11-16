# Build the first genuine workbook

Goal: two departments each display "Revenue", with different source calculations.
This is native Tableau authoring. The source calculations must live in the workbook,
so connect to the raw teaching tables rather than the preaggregated views.

## 1. Connect

In activated Tableau Desktop, Connect > PostgreSQL:

| Setting | Value |
|---|---|
| Server | 127.0.0.1 |
| Port | 54329 |
| Database | stc_poc |
| Authentication | Username and password |
| Username | poc_tableau_ro |
| Password | TABLEAU_READER_PASSWORD from the local ignored .env |

This local development database has no configured TLS; leave Require SSL unchecked
for this loopback connection. If a driver is missing, use the download link in the
Tableau connection dialog and follow its Windows installation instructions.

This address is for Desktop on this computer. Cloud platforms cannot connect to
this localhost address. Windows-to-WSL connectivity has not been verified from the
Desktop UI; if it fails, report the connection error without passwords.

## 2. Sales worksheet

Select billing.learning_invoices and drag it onto the data source canvas. Rename
the datasource "Sales Invoices". Use this table alone.

Tableau may display names as "Net Amount" rather than "net_amount". Rename the
fields back to invoice_date, net_amount, and tax_amount in the Data pane so the
following formulas can be pasted exactly. This changes display names, not the DB.

Go to Sheet 1. Analysis > Create Calculated Field:

Name: Revenue

```text
SUM([net_amount]) + SUM([tax_amount])
```

Create another field named Period:

```text
DATETRUNC('month', [invoice_date])
```

Drag Period to Rows. From its pill menu choose Exact Date and Discrete; optionally
format as MMM yyyy. Drag Revenue to Text on the Marks card. Rename the worksheet
"Sales - Revenue". Expected rows: December 2025 = 115, January 2026 = 230.

## 3. Collections worksheet

Data > New Data Source > PostgreSQL. Use the same connection settings. Select
billing.learning_payments as a SEPARATE datasource, named "Collections Payments".
Do not join it to the invoice table. Rename amount and payment_date to those exact
names in the Data pane if Tableau has changed their display names.

Create a new worksheet and select Collections Payments. Create:

Revenue:

```text
SUM([amount])
```

Period:

```text
DATETRUNC('month', [payment_date])
```

Period to Rows (Exact Date, Discrete), Revenue to Text. Rename the worksheet
"Collections - Revenue". Expected rows: January 2026 = 150, February 2026 = 130.

## 4. Dashboard and save

Dashboard > New Dashboard. Drag both worksheets onto it side by side. Name it
"Whose Revenue?". Add a text heading: "Synthetic demo: same label, different definitions".

File > Save As: inputs/department_revenue_demo.twb in this project. Use Tableau
Workbook (.twb) initially. No Cloud publication is required for offline metadata
extraction. Keep the connection credentials out of shared artifacts.

Run from the project terminal:

```bash
docker compose run --rm migration python -m service.cli tableau-analyze --path /app/inputs/department_revenue_demo.twb
```

This inventories the actual saved workbook. It does not yet convert its formulas
into a Strategy model. Review outputs/tableau_workbook_inventory.json; expected:
two department datasources, two worksheets, one dashboard, and both Revenue formulas.
Additional generated datasources or metadata may appear depending on Tableau version.

## Reference pack

```bash
docker compose run --rm migration python -m service.cli learning-prepare
```

outputs/learning_demo contains database reference CSVs, copyable formulas, explicit
metric contracts and artifact hashes. These are PostgreSQL evidence, not exports
from Tableau or Strategy. Save independent platform exports later for parity.

Official references:
- https://help.tableau.com/current/pro/desktop/en-us/examples_postgresql.htm
- https://help.tableau.com/current/pro/desktop/en-us/calculations_calculatedfields_create.htm
