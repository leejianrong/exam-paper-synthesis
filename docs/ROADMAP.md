# Roadmap

This document maps the project's **milestones -> epics -> key stories** as tracked on
the Simple Kanban board **"Exam Paper Synthesis Roadmap"** (board id `8`). Milestones are a
naming convention only: slice-backed epics are prefixed `M<n>:` and map 1:1 to the slices in
[`docs/planning/mvp/SLICES.md`](planning/mvp/SLICES.md); cross-cutting/ongoing epics carry no prefix.

Status is evidence-based (git history, open PRs via `gh`, and the code on `main`):
**done** = merged to `main`; **in_progress** = open PR / active; **todo** = planned.

## Milestone backbone (slices V1-V7)

| Milestone | Slice | Epic | Status |
|-----------|-------|------|--------|
| M1 | V1 | Generate one Ratio question | done |
| M2 | V2 | Worked solution + marks + bar model | done |
| M3 | V3 | Ratio ladder + edit operations | done |
| M4 | V4 | Review gate + current worksheet | done |
| M5 | V5 | Preview + export both PDFs (completes L3 for Ratio) | done |
| M6 | V6 | Remaining ladders (Fractions/Percentage/Speed) + `shaded_fraction` | done |
| M6b | V6b | PSLE geometry figures — angle + area ladders (`geometry_figure`) | done |
| M7 | V7 | CLI + sourced-object interchange | done |

Ongoing (un-prefixed) epics: **Foundation & CI/CD**, **Product shaping & docs**, **Marketing site**.

