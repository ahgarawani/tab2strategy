# Strategy visual authoring: qualification results and alternatives

Updated: 2026-11-14. Real tenant: Strategy 11.6.1000, using the existing trial
project and authenticated account. Runtime SDK: `mstrio-py==11.6.10.101`.
No browser authoring, AI runtime, private manipulation replay or internal metadata
writes were used for these experiments. The existing Tableau files and validated
two-bar dashboard were not modified.

## Decision

**API-based native visual reuse works. Arbitrary visual creation and field rebinding
through a supported public contract remain unestablished for this tenant.**

Do not report “Strategy cannot author visualizations through any API.” Its Java Web
SDK documents graph and dataset manipulation interfaces. This environment has not
qualified those interfaces against modern Library dashboards or obtained the
vendor SDK runtime needed to execute them. Conversely, do not describe cloning a
finished dashboard as a general Tableau-to-Strategy visualization compiler.

The practical next branch is a governed native template catalog, combined with
stable semantic identities, while seeking a release-specific SDK/rebinding contract.
Keep deterministic browser authoring as an optional fallback with explicit status.

## 1. Experiments actually executed

### A. Public API copy, native bar template and persistent clone: passed

Input: the existing genuine two-bar dashboard
`33471CA28E475A0A4A06AEA40219C956`.

The standalone script:

1. Downloaded the tenant's current default OpenAPI contract (795 paths).
2. Read the original dashboard definition.
3. Copied that dashboard into the authenticated user's private dashboard folder
   with public `POST /api/objects/{id}/copy?type=55`.
4. Marked **the copy**, not the original, as a template using public object update.
5. Created a draft with public `POST /api/dossiers/draft/instances`, specifying the
   template and original report dataset.
6. Checked chart names, native types, chapter/page placement and exact dataset IDs.
7. Saved a new persistent dashboard through document `saveAs`.
8. Reauthenticated, reopened the saved definition, and queried both actual charts.

Saved dashboard: `C699D6C01E4C7422B8ACB6A620ABC462`.
Template seed: `99143DD0FD46401169E6A1BACD7BA624`.

Both native bars retain their original titles and semantic bindings. Requests and
Average Resolution Hours match the previously reconciled source-template results
**exactly**, across 17 agencies, with zero tolerance. This establishes preservation
of existing visuals and results through an API-only clone workflow. It does not
establish new field binding, independently specified coordinates, arbitrary chart
count, filter authoring or creation without a pre-authored seed.

Evidence: `outputs/api_qualification/bar_template/qualification.json`, public
contract snapshot, draft and persisted definitions, actual chart response files,
validation CSVs, and a successfully exported 77,912-byte native overview PDF.
The PDF is export evidence; independently specified coordinates are still unverified.

### B. Template plus a different live Mosaic dataset: failed the binding gate

The script repeated the workflow with a separate diagnostic seed copy and requested
the existing live Mosaic model `076102FE11934BB0ABFF7422807C85B9` as the dataset.

The draft request returned HTTP 201, but its definition contained **both**:

- Original report `9FDA1EE5EB4010BA477296B0091AD6B6`.
- Requested Mosaic model `076102FE11934BB0ABFF7422807C85B9`.

The existing bars therefore were not established as rebound to the new model.
The dataset-set gate rejected the result, recorded `passed=false`, and did not save
the draft as a successful migrated dashboard. The original dashboard stayed intact.

Evidence: `outputs/api_qualification/bar_template_live_model`.

This result means that `templateId` plus `datasets` is not, by itself, a demonstrated
replacement contract. It does not rule out a correctly specified replacement API
or another SDK method.

### C. Public dataset replacement contract: insufficiently specified

