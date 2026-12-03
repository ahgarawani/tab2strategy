SELECT agency, COUNT(unique_key) AS "Requests",
       COUNT(unique_key) - COUNT(DISTINCT unique_key) AS "Repeat Request Records",
       COUNT(*) FILTER (WHERE status = 'Closed')::numeric / COUNT(*) AS "Closure Rate",
       COUNT(DISTINCT unique_key) AS "Unique Requests"
FROM migration_contract.nyc311_100 GROUP BY agency ORDER BY agency;

SELECT status, COUNT(unique_key) AS "Requests",
       COUNT(unique_key) - COUNT(DISTINCT unique_key) AS "Repeat Request Records",
       COUNT(*) FILTER (WHERE status = 'Closed')::numeric / COUNT(*) AS "Closure Rate",
       COUNT(DISTINCT unique_key) AS "Unique Requests"
FROM migration_contract.nyc311_100 GROUP BY status ORDER BY status;
