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

## 4. Prove before accepting

A run is accepted only when the saved Strategy objects return the same numbers as both the warehouse and a genuine Tableau export, within the profile's tolerances. Structure checks alone (for example, "the chart exists") are not acceptance.

See also: [Development guide: rules that protect the migration](development.md#rules-that-protect-the-migration) · [How to support a new calculation](how-to/support-a-new-calculation.md) · [How to add a chart type](how-to/add-a-chart-type.md)
