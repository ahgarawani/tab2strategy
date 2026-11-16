# Working on this repository

Use the root README for setup. Keep the warehouse independent of Tableau and
Strategy, and preserve the real vendor integration boundaries. Label mocked,
local-contract and real-platform evidence separately. Unsupported semantics must
produce review items rather than silently changing calculation grain or meaning.

Run `.venv/bin/python -m unittest discover -s tests -v` after code changes.
Enable `RUN_POSTGRES_CONTRACT=1` only with the local warehouse provisioned.
Optional requirements are separated by integration; do not make offline tests
require a vendor login. Document genuine response fixtures and sanitize credentials,
cookies and production data before adding them.

Before committing, inspect `git status --short`, `git diff --cached --stat` and
`git diff --cached --check`. Confirm `.env`, local inputs/output evidence, vendor
packages, virtual environments and licensed courseware remain ignored. Never use
`git add -f` for those paths. `.env.example` contains placeholders only. Do not paste
credentials into terminal recordings, issue reports or generated examples.

Keep source/configuration under version control; regenerate runtime artifacts under
`outputs/`. Update `docs/IMPLEMENTATION_STATUS.md` when capabilities or verification
boundaries change. Historical evidence is retained for traceability, but is not a
claim that a fresh clone has connected to either vendor platform.
