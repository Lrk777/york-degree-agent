# Contributing

## Workflow
1. Branch from `main` (`feature/...`, `fix/...`, `data/...` for rule-data changes).
2. Make the change with tests. Data-model changes are a new migration; rule-list changes are YAML with a source and date.
3. Open a pull request using the template. CI must be green: lint, unit, integration (Postgres + API), image build
   and the 500-user load test.
4. One approving review from CODEOWNERS. Squash-merge. `main` deploys the static site; the API image is built on every PR.

## Run the checks locally
```bash
pip install -r requirements.txt -r backend/requirements.txt
pytest -q tests                                  # unit tests (no database)
DATABASE_URL=... pytest -q tests backend/tests   # with Postgres: warehouse, service and API tests
```

## Rules of the codebase
* The language model never decides whether a requirement is met; the engine does, and every result says why.
* Unknown rule wording goes to "ask an advisor", never a guess.
* No student data is stored or logged (ADR 0003). No automation of York sign-in or student systems (ADR 0004).
* No York logos or branding; the site says it is unofficial.
