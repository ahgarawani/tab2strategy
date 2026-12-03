# Migration scope and evidence

| Workflow | Supported behavior | Evidence to inspect |
| --- | --- | --- |
| Assess and plan | Read a native Tableau workbook, classify its calculations, and preview eligible routes offline. Missing or unsupported semantics go to review. | Workbook IR, source hashes, preview plans and exceptions |
| Verify a Mosaic binding | Match the configured Strategy datasource ID, schema and physical tables to an existing model. Schema onboarding is a separate operator action. | Live binding checks, model ID and retained deployment journal |
| Author a dashboard | Execute the qualified recipe for the selected route. The default Mosaic lab uses a single horizontal bar. The explicit SQL and mixed routes have separate binding and validation requirements. | Saved dashboard and report IDs, recipe version, reopened visual and metric bindings |
| Reconcile | Compare results with the configured PostgreSQL references and genuine Tableau exports at the declared grain and tolerances. | Per-metric comparisons, source and plan hashes, reconciliation report |

A run establishes the checks recorded for its source revision and target IDs. Interaction behavior, layout, security and general workbook coverage each require their own evidence. Generated Ossie YAML remains a candidate pending Studio import and verification. The [qualification gates](GO_NO_GO.md) describe the evidence needed for a broader pilot.

Use the [CLI guide](CLI_GUIDE.md) to inspect an actual run. For past results, see the [implementation history](archive/IMPLEMENTATION_HISTORY.md), [test evidence](../TEST_EVIDENCE.md) and [mixed dashboard qualification](archive/MIXED_DASHBOARD_QUALIFICATION.md). Their dates, test counts and object IDs belong to the recorded runs.
