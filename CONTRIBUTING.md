# Contributing

The full guide is [docs/development.md](docs/development.md). In short:

1. Branch from `main`: `git switch -c my-change`.
2. Change the code. Add or update a test that shows the new behaviour ([how-to](docs/how-to/write-a-test.md)).
3. Run `./dev format` and `./dev check`. Both must pass.
4. Never commit `.env`, `secrets/`, `inputs/`, `outputs/` or real client data.
5. Open a pull request describing:
   - the behaviour change;
   - the layer you changed;
   - the commands you ran;
   - any live Strategy checks still outstanding.

Changes to conversion rules must follow the [migration policy](docs/migration-policy.md) and [Rules that protect the migration](docs/development.md#rules-that-protect-the-migration). Before changing a design choice, read [Design decisions](docs/decisions.md).
