# SCHEMA — the canonical question object

The canonical question object is the **single source of truth** for a question.
Every rendered form (worksheet, answer key, diagram) is a *view* of it. The formal
spec is `schemas/canonical-question.schema.json` (JSON Schema Draft 2020-12); this
document explains it with examples.

Related decisions: ADR-0004 (object), ADR-0012 (diagram union), ADR-0013 (multi-part
+ answer union), ADR-0014 (versioning/validation/semantics).

## Guarantees

- **Versioned** — every object carries `schema_version` (semver).
- **Validated on load** — generated *and* sourced objects are JSON-Schema-validated
  when they enter the system; invalid objects are rejected with path-pointed errors.
- **Closed** — objects use `additionalProperties: false`; stray/typo'd fields fail.
- **Interchange-grade** — the *same* schema accepts engine-generated questions and
  externally-prepared ("sourced") questions.

## Shape (top level)

| Field | Notes |
|---|---|
| `schema_version` | semver, e.g. `"1.7.0"` |
| `id` | unique instance id |
| `source_type` | `generated` \| `sourced` (drives conditional requirements) |
| `blueprint_code` | required for `generated`; `null` for `sourced` |
| `seed` | reproducibility (generated) |
| `syllabus` | `{ level, strand, topic, subtopic?, skill_codes[] }` |
| `cognitive` | `{ difficulty, cognitive_level, heuristics[]?, representations[]? }` |
| `parameters` | sampled inputs (generated); validated against the blueprint's own parameter schema |
| `question` | `{ stem?, diagram?, parts[], total_marks }` |
| `source` / `license` | required for `sourced` |
| `validation` | `{ status, checks{} }` |
| `provenance` | `{ created_by, llm_used, created_at?, parent_id?, version }`; `created_by` ∈ `engine \| ingested \| teacher` |
| `freeform` | a teacher's own question: its editor block, verbatim (1.15.0, see below) |

Conditional rules (JSON Schema `if/then`): `generated` ⇒ `blueprint_code` +
`parameters` required; `sourced` ⇒ `source` + `license` required;
`provenance.created_by: "teacher"` ⇒ `sourced` with a `freeform` block, and no other object
has one.

## Multi-part

One object = one whole question. Each entry in `question.parts[]` has its own
`text`, `answer`, `solution_steps`, and optional `diagram`, `marks`, and
`marking_scheme`. `question.total_marks` aggregates the parts. Single-part
questions are a `parts` array of length 1.

`question` also carries an optional stem-level `diagram` (schema **1.5.0**,
sibling to `stem`) — a figure shared by every part, rendered once before the
parts loop, distinct from a part's own `diagram` (both may coexist on the same
question). See "The `question.diagram` stem-level figure" below.

`part.marks` and `part.marking_scheme` are **optional** (schema **1.5.0**):
neither renderer fabricates a `[n]` mark bracket or an M/A/B breakdown when
they are absent — a part that omits `marks` prints no bracket on either sheet,
and the worksheet's answer-space blank falls back to a sensible default size.

## Discriminated unions

`answer` and `diagram` are **tagged unions** keyed by `type` — read `type`, apply
that variant's strict sub-schema.

- **answer.type** ∈ `integer | decimal | fraction | ratio | quantity | set | text | choice |
  construction | expression | tick_table | compound`
- **diagram.type** ∈ `bar_model | bar_model_before_after | geometry_figure | shaded_fraction | raster`
  (`raster` = an image reference, used by sourced/scanned diagrams). The generated
  families render to inline `<svg>`; `raster` renders to an `<img src="{asset_ref}"
  alt="{alt_text}">` — see the sourced-object note under Example 3.
  - `bar_model` and `bar_model_before_after` are **worked models** (solution aids): they carry
    the units and values a pupil must find, so renderers print them in the answer key only,
    never on the student paper (`diagram.is_worked_model`, EXA-132).
  - `bar_model` may carry an optional `total_bracket: { label }` (schema **1.1.0**) —
    a vertical curly brace across all bars labelling the total.
  - `bar_model_before_after` (schema **1.2.0**) is the before-after ratio aid: two
    `stages` (`Before`/`After`), each with one bar per person in a shared unit scale,
    plus `annotations` (labelled notes, e.g. the value of one unit and the amount
    spent) and an optional `total_bracket` labelling the invariant person's amount.
    Each bar may carry an optional `parts` (its original ratio-term count) and the
    figure an optional `view_mode` ∈ `grouped | sliced` (both schema **1.4.0**,
    KAN-310). `grouped` (the default) draws bars at original-ratio granularity with a
    per-segment unit-worth label so coprime-ish ratios never explode into a fine
    common-unit grid; `sliced` keeps the full common-unit grid with a heavy divider on
    the original-ratio boundaries and a light divider on the sub-units. `view_mode` is
    display-only (the answer is unchanged) and is flipped by the `toggle-bar-view`
    edit op.
  - `geometry_figure` (schema **1.3.0**) is a general 2D figure — see the dedicated
    section below.

