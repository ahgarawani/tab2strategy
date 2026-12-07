# Configuration

| File | Used by | Purpose |
| --- | --- | --- |
| `migration_inventory.json` | `./migrate sync`, `status`, `list` | Which workbooks the estate inventory lists (`input_glob`, default `inputs/**/*.twb*`). A live inventory refresh adds a `strategy_snapshot` line pointing at its saved Strategy snapshot. Don't commit that line: it refers to a file in your own `outputs/`. |
| `pilot_catalog.json` | The Docker `provision`, `inventory` and `reference` commands (`stc_migration/interfaces/platform_cli.py`) | Synthetic descriptions of three pilot dashboards over the demo warehouse schemas. It is not STC content. |
| `learning_metrics.json` | `platform_cli learning-prepare` | Metric definitions for the small teaching scenario in `warehouse/02_learning_demo.sql`. |

Validation profiles for your own runs belong with the inputs they describe, such as `inputs/`. The example profile lives in `examples/requests/`. See [Add a validation profile](../docs/how-to/add-a-validation-profile.md).

Credentials never go here. They belong in `.env`.
