# Notes for AI coding assistants

Follow these when changing this repository:

- The [migration policy](docs/migration-policy.md) is binding for conversion rules, routes and chart authoring.
- The [development guide](docs/development.md) describes the layers, checks and workflow. Run `./dev check` before proposing a change.
- Never run `./migrate run`, `resume`, `run-workbook`, `run-zoned`, `debug … step|continue|rerun` or scripts in `tools/` without the user's explicit approval: they write to real Strategy environments.
- Never commit `.env`, `secrets/`, `inputs/`, `outputs/` or real STC data.