> **Removed in 1.3.0:** the never-built `composite_geometry` and `area_perimeter`
> diagram types were removed from the union (superseded by `geometry_figure`). No
> shipped or golden object used them, so no real object is affected.

Units on numeric/`quantity` answers come from a **controlled vocabulary** (see the
`unit` enum in the schema), not free text. Schema **1.3.0** adds the speed units
`km/h`, `m/s`, and `m/min` (for the Speed ladder); **1.17.0** adds `l/min`, printed `ℓ/min`
(the rate of flow read off a tank graph, EXA-158).

## The `geometry_figure` diagram (schema 1.3.0)

`geometry_figure` is one general 2D figure type covering both PSLE geometry
families — angle figures (unknown angles) and area/perimeter figures (including
circles). It replaces the two sketched-but-never-built axis-aligned types
(`composite_geometry`, `area_perimeter`). A figure is a set of named `points` plus
the marks drawn on them; every labelled value is exact (it comes from the solved
parameters, never from measuring the drawing), so a deterministic figure built from
correct values is always consistent.

| Field | Req? | Notes |
|---|---|---|
| `type` | yes | const `"geometry_figure"` |
| `unit` | yes | controlled-vocabulary unit for length/area labels; angles are unitless degrees |
| `points` | yes | `≥2` named vertices `{ id, x, y }` in figure coordinates |
| `segments` | no | straight edges `{ from, to, label?, ticks? }` (`ticks` = equal-side marks) |
| `arcs` | no | circular arcs `{ center, radius>0, start_deg, end_deg, label? }` (whole/semi/quarter circles) |
| `angles` | no | angle marks `{ at, from, to, value_deg?, unknown?, right?, part_label? }`; normally exactly one sets `unknown: true` (the value to solve); `value_deg` is in (0, 360), and over 180 marks the reflex angle, drawn the long way round (EXA-150) |
| `shaded` | no | region(s) to fill, each `{ boundary: [ids…], arcs? }` |
| `labels` | no | free text labels `{ at, text }` anchored at a named point |

