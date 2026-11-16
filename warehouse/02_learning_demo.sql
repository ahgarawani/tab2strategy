-- Small, synthetic teaching example. Safe to reapply; isolated from pilot facts.
BEGIN;
CREATE TABLE IF NOT EXISTS billing.learning_invoices (
 invoice_id text PRIMARY KEY,
 invoice_date date NOT NULL,
 net_amount numeric(12,2) NOT NULL CHECK (net_amount >= 0),
 tax_amount numeric(12,2) NOT NULL CHECK (tax_amount >= 0)
);
CREATE TABLE IF NOT EXISTS billing.learning_payments (
 payment_id text PRIMARY KEY,
 invoice_id text NOT NULL REFERENCES billing.learning_invoices(invoice_id),
 payment_date date NOT NULL,
 amount numeric(12,2) NOT NULL CHECK (amount >= 0)
);
INSERT INTO billing.learning_invoices VALUES
 ('DEMO-DEC', DATE '2025-12-15',100,15),
 ('DEMO-JAN', DATE '2026-01-10',200,30)
ON CONFLICT (invoice_id) DO UPDATE SET invoice_date=EXCLUDED.invoice_date,
 net_amount=EXCLUDED.net_amount,tax_amount=EXCLUDED.tax_amount;
INSERT INTO billing.learning_payments VALUES
 ('DEMO-P1','DEMO-DEC',DATE '2026-01-05',50),
 ('DEMO-P2','DEMO-JAN',DATE '2026-01-20',100),
 ('DEMO-P3','DEMO-JAN',DATE '2026-02-05',130)
ON CONFLICT (payment_id) DO UPDATE SET invoice_id=EXCLUDED.invoice_id,
 payment_date=EXCLUDED.payment_date,amount=EXCLUDED.amount;
CREATE OR REPLACE VIEW mart.learning_sales_revenue AS
SELECT date_trunc('month',invoice_date)::date AS period,
 sum(net_amount+tax_amount) AS revenue
FROM billing.learning_invoices GROUP BY 1;
CREATE OR REPLACE VIEW mart.learning_collections_revenue AS
SELECT date_trunc('month',payment_date)::date AS period,
 sum(amount) AS revenue
FROM billing.learning_payments GROUP BY 1;
-- Explicit business names replace the ambiguous departmental label "Revenue".
CREATE OR REPLACE VIEW mart.learning_metric_comparison AS
SELECT coalesce(s.period,c.period) AS period,
 s.revenue AS invoiced_charges_including_tax,
 c.revenue AS cash_collected
FROM mart.learning_sales_revenue s
FULL JOIN mart.learning_collections_revenue c USING(period);
COMMIT;
