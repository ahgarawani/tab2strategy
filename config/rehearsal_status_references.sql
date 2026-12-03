SELECT status, COUNT(complaint_type) AS "Logged Complaints",
       COUNT(DISTINCT unique_key) AS "Unique Requests",
       COUNT(unique_key) - COUNT(DISTINCT unique_key) AS "Repeat Request Records"
FROM migration_contract.nyc311_100 GROUP BY status ORDER BY status;

SELECT agency, COUNT(complaint_type) AS "Logged Complaints",
       COUNT(DISTINCT unique_key) AS "Unique Requests",
       COUNT(unique_key) - COUNT(DISTINCT unique_key) AS "Repeat Request Records"
FROM migration_contract.nyc311_100 GROUP BY agency ORDER BY agency;
