# Draft vendor qualification request: native dashboard authoring

Prepared 2026-11-14. Not sent. No credentials, session tokens, real STC data or
private UI traffic are needed for this request.

Subject: Supported native dashboard authoring / template rebinding for Strategy 11.6.1000

We are qualifying a scripted Tableau-to-Strategy migration using supported
interfaces. Our cloud tenant reports Intelligence Server 11.6.1000 and uses
Library with mstrio-py 11.6.10.101. We can supply authenticated component build
details privately through the support channel if needed.

We have verified public REST Mosaic authoring/querying, persistent report/dashboard
creation, and native two-bar template cloning through `objects/{id}/copy`, template
object metadata, `dossiers/draft/instances` and document `saveAs`. The clone's
persisted chart results reconcile exactly.

Please provide a supported example for the following acceptance test:

1. Create a new native Library dashboard with no UI interaction during the run.
2. Add a horizontal bar chart, binding an explicitly identified Mosaic attribute
   and metric, with an explicit title and position.
3. Add another chart using a different metric or grouping dimension.
4. Save to metadata and reopen in a fresh session.
5. Read back bindings and query both chart results using public interfaces.

If de novo authoring is unavailable, please provide the supported template route:

- Clone an approved existing native chart template.
- Replace its dataset and map every old attribute/metric ID to a new ID.
- Preserve or explicitly remap visualization bindings, filter targets, aliases,
  formatting and selectors; fail on unmapped objects.
- Save a new independent dashboard and verify it in a fresh session.

Specific contract questions:

- For `PATCH /api/dossiers/{dossierId}/instances/{instanceId}/datasets`, what is the
  exact `replace` request body including the object-resolution map? The public
  OpenAPI leaves `value` unspecified; the published Postman example adds a dataset.
  A diagnostic empty replacement value returned ERR006 rejecting `/datasets` while
  saying `/datasets` is the only permitted path. We do not interpret that malformed
  request as proof that valid replacement cannot work.
- Does `templateId` plus `datasets` intentionally add datasets rather than replace
  the template's original dataset? Our diagnostic definition retained both.
- Do Java Web SDK `RWGridGraphDef`, `WebViewInstance`, and
  `RWManipulation.replaceDataSetReplaceMap` support current native Library
  dashboards in this release, or only particular Report Services document types?
- If the Java/COM SDK is required, which artifacts, licenses, runtime, network
  access and cloud deployment model are supported? Can it be an external worker
  orchestrated by Python?
- What is the supported way to specify desired fields/grain on a dashboard created
  directly from a live Mosaic model, without relying on a published cached subset
  report or browser edits?
- Which authentication and unattended authoring/service-account arrangements are
  supported, and are there relevant concurrent-session limits?

We can provide small reproducible synthetic/public-data examples. We will not use
private UI request replay, internal metadata database writes, or an undocumented
dashboard package generator as the deployment contract.
