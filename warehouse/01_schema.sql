-- Deterministic, fully synthetic telecom-style datasets. ALL amounts and names fabricated.
-- Source-system analogues are separate schemas in one independent PostgreSQL service.
CREATE SCHEMA crm;
CREATE SCHEMA billing;
CREATE SCHEMA planning;
CREATE SCHEMA itops;
CREATE SCHEMA networkops;
CREATE SCHEMA mart;

CREATE TABLE crm.accounts (
  account_id bigint PRIMARY KEY,
  segment text NOT NULL,
  region text NOT NULL,
  activation_date date NOT NULL,
  customer_class text NOT NULL
);
INSERT INTO crm.accounts
SELECT g,
 CASE WHEN g%9=0 THEN 'Government' WHEN g%4=0 THEN 'Enterprise' ELSE 'Consumer' END,
 (ARRAY['Central','East','West','North','South'])[(g%5)+1],
 DATE '2023-01-01' + (g%950),
 CASE WHEN g%11=0 THEN 'Priority' ELSE 'Standard' END
FROM generate_series(1,7000) AS g;

CREATE TABLE billing.invoice_payments (
  invoice_id bigint PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES crm.accounts(account_id),
  invoice_date date NOT NULL,
  billed_amount numeric(14,2) NOT NULL,
  collected_amount numeric(14,2) NOT NULL,
  writeoff_amount numeric(14,2) NOT NULL,
  channel text NOT NULL
);
INSERT INTO billing.invoice_payments
SELECT g,
 ((g*31)%7000)+1,
 DATE '2025-01-01' + (g%660),
 (70 + (g*17)%930)::numeric(14,2),
 (70 + (g*17)%930)::numeric(14,2) * CASE WHEN g%13=0 THEN 0 WHEN g%7=0 THEN 0.60 ELSE 1 END,
 (CASE WHEN g%97=0 THEN 20 ELSE 0 END)::numeric(14,2),
 (ARRAY['Retail','Digital','Partner'])[(g%3)+1]
FROM generate_series(1,95000) g;
CREATE INDEX ON billing.invoice_payments(account_id);
CREATE INDEX ON billing.invoice_payments(invoice_date);

CREATE TABLE planning.collection_targets (
  period date NOT NULL,
  region text NOT NULL,
  segment text NOT NULL,
  target_amount numeric(14,2) NOT NULL,
  PRIMARY KEY(period,region,segment)
);
INSERT INTO planning.collection_targets
SELECT dt::date, r.region, s.segment,
 (650000 + extract(month FROM dt)::int*25000 +
  CASE WHEN s.segment='Consumer' THEN 700000 WHEN s.segment='Enterprise' THEN 250000 ELSE 120000 END)::numeric(14,2)
FROM generate_series(DATE '2025-01-01',DATE '2026-11-01',INTERVAL '1 month') dt
CROSS JOIN (VALUES ('Central'),('East'),('West'),('North'),('South')) r(region)
CROSS JOIN (VALUES ('Consumer'),('Enterprise'),('Government')) s(segment);

CREATE TABLE itops.service_tickets (
 ticket_id bigint PRIMARY KEY,
 team text NOT NULL,
 priority text NOT NULL,
 opened_at timestamp NOT NULL,
 resolved_at timestamp,
 state text NOT NULL,
 system_name text NOT NULL
);
INSERT INTO itops.service_tickets
SELECT g,
 (ARRAY['Data Platform','BI','Applications','Network'])[(g%4)+1],
 (ARRAY['P1','P2','P3','P4'])[(g%4)+1],
 timestamp '2025-01-01' + (g%620)*INTERVAL '1 day' + (g%23)*INTERVAL '1 hour',
 CASE WHEN g%9=0 THEN NULL ELSE timestamp '2025-01-01' + (g%620)*INTERVAL '1 day' + (g%23)*INTERVAL '1 hour' + (1+(g%120))*INTERVAL '1 hour' END,
 CASE WHEN g%9=0 THEN 'Open' ELSE 'Closed' END,
 (ARRAY['Airflow','Kafka','Teradata','NiFi','Strategy'])[(g%5)+1]
FROM generate_series(1,9500) g;

CREATE TABLE networkops.cell_incidents (
 incident_id bigint PRIMARY KEY,
 site_id text NOT NULL,
 region text NOT NULL,
 occurred_on date NOT NULL,
 minutes_down integer NOT NULL,
 subscribers_impacted integer NOT NULL,
 severity text NOT NULL
);
INSERT INTO networkops.cell_incidents
SELECT g,
 'CELL-'|| lpad((1+(g%1500))::text, 5, '0'),
 (ARRAY['Central','East','West','North','South'])[(g%5)+1],
 DATE '2025-01-01' + (g%660),
 1+(g*13)%260,
 10+(g*31)%8500,
 CASE WHEN g%8=0 THEN 'Critical' WHEN g%4=0 THEN 'High' ELSE 'Normal' END
FROM generate_series(1,42000) g;

-- Governed reference views; do NOT join monthly target rows to raw invoices before grouping.
CREATE VIEW mart.finance_monthly AS
SELECT date_trunc('month',p.invoice_date)::date AS period,
       a.region, a.segment,
       count(*) AS invoices,
       sum(p.billed_amount)::numeric(18,2) AS billed,
       sum(p.collected_amount)::numeric(18,2) AS collected,
       sum(p.writeoff_amount)::numeric(18,2) AS written_off
FROM billing.invoice_payments p JOIN crm.accounts a ON p.account_id=a.account_id
GROUP BY 1,2,3;
CREATE VIEW mart.finance_vs_target AS
SELECT f.*, t.target_amount,
 CASE WHEN t.target_amount=0 THEN NULL ELSE (f.collected/t.target_amount)::numeric(14,6) END AS attainment,
 CASE WHEN f.billed=0 THEN NULL ELSE (f.collected/f.billed)::numeric(14,6) END AS collection_rate
FROM mart.finance_monthly f
LEFT JOIN planning.collection_targets t USING(period,region,segment);
CREATE VIEW mart.it_monthly AS
SELECT date_trunc('month',opened_at)::date AS period, team, priority,
 count(*) AS opened_count,
 count(resolved_at) AS resolved_count,
 count(*) FILTER(WHERE state='Open') AS open_count,
 round(avg(extract(epoch FROM (resolved_at-opened_at))/3600.0)::numeric,2) AS avg_resolution_hours
FROM itops.service_tickets GROUP BY 1,2,3;
CREATE VIEW mart.network_daily AS
SELECT occurred_on,region,
 count(*) AS incidents,
 sum(minutes_down) AS total_minutes_down,
 sum(subscribers_impacted) AS subscribers_impacted,
 count(*) FILTER (WHERE severity='Critical') AS critical_incidents
FROM networkops.cell_incidents GROUP BY 1,2;
COMMENT ON SCHEMA mart IS 'Synthetic governed analytical views for controlled Tableau-vs-Strategy parity.';
