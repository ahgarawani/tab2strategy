# Migration policy

- Automatically create Tableau-derived metrics only in an existing Mosaic model that contains the verified physical source tables. Match the configured Strategy datasource ID, schema and physical table names. Leave missing, ambiguous or unverifiable bindings for review. Schema onboarding is a separate operator action.
- When AI assists in creating a Strategy visual, retain the successful steps as a versioned, executable recipe before marking the pattern automated. Record the inputs, ordered operations, prerequisites, saved visual and binding checks, and qualification evidence. Reuse the recipe for equivalent inputs. Route unsupported cases to review. Migration execution is deterministic and uses no AI.