Post-MVP epics on the board (not yet itemised below; the board is the live source):
**M8** diagram & difficulty polish (E12, done), **Editor: bank + schema v2** (E13, done),
**Editor: WYSIWYG document editor + SaaS** (E14, deferred stories remain: EXA-90 part 3, grouped shared-stem blocks, in review; EXA-33, swap from the bank, done; EXA-90 part 1, save your own question to the bank, done; EXA-90 part 2, export to Word (.docx), done, tick tables too since EXA-177; EXA-89, tier-2 "Edit numbers…" on 11 blueprints, in review),
and **Paper format** (E15, P1–P5, P6a–d, P7, P8a, P8b and P8d done (P6d = a page summary in the Preview; live frames on the editing surface not built); P8c first three multi-part blueprints done (generator and swap wiring), then five heuristic ones (supposition, fraction of a remainder, LCM packs, ages, equal number vs amount) so Section B has 8 multi-part questions (EXA-143); starter templates carry the generated paper's cover (level left blank); P8e in progress: the P5 `average` ladder (EXA-117), then `whole_numbers`, `decimals`, `rate` (P5) and `algebra` (P6) (EXA-121), then five 1-mark Booklet A blueprints so Booklet A has no placeholders (EXA-145), then the P6 `circles` ladder (EXA-149), then five 2-mark medium rungs (ratio, percentage, speed, both geometry ladders) so Booklet B's 2-mark slots take medium questions (EXA-154), then three P5 multi-part questions (tank and tap, savings, garden path) so a P5 Paper 2 has no placeholder and every template fills at both levels (EXA-117) — see
[`planning/editor/PAPER-FORMAT.md`](planning/editor/PAPER-FORMAT.md) and [`planning/editor/P8-SHAPING.md`](planning/editor/P8-SHAPING.md)).
A comparison of generated papers with four real 2025 P6 prelims (O4, EXA-128) is in
[`planning/editor/REAL-PAPER-COMPARISON.md`](planning/editor/REAL-PAPER-COMPARISON.md): its layout gaps are EXA-134–142 (done: EXA-134, Booklet B numbers on from 16; EXA-137, a paper with empty placeholders asks before it prints; EXA-135, papers print monochrome; EXA-136, figure labels clear of lines; EXA-139, real section headers, per-section marks placement and a short right-aligned Ans: line, shown per section on the editing page too (EXA-152); EXA-151, the editor shows the engine's figures too; EXA-138, page numbers, "Go on" and end markers, pages filled with working space, one marking strip per page; EXA-140, real cover pages with the set's examiner's table, the page-count line and a blank back of the cover; EXA-141, MCQ options in one column, numbers in ascending order, the OAS sentence in the Booklet A header; EXA-142, a compact school-style answer key and cm²/×/− in key text, the default for new papers since EXA-159) and its content gaps EXA-143–150 (done: EXA-146, the generator matches the rung to the slot's marks; EXA-153, an exam set spreads its topics over the whole set; EXA-200, generated papers and sets follow the real sets' topic mix (weights from the real means, per-topic caps in a set); EXA-156, an MCQ's answer is no longer mostly the smallest or largest option; EXA-149, a Circles ladder; EXA-154, 2-mark medium rungs for five more topics; EXA-150, folded-paper, composite, reflex and two-part angle questions; EXA-147, cube-stack and net questions; EXA-148, data-table blueprints: postage, rental, tariff with GST; EXA-158, True / False / Not possible to tell tick tables (a new `tick_table` answer, schema 1.16.0, and `average_statements`); EXA-158 part 2, tank line graphs and pie charts in fractions or percentages (schema 1.17.0); EXA-144, square-grid questions on a new `grid` figure; EXA-155, π-terms multiple choice; EXA-194, growing patterns of sticks, dots and tiles on a new `pattern` figure (schema 1.18.0), three single-part rungs and two multi-part questions; EXA-195, two P5 multi-part heuristics, excess and shortage and a transfer with a constant total, so a P5 Paper 2 has 6 multi-part questions; EXA-218, single-part money questions on a Money ladder (coins, change from a note, savings on the cheaper pack, least cost of exactly N items), so a P6 set has about 3 money questions as real ones do; EXA-197, algebra answered in terms of a letter: four P6 blueprints, also as multiple choice; EXA-196, seven more 1-mark Booklet A questions: numerals and words, place value, decimal and fraction number lines, a bus timetable, ordering mixed units; EXA-217, Paper 2 Section B takes multi-part questions chosen so the stand-ins make up its 45 marks exactly, and the multi-part pattern question goes in a P6 Paper 2 too, so a P6 Section B has 9 or 10 multi-part questions and 3- or 4-mark stand-ins, 12 in all; EXA-219, a set's papers prefer blueprints the set hasn't used, among the blueprints of the topic and rung a slot chooses: repeats a set from 8.6 to 8.4 (P5) and 6.1 to 5.2 (P6), the rest forced by topics with one blueprint at a rung; EXA-199, "which chart matches the table" bar and pie MCQs and a "which is the top view" cube-stack MCQ, with picture options no test-wise guess beats; EXA-198 part 1, five blueprints with real papers' formats: rounding a decimal, a percentage to the nearest percent, a speed correct to 1 decimal place from a time in h and min, an average of measurements in mixed units, two-step sums with 4- and 5-digit numbers, and a stated number of decimal places printed exactly; EXA-198 part 2, answers in two units ("Give your answer in h and min"): a `compound` answer, schema 1.19.0, with a two-blank Ans: line and multiple choice, and `speed_hmin`, `time_add_hmin`, `measure_left_mixed`; EXA-220, seven 1-mark questions in Fractions, Charts and Angles: a fraction of a set, equivalent fractions, one operation on fractions, dividing fractions (P6), the change on a line graph, angles in a right angle, angles of a parallelogram, rhombus or trapezium, so a set's topics land nearer their targets and repeat less; EXA-228, eight more P5 questions for worksheets: a ratio in simplest form (also as multiple choice), sharing in a ratio of three, a percentage of a quantity, discount and GST, a year's interest, a fraction of the remainder, comparing bars, completing a table; and eight P5 Volume, Area & Perimeter and Measurement questions: a cuboid's missing edge, litres in a tank, pouring between tanks, a triangle's area, shaded corner triangles, a missing side, compound units, a measurement as a decimal). EXA-157: a generated question whose printed wording, figure or worked answer is not the engine's loses its verified claim.
From the P7–P8 acceptance run: **Organise and create** (O1 settings, O2 folders, O3 the + New wizard, O4 a comparison with real papers — done, see above; O1 done; O2 folders built: API and the folder view on "Your papers"; O3 the + New wizard built, with a server-derived `paper_part` (its folder chips were removed in EXA-166)) — see
[`planning/editor/ORGANIZE-SHAPING.md`](planning/editor/ORGANIZE-SHAPING.md).
The editor and app UI redesign (EXA-159–170) is planned in
[`planning/editor/UI-REDESIGN.md`](planning/editor/UI-REDESIGN.md) (approved 2026-11-19; done: S2,
EXA-159, the school key by default with an account setting for the key style; S1, EXA-160, an
editor header that fits: two rows, one Export menu, an avatar menu, and Time / first question /
marks shown / Regenerate unlocked in a Paper / Question side panel; S3, EXA-161, the question
bar: nothing at rest, a pill when a question is selected, one ⋯ menu, block shortcuts and undo
on delete; S5, EXA-163, the Paper / Insert / View / Help menus, a Ctrl+K command palette, a
shortcut sheet and the editor-wide shortcuts, and a side panel you can hide; S8, EXA-166, the
papers list: a ⋯ menu per paper and per folder, the New dialog leading with Exam set, en-SG and
relative edit times, a title search, collapsible folders, and no exam-set ticks on folders; S4, EXA-162, the
answer key as a view: a Paper | Answer key switch showing the key exactly as it prints, its
options in a strip above it, and Edit answer… for your own questions; S6, EXA-164, a section
as a compact header and the cover as a compact card, their settings in the side panel, and one
"Marks shown" control for the paper and each section; S7, EXA-165, the
states: an unknown paper is a page of its own with the way back, errors in plain words with Try again,
and loading skeletons for the papers list and the editor; S9, EXA-167, one app header on every
screen but the editor (Papers, Question bank, Classic when on, the avatar menu) and the question
bank as its own page with filters, search, review and "Import questions from a file"; S11,
EXA-169, new-paper defaults in Settings (school name, level, marks shown, key style) written
into every new paper by the server, the default level offered first in the New dialog; S12,
EXA-170, the sign-in page: the product name "Exam papers" and what it is for, a "Sign in with …"
button with its mark for each configured provider, sign-in failures in plain words, the dev stub
marked as development only, and "Exam papers" as the tab title instead of the repo name; S10,
EXA-168, one answer-key PDF for a folder's whole exam set, from the folder's ⋯ menu, with
booklet headings).

---

## M1: Generate one Ratio question (V1, shipped)

Thinnest full-stack path: `generate("ratio_medium", seed)` -> API -> Svelte, schema-valid with a validation badge.

- **done** A1 - Canonical question object + JSON-Schema validator + provenance stamping
- **done** A2 - Blueprint loader + param-schema validation + `ratio_medium` solver + golden fixtures
- **done** A3 - `generate(blueprint_code, seed)` pipeline (retry <=20, structured error, in-session dedup)
- **done** A9 - `POST /generate` + minimal Svelte Generate page with validation badge

## M2: Worked solution + marks + bar model (V2, shipped)

Make the answer explainable: worked steps, per-part M/A/B marks, and an accurate bar-model SVG.

- **done** A6 - Typed answer + ordered M/A/B `marking_scheme` + `solution_steps` from solver intermediates
- **done** A5 - `bar_model` spec builder + consistency check + spec-to-SVG renderer
- **done** Web - render worked steps, `[n]` marks, bar-model SVG, M/A/B key toggle
- **done** Bar-model refinements - canvas-width fit + vertical Total brace (schema 1.1.0)

## M3: Ratio ladder + edit operations (V3, shipped)

Full Ratio ladder plus edit transforms. Merged via PRs #11-14.

- **done** V3 slice plan doc (`docs/planning/mvp/V3-plan.md`) - PR #11 (KAN-139)
- **done** Ratio ladder: `ratio_easy` + `ratio_hard` + `bar_model_before_after` diagram (schema 1.2.0) - PR #12 (KAN-140)
- **done** Edit-ops backend: object-to-object transforms + `POST /edit/{op}` - PR #13 (KAN-141)
- **done** Web: edit buttons on QuestionCard (harder/easier hidden at ladder ends) - PR #14 (KAN-142)

## M4: Review gate + current worksheet (V4, shipped)

The human veto plus the collection surface. Merged via PRs #40-43; the store is
client-side (Svelte) and ephemeral — no server state.

- **done** A8 - Client-side (Svelte) current-worksheet store: dedup by id, up/down reorder, total-marks - PR #40 (KAN-143)
- **done** `question.total_marks` in web types (marks sum per ADR-0005) - PR #40 (KAN-188)
- **done** Approve/discard gate + "Added" state on each QuestionCard - PR #41 (KAN-144)
- **done** Worksheet tray UI: editable title, approved list (remove/reorder), total-marks - PR #42 (KAN-145)
- **done** App.svelte wiring: approve/discard handlers + tray mount - PR #43 (KAN-189)
- **done** vitest + e2e coverage for the worksheet flow - PR #43 (KAN-190)

## M5: Preview + export both PDFs (V5, shipped) - completes L3 for Ratio

Trustworthy WYSIWYG printable output. Merged via PRs #45, #46, #48-50. PDF
generation uses headless Chromium (Playwright) at the API boundary; KaTeX is
vendored self-contained (no CDN), so preview and print are the same document.

- **done** V5 slice plan doc (`docs/planning/mvp/V5-plan.md`) - PR #45 (KAN-204)
- **done** Playwright dep + Chromium CI + vendored KaTeX assets - PR #46 (KAN-205)
- **done** A7 - pure `render_worksheet_html` / `render_answer_key_html` (vendored self-contained KaTeX + inline SVG + print CSS) - PR #48 (KAN-146)
- **done** `html_to_pdf` via headless Chromium + `POST /export/{preview,worksheet,answer-key}` - PR #49 (KAN-147)
- **done** Web: Preview + Export-worksheet/answer-key PDF buttons in WorksheetTray - PR #50 (KAN-148, rescoped)
- **done** KAN-206 - package engine assets (KaTeX + print.css) into the wheel - PR #74
- **done** KAN-258 - ship content/** + schemas/** as package data so `generate()` works from a wheel - PR #77

## M6: Remaining ladders + mandatory geometry (V6, shipped)

The remaining non-geometry topics (Fractions, Percentage, Speed) plus the
`shaded_fraction` mandatory figure. **Rescoped 2026-07-17:** Area/Geometry moved out
to **M6b** (rich figure geometry); the A10 blueprint work split per-topic. Each
ladder ships an independent seed-sweep invariant test.

- **done** KAN-149 - A10 Percentage ladder (e/m/h) + solver + goldens (no diagram)
- **done** KAN-232 - A10 Fractions ladder (e/m/h): `shaded_fraction` easy figure (D1)
- **done** KAN-234 - A10 Speed ladder (e/m/h) + goldens (no diagram; v1.3.0 speed units)
- **done** KAN-150 - A5 `shaded_fraction` diagram (Python + TS) + `edits.available_ops` aid-gating fix
- **done** KAN-151 - Web: topic selector fully live (all topics x 3 rungs) + wire new topics + e2e

## M6b: PSLE geometry figures — angle + area ladders (V6b, shipped)

Syllabus-aligned P5-P6 figure geometry via curated parametric templates. Two ladders
(`geometry_angle_{e,m,h}`, `geometry_area_{e,m,h}`) on one coherent `geometry_figure`
diagram system that **supersedes** `composite_geometry` + `area_perimeter`. Strictly
PSLE (no O-Level angle-chasing / tangents / Pythagoras). Shaped with the product owner
2026-07-17; blueprint: [`docs/planning/mvp/V6b-geometry-plan.md`](planning/mvp/V6b-geometry-plan.md).
Decisions G1-G7 + Q1 (2-template floor) + Q2 (schema v1.3.0).

- **done** KAN-226 - M6b geometry blueprint doc
- **done** KAN-227 - Schema v1.3.0: +`geometry_figure`, -`composite_geometry`/-`area_perimeter`, +speed units
- **done** KAN-228 - Geometry diagram system: `geometry_figure` spec + consistency check + `render_svg` (Py) + `renderGeometryFigure` (TS mirror)
- **done** KAN-229 - `geometry_angle` ladder (e/m/h) + solvers + goldens
- **done** KAN-230 - `geometry_area` ladder (e/m/h) + solvers + goldens (circles, auto-pi, inverse length)
- **done** KAN-231 - Web: geometry figures on the live card (mandatory, no toggle) + e2e
- **done** KAN-233 - Geometry template catalogue expansion (fast-follow beyond the 2/rung floor) - PR #79

### Follow-ups surfaced during V6/V6b (backlog)

- **done** KAN-236 - Independent verification harness (formalize per-blueprint invariants; retire manual golden gate) - PR #76
- **in_progress** KAN-237 - Graduate verification to full Hypothesis (generative strategies + shrinking)
- **done** KAN-241 - stamp `schema_version` 1.3.0 to match the schema
- **done** KAN-242 - `geometry_figure` renderer: fill polygon-minus-arc shaded regions (square minus circle) - PR #78
- **done** KAN-243 - Web: drive edit-button visibility from engine `available_ops` (replace `startsWith('ratio')` heuristic) - PR #75

## M7: CLI + sourced-object interchange (V7, shipped)

Headless engine access plus interchange-grade schema proof. The final MVP slice,
shipped 2026-07-17. Plan: [`docs/planning/mvp/V7-plan.md`](planning/mvp/V7-plan.md). Both
cards built in parallel in treehouse worktrees, landed serially on green CI.

- **done** KAN-152 - A9 `mathgen generate/edit/export` CLI over the engine (new `cli/`
  workspace package; own `_pdf.py` Chromium boundary; depends only on `exam-engine`,
  no FastAPI — proven by an import-guard test) - PR #69
- **done** KAN-153 - A1 sourced-object load path (`source`+`license`, `raster`
  data-URI diagram, `created_by="ingested"`): validates against the same schema and
  renders in a mixed worksheet/answer-key. Wired the `raster` `<img>` renderer branch
  (Python + TS mirror) — the load/validate/join path was unchanged but raster
  *rendering* was not; also fixed a silently-dropped `question.stem` - PR #70

---

## Hosting: Docker Compose on a DigitalOcean droplet (EXA-E16, in progress)

Replaces the Fly.io + Neon hosting of ADR-0022 (ADR-0024). Owner's choices
(2026-11-21): a 2 GB SGP1 droplet (1 GB to start, 2026-11-23); Caddy for TLS on `<ip>.sslip.io` until a domain is bought
(the name must suit subjects beyond PSLE maths); Postgres 17 in a container with nightly
`pg_dump` to DO Spaces (Cloudflare R2 since 2026-12-08); no Cloudflare in front yet; Google and GitHub sign-in; start with an empty
database. The homelab k8s idea stays a possible later move.

- **done** Compose stack: Caddy, app and Postgres 17 (`deploy/`), verified locally (EXA-178)
- **done** Publish the image to GHCR on every main merge; headless-shell Chromium, 1.82 GB (EXA-179)
- **done** Nightly `pg_dump` to Spaces and a rehearsed restore: the `backup` service, `deploy/restore.sh`, `docs/deploy/BACKUPS.md`; verified locally against an S3 stand-in (EXA-180)
- **done** Droplet runbook: firewall, SSH keys, swap, upgrades, log rotation, sign-in apps (`docs/deploy/DROPLET.md`, `SIGN-IN.md`, EXA-181)
- **done** Name the product Examsmith and buy `examsmith.app`; the app, landing page and legal pages use the name
- **done** Start on a 1 GB droplet (one PDF render at a time, memory limits raised from `.env` after a resize), created with doctl: `deploy/provision.sh` + `deploy/cloud-init.yaml` (EXA-184)
- **done** ADR-0024, LAUNCH.md for the droplet, retire `fly.toml` (EXA-182)
- **done** Uptime check on `/ready`: written in the runbook, set up by the owner at launch (EXA-183)
- **done** Invite-only sign-in for the private trial, `EXAM_ALLOWED_EMAILS` (EXA-186)
- **done** Privacy notice and terms pages at `/privacy` and `/terms` (EXA-185)
- **todo** (owner) Provision the droplet, first deploy and smoke test (EXA-184)

## Levels: worksheets, then P3–P4 (in progress)

Owner's order (2026-12-12, restated 2026-12-24): worksheets for P5–P6 first, which nothing
blocks; P3–P4 papers and worksheets once the owner has real P3–P4 papers (EXA-215). Shaping:
[`planning/editor/WORKSHEETS-SHAPING.md`](planning/editor/WORKSHEETS-SHAPING.md).

- **todo** W1: `generate_worksheet` (one topic, easy to hard, repeats with new numbers), worksheet swap, API (EXA-226)
- **todo** W2: Worksheet in the New wizard, editor side panel, e2e (EXA-227)
- **todo** W3: blueprints for the thin P5–P6 topics (EXA-228)
- **todo** W4: mixed revision worksheets (EXA-229)
- **todo** (owner) Find real P3 and P4 papers (EXA-215), then shape P3–P4 (EXA-216)

## Ongoing: Foundation & CI/CD (in progress)

Cross-cutting engineering foundation. Open PRs #8-10.

- **in_progress** CI: GitHub Actions to gate merges (`ci.yml`) - PR #8
- **in_progress** Root `CLAUDE.md` repo guide - PR #9
- **in_progress** Playwright browser e2e for the Generate flow (`e2e.yml`) - PR #10

## Ongoing: Product shaping & docs (done-history record)

- **done** Shaping: R set, breadboard, slices, V1 plan (+ADR-0016)
- **done** ADRs 0001-0015 (architecture decisions)
- **done** PRD + canonical schema (`SCHEMA.md`) + difficulty model (`DIFFICULTY.md`)
- **done** V2 slice plan doc

## Ongoing: Marketing site (done-history record)

- **done** Static GitHub Pages landing page + `pages.yml`
- **done** Humanise landing copy; mark V2 shipped
- **done** Retired the GitHub Pages site and `pages.yml` before the repo went private: its links
  point at the repo
- **done** The examsmith.app front page (`web/landing.html`) at `/`, with Request access by email;
  the app moved to `/app/`; the old `site/` removed
- **done** Roadmap list refreshed to V1–V7, W1–W4, T-series, P1–P8d and the UI redesign, with P8e under Now (EXA-174)

## Backlog / deferred (no milestone, no epic)

- **done** Pull alternative from internal bank on swap (R6.4, EXA-33): "Swap from your bank…" on a
  generated question or placeholder of a paper (built on P8d's swap, not as a V8 slice).
- **done** Promote a free-form question to the bank (EXA-90 part 1): "Save to your bank…" on a
  teacher's own question; it comes back unchanged from "From my bank" and the bank swap
  (ADR-0023). Still deferred in EXA-90: .docx export; grouped shared-stem blocks are part 3 (in review).

---

## Board summary

11 epics (added **M6b** / EPIC-39). V6/V6b carving (2026-07-17) split A10 into
per-topic cards (KAN-149/232/234), rescoped KAN-150/151, and added the M6b epic's
7 cards (KAN-226–231, 233). Counts drift as work lands — the board is the source of
truth; run `kan list --board 8` for live status.
