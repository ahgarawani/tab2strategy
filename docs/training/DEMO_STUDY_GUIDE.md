# Presenter study guide: understand, rebuild and explain the migration POC

Prepared 14 November 2026 for the next-day demonstration. Based on the repository,
retained execution evidence, and selected lessons in your **4,913-page**
`project_init/Combined_Strategy_Education_Courseware.pdf`.

The PDF page references below are the combined file's **viewer page numbers**, not
the printed numbers inside individual course manuals. See the
[courseware reading map](../study/COURSEWARE_READING_MAP.md) for targeted study.

## Start here tonight

| Time available | What to do | What you should be able to explain |
|---|---|---|
| 30 minutes | Read this guide through “The three proofs”; rehearse the [presentation runbook](../study/PRESENTATION_RUNBOOK.md) | The problem, architecture, results and honest limits |
| 90 minutes | Add the calculation/grain sections and hands-on labs 1–4 | Where the numbers come from and how metadata becomes a plan |
| About 3 hours | Add labs 5–8 and selected courseware pages | Rebuild the bars manually, inspect a Mosaic metric, reproduce API cloning |
| More time | Add labs 9–12 and the self-test | Explain validation failures, API boundaries and production work |

The times are study suggestions, not measured completion estimates. Start with
working objects, then practice on copies. You do not need to read every curriculum
or install another Strategy product before tomorrow.

Companion notes:

- [Course exercises](../study/COURSE_EXERCISES.md): supplied files, practical lessons and checked numerical results.
- [Hands-on labs](../study/HANDS_ON_LABS.md): manual UI, SQL and individual API steps.
- [Presentation runbook](../study/PRESENTATION_RUNBOOK.md): a timed demonstration and Q&A.
- [Courseware reading map](../study/COURSEWARE_READING_MAP.md): exact pages and relevance.
- [Self-test and answers](../study/SELF_TEST.md): check your understanding aloud.
- [One-page briefing](../study/QUICK_REFERENCE.md): final revision before presenting.

## 1. Your opening explanation

> We are building a scripted migration framework from Tableau to Strategy. It
> extracts native workbook definitions, applies explicit conversion rules, creates
> genuine target objects and checks the resulting numbers. This POC establishes
> selected working paths and makes unsupported cases visible. It does not yet
> establish automatic conversion of the full STC estate.

The enterprise challenge is bigger than replacing charts. Business definitions,
source connections, calculation grain, filters, security, refresh behavior and
interactions must survive migration. A similar-looking dashboard with different
numbers is a failed migration.

**Why NYC311?** The working dashboard uses one million public municipal service
requests to exercise real data access and execution. It is not STC data and not a
representative telecom business model. Finance, IT and Network pilot designs exist,
but the catalog's 63 worksheets, 4 dashboards and 29 visuals are design targets,
not migrated inventory. The Finance Control Tower remains a future milestone.

Courseware: semantic-layer problem and core concepts, PDF pp. 2925–2934.

## 2. Draw this architecture from memory

```text
                      Independent PostgreSQL warehouse
                        public_data.nyc311: 1M rows
                          /                   \
           PostgreSQL JDBC                    SDS private-data route
                    /                           \
       Genuine Tableau Desktop             Genuine Strategy Cloud
        workbook + calculations           Library / Intelligence Server
                    |                       /                 \
              saved native TWB      SQL report + bars      Mosaic models
                    |                       |                 |
                    +---- Python migration framework ---------+
                          extraction → IR → rules → deploy
                                     → reconcile → evidence
```

**PostgreSQL** stores facts. **Tableau Desktop** authors and runs the source
workbook. **Strategy Library** presents and authors target analytics.
**Intelligence Server** executes Strategy analytics. **Mosaic Studio** is the
semantic modeling workspace. **SDS** provides the local/private data access route
for the cloud environment. **Python** orchestrates and validates.

Neither Tableau nor Strategy is simulated. The warehouse is its own Docker
service. Strategy remains a genuine cloud deployment; a local SDS container does
not mean the whole Strategy platform runs locally.

