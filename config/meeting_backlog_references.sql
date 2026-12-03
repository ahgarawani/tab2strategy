SELECT agency, COUNT(unique_key) AS "Requests",
       COUNT(DISTINCT complaint_type) AS "Distinct Complaint Types",
       COUNT(*) FILTER (WHERE status = 'Pending')::numeric / COUNT(*) AS "Pending Record Share",
       COUNT(unique_key) - COUNT(DISTINCT unique_key) AS "Repeat Request Records"
FROM migration_contract.nyc311_100 GROUP BY agency ORDER BY agency;

SELECT status, COUNT(unique_key) AS "Requests",
       COUNT(DISTINCT complaint_type) AS "Distinct Complaint Types",
       COUNT(*) FILTER (WHERE status = 'Pending')::numeric / COUNT(*) AS "Pending Record Share",
       COUNT(unique_key) - COUNT(DISTINCT unique_key) AS "Repeat Request Records"
FROM migration_contract.nyc311_100 GROUP BY status ORDER BY status;
