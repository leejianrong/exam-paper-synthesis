# Contributing

## Set up

You need [uv](https://docs.astral.sh/uv/) (it installs Python itself) and Node.js 24 with npm,
as CI uses.

```bash
make install   # uv sync + npm --prefix web ci
make hooks     # the pre-push hook: ruff, mypy, pytest, web lint/check/tests and build
EXAM_DEV_AUTH=1 make dev   # API (:8000) and Vite (:5173); dev sign-in; Ctrl-C stops both
uv run playwright install chromium   # the browser that prints PDFs
```

For the browser end-to-end tests, also install the root packages and the Node Playwright
browser, as CI's `e2e.yml` does:

```bash
npm ci
npx playwright install chromium
```

Run `make` to list the main targets. Without `make`:

```bash
uv sync
EXAM_DEV_AUTH=1 uv run uvicorn app.main:app --app-dir api --reload --port 8000
npm --prefix web install
npm --prefix web run dev
```

If the API runs somewhere other than `http://localhost:8000`, set `VITE_API` for the web app.

## Check your work

| What | Command |
|------|---------|
| Python tests (a few minutes) | `make test` (`uv run pytest`; add `-n auto` to run in parallel) |
| Python lint, format, types | `make py-lint`, `make py-fmt`, `make py-typecheck` |
| Web lint, types, unit tests | `make web-lint`, `make web-typecheck`, `make web-test` |
| Web build | `make build` |
| Browser end-to-end tests | `make e2e` |
| Show goldens for a hand check | `make goldens G="ratio"` |

The pre-push hook runs all of these except e2e, and blocks the push if one fails.

## Pull requests

- Branch from `main` and open a pull request; `main` is protected. It merges once all seven CI
  checks pass (Python tests, Python quality, Web build, Web quality, e2e, Secret scan,
  Dependency audit) and it has been reviewed.
- Update `CHANGELOG.md`, and `docs/ROADMAP.md` or the planning docs when scope changes, in
  the same pull request.
- Commit messages carry no AI attribution lines.

## Rules that keep the answers right

- The engine (`engine/exam_engine/`) stays free of web code: no FastAPI or Pydantic there.
  `generate()` is pure and seeded.
- Every canonical question is validated against its JSON Schema, the single source of truth
  ([ADR-0014](docs/adr/0014-schema-formalization.md),
  [ADR-0016](docs/adr/0016-tech-stack-specifics.md)).
- A new blueprint ships with an **invariant test** (`tests/test_invariants_*.py`) that
  re-derives the answer a different way from its solver, and with **golden fixtures**
  (`tests/golden/*.jsonl`) that a person has checked by hand, never a model.
- Test fixtures use made-up school names only.

[`CLAUDE.md`](CLAUDE.md) has the full map of the code and the conventions in detail.