The local address `127.0.0.1:54329` is usable by Desktop on this computer. Strategy
Cloud cannot use this computer's localhost as its database address. SDS runs on a
Docker network where the warehouse service resolves as `warehouse` on port 5432.
The host-published port and container-network port serve different callers.

Courseware: architecture/models/schema pp. 2959–2963; query modes pp. 3007–3009.
SDS configuration is project-specific; the courseware is not its deployment manual.

## 3. Keep the three proofs separate

### Proof A: selected source-to-target chart conversion

Open `inputs/nyc311_resolution.twb`, dashboard **NYC311 Resolution**. It contains
Requests by Agency and Resolution Hours by Agency as two horizontal bars.

The framework reads those definitions, builds a supported plan, creates a
Freeform SQL report through REST, and saves a native Strategy dashboard. A
deterministic headless browser script configured its two bars through the normal
Library editor. This runtime uses no AI agent.

Target: [NYC311 Resolution Automated](https://env-q0c065la1gt9llrp.cloud.strategy.com/MicroStrategyLibrary/app/CFEC001F965C4B1E8A0384FADD98F89D/33471CA28E475A0A4A06AEA40219C956).

The actual chart results match independent SQL and saved genuine Tableau exports
across 17 agencies. Requests is exact; average duration is accepted within
`0.000001` hours. The dashboard uses **report-local SQL definitions**. It does not
consume the separately deployed Mosaic model.

Say: “This proves a bounded, scripted conversion with structural and numerical
checks.” Do not say: “Every Tableau dashboard now migrates automatically.”

### Proof B: native visual reuse through public APIs

Public APIs copied the existing native two-bar dashboard, marked the private copy
as a template, instantiated it, saved a new dashboard and reopened it. Both chart
results are exactly preserved. No browser authoring was needed during this clone.

Target: [API Template Clone](https://env-q0c065la1gt9llrp.cloud.strategy.com/MicroStrategyLibrary/app/CFEC001F965C4B1E8A0384FADD98F89D/C699D6C01E4C7422B8ACB6A620ABC462).

This requires an existing chart seed and retains its dataset bindings. Requesting
a different Mosaic dataset added it alongside the old dataset; the qualification
gate rejected that as failed rebinding. Creating a brand-new arbitrary layout and
rebinding every field through a supported contract remain unresolved.

Say: “API-only template reuse works; generic visual construction is still under
qualification.” Cloning finished charts is not de novo chart translation.

### Proof C: reusable Mosaic metrics in native dashboards

A published **105-row diagnostic model** exposes a Requests metric. Two native
dashboards use the same metric ID at Agency and Status grains. They match SQL
exactly: 9 Agency groups and 3 Status groups. These are native grids created through
APIs, with no browser authoring.

- [Mosaic Agency grid](https://env-q0c065la1gt9llrp.cloud.strategy.com/MicroStrategyLibrary/app/CFEC001F965C4B1E8A0384FADD98F89D/4079A940FF4124DD51325589B70ADDD4).
- [Mosaic Status grid](https://env-q0c065la1gt9llrp.cloud.strategy.com/MicroStrategyLibrary/app/CFEC001F965C4B1E8A0384FADD98F89D/430132EE70461651E4E65BA7CBCBE8A2).

This proves a reusable semantic definition feeding multiple saved dashboards.
It does not prove full-source cached publication or Tableau parity for those grids.
The separately verified live Mosaic model queries the million-row source for
Requests and Closed Rate; it is a different model from this cached diagnostic.

The next architectural join is reusable Mosaic definitions feeding the desired
native charts, with qualified bindings and interactions.

## 4. Vocabulary translated into this demo

| Term | Meaning | Concrete example |
|---|---|---|
| Warehouse table | Physical stored records | `public_data.nyc311` |
| Row grain | What one source row represents | One request in the main snapshot |
| Attribute/dimension | A business grouping or descriptive identifier | Agency, Borough, Status |
| Attribute form | A representation of an attribute, such as ID or description | The text ID form of `src_agency` |
| Fact | A measurable source value or observation | Eligible duration at request grain; a request occurrence |
| Metric | A calculation with aggregation and context | COUNT of request keys; AVG of eligible durations |
| Dataset | The data/semantic objects available to a report or dashboard | A saved report or Mosaic model |
| Report | A reusable analytical query/template | Agency plus Requests and Average Resolution Hours |
| Visualization | One graphical or tabular presentation | A horizontal bar chart or native grid |
| Dashboard | Chapters/pages containing visualizations and interactions | NYC311 Resolution |
| Mosaic model | A model-specific set of semantic definitions over sources | The live NYC311 model or small cached count model |
| Mosaic schema | The enterprise modeling layer, distinct from one model | Not comprehensively built in this POC |
| IR | Canonical intermediate representation | `workbook_ir.json` with fields, dependencies and source IDs |
| Mapping | Traceable source-to-target identity association | Source Requests field → saved Strategy metric ID |
| Candidate | Translated definition requiring further validation | An Ossie YAML metric not yet Studio-imported |
| Instance | Temporary runtime/editing state of an object | A dashboard `mid` or report modeling instance |
| Changeset | Group of metadata/model edits committed or discarded | Mosaic model creation transaction |
| Plan hash | Fingerprint of intended conversion inputs/settings | Protects a deployment journal from another plan |

Mosaic's **Base Metric** UI terminology and this adapter's implementation are not
identical. The adapter may aggregate an attribute ID form in a metric expression;
that does not mean it created a separate native fact/base-metric object for every
measure. Explain the actual object definitions, not just the icon vocabulary.

Courseware: pp. 2934–2936, 2959–2963, 3027–3032, 3081–3082.

## 5. Know the calculations well enough to do them on paper

### Requests

```text
COUNT([unique_key])
```

This counts non-NULL keys. It is not automatically COUNT DISTINCT or COUNT of all
rows. In the main snapshot all million keys are present, so COUNT(key) equals
COUNT(*). That equality can hide a bad translation.

The small diagnostic deliberately contains 105 rows, 103 non-NULL key occurrences
and 100 distinct non-NULL keys. These answer three different questions. Its cached
metric is:

```text
NullToZero(Count<Distinct=False>([src_unique_key]@ID))
```

The explicit non-distinct setting preserves duplicates. The NullToZero wrapper
matches SQL COUNT's zero for an all-NULL input group in the tested engine path.
It is not a blanket instruction to turn every NULL metric into zero.

### Row-level Resolution Hours and aggregate Average Resolution Hours

```text
IF [closed_date] >= [created_date] THEN
    DATEDIFF('minute', [created_date], [closed_date]) / 60.0
END

AVG([Resolution Hours])
```

First calculate each eligible request's duration, then average those row results
within Agency. NULL dates and dates where closure precedes creation produce no
duration; AVG excludes those rows from its denominator. The snapshot includes
5,990 negative-duration records, making this a meaningful rule.

DATEDIFF in minutes counts minute boundaries. From 12:00:59 to 12:01:01 crosses
one boundary: the result is `1 / 60` hours, even though two seconds elapsed.
Replacing it with exact elapsed seconds changes the business result.

The SQL lowering for verified `timestamp without time zone` columns is:

```sql
AVG(CASE WHEN closed_date >= created_date THEN
  EXTRACT(EPOCH FROM (
    DATE_TRUNC('minute', closed_date)
    - DATE_TRUNC('minute', created_date)
  )) / 3600.0
END)
```

The actual comparison remains before truncation. A closure at 12:00:01 preceding
creation at 12:00:59 is invalid even though both truncate to 12:00:00.

### Closed Rate: a separate semantic example

```text
SUM(IF [status] = "Closed" THEN 1 ELSE 0 END) / COUNT([unique_key])
```

This is status-based, while duration eligibility is timestamp-based. A closed
status does not guarantee a valid duration. The separately deployed live Mosaic
model includes this ratio; it is not one of the two displayed bar measures.

Courseware: metrics pp. 690–753; conditional metrics pp. 1637–1655; Mosaic
aggregation/types pp. 3075–3082. Tableau-specific date behavior is established
by the code's PostgreSQL boundary tests and the source formula, not those courses.

## 6. Grain, joins and filters: the questions architects will ask

**Grain:** Requests by Agency means one output row per Agency. Status is another
query grain. Grouped chart output has fewer rows than the input table by design:
17 chart groups does not mean the engine read only 17 source records.

**Weighted averages:** if a group has 10 observations averaging 2 hours and another
has 100 averaging 20, their overall average is `(10*2 + 100*20)/110`, about 18.36,
not 11. Preserve numerator and eligible denominator when planning a reusable
aggregate model. Distinct counts also cannot generally be summed across groups
where keys overlap.

**Join fanout:** joining one invoice to multiple payments repeats invoice amounts.
The synthetic teaching tables demonstrate an incorrect total of 575 versus a
correct invoice total of 345. One shared database does not prevent this mistake.

**Filters:** a filter before aggregation, after aggregation, or inside a single
metric can change different parts of the calculation. A filter may also affect a
Tableau LOD or table calculation differently. Preserve phase and scope; do not
translate every filter to the same WHERE clause.

**Parameters:** a parameter is an input value; its effect depends on formulas,
filters or controls referencing it. It is not automatically equivalent to a filter.

The working two-bar profile is unfiltered, with one direct PostgreSQL table and
one shared text grouping field. The three-chart filtered candidate is rejected,
not silently simplified. Complex joins, LODs, table calculations, arbitrary sorts,
extra encodings, drill paths and security rules need additional qualified adapters.

Courseware: pp. 531–560, 561–578, 1521–1533, 1637–1655, 3038–3049, 3076, 3093–3096.

## 7. Walk one field through the framework

1. **Extract.** `service/adapters/tableau_xml.py` reads a TWB or the TWB inside a TWBX.
   It extracts connections, physical table, fields, formulas, shelves, marks and
   partial risks. It is deliberately incomplete for arbitrary workbook features.
2. **Normalize.** `service/domain/workbook.py` turns that metadata into frozen Python
   dataclasses: Workbook, Source and Field. Each field retains source scope and
   calculated dependencies.
3. **Decide.** Rules accept fully recognized patterns. Unresolved or unsupported
   definitions become explicit exceptions. A plan is not a deployment.
4. **Lower to a target.** The generic offline compiler emits semantic candidates;
   `strategy_deploy.py` has a qualified Mosaic subset; `dashboard_translation.py`
   has a separate two-chart SQL projection and duration rule.
5. **Deploy.** Public REST creates reports/models/dashboard instances and saves
   persistent objects. Visual setup uses the browser fallback or an existing native
   template, according to the selected route.
6. **Read back.** The framework checks actual object IDs, datasource/model binding
   and saved visual structure. Temporary instance creation alone is insufficient.
7. **Reconcile.** Compare actual Strategy chart data with SQL and genuine Tableau
   references under a declared grain, filter context and tolerance.
8. **Report.** Journals, mappings, exception files, source/plan hashes and manifests
   make the result reviewable and constrain retries.

The offline compiler may flag Average Resolution Hours as a blocked dependency
while the specialized dashboard adapter converts it. That reflects different
rule coverage and target scope. The bar path did not import the offline YAML.
Likewise, an offline module's “not deployed” status is not the global project's
latest vendor status. Read each artifact's scope and the latest qualification notes.

Source identities currently include the workbook hash. They are deterministic for
the same input, but not stable across all revisions. Cross-revision reuse and
concurrent deployment are future work. Do not describe the factory as fully
idempotent under arbitrary edits and parallel workers.

## 8. REST and SDK concepts you should be able to explain

`GET` reads a resource; `POST` commonly creates or executes; `PUT` updates a defined
resource; `PATCH` applies specified changes. Exact behavior comes from each
endpoint's contract. A successful status code is necessary, not sufficient.

The Strategy connection manages authentication tokens and cookies. The project
ID selects the metadata project. An object ID identifies a persistent object;
an instance ID identifies temporary editing/execution state. A Mosaic changeset
has a different lifecycle from a dashboard instance. Save/commit persists work;
reopening in a fresh session tests that persistence.

`mstrio-py` wraps supported REST workflows. A Python class named Dashboard does
not guarantee methods for every editor button. The courseware's broad descriptions
of SDK/UI capabilities, including p. 3372, are learning context, not proof of
arbitrary persistent chart authoring in this installed build.

Ossie interchange YAML, Mosaic backup/restore YAML and `.mstr` dashboard packages
are different formats. Schema-valid Ossie output is still a candidate until
imported and reconciled. A model import does not author dashboard charts.

Courseware: pp. 3241–3247, 3303–3322, 3372–3379; Ossie pp. 2999–3002, 3221–3222.

## 9. What makes validation credible

The comparison contract includes keys, metric definitions, aggregation grain,
filters, data snapshot, NULL handling, numeric precision and user context.
The same source table alone does not establish equivalent results.

For the main bars:

| Check | Result / policy |
|---|---|
| Input rows | 1,000,000 |
| Agency keys | Same 17 groups |
| Requests | Exact, absolute tolerance 0 |
| Average duration versus SQL | Maximum difference about `4.52e-11` hours |
| Average duration versus six-decimal Tableau export | Maximum difference about `4.98e-7` hours |
| Accepted duration tolerance | `1e-6` hours, approximately 3.6 milliseconds |
| Structural evidence | Two native bars, titles and side-by-side arrangement |
| Unproved | Pixel-perfect rendering, full workbook behavior, arbitrary interactions/security |

The API clone is compared to the already reconciled target bars with zero
tolerance. That preserves previous evidence; it is not an independent new
Tableau-source migration.

The live Mosaic Closed Rate contract has a separate `1e-10` tolerance. A stricter
`1e-12` comparison failed and is retained. Do not change tolerances merely to make
a run green; justify them by metric meaning and observed serialization precision.

61 local tests passed in the latest recorded qualification, including the real
PostgreSQL contract. These are not 61 successfully migrated dashboards.

## 10. Security, ownership and production readiness

The warehouse has separate Tableau, Strategy and migration reader accounts.
Credentials are stored in ignored local settings and are not part of the slides.
Read-only database permissions do not prove row-level security for end users.

Authentication answers “who are you?”; authorization answers “what can you do or
see?” Object permissions and row-level restrictions are separate. A dashboard
filter is not an access-control boundary. Production validation needs multiple
identities and denied-access tests. Mosaic supports governance concepts covered
in the courseware; those capabilities have not all been configured/tested here.

The local SDS/WSL deployment is a POC, below/outside documented production sizing
and host targets. Packaging, supported authentication, secrets management,
refresh/snapshot consistency, performance/concurrency, source connectivity,
cross-revision mappings and recovery need further qualification.

Courseware: pp. 3155–3175, 3449–3452, 3633–3636, 3679–3703.

## 11. Close with the next technical milestone

> We can reconstruct and reconcile a supported source dashboard, reuse native
> chart templates through public APIs, and reuse a Mosaic metric across native
> dashboards. Next we need a supported field-binding/authoring contract, direct
> Mosaic-backed chart parity, and an independently authored filtered holdout.
> We will measure automation coverage from native feature inventories rather
> than infer it from dashboard counts.

The [API qualification](../archive/API_AUTHORING_QUALIFICATION.md) details the options:
native template families with stable semantic contracts, a vendor-qualified Java
SDK bridge, an explicitly optional browser fallback, or manual visual completion
with automated semantic migration. No proof rules out every possible vendor API.

## Source and evidence policy

Courseware summaries are original study notes tied to selected pages and bookmarks;
they do not reproduce the full course manuals. Product features described in a
lesson are not automatically implemented features of this framework. Historical
evidence is dated; inspect fresh rehearsal results before calling anything “live.”

Preparation check on 14 November 2026: the documented chart reconciliation was
executed against the real target in a separate local rehearsal folder and passed
again. Counts were exact and duration remained within the declared tolerance.
This was fresh Strategy/SQL execution against retained Tableau exports, not a new
manual Tableau/Strategy authoring test. Evidence:
`outputs/study_preparation/chart_check/validation/reconciliation.json`.

For endpoint details, prefer the installed contract and the
[official Strategy report workflow](https://microstrategy.github.io/rest-api-docs/common-workflows/analytics/manage-reports/manage-report-objects/create-a-new-report/).
For future automated source exports, note Tableau's per-view permissions and
first-view dashboard-export limitation in its
[official workbook/view methods](https://help.tableau.com/current/api/rest_api/en-us/REST/rest_api_ref_workbooks_and_views.htm).
