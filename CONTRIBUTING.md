# Development guide

The public entry point is the migration console. Start from a command that exhibits the behavior you want to change and trace it to the use case and adapter. The checkout launcher and installed CLI share that path. [Low-level design](docs/LOW_LEVEL_DESIGN.md) · [Operator workflow](docs/OPERATIONS.md)

## Set up and reproduce

From the repository root on Linux or WSL, create an isolated environment and run the baseline offline suite. Editable installation exposes the checkout as an installed package and registers the console command.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
./migrate --help
.venv/bin/python -m unittest discover -s tests -v
```

For an isolated operator workspace, set `STC_MIGRATION_WORKSPACE` to a temporary directory and give the command a synthetic workbook or a sanitized fixture. Configure optional vendor dependencies, PostgreSQL and local credentials only for the integration being exercised. [Integration setup](README.md)

## Choose the owner of a change

| If the change concerns… | Start here | Keep the contract clear |
| --- | --- | --- |
| Meaning of a field, formula, binding or comparison | `stc_migration/domain/` | Work with values and stable source identities. Test the accepted rule and its ambiguous or unsupported case. |
| Stage order, validation, recovery or a review decision | `stc_migration/application/` | Put orchestration in the use case. Reuse an existing port for external work. Introduce a new capability only when the use case needs it. |
| Tableau XML, Strategy, browser automation, subprocesses, PostgreSQL or run storage | `stc_migration/adapters/` | Translate external data at the boundary. Keep vendor-specific errors, IDs and response shapes visible in the appropriate evidence. Wire a changed dependency in `stc_migration/bootstrap.py`. |
| Arguments, terminal interactions, output or exit codes | `stc_migration/interfaces/` | Call the shared use case. Exercise CLI and terminal paths when both expose the operation. Preserve JSON output and legacy launcher behavior. |
| A qualification experiment or operator utility | `tools/qualification/` or `tools/` | Give it a specific purpose. Runtime code must import from the installed package. Existing filenames under `scripts/` delegate to package commands. |

For example, a change to Mosaic physical matching starts in `stc_migration/domain/model_bindings.py`. Exercise the rule directly, then cover its effect on dashboard eligibility in `tests/test_workbook_run.py`. A change to the shape returned by Strategy belongs in its adapter and a sanitized response fixture. [Architecture tests](tests/test_architecture.py) · [Fixture provenance](tests/fixtures/STRATEGY_RESPONSE_PROVENANCE.md)

## Preserve migration behavior

- Match the configured Strategy datasource ID and the complete set of schema-qualified physical tables before creating Tableau-derived metrics in an existing Mosaic model. Route missing, ambiguous or unverifiable bindings to review. Keep schema onboarding an explicit operator action.
- Preserve aggregation grain, null handling, filter semantics and stable field identities. If a rule changes, demonstrate it with inputs where the old and new interpretations produce different results.
- For a new visual pattern, qualify the saved and reopened object. Retain a versioned executable recipe with its prerequisites, inputs, ordered operations, saved target IDs, binding checks and qualification evidence. Migration execution stays deterministic. [Project policies](AGENTS.md)
- For changes to a stage, exercise failure after a partial write and resume from the retained journal. Keep old runs readable and respect pinned input hashes, retired targets and the run lock. Preserve the distinction between a successful local preview, a vendor save and a reconciled target.

## Verify and submit

Run a focused suite during development, then the full offline suite. For example, from the repository root:

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_workbook_run.py' -v
.venv/bin/python -m unittest discover -s tests -v
git diff --check
```

For SQL or privilege changes, provision the local warehouse and run the suite with `RUN_POSTGRES_CONTRACT=1`. For packaging changes, build with `.venv/bin/python -m pip wheel --no-deps . -w dist`, install that wheel into a separate environment and run `stc-migrate` outside the checkout. Exercise the affected entry point with representative inputs.

In the pull request, describe the user-visible behavior, the layer that owns it, the commands you ran and what they demonstrated. Identify any live integration or qualification checks still outstanding. Update the operator guide for workflow changes and the design document for changes to ports, routes or artifacts. Keep reproducible configuration, synthetic fixtures and sanitized response provenance in Git. Keep credentials, vendor packages, raw exports, run journals, meeting material and personal course packs local. Review `git diff --cached --stat` and `git diff --cached --check` before committing.
