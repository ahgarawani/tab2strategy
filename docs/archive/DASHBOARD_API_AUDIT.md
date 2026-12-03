# Strategy dashboard authoring boundary — 2026-11-12

**2026-11-14 update:** public APIs now demonstrably clone, persist and reopen the
native two-bar template, with exact result preservation. Supplying a different
dataset added it alongside the original rather than proving rebinding. Two native
grids also now consume the same published Mosaic metric at different grains and
reconcile exactly. These findings supersede the earlier grid-only template scope
below. Arbitrary chart construction and supported replacement mapping remain open.
See [API_AUTHORING_QUALIFICATION.md](API_AUTHORING_QUALIFICATION.md).

The trial's `/api/openapi.json` advertises 795 default paths. Fetching the same
specification with `visibility=all` exposes 1,211 paths, including internal and
deprecated operations. Presence in the expanded file is not evidence of a
supported public authoring contract. Both snapshots are retained under ignored
`outputs/strategy_discovery`.

| Capability | Evidence | Status |
|---|---|---|
| Native report modeling | Public POST `/api/model/reports`, instance save | Verified with subset and Freeform SQL reports |
| Persistent dashboard creation | Public POST `/api/dossiers/instances`, document Save As | Verified, including fresh-session reopen and actual grid data |
| Native PDF export | Public document PDF API | Verified; real grid PDF retained |
| Reuse an existing template | Public draft `templateId`, public object `template` property | In-memory clone of an owned native grid verified after explicitly marking it as a template |
| Change chart type, coordinates, field placement | No documented public operation established in the reviewed contracts | Unverified; not implemented |
| Public dossier manipulations | `setFilter`, `setCurrentPanel` | These actions do not establish chart authoring |
| `/api/dashboards/json` | Expanded specification: visibility **deprecated**, description "Create dashboard object from a report" | Does not establish an arbitrary JSON chart/layout specification; not used |
| `/api/dashboards` import | Expanded specification: visibility **deprecated**, imports opaque `.mstr` content | No supported `.mstr` generation contract established; not used |
| Generic dashboard manipulation endpoint | Expanded specification: visibility **internal**, currently supports only method 266 for selector conversion | Excluded from the supported pipeline; no calls made |

A genuine grid is now automated and reconciled. A matching horizontal bar chart
still requires either a confirmed vendor-supported authoring interface or an
explicitly manual, pre-authored Strategy template. The template clone experiment
establishes cloning an existing grid and retaining its report dataset, not chart
conversion, dataset replacement or automated generation of templates. The first
clone attempt using a normal dashboard failed; marking the owned diagnostic
object as a template succeeded. The main validated dashboard was not changed.

The Visualization SDK creates visualization plug-ins, while the Embedding SDK
supports displaying dashboards and authoring UI. Those capabilities alone do not
establish scriptable persistent chart/layout construction. This audit does not
prove that all vendor SDKs lack authoring support; direct server SDK alternatives
and vendor confirmation remain open.

Official references:

- [Create dashboard instances](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-dossiers/create-instance/)
- [REST API Explorer](https://microstrategy.github.io/rest-api-docs/getting-started/microstrategy-rest-api-explorer/)
- [Visualization SDK](https://www2.strategy.com/producthelp/Current/VisSDK/Content/topics/Introduction_to_the_Visualization_SDK.htm)
- [Embedding SDK](https://microstrategy.github.io/embedding-sdk-docs/)

## Implemented UI fallback

The absence of an established public arbitrary chart-authoring operation no longer
blocks the two-chart MVP: a deterministic headless Playwright script now uses the
normal Library editor to create/save both horizontal bars. It was tested as a
standalone runtime on a fresh target and rerun without duplication. This preserves
the genuine Strategy product boundary and avoids an AI runtime, but does not turn
UI automation into a supported REST authoring contract. UI release sensitivity
remains an explicit limitation. See TWO_CHART_DEMO.md and its vendor evidence.
