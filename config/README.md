# Configuration

| File | Used by | Purpose |
| --- | --- | --- |
| `migration_inventory.json` | `./migrate sync`, `status`, `list` | Which workbooks the estate inventory lists (`input_glob`, default `inputs/**/*.twb*`). A live inventory refresh saves what Strategy holds to `outputs/control/strategy-live-inventory.json`, and `sync` reads it when it exists. Add a `strategy_snapshot` line only to read another file, and don't commit it: it refers to a file in your own `outputs/`. |
| `pilot_catalog.json` | The Docker `provision`, `inventory` and `reference` commands (`stc_migration/interfaces/platform_cli.py`) | Synthetic descriptions of three pilot dashboards over the demo warehouse schemas. It is not STC content. |

Validation profiles for your own runs belong with the inputs they describe, such as `inputs/`. The example profile lives in `examples/requests/`. See [Add a validation profile](../docs/how-to/add-a-validation-profile.md).

Credentials never go here. They belong in `.env`.
