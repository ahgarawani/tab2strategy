-- Business definitions for the first native Tableau workbooks.
-- Public NYC operational data, not telecom or STC records.
SELECT borough, count(unique_key) AS requests
FROM public_data.nyc311 GROUP BY borough ORDER BY borough;

SELECT date_trunc('month',created_date)::date AS period,
 count(unique_key) AS requests
FROM public_data.nyc311 GROUP BY 1 ORDER BY 1;

-- Match Tableau DATEDIFF('minute', created_date, closed_date) / 60.0:
-- minute boundaries, rather than exact fractional elapsed seconds.
SELECT agency,
 count(unique_key) AS requests,
 count(*) FILTER(WHERE status='Closed')::numeric / nullif(count(unique_key),0) AS closed_rate,
 avg(CASE WHEN closed_date >= created_date THEN
 extract(epoch FROM (date_trunc('minute',closed_date)-date_trunc('minute',created_date)))/3600.0
 END) AS avg_resolution_hours
FROM public_data.nyc311 GROUP BY agency ORDER BY agency;
