# Design decisions

This page records the main choices behind the tool, why each was made and what it costs. Read it before changing anything on this list: most of them protect the central promise that **a migrated dashboard is only accepted when its numbers are proved to match Tableau**.

Each decision shows where the reason comes from:

- **Stated**: written in the code, its comments or the original project records.
- **Inferred**: reconstructed from how the code behaves. These are marked so the project owner can confirm or correct them.

```mermaid
flowchart TD
    P["Promise: a migrated dashboard is accepted only<br/>when its numbers are proved to match Tableau"]
    P --> D1["No guessing, no AI<br/>(1, 9)"]
    P --> D2["Three-way comparison with a<br/>genuine Tableau export (2);<br/>zoned route: parity pending"]
    P --> D3["Inputs pinned by digest (3)"]
    P --> D4["Every outside change journaled<br/>before it is made (5, 6)"]
    D1 --> R["Narrow but verified scope (7, 8)"]
    D4 --> W["Stages as separate processes (4)"]
    D2 --> L["Shared local warehouse (11, 12)"]
```

## 1. Fixed rules, no AI, no guessing

**Decision.** Migration is deterministic Python: the same workbook always gives the same plan. Anything the rules cannot convert with certainty becomes a review item instead of a best guess.

**Why (stated).** A migration that is sometimes wrong cannot be trusted at estate scale, and a person must be able to explain every converted number. The [migration policy](migration-policy.md) makes this binding; `compile_workbook` stamps its output "deterministic Python; no AI or desktop automation" ([workbook.py](../stc_migration/domain/workbook.py)).

**Cost.** Coverage grows only as fast as rules are written and verified. Many real dashboards produce review items today.