`angles[].part_label` (schema **1.5.0**) names which `part.label` a given
unknown answers, for a **stem-level** figure shared by more than one part (see
below) — e.g. two unknowns on one shared figure, one bound to part `"a"` and
the other to part `"b"`. Null/absent for a part-scoped figure or a figure with
a single unknown (today's default, unaffected). `check_geometry_figure_consistency`
accepts an optional `part_solutions` keyword ( `{part_label: {"answer": {...}}}` )
to verify each bound unknown against its own part's answer instead of a single
shared `solution["answer"]`; omitting it keeps the original single-unknown
behaviour unchanged.

## The `question.diagram` stem-level figure (schema 1.5.0)

A `question` may carry an optional `diagram` (any of the diagram union
variants), sibling to `stem` and `parts`. It is a figure shared by *every*
part — e.g. one `geometry_figure` with two angles, each bound via
`part_label` to the part that asks for it. Both renderers print it once,
right after the stem and before the parts loop (never duplicated per part).
It is independent of each part's own (part-scoped) `diagram`: a question may
carry a stem figure *and* a part with its own supplementary figure.

## The `answer.type: "choice"` MCQ answer (schema 1.5.0)

```json
{
  "type": "choice",
  "options": [
    { "label": "1", "text": "A rectangle" },
    { "label": "2", "text": "A rhombus", "diagram": { "type": "geometry_figure", "...": "..." } }
  ],
  "correct": "2"
}
```

| Field | Req? | Notes |
|---|---|---|
| `options` | yes | `≥2` choices, each `{ label, text?, diagram? }` — a choice may carry text, a diagram, or both |
| `correct` | yes | the `label` of the correct option |

Options are **question content**, not the answer — the worksheet renders every
option (text and/or diagram) exactly as the answer key does; only which one is
`correct` is secret. The answer key marks the correct `<li>` and its "Answer:"
line names the option, e.g. `Answer: (2) A rhombus`. The schema does not
enforce that `correct` names an existing `options[].label`, or that every
option carries at least one of `text`/`diagram` — left to human review
(ADR-0019), the same standing as other sourced-content correctness properties
the schema doesn't structurally enforce.

## `diagram.type: "chart"` (schema 1.7.0)

One additive growth (tier-2 slice T1, `docs/planning/editor/TIER2-SHAPING.md`); every
1.6.0 object still validates. A statistical figure whose **data is the figure**: the
renderer derives the drawing from the spec, so what prints is provably what is described.
It is valid anywhere a `diagram` is (stem, part, MCQ option).

- **`kind: "bar" | "line"`** — `x_axis{title?, categories[]}`, `y_axis{title?, unit?, min, max,
  step}`, `series[{name, values[], show_values?}]`. `values` has one entry per category
  (`null` = no bar/point; a line breaks there). Several series draw as grouped bars, or as
  lines told apart by dash style as well as colour (greyscale-safe), with a legend.
- **`kind: "pie"`** — `sectors[{label, value, show_value?}]`, optional `value_unit` (a `"%"`
  pie must sum to 100). `show_value: false` draws the sector at its true size and labels it,
  but **never prints its number** — the usual "find the missing percentage" shape. This hides the *text* only: the wedge's angle and the 100% total still determine the value, exactly as on the printed paper, so it is not a secrecy mechanism.
- A **bar** chart's axis must start at 0 (a truncated or negative axis misleads); a line axis may not. Every number must print exactly (≤ 3 decimals) and be finite.
- **Numeric time axis (schema 1.17.0, EXA-158 part 2).** A `line` may give `x_axis{title?, min, max,
  step}` instead of `categories`, with each series as `points[[x, y], ...]` in increasing `x`
  (not `values`). It draws vertical gridlines at every `x` step and joins the points with
  straight lines, e.g. the water in a tank over time. Only a line may have a numeric `x` axis.
- **Fraction pie (1.17.0, EXA-158 part 2).** `value_unit: "fraction"`: each sector's `value` is a whole
  number of equal parts and prints as `value / total` in lowest terms, stacked under the sector's
  name (a hidden one prints the name only).
- Mixing the two shapes (a pie with `series`, a bar with `sectors`) is a schema error.
- **Consistency is a load-gate check, not schema**: `exam_engine.chart.check_chart_consistency`
  (series align with categories, values lie on the axis, `step` divides the span, a percent
  pie sums to 100) runs inside `canonical.load`, so a chart whose numbers contradict its own
  axis is rejected with a path-pointed error (`question.diagram: chart inconsistent: …`).
- Rendering is Python only (`render_chart_svg`; Inter, one font declaration); the editor shows
  bank questions through `POST /render/question`, so no TypeScript mirror is needed.

## `diagram.type: "solid"` (schema 1.8.0)

One additive growth (tier-2 slice T2); every 1.7.0 object still validates. A cuboid or an
open-top container with an optional fill level, valid anywhere a `diagram` is (stem, part,
MCQ option). As with `chart`, the data is the figure.

- **`kind: "cuboid" | "container"`**, `dims{length, width, height}` (all > 0), `unit?`,
  `title?`, `hidden_dims[]` (any of `length|width|height`), `fill{height, show_height?}`
  (container only, `0 <= height <= dims.height`).
- Drawn in a **fixed oblique projection** (front face to scale, depth at half length, no
  perspective); the hidden back-bottom-left edges are dashed. A hidden dimension, or a fill
  with `show_height: false`, is drawn true to scale but printed as `?`. As with pie sectors
  this hides the *text* only; the proportions still show the value.
- **Consistency is a load-gate check, not schema**: `exam_engine.solid.check_solid_consistency`
  (positive finite dims, exact printing, fill within the height, no fill on a plain cuboid)
  runs inside `canonical.load` (`question.diagram: solid inconsistent: …`).
- `solid_volume` / `fill_volume` derive volume claims from the dims for blueprints/tests.
- Server-side rendering only (`render_solid_svg`; Inter); no TS mirror.

## `diagram.type: "number_line"` (schema 1.9.0)

Additive (tier-2 slice T3); every 1.8.0 object still validates. Valid anywhere a `diagram` is.

- `start`, `end`, `divisions` (equal intervals, 1-100), `label_style: "decimal" | "fraction"`
  (fractions print stacked, mixed numbers as whole + stacked part), `labelled[]` (tick indices
  whose value is printed; every other tick is a plain mark), `marked_points[{at, label, known?}]`
  (lettered arrows). Tick positions and values are derived, never authored.
- Load-gate checks (`exam_engine.number_line.check_number_line_consistency`): valid bounded
  range, labelled ticks exist, labels print exactly, points lie inside the range **and on a
  tick**, and an unknown point (`known` false, the default) never sits on a labelled tick,
  because the tick label beside it would print its value.
- Server-side rendering only.

### Answer-vs-givens in the key (no schema change)

A `construction` answer's completed figure is rendered with the part's (or stem's) figure as
`given`: segments, grid cells and point labels that were **not** in the figure the student was
handed are drawn in an accent colour and heavier, so the key shows what to add.

## `diagram.type: "panels"` (schema 1.10.0)

Additive (tier-2 slice T4); every 1.9.0 object still validates. Two to four figures side by
side with an arrow between each pair (`arrows`, default true), e.g. a before/after tank.

- `panels[{title?, figure}]`; each `figure` is any vector diagram (titles ≤ 40 chars), drawn at its own scale as a
  nested `<svg>`. Panels may not nest and may not be `raster`.
- Load gate (`exam_engine.diagram.check_panels_consistency`): count, unique titles, no nesting,
  vector only (the schema enforces both via `diagram_vector`, which also bounds validation depth), plus each `chart`/`solid`/`number_line` panel's own checks, reported as
  `panelN_<check>` (`question.diagram: panels inconsistent: panel2_fill_within_height`).
- Server-side rendering only. MCQ options can already hold a `panels` figure.

## `answer.type: "expression"` (schema 1.11.0)

Additive (tier-2 slice T5); every 1.10.0 object still validates. For answers "in terms of π" or
"in terms of n", e.g. `(42π + 84) m` or `$17n`, which previously collapsed into `text`.

- `terms[{coefficient, symbol?, power?}]` (1-6 terms), `unit?`. `symbol` is `π`, a single
  letter, or `null` for the constant; `power` 1-4 (default 1). One symbol per term, so `πr²` is
  not expressible (deliberate; `42π` and `2n + 3` are).
- **Collected form is the contract** (load gate, `exam_engine.expression`): non-zero finite
  coefficients that print exactly, like terms collected, constants without a power, terms in
  canonical order (higher power first, symbols alphabetical, constant last). So equal expressions
  have one representation and `expressions_equal` / `evaluate` can verify them.
- Printed as KaTeX in the key (`to_latex`: `\left(42\pi + 84\right)\ \text{m}`, `\$17n`,
  `\$(7n - 8)`) and as a `math` node by `convert`. Like every answer it appears only in the key.
- Web mirror: `fmtAnswer` in `web/src/lib/format.ts` (the circles ladder answers some
  perimeters in terms of π).
- Multiple choice (EXA-155): `mcq.to_mcq` converts an answer in terms of π (π and constant terms
  only). Each option's `text` is the same `\(…\)` KaTeX as the key (`mcq.answer_text`), the wrong
  options are the solver's expression slips with reasons, listed by coefficient (π part, then the
  number). A blueprint that answers some questions this way declares it in its YAML
  (`answer.types: [integer, decimal, expression]`); the paper generator lets a blueprint into a
  multiple-choice slot only when every declared type converts.
- Multiple choice in terms of a letter (EXA-197): an answer `an + b` in one letter, with a whole
  letter part of at least 1, converts too, as the same 2 × 2 grid: two letter parts × two numbers
  taken from the solver's slips that change one part (then near misses), whole numbers only, the
  seed picking which side of the answer's each wrong part lies (so the answer is no fixed corner
  of the grid), in a seeded order (by coefficient, an `n + 5` answer could only be (1) or (2)). `expression.linear` / `letter_parts` build and
  read such an answer.

