# Draft for the pilot team | Which Tableau definitions belong in Mosaic?

**Proposed decision.** Allow automatic deployment into the pilot’s scoped Mosaic model when an exact conversion rule applies, the source binding is known, and its dependencies qualify. Reusing that definition across business teams is a second decision. A count can be technically correct in two dashboards even when “Request” refers to a different event population in each.

## Placement and review criteria

| Source case | Pilot disposition | Evidence or decision needed |
|---|---|---|
| Direct PostgreSQL table with known binding, supported physical columns, one text grouping and `COUNT([physical_text_field])` | Automatic candidate for the proven cached Mosaic path. The selected dashboard can consume it as a single unfiltered horizontal bar. | Check source revision, table and types. Count non-null values, preserve duplicates and return zero for an all-null group. Publish, query Mosaic and check every saved chart group against Tableau and independent SQL. |
| Identical-looking field across workbooks | Propose reuse of an existing governed ID. Keep separate identities until the equivalence criteria pass. | Compare business entity, source lineage, grain, units, time basis, filter population and access policy. Have the owner approve first reuse. Prove it on both consumers and a second grouping. This broader reuse policy is proposed. |
| Simple SUM, AVG, ratio, COUNTD, or arithmetic around COUNT | Route by exact expression, input type and execution mode. An unqualified expression goes to engineering. | Live mode, cached mode and report-local SQL have different qualified rules. The verified SQL duration average gives no evidence for cached Mosaic AVG. Prove nulls, duplicates, decimal precision and denominator against independent references before adding a rule. |
| Billed Revenue and Cash Collected both captioned “Revenue” | Business definition review | Ask Finance which reporting question each answers. Record approved separate names and both formulas, or commission an explicit consolidation rule. Test an invoice billed at 100 with only 60 collected. |
| Customer-level FIXED expression, monthly targets related to invoice lines, multiple facts or custom SQL | Data model review before promotion | Ask the data owner to identify grain, keys, cardinality, unmatched rows and filter order. Test two invoice lines against one target. Duplicating the target when summing is a failure even if both dashboards show the same grand total for a simpler fixture. |
| Running total, percent of visible total, parameter-driven selection or action | Keep the calculation in view context until its partition, order, frame, filter scope and reset behavior are specified. Route to a dashboard rule or manual authoring. | Analyst supplies select, clear, tie and empty-result examples. Move reusable base measures into Mosaic only when they independently qualify. |
| Titles, colors, axes, mark type and layout | Visual plan | Preserve source intent and inspect the saved native dashboard. Route unsupported visual properties to the dashboard author. |
| Row-level restrictions or identity-dependent definitions | Access-policy review before deployment to a shared audience | Security owner maps identities and entitlements. Verify allowed and denied results with representative users and confirm how the chosen cache mode applies the policy. |
| Missing export, unavailable data source, interrupted target creation | Evidence or operational task | Route to the source owner or operator with the missing artifact or journal ID. Preserve the last known target identity for a safe retry. |

The cached COUNT path is the current end-to-end automation claim. The table proposes how to extend it. The offline compiler also emits candidates that require target qualification. A candidate IR, a working SQL fallback, and a saved model each answer different questions about readiness. [Model planner](../../service/adapters/strategy_deploy.py) · [Integrated planner and execution gates](../../service/application/pipeline.py)

## Proposed review lifecycle

1. **Raise a finding at the earliest unresolved dependency.** Attach the source revision, object and consuming worksheets, expression, proposed target and rule version, reason, expected grain, owner role, and a concrete question. For “Double Requests,” ask the rule maintainer to qualify scaling an aggregate and test zero, duplicate and null inputs. Asking a business owner to approve arithmetic would leave the missing rule unresolved.
2. **Bound the effect.** Hold the affected object and every dashboard that depends on it. Continue independent workbooks. Within a partially supported workbook, expose which views remain deliverable and which are held. Object-level scheduling across a dependency graph is future work.
3. **Record a decision with evidence.** Keep the reviewer, rationale, scope, version and expected results. The implementation supports deferral and approved separate names for a metric conflict. The latter exports a naming overlay for explicit semantic deployment. Proposed outcomes such as reuse a governed metric, keep local, approve a join contract, or commission a new rule need implementation and tests.
4. **Recompile and verify.** Recheck the rule and source revisions, regenerate dependent plans and query the resulting objects. A deferral keeps the case open for later work. A recorded naming decision alone supplies neither a deployable conversion rule nor parity evidence.
5. **Reuse the resolution carefully.** Index approved definitions by source lineage, meaning, grain, policy and rule version. A caption is insufficient. Reopen the decision when those inputs change. Track review cases by cause so ten affected sheets can share one owner question.

