# Large-data starter workbooks

Source: https://data.cityofnewyork.us/d/erm2-nwe9
Public municipal service requests; not STC or telecom data. Only request IDs,
created/closed timestamps, agency, complaint category, borough and status are
imported. Addresses, names and narrative text are excluded.

Import: `.venv/bin/python tools/qualification/import_nyc311.py --rows 1000000`.
Requires existing ignored local .env with warehouse admin credentials. Downloads
four pages concurrently, caches responses and hashes under outputs/nyc311_snapshot,
then loads a temporary table via COPY. It atomically replaces ONLY the dedicated
public_data.nyc311 snapshot table. Retry reuses cached pages. A new download
requires moving the cache aside. Live source pagination is not a transactional
snapshot; duplicate IDs fail the load. This slice is selected by source row ID,
not randomly sampled or representative of all NYC activity.

Native Tableau Desktop should use the PostgreSQL named connector and
public_data.nyc311, with poc_tableau_ro. Expected initial workbooks:

1. NYC311 Overview: Requests by Borough; Monthly Requests; one dashboard.
2. NYC311 Resolution: Requests by Agency; Average Resolution Hours; closure rate.

Suggested native calculated fields (use displayed Tableau field names):

```
Requests = COUNT([Unique Key])
Closed Rate = SUM(IF [Status] = "Closed" THEN 1 ELSE 0 END) / COUNT([Unique Key])
Resolution Hours = IF [Closed Date] >= [Created Date] THEN
    DATEDIFF('minute', [Created Date], [Closed Date]) / 60.0 END
```

Use AVG(Resolution Hours); null or negative durations are excluded, not zeroed.
Closed Rate uses current status, while duration uses timestamp validity: these
are deliberately distinct definitions. Reference SQL is config/nyc311_validation.sql.
Workbooks must be saved by actual Tableau Desktop; no fabricated TWB files.
Windows JDBC driver download: https://jdbc.postgresql.org/download/
Official Tableau driver location: C:\Program Files\Tableau\Drivers.

Desktop GUI automation, if used, is an authoring aid rather than a vendor-supported
migration deployment API. PostgreSQL data loading does not establish native
workbook creation or Strategy parity.

## Completed native artifacts

Open inputs/nyc311_overview.twb or inputs/nyc311_resolution.twb in Tableau Desktop.
Both use live PostgreSQL, so start the warehouse first. Tableau may ask for the
poc_tableau_ro password when reopened. Passwords are not saved in these files.
Resolution retains the original overview content and adds agency charts.

Verification:

```bash
.venv/bin/python tools/qualification/verify_native_workbooks.py
.venv/bin/python tools/qualification/reconcile_tableau_nyc311.py
```

The reconciliation command uses recorded native TSV exports. To check a later
refresh, first regenerate SQL references with tools/qualification/validate_nyc311.py and
recopy the corresponding Tableau crosstabs. A successful replay of old artifacts
is not evidence of refreshed data parity. Counts compare exactly; average hours
compare at 0.000001 absolute tolerance after six-decimal native export formatting.