## `question.table`, `geometry_figure.grid`/`polygons`, and `answer.type: "construction"` (schema 1.6.0)

Three additive growths (ADR-0020, editor slice E3); every 1.5.0 object still validates.

- **`question.table`** — a content-level table, sibling of `stem`/`diagram`, rendered once
  before the parts as a real `<table>`: `{ caption?, headers?, rows: [[cell…]] }`. A cell is a
  plain string/number/`null` (empty), or `{ "answer_for": "<part.label>" }`, which marks the
  cell as that part's answer surface — blank on the worksheet, filled with the part's answer
  in the answer key. The label is not schema-enforced to exist (human review).
- **`geometry_figure.grid`** — a square-grid backdrop `{ cell_size, cols, rows, origin?,
  show_axes? }`, and **`polygons[]`** — `{ cells: [[col,row]…], fill?, label? }`, each cell
  drawn as its own bordered unit square (the lines between cells are content: net folds,
  countable rod squares). `points` may now be empty so a grid-only figure (a net) is valid.
- **`answer.type: "construction"`** — `{ type, diagram: geometry_figure }`: the answer is
  itself a figure. The worksheet shows the part's own (incomplete) `diagram`; the answer key
  draws the completed one instead of an "Answer:" line.

## Marking

Each `marking_scheme` entry has a `type` — **M** (method) / **A** (accuracy) /
**B** (independent). Worksheets render marks-per-part as `[n]`; the M/A/B breakdown
shows only in the detailed answer-key mode (ADR-0005).

