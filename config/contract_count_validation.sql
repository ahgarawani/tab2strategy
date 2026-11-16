-- Diagnostic fixture, never STC production data or a Desktop dashboard claim.
SELECT agency, COUNT(unique_key) AS requests
FROM migration_contract.nyc311_100
GROUP BY agency
ORDER BY agency;
