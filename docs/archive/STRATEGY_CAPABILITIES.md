# Strategy target capability evidence

Discovery date: 2026-11-11. User-reported Library build: 11.6.1000.01589.
The CustomApp query ID is an application identifier, not a verified project ID.
The Library base URL is configured in ignored .env without CustomApp or query.
The build has not yet been independently retrieved through authenticated SDK access.

## Actual tenant evidence

Anonymous GET /api/status returned HTTP 200; the configured Intelligence Server
flag is true. The API Playground is available at /api-docs/index.html. Its own
configuration points to /api/openapi.json, which returned HTTP 200. Recorded the
entire deployed specification and SHA256 under outputs/strategy_discovery.
It advertises 795 paths, info.version=2026 (not a full product build identifier).
No authentication credentials, session cookies or browser tokens were accessed.
No model, datasource, dashboard or permission changes were made.

Advertised target operations include:

| Operation | Deployed specification | Executed |
|---|---|---|
| Authenticate and list projects | POST /api/auth/login; GET /api/projects | No |
| Create model | POST /api/model/dataModels | No |
| Create model table | POST /api/model/dataModels/{dataModelId}/tables | No |
| Create attribute | POST /api/model/dataModels/{dataModelId}/attributes | No |
| Create base metric | POST /api/model/dataModels/{dataModelId}/factMetrics | No |
| Create semantic metric | POST /api/model/dataModels/{dataModelId}/metrics | No |
| Commit modeling changes | POST /api/model/changesets/{changesetId}/commit | No |
| Publish model | POST /api/dataModels/{dataModelId}/publish | No |
| Restore native model YAML | POST /api/model/dataModels/{dataModelId}/restore | No |
| Persist arbitrary new dashboard layout | No verified authoring route identified | No |

A route advertised in the deployed OpenAPI does not prove the trial user's
privileges, license entitlement, warehouse connectivity or execution behavior.
The documented model publication workflow also needs model instances and data
pipeline/workspace setup. It is not a one-call creation/publish promise.

## Official SDK review

Reviewed PyPI release mstrio-py 11.6.10.101, including the published wheel source;
verified the downloaded wheel SHA256 against PyPI metadata. Optional dependency
is pinned in service/requirements-strategy.txt, separate from offline compiler
requirements. Python 3.10 and 3.12 are within the SDK's declared supported range.
Runtime compatibility still needs authenticated verification on this tenant.

Use mstrio.connection.Connection for sessions and project discovery. The
MosaicModel class provides existing-object initialization, listing, alteration
and management mixins; no from-scratch Mosaic schema construction method was
identified in this release's reviewed class. It is not equivalent to the
separate documented REST model-building workflow. Continue checking module
coverage before adding REST adapters for missing operations.

Dashboard.publish publishes/shares an existing dashboard to user libraries; it
does not demonstrate programmatic construction of arbitrary visualization layout.
Likewise, dossier draft/instance creation endpoints describe in-memory objects;
persistence remains a separate capability investigation. This is an unresolved
coverage question, not proof that scripted dashboard migration is impossible.

## YAML formats must remain distinct

The official native model restore workflow explicitly says the YAML is for
restoring existing exported models, not creating new models or directly editing
objects. Do not send generated Apache Ossie candidates to this endpoint.
The source compiler's Ossie development-schema output remains unverified against
this target. Direct model-building APIs may provide the supported deployment path;
Ossie is not assumed to be mandatory.

## Run the SDK-only read probe

```bash
.venv/bin/python -m pip install -r service/requirements-strategy.txt
.venv/bin/python tools/operations/probe_strategy_sdk.py
```

Set Strategy username/password in local .env, or STRATEGY_API_TOKEN if your tenant
issues a supported API token. Do not paste secrets into chat. No project ID is
required for initial project discovery. SSO/identity configuration needs its own
documented authentication flow; browser session scraping is not an adapter.
The probe uses TLS verification, timeouts, no object writes, and closes sessions.
Unit tests verify URL normalization, no login without credentials, session cleanup
and credential omission. Authenticated SDK behavior is now tested; see the dated results below.

## Primary references

- https://microstrategy.github.io/
- https://github.com/MicroStrategy/mstrio-py
- https://pypi.org/project/mstrio-py/11.6.10.101/
- https://www2.strategy.com/producthelp/Current/mstrio-py/mstrio.project_objects.mosaic_model.html
- https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/end-to-end/create-a-data-model-from-scratch/
- https://microstrategy.github.io/rest-api-docs/common-workflows/mosaic/manage-data-models/restore-a-data-model/

## Authenticated result — 2026-11-11

The local .env credentials now authenticate through mstrio-py. The SDK independently
reports Intelligence Server 11.6.1000 and lists one accessible project. A subsequent
SDK inventory lists two sample Mosaic models. GET project datasources returned an
empty list; no connectivity claim follows. No target objects were written.

## Container deployment clarification

The vendor's April 2026 Customer Managed Cloud Service Guide confirms that CMC
uses Docker images and Kubernetes, with vendor registry artifacts, Helm charts
and Strategy Operator. A supported local laptop deployment is not established by
that fact. Current trial entitlement to those images or a local license is unknown.

- https://assets.contentstack.io/v3/assets/bltb564490bc5201f31/bltb2061594e264430b/69ea7e66657b98e7ec3a060e/strategy-cmc-service-guide_english_04_2026.pdf
- https://www2.strategy.com/producthelp/Current/MCE/en-us/Content/secure_data_service.htm

SDS provides a local containerized connectivity agent for eligible cloud environments;
it does not install Library/Intelligence Server locally. Confirm DGS enablement and
Mosaic support on the trial before proposing it as the warehouse connection path.

## Executed model-authoring contract — 2026-11-11

The documented changeset/model REST workflow succeeded on the supplied tenant
using the SDK connection as transport. Created a model shell from a workbook-derived
plan, read it back inside the changeset, discarded the changeset and confirmed 404
outside it. No source tables, attributes, metrics, commit or publish were attempted.
This confirms scripted model-shell creation; it does not validate generated Ossie.

The preflight settings route returned 401. DGS/SDS enablement remains unverified.
The /api/gateways inventory describes database drivers, not SDS agent readiness.
Warehouse deployment is gated on an explicit, cloud-reachable datasource binding.

## Persistent dashboard discovery — 2026-11-12

Supersedes any earlier statement that no persistent creation interface was found:
public `POST /api/dossiers/draft/instances` followed by
`POST /api/documents/{id}/instances/{mid}/saveAs` successfully created a persistent
native object, verified after logout and fresh-session reopen. This proves object
persistence only. No arbitrary chart/layout authoring capability follows from it.

Modeling REST also successfully created/saved a selected-object subset report.
`POST /api/dossiers/instances` with that report failed against the current live
Mosaic model because it demanded a published cube. A separate in-memory model is
under investigation. Native-grid deployment implementation and exact verification
limits are documented in DASHBOARD_AUTOMATION.md.