**A minimal review card for the meeting**

| Field | Example |
|---|---|
| Affected object and consumers | Double Requests in the Manual Double Requests workbook and its chart |
| Trigger | The planner has no verified aggregate rule for `COUNT([unique_key]) * 2` |
| Owner and next action | Conversion engineer qualifies the expression and specifies the target execution mode. Analyst confirms the intended business definition if enterprise reuse is proposed. |
| Acceptance | Same group keys and twice each group’s non-null count in Tableau, SQL and the chosen target. Check duplicate keys and a group containing only null keys. Qualify the chart orientation separately. |
| Current disposition | Rejected attempt retained for inspection. Engineering work and a new plan are required. |

Today the TUI can expose the finding, source revision, reason and saved IR. Reviewer assignment, authenticated sign-off, partial-workbook scheduling and promotion into a shared catalog are proposed capabilities. [Current review implementation](../../service/adapters/migration_control.py) · [Decision example](../FRAMEWORK_OPERATING_GUIDE.md#8-human-review-with-a-concrete-decision)

## Findings from the stress run

- The same cached COUNT rule produced exact Tableau and Strategy results for two counted fields. The all-null Agency group returned 0 for request IDs and 2 for complaint types. The formula input belongs in the reuse contract.
- Borough grouping produced a blank source key. The automatic path now asks for a distinction between NULL and a genuine blank before deploying. It also stops on repeated grouping keys.
- The all-null metric case returned a valid zero. The empty filter case returned no groups. A missing result and a present zero require different handling.
- A decimal MIN and guarded duration AVG worked through the report-local SQL route. These results do not qualify cached Mosaic for those aggregates. The weighted ratio and table calculations still require explicit contracts.

The experiments and executable chart recipes are in the [generalization stress run](../archive/GENERALIZATION_STRESS_RUN.md).

### Existing-model extension and mixed dashboard

- The pilot now has live evidence for distinct non-null COUNT, count minus distinct count, and a conditional row rate in an existing cached Mosaic model. The scope is one approved direct source with bound physical attributes. Test the definitions at a second grain before offering them for wider reuse.
- A numerically plausible conditional SUM passed by Agency and failed when grouped by the condition attribute, Status. It stays in engineering review. Check the actual response at the affected grain before deciding whether to rewrite the definition or change the target modeling approach.
- The extension workflow supports exact reuse, additive changes, and explicit replacement of a metric from a prior extension. It checks retained IDs and definitions before writes, commits a changeset, republishes, and verifies both old and new consumers. A name conflict without approved replacement remains a review item.

[Mixed dashboard qualification](../archive/MIXED_DASHBOARD_QUALIFICATION.md)

## Groundwork by decision date

| When | Deliverable and accountable role | Limitation it addresses |
|---|---|---|
| Before the meeting | Tableau owner exports the exact baseline worksheet as a crosstab and captures its view. Operator rehearses that pinned run and retains the chart IDs, values and stage history. | A live target can exist even when the local run journal and source reference are missing. |
| Before estimating coverage | Tableau administrator supplies an authorized manifest of published revisions, shared data sources, owners and access gaps. Select representative workbooks by use, complexity and department. Keep a holdout chosen by another researcher. | Local files and generated stress cases supply a biased denominator. |
| Before promoting shared metrics | Data steward builds a small dictionary of business terms, grain, keys, dates, null policies and candidate Mosaic IDs. Source and target owners agree on matched data snapshots and acceptable tolerances. | Similar formulas can disagree because of joins, refresh times, filter order or security. |
| Before promising native visual fidelity | Strategy specialist qualifies each adapter against the actual tenant build. Exercise save, reopen, rebind, query, filter and clear. Include one user-judged visual comparison at a fixed viewport. | UI automation depends on editor behavior. Appearance, interactions, numbers and access each need evidence. |
| Before production throughput commitments | Operator measures per-workbook setup, cache publication, time per chart, retries, review time and cleanup on a pilot batch. Test resume after a timeout and conflicting updates. | Unit tests cannot predict tenant capacity, cache freshness, browser stability or the cost of exceptions. |
| Before restricted or collaborative production use | Administrators provision appropriate project permissions, source connectivity, user mappings, authenticated decision storage, evidence retention and named owners. | The local SQLite review ledger and supplied reviewer names are appropriate to a workstation pilot. Production sign-off and access control need a shared trust boundary. |

**Team pilot exit test.** A teammate supplies an unfamiliar workbook and expected answers. Another team member operates the migration. The dashboard owner signs off on the agreed numerical, visual and interaction checks. Record eligible, accepted, pending and blocked counts against the fixed inventory, with manual minutes and owner per blocker. That provides a basis for choosing the next rule to implement.
