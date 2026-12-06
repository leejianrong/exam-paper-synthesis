# Contributing

## Set up

You need [uv](https://docs.astral.sh/uv/) (it installs Python itself) and Node.js 24 with npm,
as CI uses.

```bash
make install   # uv sync + npm --prefix web ci
make hooks     # the pre-push hook: ruff, mypy, pytest, web lint/check/tests and build
make dev       # API (:8000) and Vite (:5173) together; Ctrl-C stops both
uv run playwright install chromium   # for PDF export and the e2e tests
```

Run `make` to list every target. Without `make`:

```bash
uv sync
uv run uvicorn app.main:app --app-dir api --reload --port 8000
npm --prefix web install
npm --prefix web run dev
```

If the API runs somewhere other than `http://localhost:8000`, set `VITE_API` for the web app.

## Check your work

| What | Command |
|------|---------|
| Python tests (a few minutes) | `make test` (`uv run pytest`) |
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
  ([ADR-0016](docs/adr/)).
- A new blueprint ships with an **invariant test** (`tests/test_invariants_*.py`) that
  re-derives the answer a different way from its solver, and with **golden fixtures**
  (`tests/golden/*.jsonl`) that a person has checked by hand, never a model.
- Test fixtures use made-up school names only.

[`CLAUDE.md`](CLAUDE.md) has the full map of the code and the conventions in detail.
