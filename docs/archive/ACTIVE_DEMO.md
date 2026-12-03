# Retained demonstration inventory, 15 November 2026

This inventory records the POC objects observed after cleanup on 15 November 2026. Use the CLI’s inventory refresh to check present ownership and state. Historical sources and evidence remain outside the active
inventory; original golden workbook bytes are preserved.

| Pair | Tableau workbook | Genuine Strategy dashboard | Binding |
|---|---|---|---|
| Requests | `inputs/demo/mosaic_requests.twb` / Mosaic Requests | C1FB3E1DBD40878676906499768478B9 | Report 844549254A4A6F17B20A33AB29B64E6D -> cached Mosaic model 3417F08E567F4C67AB4F2B1C0DA25751 -> metric 5470294EE90F405DBFC16264C13AE686 |
| Resolution | `inputs/demo/nyc311_resolution.twb` / NYC311 Resolution | 994F55ECE144B5F5B84A61A71AF3821A | Report-local SQL; no unused semantic model retained |

Both targets were scripted, saved, reopened and published to the authenticated
user's Library. Chart types, source blue and checked business results match.
Requests agrees exactly with genuine Tableau and PostgreSQL at nine Agency groups;
Resolution's count agrees exactly and its average duration agrees within the
explicit 1e-6 hour tolerance at 17 groups. Typography, axis captions, chart sizing,
complete canvas layout, interactions and security parity remain incomplete. These
are the two closest qualified demo pairs, **not pixel-identical migrations**.

Fresh genuine source crosstabs and screenshots are tied to source hashes under
`outputs/source_validation`. The curated generation's initial failed load/export
attempts remain under `outputs/curated_demo/desktop_initial_failures.json`; successful
reconnect/retry evidence is recorded separately. No failure is erased or promoted
without actual export evidence. Captures now verify the foreground Tableau process.

Cleanup removed 19 POC dashboards, 16 obsolete reports and five obsolete POC
models. Exact-ID ownership evidence, dependency checks and deletion events remain
under `outputs/cleanup`. Two vendor-provided sample models were preserved because
they are not POC-created content. Active CLI configuration indexes inputs/demo;
retired model/dashboard IDs are excluded even though their journals are retained.

The [operating-guide exercise](../FRAMEWORK_OPERATING_GUIDE.md#5-hands-on-lab-your-tableau-visual-must-consume-mosaic)
requires verifying an existing published model before the visual can be deployed. The
[education and IR walkthrough](../training/EDUCATION_AND_IR_WALKTHROUGH.md) explains the exact
model construction and current visual binding. The user's own future lab is not
a completed vendor run merely because this demonstration passed.

```bash
./migrate sync
./migrate status
./migrate list --kind dashboard
./migrate list --kind mosaic_model
```
