# Examsmith

Generate exam papers and answer keys that are ready for printing. Every answer is worked out
by a deterministic solver, not a language model, so the key is always the solution to the
question on the page.

![A generated Primary 6 maths question with a line graph, as printed (left), and the same question in the answer key with worked steps and the M/A marking scheme (right)](docs/img/sample-paper-and-key.png)

*Question 9 of a generated P6 Paper 2: the student paper (left) and its answer key (right).*

## What it does

- **One-click papers.** Pick a paper (Paper 1 Booklet A or B, or Paper 2) and a level, and get
  a full paper: cover page, sections at their marks targets, working space, `Ans:` lines and
  page furniture laid out the way a school paper prints.
- **Answer keys you can trust.** The key's steps and marking scheme come from the same solver
  that made the question, and an independent test per question type re-derives every answer
  a different way.
- **Edit like a document.** Swap, lock or regenerate a question, edit names and numbers, write
  your own questions, and keep the ones you like in a question bank.
- **Print or keep editing.** Export the paper and its key as PDF, or as Word to keep editing
  there. A whole exam set can share one answer key.

Today the questions cover Singapore PSLE mathematics for Primary 5 and 6. Other subjects and
levels are planned.

## Quick start

You need [uv](https://docs.astral.sh/uv/), Node.js 24 with npm, and read access to this
private repository.

```bash
git clone https://github.com/leejianrong/exam-paper-synthesis.git
cd exam-paper-synthesis
make install   # Python workspace (uv sync) and the web app's packages (npm ci)
EXAM_DEV_AUTH=1 make dev   # API on http://localhost:8000, web app on http://localhost:5173
```

Open <http://localhost:5173>. `EXAM_DEV_AUTH=1` turns on a development sign-in, so you need no
Google or GitHub app locally (see [`docs/AUTH.md`](docs/AUTH.md)); without it, or OAuth keys,
the editor stays locked. PDF export needs a browser for Playwright:
`uv run playwright install chromium`.

## Usage without the web app

The engine also runs from the command line, with no server:

```bash
uv run mathgen generate ratio_medium --seed 7 --out q.json      # one question, as JSON
uv run mathgen edit make-harder q.json --out q2.json            # the next rung up
uv run mathgen export worksheet q2.json --title "Review" --out ws.pdf
uv run mathgen export answer-key q2.json --title "Review" --out key.pdf
```

Or over HTTP, with the API running (OpenAPI docs at <http://localhost:8000/docs>):

```bash
curl -X POST http://localhost:8000/generate \
  -H 'content-type: application/json' \
  -d '{"blueprint_code": "ratio_medium", "count": 3}'
```

## How it works

```mermaid
flowchart LR
  B["Blueprint<br/>(YAML wording + Python solver)"] --> G["generate(code, seed)<br/>sample, solve, validate"]
  G --> Q["Canonical question<br/>(JSON Schema checked)"]
  Q --> P["Paper<br/>(templates, sections, editor)"]
  P --> R["Renderer"]
  R --> O["Paper and key<br/>PDF or Word"]
```

- A **blueprint** is declarative YAML (wording, parameters, marks) plus a Python **solver**
  that owns the maths ([ADR-0003](docs/adr/0003-blueprint-representation.md)).
- `generate(blueprint_code, seed)` is a pure function: the same seed always gives the same
  question. Every question is checked against a JSON Schema before it is used.
- Each blueprint ships an **invariant test** that sweeps many seeds and re-derives the answer
  independently (from the figure, the printed numbers, or a brute-force search), plus
  hand-checked golden examples.

The repository holds the engine (`engine/`), a FastAPI service (`api/`), the `mathgen` CLI
(`cli/`), the Svelte web app (`web/`) and an old landing page (`site/`, not deployed).

## Hosting

Production runs as a Docker Compose stack (Caddy, the app image, Postgres) on one
DigitalOcean droplet, with nightly backups to DigitalOcean Spaces. See
[`docs/deploy/DROPLET.md`](docs/deploy/DROPLET.md) for setting up the server,
[`docs/deploy/SIGN-IN.md`](docs/deploy/SIGN-IN.md) for Google and GitHub sign-in, and
[`docs/LAUNCH.md`](docs/LAUNCH.md) for the launch checklist.

## Documentation

| Doc | What |
|-----|------|
| [`docs/ROADMAP.md`](docs/ROADMAP.md), [`CHANGELOG.md`](CHANGELOG.md) | What is done and what is next |
| [`docs/SCHEMA.md`](docs/SCHEMA.md) | The canonical question object |
| [`docs/DIFFICULTY.md`](docs/DIFFICULTY.md) | How difficulty is modelled |
| [`docs/CONTEXT.md`](docs/CONTEXT.md) | Glossary and decision register |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`docs/planning/`](docs/planning/) | Product requirements and shaping, per initiative |

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the development setup, tests and the pull
request rules.

## License

Proprietary: all rights reserved. The source is not licensed for use, copying or distribution.
