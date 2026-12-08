# Migration policy

These rules protect the tool's central promise: a migrated dashboard is only accepted when it is proved to match Tableau. Every change to conversion rules, routes or chart authoring must follow them. [Design decisions](decisions.md) explains the reasoning behind each.

## 1. Build on existing models; never improvise a binding

The tool may create metrics derived from Tableau only inside an **existing Mosaic model** that already contains the source's physical tables. It verifies the binding by matching three things exactly:

- the Strategy datasource ID configured in `.env`;
- the schema name;
- the physical table names.

If the binding is missing, ambiguous or cannot be verified, the item goes to review: the tool does not pick a "close enough" model. Adding a table to a model (schema onboarding) is a separate step that an operator does on purpose.

## 2. Automate a chart pattern only with a recipe and evidence

Charts are built by driving the Strategy Library editor. Before a chart pattern counts as automated:

- the successful steps are kept as a **versioned, executable recipe** (`dashboard/visual-recipe.json` in a run);
- the recipe records its inputs, the ordered operations, prerequisites, the saved visual and binding checks, and the qualification evidence;
- equivalent inputs reuse the same recipe.

Unsupported cases go to review.

## 3. No AI and no guessing during migration

Migration runs are deterministic: the same inputs always give the same result. An AI assistant may help a developer *design* and qualify a new recipe, but nothing in a migration run calls an AI model or infers missing information.

An operator may supply the translation of one exact calculation, with values read from Tableau that its SQL must reproduce ([decision 1](decisions.md#1-fixed-rules-no-ai-no-guessing)). It is a recorded human decision, reviewed and committed like code, and its numbers are checked like a built-in rule's.

Until the pipeline covers more, an AI agent may help fill its gaps, as a temporary exception ([decision 1](decisions.md#1-fixed-rules-no-ai-no-guessing), [Working with an AI agent](agents.md)). Agent-assisted work is always labelled as such, checked, and captured as something the deterministic pipeline reads. Translations and recipes made without Tableau's own numbers are provisional, never permanent rules.

## 4. Prove before accepting

Full Tableau parity requires the saved Strategy objects to return the same numbers as the warehouse and a genuine Tableau reference within the profile's tolerances.

While the Tableau source execution service is unavailable, a zoned run can qualify warehouse parity and Strategy interaction behavior. Compare the saved results with independent SQL for each tested state. Record the result with Tableau parity pending (`target_verified_source_or_parity_pending`). This is the project owner's decision: a genuine Tableau export needs Tableau Desktop, which does not fit full automation ([decision 2](decisions.md#2-prove-the-numbers-three-ways-with-a-genuine-tableau-export)). [Deferred source execution](roadmap.md#independent-tableau-reference-capture)

See also: [Development guide: rules that protect the migration](development.md#rules-that-protect-the-migration) · [How to support a new calculation](how-to/support-a-new-calculation.md) · [How to add a chart type](how-to/add-a-chart-type.md)