**Operator translations (stated: the project owner's decision, December 2026).** An operator may record the translation of one exact calculation: a Strategy formula, a PostgreSQL expression, and values read from Tableau that the expression must reproduce ([Translate a calculation yourself](operations.md#translate-a-calculation-yourself)). This keeps the decision: the tool still guesses nothing, a person who can explain the number supplies it, and the same inputs and rules file always give the same plan. A translation is tied to the calculation's text by digest, and its formula and SQL are part of the model plan, so editing one changes the plan's identity ([decision 6](#6-the-plan-digest-is-the-identity-of-target-objects)). Translations are shared in `rules/metric_translations.json` and reviewed like code.

**Temporary exception: agent-assisted work (stated: the project owner's decision, December 2026).** The decision above stays the goal. Until the pipeline covers more, an AI agent may fill its gaps: translate calculations, model schemas in Mosaic, build dashboards no recipe covers. Such work is labelled agent-assisted in a report that keeps it apart from what the pipeline did; it is checked against the warehouse and, wherever possible, against Tableau's own numbers; and what the agent learns is captured as a translation, recipe or model spec that the pipeline then uses on its own. A translation or recipe without Tableau's numbers behind it is provisional and never a permanent rule. The migration runs themselves still call no AI model. See [Working with an AI agent](agents.md).

## 2. Prove the numbers three ways, with a genuine Tableau export

**Decision.** A run compares what Strategy returns with both the warehouse (reference SQL) and an export taken from Tableau itself. A validation profile without a Tableau export is refused.

**Why (stated).** The code says "warehouse-only checks do not qualify this pipeline" ([pipeline.py](../stc_migration/application/pipeline.py), `attach_profile`). Comparing Strategy with SQL alone proves Strategy computes the SQL, not that it matches what users saw in Tableau. The Tableau export catches differences in Tableau's own logic, such as NULL handling and data-source filters.

**Cost.** Someone must export a crosstab from Tableau for every migrated chart.

**Exception for the zoned route (stated: the project owner's decision, December 2026).** A genuine Tableau export needs Tableau Desktop, which a person must operate, so it does not fit a fully automated migration. Until the tool can query a Tableau Server for reference values, a zoned run may end as `target_verified_source_or_parity_pending`: the saved Strategy dashboard matched independent warehouse SQL in every tested state and its interactions were checked in Strategy, but Tableau parity is still open. This status is not full acceptance. The [migration policy](migration-policy.md#4-prove-before-accepting) states the rule and the [roadmap](roadmap.md#independent-tableau-reference-capture) has the step that closes the gap. Runs that use a validation profile still refuse one without a Tableau export.

## 3. Pin every input by digest

**Decision.** `plan` copies the workbook, reference SQL, Tableau exports and validation profile into the run folder and records their SHA-256 digests. `verify_inputs` checks them again before every stage. A changed input means a new run, never a silently updated one.

**Why (stated).** Evidence is only meaningful if it is tied to the exact inputs it was computed from ([pipeline.py](../stc_migration/application/pipeline.py), `attach_profile`, `verify_inputs`).

**Cost.** Fixing a reference file means planning again under a new run name.

## 4. Run each stage as a separate process

**Decision.** Stages that talk to Strategy run as child Python processes (`python -m stc_migration.interfaces.commands.<worker>`), started by [process.py](../stc_migration/adapters/execution/process.py). The parent records the result in the run journal.

**Why (stated in [architecture](architecture.md)).** A crash, hang or browser failure in one stage cannot corrupt the run's records. A stuck stage can be stopped. Every stage leaves its own log. **Inferred:** it also keeps heavy vendor libraries (the Strategy SDK, Playwright) out of the console, so offline commands start fast and work without them.

**Cost.** Passing information between stages goes through files, and debugging needs the stage logs.

## 5. Journal before every outside change

**Decision.** Each Strategy REST call is recorded as `pending` before it is sent. A call that fails without an answer is marked `outcome_unknown`, because Strategy may have acted anyway. Model objects are built inside a Strategy changeset, which stays invisible until it is committed, and the commit is journaled first. Reuse refuses any journal with pending or unknown steps.

**Why (stated).** Strategy has no transactions across calls. Without the journal, a failure halfway would leave unknown objects behind and a resume could create duplicates ([deploy.py](../stc_migration/adapters/strategy/deploy.py), `Deployment`; [pipeline.py](../stc_migration/application/pipeline.py), `reuse_model`).

**Cost.** More files per run, and recovery sometimes needs a person to check the target.

## 6. The plan digest is the identity of target objects

**Decision.** The SHA-256 of a plan goes into the names and descriptions of the objects it creates. An output folder refuses to mix plans.

**Why (stated).** Rerunning the same plan can then find and reuse its own objects instead of creating duplicates, and objects can be traced back to the plan that made them ([deploy.py](../stc_migration/adapters/strategy/deploy.py)).

**Cost.** Any change to a plan produces new objects. Old ones must be retired deliberately (`tools/cleanup_demo_estate.py`).

## 7. Reuse an existing Mosaic model; never create one by default

**Decision.** The default `mosaic` route finds the published Mosaic model that already holds the source table on the configured datasource, verifies it and reuses it. It never creates or changes a model. Adding a table to a model ("schema onboarding") is a separate, deliberate operator action.

**Why (stated).** The [migration policy](migration-policy.md): models are shared semantic layers owned by the Strategy team, and dashboards should be built on them, not create private copies. Missing or ambiguous bindings go to review. If more than one model matches, the tool stops rather than picking one.

**Cost.** A suitable model must exist before a dashboard can be migrated.

## 8. A deliberately narrow default route: COUNT on one horizontal bar

**Decision.** The default route accepts one unfiltered horizontal bar with a `COUNT` of a text column. Other aggregates are converted by the semantic rules but not deployed on this route.

**Why (stated).** Cached (in-memory) Mosaic was verified only for `COUNT` of text columns. Strategy's `ApplyAgg` returned NULL for cached conditional ratios during vendor testing ([deploy.py](../stc_migration/adapters/strategy/deploy.py), near `plan_model`). The route also refuses to fall back to SQL silently ([stage_plans.py](../stc_migration/adapters/execution/stage_plans.py)). Only behaviour verified against real Strategy counts as supported.

**Cost.** Most dashboards are not yet eligible for the default route. See [Gaps and next steps](roadmap.md).

## 9. Author charts by driving the Library editor in a browser

**Decision.** The `visual` stage opens the Strategy Library editor in a headless Chromium browser (Playwright) and builds the chart through the same menus a person would use. The steps are recorded as a versioned recipe, and the saved chart is reopened and checked.

**Why (stated).** The tool generates "no private Strategy API definitions" ([dashboard_translation.py](../stc_migration/adapters/translation/dashboard_translation.py)). **Inferred:** Strategy's public REST API does not offer a supported way to define a dashboard visualization, so writing the internal dashboard definition directly would depend on undocumented formats. The editor produces exactly what a person would have built. The [migration policy](migration-policy.md) requires each automated pattern to be kept as a recipe with its qualification evidence.

**Cost.** The automation is sensitive to Strategy UI changes, and a Strategy upgrade can break it. That is why every saved chart is reopened and its values are reconciled.

## 10. Keep rules apart from connections (ports and adapters)

**Decision.** The code is layered: `domain` (rules), `application` (workflow), `adapters` (connections to Tableau files, Strategy, PostgreSQL and the disk) and `interfaces` (commands and screens). Inner layers never import outer ones, and a test enforces it.

**Why (stated).** Rules and workflow can be tested offline in seconds without Strategy or a database, and a vendor change touches only its adapter. This was confirmed when preparing the repository for the team.

**Cost.** A new outside operation needs a port (its description) and an adapter (its implementation). See [Architecture](architecture.md).

## 11. A local PostgreSQL warehouse shared by Tableau and Strategy

**Decision.** Docker runs one PostgreSQL warehouse. Tableau Desktop, Strategy (through SDS) and the tool's reference queries all read it, each with its own read-only user.

**Why (inferred).** The comparison is only fair when every side reads the same data. A local, synthetic warehouse makes this repeatable without STC data or access to STC systems.

**Cost.** Strategy Cloud cannot reach a laptop on its own, which is why the SDS agent exists ([decision 12](#12-reach-the-local-warehouse-from-strategy-cloud-through-sds)).

## 12. Reach the local warehouse from Strategy Cloud through SDS

**Decision.** A Strategy Secure Data Service (SDS) agent runs next to the warehouse and connects out to Strategy Cloud. Strategy's datasource points at the agent.

**Why (stated).** Strategy Cloud cannot connect into a private network, and the warehouse password must never leave the machine. [SDS setup](sds-setup.md) explains how it works.

**Cost.** The agent runs below the vendor's sizing and on an unsupported host. It is fit for the proof of concept only.

## 13. An Ossie semantic model next to the Strategy plan

**Decision.** Extraction also writes a candidate model in Ossie, an open semantic-model format, and checks it against the pinned schema in `stc_migration/resources/ossie/`.

**Why (inferred).** Ossie gives a vendor-neutral record of what the workbook *means*, independent of how Strategy implements it. This makes the conversion reviewable and reusable for another target.

## 14. A local SQLite inventory for the estate

**Decision.** Estate-wide information (workbooks found, findings, review decisions) is kept in `outputs/control/state.sqlite`.

**Why (inferred).** It needs no server, travels with `outputs/`, and keeps cross-run questions ("what still needs review?") separate from each run's own journal.

## 15. Run from the source folder, not as an installed package

**Decision.** The tool runs from its folder (`./init`, `./migrate`). Dependencies are listed in `requirements*.txt`. An earlier attempt to package it for `pip install` was removed in December 2026.

**Why (stated).** The team works from the repository. A package added a second way to run the tool (with a separate "workspace" concept) that nobody needed yet. It can be reintroduced when the tool is distributed beyond the team.

## 16. One settings file, `.env`

**Decision.** Every setting lives in `.env`. The terminal screen's Settings tab and `./dev env` both edit it, through one list of settings in `settings_file.py`. A separate per-target profile file (`.env.migration`) was removed in December 2026.

**Why (stated).** Settings must live in one place. With two files, it was not clear which value a run would use.

## 17. Seven fixed migration steps

**Decision.** Progress is shown as seven fixed, plainly named steps (see [concepts](concepts.md#the-migration-steps)). Each route's stages map onto them in `domain/progress.py`.

**Why (stated).** People compare dashboards against each other; changing names would be disorienting. The steps can change as the tool develops, in the same change as this page. The Tableau comparison step is left out until a Tableau Server can be queried.

## 18. In-memory models by default, live per workbook

**Decision.** `./migrate models` creates in-memory (cached) Mosaic models unless `--serve-mode live` is given for a workbook. The chosen mode is recorded in each table's plan and kept by later runs. A live model counts as ready (`published`) once it is committed.

**Why (stated).** Cached dashboards are fast and keep working while the warehouse, often a developer's PC behind the SDS agent, is off. But loading through SDS runs at about 200 rows a second: the 1.5-million-row Store Supply Chain table took about two hours per load, and adding metrics loads it again. Live models skip both loads, so they suit big tables and quick checks. Both are checked against the warehouse the same way.

## 19. Upload extracts as datasets

**Decision.** `./migrate models --serve-mode upload` reads a .twbx's extract tables and sends their rows to Strategy through its push-data API, as one in-memory dataset (a Super Cube) per table. Its totals, grouped by a few text columns, are compared with the same totals computed from the extract. It is an option next to the two Mosaic modes, not a replacement.

**Why (stated: the project owner's request, December 2026).** Both Mosaic modes go through the SDS agent: an in-memory load ran at about 200 rows a second, and live dashboards running many queries at once lost connections. Uploading skips the agent and the warehouse: the 1.5-million-row Store Supply Chain extract took about 6 minutes instead of about 3½ hours. Checking against the extract keeps the promise for this data: the extract is what Tableau showed.

**Cost.** Strategy's public pipeline API imports files only from a URL, so an upload cannot feed a Mosaic model. The dataset holds the extract's columns, summed by default, without the workbook's calculated metrics, and the dashboard routes, which need a Mosaic model, do not use it yet ([roadmap](roadmap.md#uploaded-data-in-mosaic)).

## Changing a decision

Discuss it with the project owner first. Then update this page in the same change as the code, saying what replaced the old decision and why.

See also: [Architecture](architecture.md) · [Code walkthrough](code-walkthrough.md) · [Gaps and next steps](roadmap.md)