How a paper's key prints is a setting of the *document*, not of the question
(`settings.key_options` in `schemas/document.schema.json`). Since document schema 1.16.0
(EXA-159) a new paper starts with the **school key** (`layout: compact`): the solution
steps and the answer, never the question, the marks or the M/A/B lines unless the teacher
turns them on (`show_marks`, `show_scheme`), and a 1-mark question's answer alone unless
`one_mark_working` is on. An MCQ's marking-scheme line keeps its distractor reasons
("Wrong options: …") for the worked solutions (`layout: full`) only. A saved paper without
these fields keeps its options: no `key_options` is the worked solutions with M/A lines,
exactly as before. A paper saved with the compact key before 1.16.0 keeps its M/A lines and
1-mark working but prints in the new school layout (header from the cover, padded grid, one
row per multi-part question, no section titles).

A shared stem (document schema 1.18.0, EXA-90) is a `groupStem` block in the *document*, not a
field of a question: text and figures before the next `count` questions, with a lead line derived
from their numbers. The questions it covers are ordinary canonical objects (or free-form blocks);
nothing in the canonical schema changes. See `docs/planning/editor/SHARED-STEM-SHAPING.md`.

A topic worksheet (document schema 1.19.0, EXA-226) is a document whose `settings.worksheet`
is `{level, topic}`: swap and regenerate keep to that topic, and the student sheet's header
prints a score box instead of the total. Its questions are ordinary canonical objects. See
`docs/planning/editor/WORKSHEETS-SHAPING.md`.

---

## Example 1 — generated, multi-part, with a bar-model aid

```json
{
  "schema_version": "1.4.0",
  "id": "qi_01H8XR",
  "source_type": "generated",
  "blueprint_code": "P6_RATIO_BEFORE_AFTER_001",
  "seed": 184922,
  "syllabus": {
    "level": "P6", "strand": "Number and Algebra",
    "topic": "Ratio", "subtopic": "Before-after ratio",
    "skill_codes": ["P6_STD_NA_RATIO_007"]
  },
  "cognitive": {
    "difficulty": "hard", "cognitive_level": "non_routine_heuristic",
    "heuristics": ["before_after", "invariance"],
    "representations": ["word_problem", "bar_model"]
  },
  "parameters": { "old_ratio": [3, 5], "change_amount": 24, "invariant": "B" },
  "question": {
    "stem": "Ali and Bala had marbles in the ratio 3 : 5.",
    "parts": [
      {
        "label": "a",
        "text": "After Ali received 24 more marbles, the ratio became 7 : 10. How many marbles did Ali have at first?",
        "marks": 3,
        "answer": { "type": "integer", "value": 144, "unit": "marbles" },
        "marking_scheme": [
          { "mark": 1, "type": "M", "description": "Equalises Bala's (invariant) units." },
          { "mark": 1, "type": "M", "description": "Finds the value of one unit (24)." },
          { "mark": 1, "type": "A", "description": "Correct answer 144." }
        ],
        "solution_steps": [
          { "text": "Bala is unchanged; make Bala's units equal: 6 : 10 → 7 : 10.", "expr": null },
          { "text": "Increase in Ali = 1 unit = 24.", "expr": "24/1" },
          { "text": "Ali at first = 6 units = 6 × 24 = 144.", "expr": "6*24" }
        ],
        "diagram": {
          "type": "bar_model",
          "bars": [ { "label": "Ali", "units": 6 }, { "label": "Bala", "units": 10 } ],
          "annotations": [ { "from_unit": 6, "to_unit": 7, "label": "24" } ],
          "total_bracket": { "label": "Total = 384" }
        }
      }
    ],
    "total_marks": 3
  },
  "validation": {
    "status": "pass",
    "checks": { "answer_verified": true, "unique": true, "diagram_consistent": true, "within_level": true }
  },
  "provenance": { "created_by": "engine", "llm_used": false, "created_at": null, "parent_id": null, "version": 1 }
}
```

## Example 2 — generated geometry (mandatory `geometry_figure`)

An unknown-angle figure: two angles of a triangle are given, the third is the
answer. The `angles[]` entry with `"unknown": true` equals the solved answer, and
every given `value_deg` equals its sampled parameter — that is what the diagram
consistency check asserts.