The public default contract contains
`PATCH /api/dossiers/{dossierId}/instances/{instanceId}/datasets` and advertises
`addElements` and `replace`. However, `value` is documented only as an object;
the replacement/mapping fields are unspecified. The vendor's published Postman
example demonstrates adding a dataset, not a complete replacement mapping.
[Vendor Postman example](https://www.postman.com/microstrategysdk/microstrategy-rest-api/documentation/77temg9/strategy-rest-api?entity=request-16131298-23ec4b2a-ac90-4860-93ae-1860141ac3f3).

A bounded request-shape probe used `op=replace`, `path=/datasets`, `value={}` on an
instance of the private diagnostic clone. It returned HTTP 400 / ERR006, with a
message rejecting `/datasets` while saying that `/datasets` is the only permitted
path. This contradictory response does not identify a working mapping contract.
No save followed. The experiment is evidence of incomplete qualification, not
proof that correctly populated replacement requests cannot work.

Evidence: `outputs/api_qualification/dataset_replace/request.json` and `response.json`.
No guessed private action payloads were promoted into the migration engine.

### D. Report graph/view-state route: no graph write contract established

The current public `ms-ReportForPOST` accepts information, source type, datasource,
grid, advanced properties and timezone. Its grid schema exposes view template and
view filter. Neither surface specifies graph type or dashboard chart geometry.

`persistReportViewState` exists on dashboard creation, but does not document how to
author an arbitrary graph state. No unsupported graph properties were inserted into
report requests merely to obtain a nominal success response.
[Official dashboard instance workflow](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-dossiers/create-instance/).

The inspected Python `Dashboard` class provides management, sharing and consumption
metadata; no chart/layout construction method was identified in its inspected
public surface. SDK method presence alone would still require an execution test.
Evidence: `outputs/api_qualification/sdk_dashboard_surface.json`.

### E. Direct Mosaic datasets: draft metadata accepted

Public draft creation accepted both the existing cached diagnostic model and the
existing live million-row-source model as datasets, returning real Mosaic object
IDs and a default grid definition. This is useful: the earlier failure of a subset
report against a live model does not establish that Library cannot consume live
Mosaic datasets directly.

No claim of live-model chart execution follows from a draft definition. Selecting
the desired fields and validating a saved live-model visualization remain separate
steps. Querying every attribute in the default million-row grid was not used as a
substitute for a controlled dashboard query.

Evidence: `outputs/api_qualification/mosaic_consumption`.

### F. Reusable Mosaic metric in two persistent dashboards: passed

Using the already published and reconciled 105-row diagnostic Mosaic model
`DE52CD0D269A4D2F84FF4AADEDB28CE7`, public APIs created and saved two subset reports
and two native grid dashboards. Both reference the **same** reusable Requests
metric `EE57E0433DD44252B29ABF354A939B47`:

| Grain | Saved dashboard | Report | SQL reconciliation |
|---|---|---|---|
| Agency | `4079A940FF4124DD51325589B70ADDD4` | `DF0FECC0C64827E87D51BCB60CC95E1E` | 9 groups, exact |
| Status | `430132EE70461651E4E65BA7CBCBE8A2` | `20CEA6EC4146989DD4A743910B14DB5C` | 3 groups, exact |

The native report definitions were reread, including the source model ID and field
IDs. Actual dashboard grid results were obtained in fresh sessions and compared
to independent read-only PostgreSQL COUNT queries. The count contract preserves
duplicate non-NULL inputs and returns zero for the all-NULL count group.

This proves **Mosaic → native report → persistent dashboard → reconciled results**
for this bounded cached COUNT contract and two grouping levels. These are genuine
Strategy grids, with no browser authoring. They do not establish bar-chart parity,
Tableau parity, source-scale cache publication, security equivalence or interactive
filter behavior. The million-row two-bar dashboard still consumes report-local SQL.

Evidence: `outputs/api_qualification/mosaic_reuse_grids/result.json`, per-grain
report readbacks, visualization responses, SQL/Strategy CSVs and reconciliation.
Same-plan rerun reuses the saved IDs and verifies their definitions rather than
creating duplicates. Own-Library publication is optional and occurs only after
that grain's reconciliation passes.

## 2. Source generalization probe and current blocker

`prepare_generalization_probe.py` produces a separate candidate from a copy of the
known native workbook. It has three worksheets, Agency and Borough grouping grains,
and the same categorical status filter policy on all sheets. It also produces
independent SQL oracles for Closed and Open scenarios in a read-only repeatable-read
transaction, plus extracted inventory and canonical IR.

The current two-chart adapter explicitly rejects it. No filtered or mixed-grain
source features are silently dropped. This is an expected coverage failure.

The generated file is **not an independently authored holdout**, and has not passed
Tableau schema/loadability or result validation. A common sheet filter policy is
also not proof of a working interactive shared selector. These statuses are
explicit in `outputs/api_qualification/generalization_probe/manifest.json`.

Windows PowerShell execution now returns `Permission denied` in this session,
preventing Tableau Desktop authoring/verification through the previously used
interop mechanism. No Tableau Server/Cloud source session is available as an
alternative. This blocks a genuine new source-platform execution, not offline
preparation or Strategy experiments. No attempt was made to bypass those OS access
restrictions.

The later holdout acceptance test must use an independently authored native workbook,
qualify its three-chart template/layout, map both grains, and reconcile Closed,
Open, All, multiple selections and clearing. The candidate and SQL oracles are
preparation; the test has not passed.

## 3. API alternatives worth pursuing

### Preferred near-term route: native templates with stable semantic contracts

Create a small, approved native template catalog for common dashboard patterns.
Author the seed once per pattern, then automate object creation, semantic models,
cloning, supported selectors, validation and audit evidence through public APIs.
Keep template preparation recorded as manual or separately automated setup.

The most promising design retains canonical Mosaic attribute/metric identities
across dashboards, reducing the need for per-workbook dataset replacement. Existing
selectors may support different members or predefined metric selections where the
template was designed for that purpose. Selector manipulation is documented; new
selector authoring and arbitrary field replacement are not inferred from it.
[Official selector API](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-selectors/).

**Verified here:** two-bar clone, persistence, reopen and exact data preservation.
**Still required:** a new source-to-template mapping, appropriate filter/metric
selection, approved template coverage and reconciliation. If a template needs a
different model/field mapping, this route still depends on a qualified replacement
contract. It is not a fully general converter.

### Best candidate for broader programmatic authoring: vendor Web SDK bridge

The Java Web SDK documents `RWGridGraphDef.setDisplayMode`, dataset binding, and
`WebViewInstance` access to template/graph objects. `RWManipulation` documents
dataset replacement including an explicit object-resolution map. These interfaces
are stronger leads than assuming the Python management SDK must expose authoring.
[Grid/graph definition](https://www2.strategy.com/producthelp/Current/ReferenceFiles/reference/com/microstrategy/web/objects/rw/RWGridGraphDef.html),
[View instance](https://www2.strategy.com/producthelp/Current/ReferenceFiles/reference/com/microstrategy/web/objects/WebViewInstance.html),
[Dataset manipulation](https://www2.strategy.com/producthelp/Current/ReferenceFiles/reference/com/microstrategy/web/objects/rw/RWManipulation.html).

A small Java worker could sit behind the Python orchestrator if Strategy confirms
support for the installed release and modern dashboard type. The published Java
references include longstanding Report Services interfaces; their presence is not
proof of full modern dossier authoring support. Needed dependencies are the actual
compatible vendor SDK artifacts, supported runtime/deployment and authentication
path, and a vendor-supported example. Java itself is installed locally; those
vendor dependencies have not been established. No executable modern-dashboard
authoring proof is claimed for this route.

### Optional fallback: deterministic headless browser adapter

Retain the existing normal-UI adapter for features lacking a qualified public
interface. Its runtime uses scripts rather than an AI agent and creates genuine
Strategy objects. It needs versioned selectors, safe recovery and acceptance tests.
Choose this route explicitly if the MVP values broad native behavior before a
fully API-only authoring path is available. Do not describe it as public API
authoring or silently make it mandatory for all migrations.

### Manual visual completion with automated semantics

If unattended UI is unacceptable and the vendor cannot supply an authoring contract,
automate extraction, semantic deployment, native report creation and reconciliation,
then give an author a precise visual plan and exception list. This is an honestly
partially automated migration. It may be preferable to maintaining an unqualified
browser workflow, depending on the estate's pattern reuse and review requirements.

### External rendering is a different product outcome

A custom dashboard can consume Strategy data APIs and render charts under our
control. This could automate presentation fully, but it would not reconstruct
native Strategy dashboards and does not meet the current target requirement.
It is an alternative only if that requirement changes.

Do not use unsupported internal metadata writes, manufacture undocumented `.mstr`
packages, or replay private UI requests as the production solution.

## 4. Concrete next decision

The API-only template branch now has a real successful visual reuse result, and
the semantic branch has real reusable-model dashboard consumption. Their remaining
join is a supported field/selector mapping, followed by an unfamiliar source test.

Use [STRATEGY_AUTHORING_SUPPORT_REQUEST.md](../team/STRATEGY_AUTHORING_SUPPORT_REQUEST.md)
to request a build-specific working example. It is a prepared draft, not a message
sent to anyone. While awaiting vendor clarification, preserve the working demo,
qualify a small canonical template family, and finish the source test once genuine
Tableau execution is available.

## Reproduction

These commands use existing ignored credentials and the optional SDK environment.
Diagnostic template runs refuse to repeat mutations in an existing output folder;
inspect the retained journal instead. Use a new directory only when intentionally
creating a new diagnostic copy. Mosaic same-plan reruns reuse their saved IDs.

```bash
# Dry-run: no authentication or writes.
.venv/bin/python tools/qualification/qualify_dashboard_api.py \
  --source-dashboard 33471CA28E475A0A4A06AEA40219C956 \
  --output outputs/api_qualification/new_template_run
# Add --commit to intentionally create the private seed and clone.

.venv/bin/python tools/qualification/qualify_mosaic_consumption.py \
  --deployment outputs/mosaic/publication_count_v1 \
  --output outputs/api_qualification/mosaic_reuse_grids --commit

.venv/bin/python tools/qualification/prepare_generalization_probe.py \
  --output outputs/api_qualification/new_source_probe

RUN_POSTGRES_CONTRACT=1 .venv/bin/python -m unittest discover -s tests -v
```

The new commands currently use host `.venv`, not a fully qualified migration Docker
image. The default API qualification is not automatic native field rebinding.

Local verification: 61 tests pass with `RUN_POSTGRES_CONTRACT=1`, including the
PostgreSQL duration-boundary contract, template false-success rejection, and a real
Mosaic subset readback fixture rejecting an unexpected source model. These tests
are distinct from the live experiments above; they are not 61 vendor migrations.
