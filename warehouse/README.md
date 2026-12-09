# Warehouse

The local PostgreSQL warehouse is independent of Tableau and Strategy. Both read the same data from it, and the migration tool uses it for independent reference values. Start it with `./dev warehouse`.

| File | Contents |
| --- | --- |
| `01_schema.sql` | Synthetic pilot schemas (`crm`, `billing`, `planning`, `itops`, `networkops`) and `mart` views. |
| `03_example_requests.sql` | The table `migration_contract.nyc311_100` used by `examples/`. It holds 100 public NYC 311 service requests and five diagnostic rows. |

The container runs these files in name order, **only the first time** it starts with an empty data volume. To load a new or changed file into an existing warehouse, run it by hand:

```bash
docker compose exec -T warehouse psql -U poc_owner -d tab2strategy < warehouse/03_example_requests.sql
docker compose --profile provision run --rm provision   # re-grant the read-only users
```

To start from scratch, `docker compose down -v` deletes the data volume. The next start reloads everything. This also deletes any data you added.

Provisioning (`tab2strategy/interfaces/platform_cli.py`, `provision`) creates three read-only users with passwords from `.env`:

- `poc_tableau_ro` for Tableau;
- `poc_strategy_ro` for Strategy through SDS;
- `poc_migration_ro` for this tool's reference queries.

When you add a schema, add it to the grant list there too.

See also: [Set up on Windows](../docs/setup-windows.md#6-run-the-setup-script) · [SDS setup](../docs/sds-setup.md) · [Troubleshooting](../docs/troubleshooting.md)