```json
{
  "schema_version": "1.4.0",
  "id": "qi_01H8XS",
  "source_type": "generated",
  "blueprint_code": "geometry_angle_easy",
  "seed": 5521,
  "syllabus": { "level": "P5", "strand": "Geometry and Measurement", "topic": "Geometry (Angles)", "subtopic": null, "skill_codes": ["P5_STD_GM_ANGLE_002"] },
  "cognitive": { "difficulty": "easy", "cognitive_level": "routine_procedural", "representations": ["diagram"] },
  "parameters": { "angle_a": 50, "angle_b": 60 },
  "question": {
    "parts": [
      {
        "label": "a",
        "text": "In the triangle below, find the unknown angle x.",
        "marks": 2,
        "answer": { "type": "integer", "value": 70, "unit": "degrees" },
        "marking_scheme": [
          { "mark": 1, "type": "M", "description": "Uses angle sum of a triangle = 180°." },
          { "mark": 1, "type": "A", "description": "Correct answer 70°." }
        ],
        "solution_steps": [ { "text": "x = 180° − 50° − 60° = 70°.", "expr": "180-50-60" } ],
        "diagram": {
          "type": "geometry_figure",
          "unit": "degrees",
          "points": [
            { "id": "A", "x": 0, "y": 0 },
            { "id": "B", "x": 8, "y": 0 },
            { "id": "C", "x": 3, "y": 5 }
          ],
          "segments": [
            { "from": "A", "to": "B" },
            { "from": "B", "to": "C" },
            { "from": "C", "to": "A" }
          ],
          "angles": [
            { "at": "A", "from": "B", "to": "C", "value_deg": 50 },
            { "at": "B", "from": "C", "to": "A", "value_deg": 60 },
            { "at": "C", "from": "A", "to": "B", "unknown": true }
          ],
          "labels": [ { "at": "C", "text": "x" } ]
        }
      }
    ],
    "total_marks": 2
  },
  "validation": { "status": "pass", "checks": { "answer_verified": true, "diagram_consistent": true } },
  "provenance": { "created_by": "engine", "llm_used": false, "created_at": null, "parent_id": null, "version": 1 }
}
```

## Example 3 — sourced (externally prepared), raster diagram

```json
{
  "schema_version": "1.4.0",
  "id": "qi_src_00042",
  "source_type": "sourced",
  "blueprint_code": null,
  "seed": null,
  "syllabus": { "level": "P6", "strand": "Number and Algebra", "topic": "Percentage", "subtopic": null, "skill_codes": [] },
  "cognitive": { "difficulty": "medium", "cognitive_level": "complex_familiar" },
  "parameters": null,
  "question": {
    "parts": [
      {
        "label": "a",
        "text": "A shopkeeper gave a 20% discount on a bag marked $75. How much did a customer pay?",
        "marks": 2,
        "answer": { "type": "quantity", "value": 60, "unit": "$" },
        "marking_scheme": [
          { "mark": 1, "type": "M", "description": "Computes discount or 80% of 75." },
          { "mark": 1, "type": "A", "description": "Correct answer $60." }
        ],
        "solution_steps": [ { "text": "Pay 80% × $75 = $60.", "expr": "0.8*75" } ],
        "diagram": { "type": "raster", "asset_ref": "assets/sourced/q42.png", "alt_text": "Price tag showing $75." }
      }
    ],
    "total_marks": 2
  },
  "source": { "origin": "Sample Assessment Book", "year": 2023, "paper": "Practice 4", "reference": "Q12" },
  "license": "internal-use-only",
  "validation": { "status": "unverified", "checks": { "human_reviewed": true } },
  "provenance": { "created_by": "ingested", "llm_used": false, "created_at": null, "parent_id": null, "version": 1 }
}
```

A **sourced** object is interchange-grade: it validates on the same gate as
generated questions (`source_type: "sourced"` requires `source` + `license`;
`blueprint_code`/`seed`/`parameters` are `null`; `provenance.created_by:
"ingested"`), joins a worksheet next to generated questions, and renders through
the same HTML/PDF path. Its `raster` diagram renders as an
`<img src="{asset_ref}" alt="{alt_text}">` (wrapped in `<figure class="diagram">`,
the same wrapper the generated `<svg>` figures use). Point `asset_ref` at a
self-contained `data:` URI (base64) to keep the exported PDF host-free, mirroring
the vendored-KaTeX precedent. A hand-authored example lives at
`tests/fixtures/sourced/psle_2023_ratio.json`.

Two more hand-authored sourced fixtures exercise the schema **1.5.0** additions:
`tests/fixtures/sourced/psle_2023_mcq.json` (a single-part `answer.type:
"choice"` question — two text-only options, one diagram-only, one carrying
both) and `tests/fixtures/sourced/psle_2023_stem_diagram.json` (a two-part
question sharing one stem-level `geometry_figure` `diagram`, with two angles
each bound to its own part via `part_label`, where one part also omits
`marks`/`marking_scheme`).

## A teacher's own question: `freeform` (schema 1.15.0)

