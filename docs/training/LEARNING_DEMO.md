# Lesson 1: Why two departments disagree about Revenue

All records are synthetic. This lesson uses one PostgreSQL warehouse, two small
transaction tables, and departmental views. Separate source applications and a
vendor semantic layer are later lessons.

## Inspect the records

```bash
docker compose exec warehouse psql -U poc_owner -d stc_poc
```

Inside psql:

```sql
TABLE billing.learning_invoices;
TABLE billing.learning_payments;
SELECT * FROM mart.learning_metric_comparison ORDER BY period;
```

| Period | Invoiced charges including tax | Cash collected |
|---|---:|---:|
| December 2025 | 115.00 | NULL |
| January 2026 | 230.00 | 150.00 |
| February 2026 | NULL | 130.00 |

NULL means that department has no transaction group for that month; it has not
been silently converted into zero. The month rows are the union of both sources.

Sales calls invoice totals including tax "Revenue", grouped by invoice month.
Collections calls incoming payments "Revenue", grouped by payment month. These
are different business measures. Neither view represents accounting recognized
revenue. January cash includes 50 against December's invoice and 100 against
January's. February receives January's remaining 130. December's invoice still
has 65 unpaid.

The comparison view gives these measures distinct names. It is a SQL teaching
artifact, not a published Strategy semantic model or migration result.

## Observe a real implementation mistake

```sql
SELECT sum(i.net_amount+i.tax_amount) AS inflated_invoice_total
FROM billing.learning_invoices i
JOIN billing.learning_payments p USING(invoice_id);

SELECT sum(net_amount+tax_amount) AS correct_invoice_total
FROM billing.learning_invoices;
```

The join returns 575 instead of 345: January's invoice appears twice because it
has two payments. A model must preserve invoice grain when combining the facts.
Renaming the metric alone does not correct this join.

## Next lesson: two genuine Tableau worksheets

After Desktop activation, use PostgreSQL at 127.0.0.1:54329, database stc_poc,
reader poc_tableau_ro, with its password from the ignored local .env. Use one
separate datasource per view initially:

- mart.learning_sales_revenue
- mart.learning_collections_revenue

Build one monthly Revenue chart from each. We will inspect the native saved
workbook before introducing Strategy. Product UI steps and connector requirements
will be checked against the installed version during that lesson.

## Repeat setup

This SQL is applied explicitly, not automatically mounted by Compose:

```bash
docker compose exec -T warehouse psql -v ON_ERROR_STOP=1 -U poc_owner -d stc_poc < warehouse/02_learning_demo.sql
docker compose --profile provision run --rm provision
```

Reapplying upserts the five demonstration transactions. Use this file only for
its dedicated teaching tables. Type `\q` to leave psql.
