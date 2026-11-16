-- Independent reference: recompute the rate at borough grain, never sum agency rates.
SELECT borough, count(unique_key) AS requests,
 count(*) FILTER(WHERE status='Closed')::numeric / nullif(count(unique_key),0) AS closed_rate
FROM public_data.nyc311 GROUP BY borough ORDER BY borough;