"Save to your bank…" on a question the teacher wrote in a paper (EXA-90, ADR-0023) stores it as
a `sourced` object with `provenance.created_by: "teacher"` and the paper's `freeformQuestion`
block, verbatim, in `freeform` (body, lettered parts, images by asset id, inline maths, marks,
Ans: units and written answers; paper-only attributes such as the slot, lock and key setting are
left behind). `question` is a plain-text summary of the block (maths as `\(…\)`, a picture as
`[picture]`, each written answer as a `text` answer) for lists and pickers. The load gate
(`exam_engine.own_question.check`) validates the block against the document schema and checks
that `question.total_marks` and the number of parts agree with it. Inserting it into a paper
(`own_question.to_block`) gives the block back under a new block id, with `bank_id` naming the
bank copy. It arrives unreviewed (ADR-0019) and is never verified. Its id is `own-<block_id>`;
the gate keeps `own-` ids for teachers' questions only. `question` must equal the block's summary,
and the block may not carry a paper's attributes (`slot`, `locked`, `in_key`, `bank_id`).

## `diagram.type: "cube_stack"` (schema 1.12.0)

Additive (tier-2 slice T6); every 1.11.0 object still validates. A stack of unit cubes given as
a heightmap, plus the views of it.

- `heights[row][col]` = cubes on each cell (rows back to front, columns left to right; at most
  6 x 6, at most 8 high). `view`: `iso` (default, drawn from the front-right above), `front`,
  `side` (from the right: front row on the left) or `top`.
- Views are **derived** from the heightmap, never authored, so a "which view" answer is right by
  construction and hidden cubes are never ambiguous. `exam_engine.cube_stack` exposes
  `front_view` / `side_view` / `top_view` / `view_key` / `cube_count` for blueprints and tests
  (`view_key` makes distinct MCQ options provable).
- Load gate (`check_cube_stack_consistency`): rectangular grid, cells are integers in range, at
  least one cube, known view. Valid in MCQ options and `panels`. Server-side rendering only.

## `diagram.type: "net"` and `cube_stack.show_front` (schema 1.13.0)

Additive (EXA-147); every 1.12.0 object still validates.

- `net`: a net of a cube on a square grid. `faces` = six `{row, col, label?, shaded?}` squares
  (rows top to bottom; a label is at most 2 characters and printed in the middle of its square;
  `shaded` fills it light grey). `exam_engine.net.fold` folds it by rolling a cube over the
  squares (`None` when it is not a net of a cube) and `opposite` gives the face across.
- Load gate (`check_net_consistency`): six distinct cells, joined edge to edge, short unique
  labels. Folding is *not* a load rule, so a "which of these is not a net?" figure can be drawn.
  Valid in MCQ options and `panels`. Server-side rendering only.
- `cube_stack.show_front: true` draws a "Front" arrow on the `iso` picture (load gate: only with
  `view: "iso"`), so a "which is the front view?" question says where the front is.
- A generated question may ask multiple choice itself (`cubes_view`: picture options;
  `net_opposite`: letter options). `document.verify_snapshot` then re-solves it and requires the
  options and the correct one to match exactly.

## `diagram.type: "grid"` (schema 1.14.0)

Additive (EXA-144); every 1.13.0 object still validates. A square grid with what is drawn on it,
in grid units: `x` runs 0..`cols` left to right and `y` 0..`rows` top to bottom (grid points),
and cell `(col, row)` has its top-left corner at point `(col, row)`.

- `cols` (1–16), `rows` (1–12), `style`: `lines` (default) or `dots`, `compass`: a four-point
  rose beside the grid (north is up).
- `cells`: whole squares, `shaded` (default true) and/or with a `label` letter in the middle.
- `polygons`: `vertices` on grid points, `shaded` (default true). `segments`: `from`/`to` grid
  points, `dashed` for a line of symmetry. `points`: lettered grid points, drawn as dots.
- Load gate (`check_grid_consistency`): everything inside the grid, simple polygons, segments
  of non-zero length, distinct points and unique letters. Valid in MCQ options and `panels`.
  Server-side rendering only (`exam_engine.grid`); a point's letter goes inside a square next to
  it, clear of every grid line (`label_layout`).

## `answer.type: "tick_table"` (schema 1.16.0)

Additive (EXA-158); every 1.14.0 object still validates. The True / False / Not possible to tell
table of real P5–P6 papers: a list of statements, each ticked in exactly one column.

- `{ type, columns, rows[{statement, tick}] }`. `columns` (2–3, unique) come from the fixed set
  `True`, `False`, `Not possible to tell`, in print order; 1–8 `rows`.
- The statements and columns are question content: the student paper prints a ruled table with
  an empty box under each column (no working space, no Ans: line; the marks sit beside the
  question). Only each row's `tick` is the key: the full key and the school key print the same
  table with a tick in the right box (`render._render_tick_table`, an inline SVG tick in the
  print palette). Where a table cannot be drawn (a key's multiple-choice answer grid) the engine
  prints the ticks in row order (`tick_table.summary`); the web's Classic page lists each
  statement with its tick (`fmtAnswer` in `web/src/lib/format.ts`).
- Load gate (`exam_engine.tick_table.check_tick_table_consistency`): every tick names one of the
  table's columns, and no statement appears twice.
- Never converted to multiple choice (`mcq.to_mcq` refuses it; the paper generator never puts it
  in an MCQ slot). `document.verify_snapshot` re-solves a generated one and compares the columns
  and the ticks in row order, so a changed tick (or rows put in another order) is refused; the
  statements' words are wording (EXA-157): `wording_differences` reports a changed statement as
  `statements` and the question loses its verified claim. `convert.to_freeform` puts
  the statements in the question body and the ticks in the written answer.
- Blueprint: `average_statements` (P5 Average, 2 marks: B1 for two rows right, B1 more for all
  three, as school keys mark these tables).

## `diagram.type: "pattern"` (schema 1.18.0)

Additive (EXA-194); every 1.17.0 object still validates. The first figures of a growing pattern
(sticks, dots and lines, square tiles) side by side on one base line, each labelled below
("Figure 1", "Figure 2", ...), as real P5–P6 pattern questions draw them.

- `lattice`: `square` (default; point `(x, y)` is `x` units right and `y` down, tile
  `(col, row)` has its top-left corner at `(col, row)`) or `triangle` (for equilateral
  triangles: `x` counts half sides and `y` rows of triangle height).
- `rod_style`: `stick` (default; thick matchsticks with a gap at each end, so each can be
  counted) or `line` (thin lines joining dots).
- `figures` (2–4): `{label, rods?, dots?, tiles?}`. `rods`: `[x1, y1, x2, y2]` lattice points
  one unit apart; `dots`: `[x, y]`; `tiles`: `{col, row, shaded?}` (`shaded` = grey).
- Load gate (`exam_engine.pattern.check_pattern_consistency`): 2–4 figures with unique labels,
  none empty, coordinates in range, every rod one unit long (on the triangle lattice a step of
  `(±2, 0)` or `(±1, ±1)`), no rod, dot or tile drawn twice, tiles on the square lattice only.
  Valid in `panels`. Server-side rendering only (`render_pattern_svg`, print greys, labels by
  `label_layout`); each figure is a `<g data-figure="k">`, so a test counts what it is drawn with.
- The figure is the question: `document.verify_snapshot` re-draws it from the parameters and
  refuses a snapshot whose figure differs (as for `cube_stack`, `net` and `grid`).
- Blueprints: `pattern_figure`, `pattern_general`, `pattern_reverse`, `pattern_structured`,
  `pattern_tiles_structured` (`blueprints/solvers/patterns.py`).

## `answer.type: "compound"` (schema 1.19.0)

Additive (EXA-198); every 1.18.0 object still validates. A measurement answered in two units, as
real papers ask for it: "Give your answer in h and min", "in kg and g".

- `{ type: "compound", parts: [{value, unit}, {value, unit}] }`, larger unit first:
  `[{value: 2, unit: "h"}, {value: 35, unit: "min"}]` prints `2 h 35 min`. The pairs are
  `h`/`min` (60), `kg`/`g`, `km`/`m`, `l`/`ml` (1000; printed `ℓ`/`mℓ` via `units.printed_unit`)
  and `m`/`cm` (100). Values are whole numbers, not negative (schema).
- Load gate (`exam_engine.compound.check_compound_consistency`): the pair is one of those, the
  smaller part is below its base, and the larger part is at least 1. A 45-minute answer is a
  `quantity` in `min`, as PSLE writes it, never `0 h 45 min`. A smaller part of 0
  (`3 h 0 min`) is still a value and loads, but no blueprint asks for one, and a multiple-choice
  option never shows one.
- Printing: the key, the school key, the Word export, the free-form copy (`convert`) and the
  web's `fmtAnswer` print `2 h 35 min`. On a paper the Ans: line has two shorter blanks,
  `Ans: ____ h ____ min [2]` (`render.answer_pair`; the editor's `AnswerArea` mirrors it); a
  block that sets its own `ans_unit` gets the one blank, as before.
- Multiple choice (`mcq.to_mcq`): converted by the numeric path on the total in the smaller unit
  (155 min). A solver's `distractors` hook gives wrong totals in that unit; the options are
  printed back in the two units, in ascending order, each well formed (at least 1 of the larger
  unit, the smaller part not 0). Generic slips are one of the larger unit out and near misses in
  the smaller unit, never ×10 or halving. `document.verify_snapshot` checks the correct option's
  text against the re-solved answer (`mcq.answer_text`) and compares a written answer part by
  part.
- Blueprints (`blueprints/solvers/two_units.py`, on no ladder): `speed_hmin` (P6 Speed),
  `time_add_hmin` (P5 Time), `measure_left_mixed` (P5 Measurement), 2 marks each.
