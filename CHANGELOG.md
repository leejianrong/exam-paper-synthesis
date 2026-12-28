# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Summary of work since 0.1.0 (see `docs/ROADMAP.md` and git history for detail).

### Fixed

- **Deploys no longer fill the droplet's disk** (EXA-225). Each deploy left the replaced app
  image (2.5 GB) behind; seven filled the 24 GB disk and a pull failed. The runbook's deploy
  command (`docs/deploy/DROPLET.md`) now ends with `docker image prune -f`, which removes only
  untagged images no container uses; a rollback pulls its `sha-` tag from GHCR again.
- **The editor's maths script can no longer go stale against the security policy** (EXA-189).
  The policy pins the SHA-256 of `GET /render/katex.js`, which browsers cached for a day; after a
  KaTeX upgrade a cached copy would have been blocked, leaving formulas as LaTeX source, until it
  expired. The script and `GET /render/question.css` are now `Cache-Control: no-cache` with an
  ETag: the browser keeps its copy and checks it on every use (a 304 when unchanged).
- **Small fixes after launch.**
  - The front page's hashed build files (`/static/*`) are cached by browsers for a year
    (`WebFiles` in `api/app/main.py`), and the front page and app shell are revalidated on every
    visit, so a deploy shows at once; PageSpeed had flagged 149 KB re-downloaded on each visit.
  - The two sample images on the front page are lossless WebP (110 KB and 55 KB PNG down to
    27 KB and 20 KB), and the large one is fetched first (`fetchpriority="high"`).
  - `fractions_easy` no longer says "of which 1 are shaded": the step reads "Shaded: 1 of the 6
    equal parts." Saved copies of that question show "Not verified" until swapped.
  - Shorts: the worked bar model stays hidden until every step is shown (it labelled
    "1 unit = $9" before the step that works it out), and part answers read "Answer (a): …".
  - Runbooks: `-createdb` on GoatCounter's first `db create` (ANALYTICS.md), and the certificate
    alert's `--comparison less_than` plus the verified-team-member rule for alert emails
    (DROPLET.md).

- **Maths in the editor in production.** The editor typesets its embedded questions with a
  script it fetches from `/render/katex.js` and runs inline, and the Content-Security-Policy
  allowed only the print HTML's own inline scripts, so on examsmith.app every formula in the
  editor (MCQ fraction options, for one) showed as LaTeX source while the preview and the PDF
  were fine. The policy now allows that script by its hash too (`api/app/csp.py`, tested in
  `tests/test_csp.py`).
  The browser check now covers it too (EXA-188): `tests/e2e/csp.spec.js` opens a generated
  Booklet A with a fraction option in the editor on the production-shaped server (the SPA built
  with `VITE_API=` and served by the API, one origin, the real policy), and fails unless KaTeX
  typesets the option and no frame reports a CSP violation. The earlier spec never reached the
  editor's own KaTeX, which is how the bug got past it.

### Added

- **Eight more P5 questions in Ratio, Percentage, Fractions and Data** (EXA-228, slice W3 of
  `docs/planning/editor/WORKSHEETS-SHAPING.md`), so a P5 worksheet on those topics repeats
  less. On no ladder:
  - `ratio_simplify` (easy, 1 mark): a ratio in its simplest form, of two or three counts, of a
    part to the rest ("30 pens, 12 are blue and the rest are red"), or of two measures in mixed
    units (2 ℓ 700 mℓ : 300 mℓ). The answer is a `ratio`, so `mcq` now converts a ratio answer
    too: the solver's wrong ratios (reversed, the whole used for a part, a unit change missed),
    never one equal to the answer, in a seeded order.
  - `ratio_share` (medium, 2 marks): three people share money in a ratio; one person's share
    or how much more one gets than another, with the bar model in the key. Overlaps
    `ratio_medium`.
  - `percentage_of` (easy, 1 mark): a percentage of a quantity, or what percentage one is of
    another. Overlaps `percentage_easy` and `percentage_nearest`.
  - `percentage_discount` (medium, 2 marks): the sale price, the discount as a percentage, or
    the price after a discount and 9% GST. Overlaps `percentage_medium`.
  - `percentage_interest` (medium, 2 marks): a year's interest on a deposit, the amount after a
    year, or the rate.
  - `fractions_remainder` (medium, 2 marks): a fraction spent, then a fraction of the rest;
    what is left, the second amount, or the money at first. Overlaps `fractions_medium`,
    `fraction_remainder_structured` and `percentage_remainder` (the same stories in percent).
  - `bar_graph_compare` (Statistics (Charts), medium, 2 marks): from a bar graph, the total of
    two or three bars, the difference between the most and the least, or one bar as a fraction
    or percentage of the whole. Overlaps `statistics_chart_easy`.
  - `table_complete` (Statistics (Tables), easy, 1 mark): the missing number in a table with a
    Total column or row.

  Every one has a `distractors` hook of named slips, balanced about the answer (the per-form
  position test; `ratio_simplify`'s options print in a seeded order). Invariant tests deal the money out in rounds, work in
  cents, use the units method and try every amount at first, read the bars off the drawn SVG
  and fill the table's gap by search
  (`tests/test_invariants_{ratio_p5,percentage_p5,fractions_remainder,data_p5}.py`). In exam
  sets (seeds 0–59) a P5 set's distance from its topic targets went 4.17 → 4.08 (Tables 1.35 →
  1.60 against 1.48, Ratio 2.85 → 3.02 against 2.61), its repeated blueprints 7.85 → 7.88; a P6
  set's distance 3.12 → 2.40 (Ratio 2.00 → 2.23 against 2.27, Tables 1.00 → 1.27 against
  1.28), repeats 4.37 → 4.62. A standard P5 worksheet repeats a blueprint at most 3 times in
  Ratio, Percentage and Fractions (6 before) and 4 in Tables (6). The front page now says 132
  kinds of question.

- **P5 Volume, Area & Perimeter and Measurement questions** (EXA-228, batch W3b). Eight P5
  blueprints on no ladder, so a P5 topic worksheet repeats far less (a 12-question Volume sheet
  had one blueprint up to 11 times, now 4; Area & Perimeter and Measurement 6 → 3):
  - `volume_cuboid_edge` (2 marks): a cuboid's missing edge from its volume and two edges; the
    solid is drawn with the edge marked "?".
  - `volume_liquid` (2 marks): the litres of water in a tank filled to a height, or a fraction
    full (1 ℓ = 1000 cm³); the water drawn at its level.
  - `volume_pour` (3 marks): the water level in a tank after a full container is poured in, or
    after some litres are added; two figures, the new level "?" (`overlaps` volume_hard,
    volume_structured and tap_tank_structured).
  - `triangle_area` (1 mark): a right, acute or obtuse triangle (the height outside it) with a
    slanted side given as the trap, drawn to scale.
  - `shaded_area` (3 marks): a rectangle or square with corner triangles cut off; the shaded
    triangle, or the unshaded part.
  - `rectangle_missing_side` (2 marks): a breadth from the perimeter, a square's perimeter from
    its area (or of a rectangle made of 2–4 such squares), or a side or perimeter from a shape of
    the same perimeter or area (`overlaps` geometry_area_perimeter).
  - `measurement_compound` (2 marks): times, more-than and sharing with kg and g, ℓ and mℓ, m and
    cm, km and m, answered in two units (`overlaps` measure_left_mixed).
  - `measurement_to_decimal` (1 mark): "Express 3 kg 45 g in kg." (P5 Decimals), in place of the
    24-hour clock, which is P3–P4. Its multiple-choice options go to three places, which a
    solver now opts into with `mcq_three_places`.

  Exam sets, seeds 0–59, against main with the Ratio/Percentage batch above: P5 distance from
  the topic targets 4.08 → 3.14 and repeats per set 7.9 → 6.9 (Volume 2.03 → 2.22 against 2.27,
  Area & Perimeter 2.00 → 2.25 against 2.27); P6 distance 2.40 → 2.29, repeats 4.6 → 3.8. The
  front page now says 140 kinds of question. With the new 3-mark stand-ins a P5 Paper 2 Section
  B can take 5 multi-part questions and 9 stand-ins of 3 marks (EXA-217's order: no stand-in
  under 3 marks first); when the paper's other sections take the stand-ins that plan counted,
  `generate_paper` falls back to a multi-part question of every topic and one 2-mark stand-in,
  as before. Seeds 1–200: 61 papers take the first, 139 the fallback (more 3-mark P5 questions
  would raise the first). Invariants in
  `tests/test_invariants_{volume,area,measure}_p5.py` measure each answer off the drawn figure
  or rework it from the printed text.
- **Topic worksheets, engine and API** (EXA-226, slice W1 of
  `docs/planning/editor/WORKSHEETS-SHAPING.md`). `engine/exam_engine/worksheet.py` makes a
  practice sheet on one topic at P5 or P6: 8, 12 or 16 questions, easy to hard by rung (about a
  third per rung), then up to two multi-part questions of the sheet's level on a standard or
  long sheet. A blueprint may repeat, never with the same numbers, and every blueprint of a rung
  is used before one repeats; no multiple choice unless a rung has nothing else. The sheet has
  no cover; its header has Name, Class and Date and prints "Score: ____ / N" (also in the Word
  export), and its key is worked solutions. Document schema 1.19.0 adds
  `settings.worksheet = {level, topic}`, which makes swap and regenerate keep to the topic:
  "another like this" is any blueprint of the same topic and rung, the same one included with
  new numbers; "write my own" remembers the rung and kind for when it is filled again; "another
  topic" is refused; a bank question fits when it is on the topic and multi-part exactly where
  the position is, whatever its marks. API: `GET /worksheets/topics?level=` and
  `POST /documents/worksheet`. Nets count as Solids. The editor writes schema 1.19.0; the
  worksheet wizard is W2.
- **More 1-mark questions in Fractions, Charts and Angles** (EXA-220). Seven blueprints on no
  ladder, each answered as a number or a fraction, so they fill Booklet A's multiple-choice
  slots and Booklet B's 1-mark short answers alike:
  - `fractions_of_set` (P5): "There are 36 marbles in a bag. 5/9 of them are red. How many red
    marbles are there?"
  - `fractions_equivalent` (P5): the missing number in 3/4 = ?/20, 3/4 = 15/? or 2 3/4 = ?/4.
  - `fractions_compute` (P5): one operation, 2/5 + 3/20, 7/16 − 1/4 (related denominators) or
    1/6 × 4/7, "Give your answer in its simplest form."; the answer a proper fraction.
  - `fractions_divide` (P6): 2/3 ÷ 3, or 1/2 ÷ 7/8, in its simplest form.
  - `line_graph_read` (P5, Statistics (Charts)): the change between two points of a line graph
    (a plant's height, a puppy's mass, water in a tank, a burning candle), with its unit;
    overlaps `tank_graph` and `tank_graph_structured`.
  - `geometry_angle_right` (P5): ∠AOC is a right angle and ∠AOB is given, or E is on DC of a
    rectangle and ∠ABE is given: find the rest of the right angle.
  - `geometry_angle_quadrilateral` (P5): ∠DAB of a parallelogram, rhombus or trapezium is
    given: find the angle next to it or (parallelogram, rhombus) the opposite one.

  Both angle figures are drawn to scale. Every one has a `distractors` hook of named slips
  (the ones that are not, one part only, the tops and bottoms added, multiplied instead of
  dividing, a straight line used for a right angle, a borrowed ten), balanced about the answer
  so its place in the options tells nothing within each question form (a new per-form test), and
  an angle option is never a reflex angle. A wrong fraction option is never a fraction the
  question prints (a new optional solver hook, `mcq_printed`) and one over 1 prints as a mixed
  number (`mcq_mixed = True`), as PSLE options do; other blueprints' options are unchanged.
  Invariant tests deal the set into equal groups, try every number for the "?", apply the
  textbook formulas on integers, read the line graph's points off the drawn SVG, and measure
  every stated fact and the asked angle off the figure
  (`tests/test_invariants_{fractions_one_mark,line_graph,geometry_angle_one_mark}.py`). In
  exam sets (seeds 0–59) a P5 set's distance from its topic targets went 6.45 → 4.17 and its
  repeated blueprints 10.3 → 7.9 a set (Measurement 3.75 → 3.37 against 3.18); a P6 set's
  distance 5.78 → 3.12 and repeats 5.3 → 4.4. The front page now says 124 kinds of question.
- **"Which chart matches" and "which is the top view" picture MCQs** (EXA-199). Three 1-mark
  Booklet A blueprints that ask multiple choice themselves, with pictures as options, on no
  ladder: `chart_match_bar` (P5, Statistics (Charts): "The table shows …", a table of four
  numbers, then "Which bar graph shows the information in the table?" over four bar graphs),
  `chart_match_pie` (P6: the same with four pie charts, sectors named only) and
  `cubes_top_view` (P6, Solids: a drawn solid with empty places, at the front, the back or
  between, and four top-view pictures). The wrong charts are real slips: two bars or sectors
  swapped, a bar one gridline too high or too low, a sector one share too big at another's
  expense; the four options are the table with two slips in every combination, so each chart
  is one slip from two others and no chart is the odd one out. The bar graphs' contexts (eggs,
  pets, visitors, fruit) differ from `statistics_chart_easy`'s, so a paper never has two bar
  graphs of the same thing. The wrong top views are the top view flipped left to right plus
  the front and back views or the right and left side views (a sixth of questions each; the
  solid's front row is then full, so the top view stands on a full bottom row as they do), or
  the top view with one square too many or missing and its flip (two thirds); every picture
  differs from the other three by as many squares in all. A new test
  (`tests/test_picture_options_fairness.py`) reads the options back from their SVGs and holds
  the answer's place to 15–35% and every test-wise guess to at most 32% (measured 22–29%: the
  odd one out, the option most or least like the rest, the bar most options agree on, the
  biggest or smallest total, the most or fewest squares, a full top or bottom row, squares
  hanging from the top or standing on the bottom). A single-part blueprint's stem may now take
  the solver's words (`{sentence}`), so the sentence prints before the table. Charts drawn as
  picture options (`render_svg(..., option=True)`, used by the paper's option grid, the Word
  export and `POST /render/diagram` with `option`, which the editor's options send) are drawn
  small when they have one series and at most four categories, or are pies of names only,
  sized from their labels and title; every other chart is drawn as before. `cubes_top_view`
  overlaps `cubes_view`, so no paper has both. A P5 Booklet A has 1.18 Statistics (Charts)
  questions on average (was 1.00); other topic counts are unchanged. Invariant tests read the
  bar heights, sector angles and squares off each option's SVG
  (`tests/test_invariants_chart_match.py`, `check_top_view` in
  `tests/test_invariants_solids.py`). The front page now says 109 kinds of question.
- **Questions that read like real papers: stated answer formats, mixed units, bigger numbers**
  (EXA-198, part 1). Five new blueprints, none on a ladder and none changing an existing one, so
  goldens and saved papers are untouched:
  - `decimals_rounding` (P5, 1 mark): "Round 13.798 to 2 decimal places." (or to 1 decimal
    place, or the nearest whole number); overlaps `whole_numbers_rounding`.
  - `percentage_nearest` (P6, 2 marks): "368 of the 1245 pupils ... What percentage ...? Give
    your answer to the nearest percent."
  - `speed_1dp` (P6, 2 marks): "Ravi cycled 64 km in 2 h 45 min. Find Ravi's average speed in
    km/h, correct to 1 decimal place."; overlaps `speed_minutes`.
  - `average_mixed` (P5, 2 marks): "Four parcels weigh 2 kg 15 g, 1 kg 355 g, ... Find their
    average mass in g." (lengths in m and cm, volumes in ℓ and mℓ too); overlaps `average_easy`.
  - `whole_numbers_large` (P5, 2 marks): "A stadium has 13 910 seats for a match. 5606 tickets
    were sold on Friday and 6597 tickets on Saturday. How many tickets were not sold?"

  The samplers draw only numbers that need rounding, rounding up about as often as down.
  `decimals_rounding`'s options keep a seeded order (`mcq_ascending = False`, as for the
  "which is greatest" questions): its real slips (cut off, rounded the wrong way, the digit made
  1 smaller to round down, 3.96 to 3.0 without carrying, another place, not rounded) lie mostly
  on one side of the answer, and ascending order would need a generic near miss to move it.
  `speed_1dp` drivers are grown-ups (Mr Lim, Mrs Tan). Each
  solver names its slips for multiple choice: rounded the wrong way, rounded one digit at a time,
  to another place, 2 h 45 min taken as 2.45 h, divided by one too many, no regrouping. Rounding
  is the exact `blueprints.base.round_half_up`; `tests/test_invariants_realism.py` re-derives every
  answer from the printed numbers with `decimal`'s `ROUND_HALF_UP`.

  An answer's `dp` now prints exactly that many places on the paper, the key, multiple-choice
  options and converted copies (`12.0 km/h`, `13.80`; `units.printed_number`), and on the
  Classic page's question cards (`fmtAnswer` in `web/src/lib/format.ts`; the editor shows the
  engine's own markup). Until now only money honoured it. The cm / cm² measures of
  `format_measure` (circles, area) store `dp: 2` meaning "at most 2 places" and print as before;
  every golden and 15 seeds of every blueprint render byte for byte as before. A multiple-choice
  slip with more places than asked prints them all (18.46), and a whole one prints without
  ".0"; a percentage question's options never pass 100% (a solver's `mcq_max`). The Classic
  page now prints a percentage as `30%`, as the paper does (it showed `30 %`). The front
  page now says 114 kinds of question.
- **Answers in two units: "Give your answer in h and min"** (EXA-198 part 2). A new `compound`
  answer (canonical schema 1.19.0) holds a measurement in two units, larger first: h and min,
  kg and g, km and m, ℓ and mℓ, m and cm. The load gate keeps the smaller part below its base
  and the larger at least 1 (45 min stays a quantity in min, never "0 h 45 min"). It prints as
  `2 h 35 min` in the keys, the Word export, the free-form copy and the editor, and the student
  paper's Ans: line has two blanks, `Ans: ____ h ____ min`, unless the block sets its own unit.
  It converts to multiple choice on its total in the smaller unit, the options printed back in
  the two units in ascending order, with slips such as 1 h taken as 100 min, 2.58 h read as
  2 h 58 min, the carry or the borrow left out; each blueprint draws only questions with two
  slips either side of the answer, so the answer is option (1), (2), (3) or (4) each 15-35% of
  the time (tested over 1000 seeds). Three blueprints use it, on no ladder, each 2
  marks with an invariant test that reads the numbers off the printed question:
  `speed_hmin` (P6 Speed, the time of a journey; overlaps `speed_minutes` and `speed_1dp`),
  `time_add_hmin` (P5 Time, durations added or subtracted with carrying) and `measure_left_mixed` (P5
  Measurement, what is left in kg and g, ℓ and mℓ, or km and m). Every existing question,
  key, multiple-choice copy and free-form copy is byte-identical. A P5 set now has about 3.8
  Measurement questions (was 2.0; its P5 target is 3.2) and a P6 set about 3.0 (was 2.0; the
  real sets have 2.8). The P5 excess is Booklet A's overflow: by the time its 1-mark slots are
  filled every topic with a 1-mark blueprint left is at its cap, and Measurement is the one a
  question puts least over its target. Every topic but Measurement moved towards its target.
  The front page now says 117 kinds of question.
- **An exam set prefers blueprints its other papers haven't used** (EXA-219). Only topic counts
  carried across a set (EXA-153), so the same blueprint often came back in another paper of it.
  Each paper is now also told the blueprints of the set's papers made before it
  (`generate_paper(..., set_blueprints)`, `generate_set`, the API's `set_blueprints` on
  `POST /documents/generate`, the New wizard; the report lists the paper's `blueprints`). Once
  a slot's rung and topic are chosen, a blueprint unused in the set comes first; it is a
  preference after the topic order, not a rule, so a repeat never costs a placeholder, a rung
  or a topic, and an absent field changes nothing. Over 60 sets, blueprints in more than one
  paper: P5 8.58 a set to 8.37, P6 6.08 to 5.22; topic distances (10.57 and 7.82), placeholders
  (0) and time (about 6 s for 60 sets) are unchanged. Every repeat left is forced by the topic
  choice: that topic has no other blueprint for the slot's marks at the rung it needs (P5
  Statistics (Charts) has only `statistics_chart_easy`; `grid_area`, `geometry_angle_opposite`,
  `percentage_remainder` and `whole_numbers_medium` are each the only 2-mark medium rung of
  their topic), so fewer repeats need more blueprints. Swap and regenerate are unchanged: they
  act on one paper. A set's Paper 2 is as before; its Booklets may differ for the same seed.
- **A P6 Paper 2 has the multi-part pattern question, and Section B fills exactly** (EXA-217).
  The generator chose Section B's multi-part questions topic by topic while they fit, which
  could leave a 1-mark hole no stand-in fills; that is why `pattern_structured` stayed P5. It
  now chooses them together (`paper._exact_choice`, a dynamic programme over the topics, not a
  search over subsets): still one a topic, the overlaps rule and the topic order kept, so that
  the unused stand-ins make up the rest exactly, the section has its real 12 questions, no
  stand-in is under 3 marks (real Section Bs have none) and at least 9 are multi-part (a floor,
  not a maximum, so a 5-mark Ratio or Money question can come in). A blueprint's YAML may now
  widen the papers that use it (`paper_levels`), and `pattern_structured` lists P5 and P6; a
  bank question from a blueprint goes only where the generator would put it. Over seeds 1–100
  a P6 Section B has 9 multi-part questions and 3 stand-ins (66%) or 10 and 2 (34%), stand-ins
  3+3+3, 3+3 or 3+3+4 (was 9 and 3 every time, 48% with a 2-mark stand-in); still 17
  questions, and every P6 multi-part blueprint appears (`ratio_structured` least, in 23% of
  papers). P5 is unchanged at 6 and 8 (19 questions), though a seed now gives a different
  paper. Topic balance and generation time are unchanged (60 P6 sets in about 6 s).

- **Seven more 1-mark Booklet A questions** (EXA-196), all P5 and on no difficulty ladder:
  `whole_numbers_numerals` (numerals ↔ words, with the zero slips as wrong options),
  `whole_numbers_place_value` and `decimals_place_value` (the value of a digit, or the digit in a
  place; the hundreds digit tempts for the hundredths), `decimals_number_line` (what number
  arrow P points to; divisions of 0.01 to 0.25), `fractions_number_line` (which lettered arrow
  marks a mixed number, often in eighths for a quarter), `bus_timetable` (a printed timetable:
  how long a journey takes, or the latest bus to arrive by a time, on the 12-hour clock) and
  `measurement_order` (arrange 1.2 kg, 1050 g, 1¼ kg and 1 kg 25 g; also km/m and ℓ/mℓ). All but
  `decimals_number_line` ask multiple choice themselves, so they go only in multiple-choice
  slots; numerals print with a space between groups of three (306 040). The numeral and
  timetable options are chosen so the answer sits in each place about a quarter of the time,
  for each kind of timetable question too; no numeral option is the lone one a single group of
  digits from all the others, and the answer is never alone nearest the others; the ordering
  options are real slips, never the reverse order. The number line is
  the question, so a saved copy whose figure differs from the engine's loses its verified
  claim, and `set-cosmetic` now also renames the people in a blueprint that asks multiple
  choice itself (its options are re-derived). Each has an invariant test that reads the
  printed words, digits, table or the drawn number line. `measurement_order` overlaps
  `measurement_conversion` and `fractions_number_line` overlaps `fractions_compare`, so no paper
  has both of either pair. The front page now says 106 kinds of question.
- **Algebra answered in terms of a letter** (EXA-197). Four P6 Algebra blueprints, on no
  ladder, whose answer is an `expression` in one letter (`n + 5`, `$(7p + 15)`,
  `(4n + 10) cm`): `algebra_in_terms` (1 mark: someone has d more, d fewer or d times as many
  things, years or dollars), `algebra_simplify` (1 mark: collect like terms, `3y + 7 - y + 2`),
  `algebra_terms_story` (2 marks: the cost of two kinds of items, the sum of consecutive whole or
  even numbers, a box after some are taken out and some put in, a father's age in some years)
  and `algebra_terms_figure` (2 marks: the perimeter or area of a rectangle, or the perimeter of
  an isosceles triangle, with sides in terms of the letter, figure drawn). Multiple choice now
  converts an answer in terms of a letter (`mcq.to_mcq`): a 2 × 2 grid of two letter parts and two
  numbers from the solver's slips, like the π options, so the option sharing the most parts with
  the others is right only by chance, and the seed picks which side of the answer each wrong part
  lies, so "the smallest of both" is no rule either; listed in a seeded order. The option wrong
  in both parts has the solver's own reason for it, or two reasons that each name only their own
  part's change (`mcq_slips_per_part`), never two that contradict each other. The invariant
  test replays each printed story at several values of the letter. Goldens await the owner's
  check.
- **Single-part money questions** (EXA-218). Four blueprints on a new Money ladder, so a
  generated exam set has about as many money questions as a real one (P6 set: 1.0 → 3.2 a set,
  real 3.0): `money_coins` (P5, 1 mark: coins making an amount, or how many 20-cent coins make
  $3.60), `money_change` (P5, 2 marks: change from a note after buying several of one item),
  `money_unit_price` (P5, 2 marks: how much is saved by buying a number of items in the
  cheaper of two pack sizes) and `money_least_cost` (P6, 3 marks: the least cost of exactly N
  items in two pack sizes, where the cheaper pack alone cannot make N). Money prints as plain
  text; every rung has a `distractors` hook for multiple choice. The invariant test re-derives
  each answer from the printed numbers (coin values added, change plus spending is the note,
  the saving on one times the number, every way of buying exactly N tried). `money_change`
  overlaps `decimals_hard` (both ask what is left of a note after buying), so no paper has
  both. A teacher's item swap that doesn't suit the price ("T-shirts at $4.80 each") is
  refused with a sentence (a solver's optional `cosmetic_problem` hook). The front page now
  says 95 kinds of question.
- **Excess and shortage, and a transfer with a constant total** (EXA-195). Two P5 Paper 2
  Section B heuristics, 3 = 1 + 2 marks each, in `solvers/heuristics.py`:
  `excess_shortage_structured` (Whole Numbers: items shared at two rates per pupil, left over
  or too few each time, in three variants; (a) how many more are needed for the larger share
  than the smaller, (b) how many items) and `transfer_structured` (Ratio: one person's lead turns
  round after giving some away; (a) how many were given, (b) from the ratio at the end, how many
  the giver had at first). Distinct from `ratio_structured` (P6: total from a difference, then a
  transfer to a new ratio). Invariants in `tests/test_invariants_heuristics.py` read the printed
  stem and try every class size / hand over one at a time; goldens await the hand check. A P5
  Paper 2's Section B now has 6 multi-part questions and 8 stand-ins (was 4 and 10). A blueprint
  may list `overlaps` (blueprints asking the same problem, read both ways); generating,
  swapping and regenerating never put both in one paper, so the new one never shares a paper
  with `whole_numbers_hard` (`paper.overlapping`, checked in the paper and swap invariants).
- **Upload text for every short.** `make_short.py` writes a `.txt` beside each video with a
  YouTube Shorts title (never the answer) and a description with the question, the link and
  hashtags (`shorts_plan.upload_text`).
- **Pattern questions: sticks, dots and lines, tiles** (EXA-194). A new `pattern` figure
  (canonical schema 1.18.0) draws Figures 1 to 3 (or 4) of a growing pattern side by side, each
  labelled below: matchsticks making squares or triangles, dots joined by lines, square tiles
  (grey round white). Five blueprints on the new Patterns topic: `pattern_figure` (P5, 1 mark,
  the next few figures), `pattern_general` (P5, 2 marks, a far figure), `pattern_reverse` (P6,
  2 marks, which figure has a given number), and for Paper 2 Section B `pattern_structured`
  (P5, 4 marks: a table to complete, a far figure, which figure uses N sticks) and
  `pattern_tiles_structured` (P5, 4 marks: grey tiles in a far figure, then the white tiles in
  the figure with G grey ones). The single-part ones go into multiple-choice slots with named
  slips. The invariant test counts each drawn figure off the SVG and rebuilds the figures its
  own way. The two multi-part ones are P5 for now: the P6 multi-part pool is exactly a
  Section B's 45 marks, and the generator's greedy pick would sometimes leave a 1-mark hole.
- **The Examsmith logo ("Paper Anvil": a ticked paper on an anvil, on the verify-green tile)**
  replaces the plain tick in the app header, the sign-in card, the front page and the favicon
  (SVG, a 32 px PNG fallback and an opaque 180 px Apple touch icon). The app draws it from one
  component, `web/src/lib/BrandMark.svelte`, coloured by the `--verify` and `--on-accent`
  tokens; the designer's files are kept in `docs/brand/`.

- **The front page speaks to teachers and tutors, with a Request an invite form.** New
  headline and copy for the people who set papers (a short section for parents), the
  `mailto:` link replaced by a form (email and teacher / tutor / parent) in the hero and at
  the end, posting to `/access-requests` (JSON with JavaScript; a plain form post otherwise,
  whose outcome the server writes into the page), a sticky button on phones while no form is
  on screen, the answer-key page alone as the sample on phones, a FAQ on a different paper per
  student, and `robots.txt` / `sitemap.xml`. The privacy notice lists invite requests.
- **Page-view counts for the front page** (EXA-208). A self-hosted, cookieless GoatCounter in
  the stack (`goatcounter` service, ~20–30 MB idle, capped at 96 MB) counts visits to `/` and clicks on Request
  access and Sign in. Caddy serves its script and endpoint same-origin (`/count.js`, `/count`),
  so the CSP is unchanged; the dashboard is at `STATS_HOST`. Only production builds on a real
  host load the script (`web/src/landing/analytics.ts`). The privacy notice describes it.
  Set-up: `docs/deploy/ANALYTICS.md`.

### Changed

- **`geometry_figure` in its own module** (EXA-222, internal). Its check and renderer moved from
  `diagram.py` to `geometry_figure.py`; every rendered figure, worksheet and key is byte-identical.
- **Internal: one inline-rename helper (EXA-223).** A paper row and a folder heading on "Your papers" share `web/src/lib/editor/inlineRename.svelte.ts`; no change in behaviour.
- **Shared solver formatting helpers** (EXA-221, internal). Money and mixed-number helpers live in
  `blueprints/solvers/_format.py`, `math.lcm` and `pi_value` replace local copies, and dead code
  is gone; every generated question is byte-identical.
- **Generated papers follow the real papers' topic mix (EXA-200, #297).** Topics used to be spread
  evenly, so a P6 set gave Speed, Rate and Average about 2.4 questions each and Fractions and
  Angles only 2–2.5. Each topic now has a weight, its mean in four real P6 sets
  (`paper.REAL_TOPIC_MEANS`; a topic not in the table, such as a new one, weighs 1.5), and a
  slot takes the topic most under its share (Sainte-Laguë), each topic starting from a seeded
  point per paper so a lone Booklet A still has a table, net or solids question in a fair share
  of papers. In an exam set a topic is full at its target rounded (`paper.set_topic_cap`, was 3
  for every topic), ranked below the rung rule. A paper takes one multi-part question a topic
  while a stand-in or another topic fits (a P6 Section B: 9 multi-part and 3 stand-ins, was
  11 and none), and "Regenerate unlocked" and swaps choose the same way. Over 60 seeds a P6
  set's total distance from the real means fell from 16.4 to 9.6 questions (worst topic over:
  1.3 to 0.7); P5 from 19.9 to 15.4. Tested by `tests/test_topic_balance.py`.

- **Backups go to Cloudflare R2 instead of DigitalOcean Spaces** (free at this size). The
  backup job's settings are now `BACKUP_BUCKET`, `BACKUP_S3_ENDPOINT`,
  `BACKUP_S3_ACCESS_KEY_ID` and `BACKUP_S3_SECRET_ACCESS_KEY`; rclone's remote is `store:`
  (provider Cloudflare, region `auto`, no bucket check, since the token is scoped to one
  bucket). `docs/deploy/BACKUPS.md` covers the bucket, its 14-day lifecycle rule and the
  token, and the privacy notice says where the backups are kept (updated 8 December 2026).
- **A front page at examsmith.app.** `/` is now a public page: what Examsmith does, a generated
  question beside its answer key, why the key is right, the three steps, the topics covered and
  common questions, with one action, Request access (an email to `EXAM_CONTACT_EMAIL`, filled in
  by the server). The app moved to `/app/`, so production's `EXAM_WEB_URL` ends in `/app`; the
  CORS default uses only its origin. The page is a second Vite entry (`web/landing.html`) on the
  app's fonts and tokens, now in `fonts.css` and `tokens.css`; its only script sends an old
  `/#/…` link on to `/app/#/…`. The production gate refuses an `EXAM_WEB_URL` that doesn't end
  in `/app` when the build has the front page, and the privacy and terms pages link to the app.
  The old `site/` page is gone.
- **Ready for a private repository.** CI runs on pull requests only (main is strict, so the
  merge commit's run repeated the PR's), the Python tests run in parallel (`pytest-xdist`,
  `-n auto`), the Postgres pass runs only the API modules instead of the whole suite again,
  superseded e2e runs are cancelled, and docs-only PRs skip the image build. A small
  `cache.yml` keeps main's uv and npm caches warm when a lockfile changes. The GitHub Pages
  workflow is gone. The droplet clones with a read-only deploy key and pulls the image after a
  `read:packages` login (DROPLET.md step 8); cloud-init no longer clones. The README states the
  code is proprietary.
- **README for Examsmith.** It leads with what the product does, shows a generated question
  and its answer key (`docs/img/sample-paper-and-key.png`, made by the engine), and keeps only
  the user quick start and CLI examples. The development setup, checks and pull request rules
  moved to a new `CONTRIBUTING.md`. The GitHub description now reads "Generate exam papers and
  answer keys that are ready for printing."
- **Python dependencies (Dependabot #272, #273, #274, in one lock).** FastAPI 0.165.0
  (Starlette 1.10.0), Pydantic 2.14.4, Playwright 1.65.2 (a newer Chromium headless shell: run
  `uv run playwright install chromium` after syncing), pypdf 7.1.1 (tests only), Hypothesis
  6.170.17, ruff 0.17.6 and the PyYAML type stubs. No code changes were needed.
- **jsdom 31 for the web unit tests (Dependabot #270).** jsdom 31 rounds CSS pixel values,
  supports adopted stylesheets, and fires no `load` event for an iframe's `srcdoc`. The tests
  now allow the first two, and `web/src/setupTests.ts` fires `load` after `srcdoc` is set, as a
  browser does, so the answer key view's tests see their frame draw. No app code changed.
- **The product is called Examsmith** (domain `examsmith.app`). The app header, the sign-in
  page, the tab title, the landing page and the privacy and terms pages say Examsmith instead of
  "Exam papers"; the sign-in guide names the Google and GitHub apps the same.

### Added

- **Access requests from the front page.** `POST /access-requests` (no sign-in) takes an email
  and a role (teacher, tutor, parent or other) as JSON (201, or 422 with a sentence) or as a
  plain form (a 303 back to `/?requested=1#request`, `?request_error=1` or
  `?request_error=rate`). Five requests per client address per 10 minutes; a filled-in
  `website` honeypot is answered as a success and kept nowhere; a repeat from the same address
  updates its row. The site's owners, the verified addresses in the new `EXAM_ADMIN_EMAILS`,
  see the list at `#/requests` (Access requests in the account menu; `/auth/me` now says
  `is_owner`) and can delete a row; to anyone else `GET` / `DELETE /access-requests` are a 404.
  Stored in SQLite or Postgres like every store (`api/app/access_requests.py`, tests in
  `tests/test_api_access_requests.py` and `web/src/lib/RequestsPage.test.ts`).
- **Question of the day shorts** (EXA-209). `marketing/shorts/make_short.py` turns one generated
  question into a vertical video for YouTube Shorts, Instagram Reels and TikTok (1080 x 1920,
  H.264 + AAC, 20 to 45 s): a title card, the question with its figure, a five-second "Pause and
  try it" countdown, the worked steps one at a time, the boxed answer and an end card pointing to
  examsmith.app. The question and steps are the engine's own print markup, screenshotted with
  Playwright, so the maths matches the PDFs; captions are burned in. Deterministic for a
  blueprint and seed; `--batch N` picks varied blueprints and seeds for a week of posts. Videos go
  to the gitignored `marketing/shorts/out/`.

- **A 1 GB droplet to start, created with doctl (EXA-184).** `deploy/provision.sh` makes the
  production droplet (Basic 1 GB, Singapore, Ubuntu 24.04) and its cloud firewall with `doctl`,
  and `deploy/cloud-init.yaml` prepares it on first boot: the deploy user and SSH hardening,
  2 GB swap, automatic security updates, Docker with log rotation and a checkout of the repo.
  The Compose stack now fits 1 GB: one PDF render at a time (`EXAM_EXPORT_CONCURRENCY=1`; one
  render peaks at ~370 MB), app 768 MB, Postgres 256 MB. The limits come from `.env`, and
  `docs/deploy/DROPLET.md` says how to resize to 2 GB and raise them; the monitoring alerts can
  be made with doctl too.

- **One answer key for a whole exam set (EXA-168, UI redesign S10).** A folder that holds an exam
  set (one Booklet A, one Booklet B and one Paper 2) has **Download the set’s answer key** in its
  ⋯ menu on Your papers: one PDF with the school, level, subject and exam from the covers at the
  top once, then each paper under its heading ("Paper 1 Booklet A", "Paper 1 Booklet B",
  "Paper 2") in its own key style and options, numbered as the paper numbers it (Booklet B from
  16). Paper 1's booklets flow on; Paper 2 starts a new page; the page numbers run through the
  set. While the set is incomplete or holds a paper twice the item is greyed out and says why
  ("This folder has no Booklet B."). A paper named on its cover beats one whose title only looks
  like the part, and two equally likely papers are named. The three covers must agree on level,
  school, subject and exam, or the download says where they differ ("Booklet A is Primary 5 but
  Booklet B is Primary 6."). Empty generator placeholders are named, with **Download
  anyway**. The API is `POST /folders/{id}/key` (PDF, one export from the allowance) and
  `GET /folders/{id}/key/preview` (HTML).

- **P5 multi-part questions (EXA-117).** Three 4-mark Paper 2 Section B questions a P5 paper
  can use (every multi-part question before was P6): `tap_tank_structured` (Volume: how long a
  tap takes to fill an empty tank, then the water level after some minutes), `savings_structured`
  (Money: one saver's money after some weeks, then when two savers have the same amount) and
  `garden_path_structured` (Area & Perimeter: the area of a path round a garden, then the cost
  of fencing its outer edge), each 2 + 2 marks. A generated P5 Paper 2 now has no placeholder
  (it always left one 4-mark gap), so every paper template fills at P5 and P6. A paper takes
  multi-part questions of its own level only, so a P6 Paper 2 is unchanged.

- **Tank line graphs and pie charts in fractions or percentages (EXA-158, part 2).** Five new
  P6 Statistics (Charts) blueprints, on no ladder: `pie_fraction` (1 mark: the fraction of the
  unlabelled sector), `pie_percent_more` (2 marks: how much more was spent on one sector than
  another, from a percentage pie and the total), `pie_fraction_amount` (3 marks: one sector's
  amount gives the whole, then the unlabelled sector's share), `tank_graph` (2 marks: the water
  that flowed in between two times, or the rate in ℓ/min, read off a line graph of the volume
  in a tank) and the two-part `tank_graph_structured` for Paper 2 (the rate, then how many
  minutes until the tank of a given capacity is full; the graph prints after the shared
  stem, before (a), via a new blueprint option `figure_in_stem`). The `chart` figure (canonical schema
  1.17.0) gains a numeric time axis with vertical gridlines, each line given as its corners,
  and a fraction pie that prints each sector as a stacked fraction; the unit `l/min` prints as
  ℓ/min. The invariant tests read every answer back off the drawn SVG: the graph's corners from
  the gridlines and tick labels, the pie's shares from its arcs. The paper generator places all but `pie_fraction_amount`
  (3 marks): Paper 2 Section A takes 2-mark questions and Section B already has the tank
  question for the topic, so it is for adding by hand for now.

- **True / False / Not possible to tell tables (EXA-158).** A question can now ask the pupil to
  tick one box per statement, as real P5–P6 papers do: a new `tick_table` answer (canonical
  schema 1.16.0). The student paper prints the statements in a ruled table with an empty box
  under True, False and Not possible to tell; the full key and the school key print the same
  table with the ticks. A new P5 Average blueprint, `average_statements` (2 marks), gives three
  statements about containers whose average is known ("At least one of the jars P, Q and R
  contains 25 sweets or more"); "Not possible to tell" is ticked only when the facts allow it
  either way, and the key's working shows two fillings that disagree. The paper generator can
  place it in a 2-mark short-answer or structured slot, never as multiple choice; the editor
  shows it as it prints. A changed tick is refused like any changed answer; a changed statement only
  takes the verified claim away, like other changed wording (EXA-157).

- **Invite-only sign-in for the private trial (EXA-186).** `EXAM_ALLOWED_EMAILS` (addresses and
  `@domain` entries) closes sign-in to everyone else, with Google or GitHub: only a verified
  email on the list may sign in, nobody else gets an account, and taking an address off the
  list ends its sessions at once. The sign-in page says "This server is open to invited
  teachers only"; the Microsoft button is hidden while the list is set (Microsoft never verifies
  an email), and in production an entry without an `@` stops the server from starting. Empty =
  open to all (`api/app/allowlist.py`; `docs/deploy/SIGN-IN.md`).
- **Privacy notice and terms (EXA-185).** `/privacy` and `/terms` are plain pages anyone can
  read signed out (Google's consent screen links to them). The privacy notice covers what is
  kept and for how long (the sign-in profile, papers, folders, bank, images, settings, export
  times for 24 hours, the 30-day session and the two 10-minute sign-in cookies, error logs only),
  the Google user data and the Limited Use statement, that nothing is sold or used for adverts or
  training, where it lives (DigitalOcean in Singapore, backups deleted after 14 days; Google and
  GitHub largely in the US), how to download, correct or delete it, and the data protection
  officer. The terms cover fair use, the export allowance, no warranty and Singapore law. The
  image no longer writes a per-request access log (uvicorn `--no-access-log`), so the notice
  can promise no log of visits or addresses. The contact address comes from `EXAM_CONTACT_EMAIL`.
  The sign-in screen links both; the account menu has *Privacy and terms*
  (`api/app/routes_legal.py`).

- **Droplet runbook and launch checklist (EXA-181, EXA-182, EXA-183).**
  `docs/deploy/DROPLET.md` sets up the production server step by step, each with a check: the
  SGP1 droplet, a cloud firewall (22/80/443 only; Docker goes around `ufw`), a `deploy` user
  with root and password logins off, 2 GB swap, automatic security updates with reboots at
  03:30 SGT, Docker from its own repository with log rotation, the Google and GitHub sign-in
  apps, the first deploy, uptime and resource alerts on `/ready`, and the day-to-day commands
  (deploy, roll back, logs, hostname change). `docs/deploy/SIGN-IN.md` walks through the Google
  and GitHub sign-in apps click by click: what only the owner can do in each console, Google's
  Testing mode and test users for the private trial on sslip.io, the checks, the common errors,
  local-development apps, and the move to a real domain. ADR-0024 records the hosting decision and
  supersedes ADR-0022's Fly.io + Neon; `docs/LAUNCH.md` is rewritten for the droplet; `fly.toml`
  is removed.

- **The production image is published to GHCR (EXA-179).** A new `Image` workflow builds the
  Dockerfile on every pull request and prints Paper 2's student paper and key with the image's
  own browser (`deploy/image_smoke.py`), so a missing system library fails in CI, not on a
  teacher's first export. On main it pushes `ghcr.io/leejianrong/exam-paper-synthesis:latest`
  and `:sha-<commit>` from a separate job (pull requests keep a read-only token; main runs are
  never cancelled, so every merge's tag exists to roll back to). The image installs only
  Chromium's headless shell: 1.82 GB instead of 2.68 GB, with the same printed pages (all 21
  pages of the test papers render identically). uv in the image is pinned (0.13.9) instead of
  `latest`. The package is public, so the droplet pulls it without a login.

- **Nightly database backups to DigitalOcean Spaces (EXA-180).** A `backup` service in
  `deploy/compose.yaml` (`deploy/backup/`: Alpine with the Postgres 17 client and rclone 1.71,
  128 MB) runs `pg_dump -Fc` every day at 03:00 Singapore time (`BACKUP_TIME`) and uploads it
  as `exam-<UTC timestamp>.dump` to the bucket in `SPACES_BUCKET`. A dump is uploaded only when
  every byte of it reads back (`pg_restore -f /dev/null`) and the database has tables; any
  failed step exits non-zero and logs `backup FAILED`. Every night, whether or not the dump
  worked, the job deletes every object in the backup folder older than 14 days (safety dumps
  too), as the privacy notice promises; a 14-day Spaces lifecycle rule is the backstop and
  bucket versioning stays off. Back up now with `docker compose exec backup exam-backup now`.
  `deploy/restore.sh` restores the newest or a named dump: it asks first, stops the app and the
  backup job, uploads a `pre-restore-…` safety dump, loads the dump into a scratch database and
  swaps it in only once it has loaded, then starts both again. `docs/deploy/BACKUPS.md` covers
  setup, daily checks and the restore drill. Bucket keys reach the container only as
  environment variables.

- **Production stack for a droplet (EXA-178).** `deploy/compose.yaml` runs the app image
  behind Caddy (automatic Let's Encrypt TLS, http → https, compression) with Postgres 17 on a
  named volume. Only Caddy publishes ports. Memory is budgeted for a 2 GB droplet (app 1.2 GB
  with a 512 MB `/dev/shm` for Chromium, Postgres 384 MB tuned for 25 connections, Caddy
  128 MB). `deploy/.env.example` lists every value the production gate needs; the sign-in
  limits see the visitor's address through Caddy's `X-Forwarded-For`. `.dockerignore` keeps
  `.env` files out of the image. The production image builds again: Playwright's bundled node
  needs `libatomic1`, which the slim base image lacks (the build had been failing unnoticed,
  since no CI job builds the image yet; EXA-179 adds one).

- **Export to Word (EXA-90).** The Export menu has **Student paper (Word)** and **Answer key
  (Word)**: an editable .docx to change in Word. It keeps the paper's structure: the cover (its
  fields and the examiner's table as Word tables), section headers with their marks sentence
  and instructions, numbered questions with [n] at the right, lettered parts with their own
  marks, shared stems with their lead line (kept with their first question; repeated in the
  worked key when it shows the questions), MCQ options one to a line, data tables as real tables, working space and the
  `Ans:` line with its unit, page breaks (the cover, blank pages, each structured question),
  and the key: the school key as tables with an answer grid for Booklet A, or the worked key.
  Figures are the engine's own, rasterised by the PDF export's Chromium at their print size;
  uploaded images are embedded as they are. Inline maths becomes a Word equation (a small
  LaTeX reader covering what the papers use; anything else stays as the LaTeX typed). The
  marking strip, tally boxes and page footers are left out: Word paginates the document
  itself, but a question's text and figure are kept with its working space. Characters Word
  cannot hold (a pasted vertical tab) are dropped, and a picture Word cannot read prints
  "[image unavailable]". A Word export counts against the export allowance like a PDF. API:
  `POST /documents/{id}/export/docx?mode=student|key` (`api/app/docx_export.py`,
  `docx_math.py`; new api dependency `python-docx`, MIT).

- **Shared stems (EXA-90).** Insert ▸ **Shared stem** puts a block of text, figures or equations
  above questions that all use it, and the paper prints "Use the information below to answer
  Questions 12 and 13." from their numbers. Each question keeps its own number, marks, working
  space and Ans: line (in Booklet A each can be its own multiple choice). The stem's − and +
  let a question go or take the next one in; moving a question at the group's edge steps it out
  or in. The stem stays on the page of its first question, and the worked-solutions key repeats
  it when it shows the question text. Regenerate unlocked keeps the questions under a stem, and
  a stem with no questions after it asks before the PDF prints. Document schema 1.18.0 (`groupStem`); older papers are
  unchanged. See `docs/planning/editor/SHARED-STEM-SHAPING.md`.

- **Save your own question to your bank (EXA-90).** A question you wrote has **Save to your
  bank…** in its ⋯ menu. A small dialog asks its topic (the app's topic list), level (starting at
  the paper's) and difficulty; a single-part question's marks start at the block's, a multi-part
  question's are its parts'. The bank keeps the question exactly as written (parts, pictures,
  maths, Ans: units and answers), so **From my bank** and **Swap from your bank…** put it back
  into any of your papers unchanged, to edit like any question of yours. Saving the same question
  again says it is already in your bank and offers to replace that copy. It arrives unreviewed,
  like an import, and is never marked verified. Canonical schema **1.15.0** (`freeform` block,
  `provenance.created_by: "teacher"`), document schema **1.17.0** (`bank_id` on a free-form
  question), `POST /bank/own`, `GET /bank/topics`, ADR-0023.
- **Edit numbers (EXA-89, tier-2 edits).** A generated question's ⋯ menu has **Edit numbers…**
  for eleven blueprints (Ratio easy/medium, Percentage easy/medium/hard, Speed easy/medium/hard,
  Fractions medium/hard, Average easy): change the amount shared, the ratio terms, a
  percentage, a speed or the listed scores, and the engine solves the question again, so the
  answer, the working, the bar model and the key stay engine-proven. Names and items are kept.
  Numbers that don't make a question of that kind are refused with the reason inline ("The
  amount must be a multiple of 12: $301 can't be shared in the ratio 9 : 3 in whole dollars.").
  The edited question is locked (and a notice says so), so **Regenerate unlocked** or a swap
  doesn't throw your numbers away; one Undo reverts both. Engine: number roles marked `edit: free` (with a label) in the
  blueprint YAML, the solver's `number_problem` hook, `exam_engine/numbers.py` and the
  `set-numbers` edit op; API: `POST /edit/set-numbers`, the free numbers listed by
  `GET /blueprints/{code}/params`; CLI: `mathgen edit set-numbers --set total=140`. Not offered on
  a multiple-choice copy, a multi-part question or a decimals view.

- **Swap from your bank (EXA-33, R6.4).** A generated question, or an empty placeholder, has
  **Swap from your bank…** in its ⋯ menu. It lists the questions in your own bank that fit
  that place: the same marks and kind of answer (multiple choice in Booklet A, a single
  written-answer question in a short-answer section), no higher level than the paper, and not
  already in the paper, with the question's topic first and reviewed questions before
  unreviewed ones. Each shows its topic, marks, review status and the question as it prints;
  a longer list can be searched. Picking one puts it in that place as a bank question, exactly
  as inserting it from the bank would, keeping the position's working space, key setting and
  slot, so the section's marks stay on target. A generated question picked this way is locked,
  so **Regenerate unlocked** keeps it. The paper is saved before the list is worked out, so a
  question you have just inserted is not offered again. Locked questions can't be swapped. When nothing
  fits, the dialog says so. Only your own bank is ever offered (`GET
  /documents/{id}/swap/bank`, `POST /documents/{id}/swap` with `mode: "bank"`).
- **Defaults for new papers (EXA-169, UI redesign S11).** Settings has a **New papers** group:
  the school name, the level (Not set, P5 or P6), **Marks shown** (the editor's own control and
  labels) and the answer key style. Each paper made from then on starts with them: the school
  name and level on the cover, the marks placement in the paper's settings, the key style as
  before. The server writes them, so the blank paper, an empty starter, a generated paper and
  every paper of an exam set all get them, from any client. The New dialog offers your level
  first (focused and marked "Your default") and names a new exam set's folder after it; the
  other level is still one click away, and a level asked for explicitly wins. Left empty,
  nothing changes; papers you already have are never touched.
- **Sign-in page and one product name (EXA-170, UI redesign S12).** The sign-in page shows the
  product name, **Exam papers**, and what it is for ("Singapore P5–P6 maths papers with answer
  keys you can trust"), then one button per configured provider in that provider's wording and
  with its mark: "Sign in with Google", "Sign in with Microsoft", "Sign in with GitHub". A failed
  or cancelled sign-in is explained in plain words, and a server that can't be reached offers
  Try again. With the local development stub on, a dashed "Development only" panel offers
  "Continue without signing in". The browser tab, the landing page and a new favicon use the
  same name as the app header instead of "Exam Paper Synthesis".
- **One app header and a Question bank page (EXA-167, UI redesign S9).** Your papers, the
  question bank, Settings and the Classic generator now share one header: the product name,
  **Papers** and **Question bank** (and **Classic** while *Show the Classic generator* is on),
  and the avatar menu with Settings, Download my data, Sign out and Delete my account. The
  current place is marked for screen readers (`aria-current`) and the header fits a phone. The
  page's own ad-hoc links ("Settings" and "Classic generator" on the list, "← Your papers" on
  Settings, "Back to your papers" on the Classic-off page) and the Classic page's own wordmark
  are gone. The editor keeps its own header with its back arrow. The question bank
  (`#/bank`) lists every question you imported, drawn as it prints, with a search and filters
  for topic, level, difficulty, imported or generated, and reviewed or not; each imported
  question carries its review mark (still confirmed, ADR-0019), and **Import questions from a
  file** opens the existing import (duplicates reported unless *Replace* is ticked) in a
  dialog. Long banks draw 20 at a time. The add-question picker's "From my bank" tab is
  unchanged.
- **Plain errors, a not-found page and loading skeletons (EXA-165, UI redesign S7).** Opening a
  paper that doesn't exist (or was deleted) shows a page that says so, with **Back to Your
  papers**, instead of an empty editor claiming "Saved" (the server answers "not found" for
  another account's paper too). A server that can't be reached and a server failure each get
  their own page with **Try again**; a "no access" page is there only as a fallback. Errors across the app are in plain words with no status codes or server text: one
  helper (`web/src/lib/errors.ts`) words every failed request (signed out, no access, doesn't
  exist, changed elsewhere, too large, the server's own reason, too many requests with how long
  to wait, "Something went wrong on our side", "Can't reach the server") and says what didn't
  happen first ("Couldn't load your papers.", "The question wasn't swapped."). **Try again**
  appears where the same request may work in a moment: the papers list, opening a paper,
  saving (the save chip says **Not saved**, where it used to promise "will retry", and the
  strip under the header retries), exports and the preview, swap and regenerate,
  listing folders, generating questions, the question bank and the settings (a wait of over a
  minute for "too many requests" offers none). A failed **Make a copy** or new paper is never
  retried for you, as it may have been made although the reply was lost: it says to check Your
  papers first. The
  papers list and the editor show grey skeletons while they load; with reduced motion they hold
  still.
- **Section and cover settings in the side panel (EXA-164, UI redesign S6).** On the page a
  section is now a compact header (its title, "Questions 16–30 · 40 / 40 marks", the mode and
  whether it has a marking margin, and its instructions; a generic title such as "Section A",
  which the paper does not print, shows faint with "title not printed") and the cover a compact
  card (school, exam, then level · subject · paper), with no form fields in the way. A click
  selects one and the side panel's second tab shows its settings, named by the section's title
  or "Cover page": every field the inline forms had (section title, instructions, mode, marks
  target, marks shown, marking margin; the cover's school, exam, level, subject, paper, date,
  instructions and its three switches). Its **Edit** button, or **Alt+Enter** with it selected,
  goes straight to its first field and shows the side panel if it was hidden; Escape goes back
  to the page. Paper > Cover page… lands on the cover's School field in the panel. **Marks
  shown** is one control with one set of labels for the paper and each section (After the Ans:
  line, Beside each question, Both; a section adds In the section header and its default, "Same
  as the paper" or "Short answer default"), with a line under it saying what the section's
  choice comes to; the paper's says that sections follow it unless they set their own, and that
  multiple-choice and short-answer sections show marks in the section header. The settings are
  disabled while a swap or regenerate runs. Alt+Enter on a selected section or cover no longer
  types a new line after it.

- **The answer key as a view (EXA-162, UI redesign S4).** The editor header has a **Paper |
  Answer key** switch (also View > Paper / Answer key, the command palette and Ctrl+Alt+K;
  an icon pair below 1200 px, in Menu > View on a phone). The answer key view shows the key
  exactly as it prints: it is the server's own key HTML, the page the Answer key PDF is made
  from, so screen and PDF can't drift. It redraws a moment after each edit, keeps the old key
  on screen until the new one has drawn (the scroll position stays), says when it is loading,
  and offers Try again if it fails. Switching to it with a question selected scrolls to that
  question's row; each view keeps its own scroll position. The key options moved out of the
  side panel into a strip above the key: **Style** (School key / Worked solutions) and
  **Show** (the question, for worked solutions; marking scheme (M1, A1); marks and working for
  1-mark questions, for the school key). Under the strip, **Not in the key** lists the
  questions left out (from the question's ⋯ menu) with an Include button each, and **Your
  answers** lists your own questions, marking the ones with no answer yet. Your own question's
  answer is now written in **Edit answer…**, in its ⋯ menu (or from that list, or by clicking
  its row in the key): a dialog with the question above the answer, one answer per part. The
  old editable key under the paper is gone.
- **A tidier papers list (EXA-166, UI redesign S8).** Each paper's actions sit behind one ⋯
  button (shown on hover or focus with a mouse, always on a touch screen; also Shift+F10, the
  Menu key or a right-click on the row outside its title link): **Open**, **Rename** (the title becomes a field: Enter
  saves, Escape backs out), **Move to folder…** (a dialog), **Make a copy** ("Copy of …" in the
  same folder) and **Delete…** (asks in a dialog). There is no red Delete or Move button on
  every row any more. A folder's Rename, Delete and "+ New in folder" moved into its own ⋯
  menu, and deleting a folder asks in a dialog too. Folders collapse from their name and stay
  collapsed in this browser. A search box filters papers by title (every word, any order,
  ignoring case); while searching, folders show only their matches ("2 matches") and screen
  readers hear how many papers match. Edit times are en-SG
  ("19 Nov 2026, 9:05 am"), and recent ones relative ("5 min ago", "today, 9:05 am",
  "yesterday, 4:40 pm"), with the full time as a tooltip. The **+ New** dialog now leads with
  **Exam set** (first and focused), then Single paper, Blank paper and New folder. At the owner's
  request the Booklet A / Booklet B / Paper 2 ticks are gone from the folder headers.
- **Menus and keyboard shortcuts in the editor (EXA-163, UI redesign S5).** Under the paper's
  title sits a menu row: **Paper** (Paper settings…, Cover page…, Regenerate N unlocked
  questions…, Rename, Move to folder…, Make a copy, Delete paper…), **Insert** (Question…,
  Section, Cover page, Blank or rough-work page, Page break, Image…, Equation), **View** (Paper,
  Answer key, Preview pages, Show side panel) and **Help** (Keyboard shortcuts, What “verified”
  means). It is a real menubar: ←/→ move between menus, also while one is open. Below 900 px it
  folds into one "Menu" button. The toolbar keeps + Question and + Section; cover page, blank
  page and page break left its ⋯, which now only holds lists, equation and image on a narrow
  window. Editor-wide shortcuts (Cmd on a Mac, shown as ⌘ there): **Ctrl+K** a command palette
  that finds any menu row or the selected question's actions by name, **Ctrl+Enter** add a
  question, **Ctrl+Alt+K** go to the answer key and back, **Ctrl+P** preview the pages instead
  of printing the screen, **Ctrl+\\** show or hide the side panel, **Ctrl+/** the shortcut sheet,
  **Ctrl+M** an equation. Typing keys (Ctrl+B/I/U/Z/Y) and the browser's own (Ctrl+R/L/T/W)
  are untouched, and the inserts never fire from a form field. Hiding the side panel gives the
  page its full A4 width (between 900 and 1199 px it was narrower), and the choice is
  remembered in this browser. Make a copy is done in the browser (a new paper, then this
  paper's content saved into it), so the API is unchanged.
- **The question bar and menu (EXA-161, UI redesign S3).** A question carries no buttons at
  rest and no blank band under it any more. A locked question shows a small padlock badge by
  its number ("locked" for screen readers, "Locked: kept when you regenerate" as its tooltip);
  a placeholder keeps its dashed outline. Hovering shows a ⋮⋮ handle in the left gutter that
  opens the question's menu. Selecting a question (a click, Tab, or the caret in its text)
  shows a pill on its top edge: **Another like this**, Lock and ⋯ for a generated question;
  marks, **+ Part**, Lock and ⋯ for your own; **Fill with a question** and ⋯ for a placeholder.
  The ⋯ menu (also on a right-click, Shift+F10 or the ContextMenu key) runs: change it (another
  like this, another topic, easier, harder, edit names, and the engine's own edits such as
  change to decimals), keep it (lock, leave out of / include in the answer key), place it (move
  up, move down, add question below), take it over (**Replace with my own question**, was
  "Write my own"; **Edit as my own text…**, was "Convert to free-form", now asking first that
  the engine stops checking it) and Delete. Rows that don't apply are left out. "Regenerate"
  is now "Another like this" (the like-swap already draws a new seed of the same blueprint).
  Shortcuts on a focused or selected question, never while typing: R another like this, L lock,
  [ and ] easier and harder, Alt+↑/↓ move, Del delete with a "Question deleted · Undo" toast
  instead of a confirmation. Questions are focusable groups named like "Question 6, 2 marks,
  locked". In Add question the tabs read **Generate** and **Write my own**. The shortcut
  handling lives in `web/src/lib/editor/shortcuts.ts` for the global shortcuts to come (S5).
  A placeholder you have written in is yours: it shows no Lock, and it no longer counts as a
  generated place, so a paper with nothing left to regenerate has no "Generated paper" group
  (it showed "Locked 0 of 0" and a disabled "Regenerate 0 unlocked…").

- **An editor header that fits (EXA-160, UI redesign S1).** The editor's top bar, which ran
  off the screen below 1400 px and hid Preview and the PDFs, is now one sticky header of two
  rows. Row one: back, the folder / title breadcrumb, the save state, the marks total in neutral
  ink (red with an icon only when a section is off its target), Preview, one green **Export ▾**
  menu (student paper, answer key, paper and key together, and the exports left today as its
  footer) and an account avatar menu that replaces the account chip on every screen. Row two is
  the formatting toolbar: + Question, + Section, undo/redo, a text style menu, B I U, lists,
  equation (it now says why it is unavailable) and image; cover page, blank page and page break
  sit in its ⋯ for now. Time, first question number, marks shown and Regenerate unlocked moved
  to a right side panel with a Paper tab (marks per section, question count, layout, the answer
  key options for now, the generated paper's lock count) and a Question tab (the inspector,
  brought forward when you click a question). Regenerate unlocked asks first and names what it
  replaces and keeps. No horizontal scroll at any width from 768 px; below 1200 px the total
  moves to the panel and below 1024 px the toolbar's tail moves into ⋯. A reusable `Menu`
  component (WAI-ARIA menu button: arrows, Home/End, type-ahead, Esc returns focus) serves the
  header and toolbar and is ready for the question and app menus to come.

- **The school key by default (EXA-159).** New, template and generated papers start with the
  answer key schools issue: a header block from the cover (school, level, subject, exam; an
  empty line left out), an answer grid for Booklet A, then ruled tables with the solver's short
  working and a right-aligned "Ans:". 1-mark answers sit two to a row with no working, structured
  questions keep their parts on their own lines, and no marks, M1/A1 lines, distractor reasons or
  question text print. The key flows on from page to page and a row never splits: a P6 exam
  set's keys drop from 31 pages to 5. Marking scheme, marks and 1-mark working are options in
  the editor's "Answer key" group; the old layout stays as "Worked solutions". A new account
  setting, "Answer key style: School key / Worked solutions", picks which one new papers get.
  Saved papers keep their own key options (worked-solution papers print exactly as before; a
  paper saved with the compact key keeps its M/A lines and 1-mark working but takes the new
  school layout). Switching the style in the editor starts from that style's defaults. Document schema 1.16.0 (`key_options.show_marks`,
  `key_options.one_mark_working`). The e2e run's ports can now be moved with `E2E_API_PORT`,
  `E2E_WEB_PORT` and `E2E_CSP_PORT`, so it can run beside the dev servers.

- **Square-grid questions (EXA-144).** Real P5/P6 prelims set about 3 grid questions a set and
  we had none. A new `grid` figure (canonical schema 1.14.0: lines or dots, shaded or lettered
  squares, figures, lines, lettered points, a compass rose), drawn by the server in greys with
  letters clear of every line, and four blueprints: the area of a shaded figure by counting
  whole and half squares (2 marks), and three 1-mark multiple-choice questions with letter
  options: which point makes a line parallel or perpendicular to AB, which place lies in a
  compass direction or is faced after a turn, and which square completes a symmetric figure.
  Drawing answers (shade, complete, draw) are not built.

- **Data-table questions (EXA-148).** Three new blueprints print a data table before the
  question (the existing content-level `question.table`, filled by a new optional solver hook
  `table()`; no schema change): `postage_table` (P5, 2 marks: postage for two letters from a
  table of mass bands), `rental_table` (P5, 3 marks: the greatest number of hours a sum of
  money rents an item for, from a three-item rental table) and `tariff_gst` (P6, 4 marks,
  multi-part: a three-band water or electricity tariff, then the bill with 9% GST). The paper
  generator places them by their marks; P5 Booklet B and Paper 2 have fewer placeholders. The
  editor's question blocks, the Add question picker and the Classic page now show a question's
  table too. A solver can ask for whole-number options only (`mcq_whole`, used for rental
  hours).

- **Cube stacks and nets (EXA-147).** Four new questions on solids, as real P6 prelims ask
  them: count the cubes in a drawn solid, hidden ones included (1 mark); the least cubes to add
  to make it a cuboid or a cube (2 marks); which picture is the front or side view (1 mark,
  picture options); and which face of a folded net is opposite a marked face (1 mark, letter
  options). Nets are a new figure (`net`, canonical schema 1.13.0), and a stack of cubes can now
  show a "Front" arrow. The two picture and letter questions go into Booklet A as they are.

- **Deeper P6 angle questions (EXA-150).** Four new blueprints, each with a figure drawn to
  scale: a rectangle's corner folded along a line (2 marks), a rhombus, parallelogram or
  trapezium joined to an isosceles or equilateral triangle (3 marks), reflex angles at a point
  (2 marks), and a two-part Paper 2 question on a rhombus with an equilateral triangle inside
  it (4 marks). Figures can now mark a reflex angle: it is drawn the long way round, on a wider
  arc. A P6 Paper 2 now has 9 multi-part questions in Section B and 3 stand-ins.

- **2-mark medium questions for Ratio, Percentage, Speed and both Geometry topics (EXA-154).**
  Five new blueprints, each a rung between the topic's 2-mark easy and 3-mark medium ones: the
  total from a ratio and a difference, a percentage of the remainder, speed with the time in
  minutes, vertically opposite angles, and a rectangle's area from its perimeter (or the
  reverse). A P6 Booklet B now fills all ten 2-mark slots with medium questions (was 7 of 10)
  and covers 13.5 topics on average (was 11.5); a P5 Booklet B has no placeholders (was 2). In
  Paper 2 a stand-in (and any swap or "Regenerate unlocked") never gives a topic a third
  question, and the 3-mark stand-ins are chosen first, so a P5 Section B takes `ratio_medium`
  rather than a 2-mark easy question. Paper 2's multi-part questions are picked before any
  other question, so a P6 Paper 2 keeps all 8 of them under the same cap of 2 a topic.

- **Multiple choice in terms of π (EXA-155).** A perimeter left "in terms of π" can now be a
  Booklet A question: four options such as (6π + 24) cm, printed like the answer key and listed
  by the π part then the number, whose wrong options are real slips with reasons (the radius
  used as the diameter, a missed or an extra straight edge, π × r × r for the curved edge,
  halved twice). The options are a 2 × 2 grid of two π parts (the right one and a slip) and two
  numbers (the right one and a slip), so every part is in exactly two options and the answer is
  not the one that shares a part with all the others; the answer is in each place about a
  quarter of the time.
  The 2-mark circles rung now sometimes asks a quarter circle's or a square-and-semicircle's
  perimeter in terms of π. A blueprint now lists every answer type it can give, and the paper
  generator only puts it in a multiple-choice slot when all of them convert (the 3-mark circles
  rung said "decimal" while one form answered in terms of π).

- **A P6 Circles ladder (EXA-149).** Three blueprints with a drawn figure: the circumference or
  area of a circle, semicircle or quarter circle (1 mark); the perimeter or area of a square or
  rectangle with a semicircle, or a quarter circle's perimeter (2 marks); and shaded regions made
  by quarter circles and semicircles in a square or rectangle (3 marks), some answered "in terms
  of π". Stems say "Take π = 3.14" or "22/7" with numbers that give tidy answers, and the
  multiple-choice copies offer real slips (radius for diameter, a whole circle for a half, the
  inside edge counted). Every generated P6 paper part now has a circle question.

- **Five more multi-part questions for Paper 2 Section B, built on the real heuristics
  (EXA-143).** Supposition (tickets at two prices), a fraction of a remainder with the cost of
  each item, packs of two sizes with a budget (LCM), ages with the constant difference, and
  equal number vs equal amount at two prices; each has 2–3 parts worth 3, 4 or 5 marks with a
  short lead-in part. A generated P6 Paper 2 now has 8 multi-part questions in Section B
  (was 3) and 4 single-part stand-ins (was 9).

- **A compact answer key, like a real school key (EXA-142).** A new answer-key layout,
  "Compact" (document schema 1.14.0, `key_options.layout`; "Full" stays the default): a header
  block (school, level, subject, exam) from the cover, an answer grid for each multiple-choice
  section (question numbers in a row, the correct option under each), then a two-column table of
  each question's working with a right-aligned "Ans:". It keeps the paper's numbers (Booklet B
  starts at Q16), prints M1/A1 only when "M/A marks" is on, and is a choice in the editor's
  answer-key options. A generated Booklet A key goes from 9 pages to 1.

### Changed

- **Landing page roadmap brought up to date (EXA-174).** The roadmap on the landing page
  (`site/index.html`) listed only V1–V3 as shipped. It now shows what has shipped (the MVP
  slices V1–V7, the paper editor, bank and accounts W1–W4, the T-series figures and answer types,
  the paper format and one-click papers P1–P8d, the editor and app redesign), what is in progress
  (the exam-set answer key, more topics in P8e) and what is planned later. The hero chip, the note
  under the geometry showcase and the closing paragraph no longer call shipped work "planned"
  or "being built", and the hero no longer says "No accounts". The sample question's bar model
  moved into its answer key (bar models are worked solutions, EXA-132), and the feature cards
  describe one-click papers, keep / swap / lock and the bank's review mark instead of the
  Classic page's batch and review gate.

- **Test fixtures use a made-up school name (EXA-173).** Tests and the cover's School
  field hint no longer use a name that could read as a real school: fixtures say "Example
  Primary School" and the field's hint reads "Your school’s name".

- **An exam set spreads its topics over the whole set (EXA-153).** The "+ New" wizard's exam
  set used to choose topics paper by paper, so a topic could have 6 questions in a P6 set. Each
  paper is now told the topics of the papers made before it and fills a topic past 3 questions
  only when nothing else fits, so no topic has more than 4 in a P6 set (5 in a P5 set). The set
  is filled Paper 2 first, so its hard questions keep their rung; Booklet A, filled last, now
  takes an easier question in about 3 of its 5 two-mark MCQs. A single paper is generated
  exactly as before.
- **Generated papers match difficulty to marks (EXA-146).** A 2-mark slot now takes a medium or
  hard question and a 3-to-5-mark one a hard question whenever the content has one left, so a
  2-mark Booklet A MCQ is no longer a one-step distance = speed x time. P6 Booklet A and Paper 2
  now fit fully (from 67% and 75% of slots), with no new placeholders. Swaps and "Regenerate
  unlocked" follow the same rule, and "another topic" is refused rather than swap in an easier
  question.
- **Multiple-choice options read like a real Booklet A (EXA-141).** Options print in one column,
  (1) to (4) under the question, on the paper, in the answer key and in the editor; only picture
  options keep a 2 x 2 grid. Number options are listed smallest first, as on real papers; the
  last wrong option is chosen so the right answer's place still varies (a "which is the
  greatest?" question keeps a mixed order). The Booklet A header now ends "Make your choice
  (1, 2, 3 or 4) and shade your answer on the Optical Answer Sheet."
- **The cover page looks and reads like a real P6 cover (EXA-140).** The title block is centred
  and bold, one line each: school, exam, level, subject, paper and "(Booklet A)". The fields are
  "Name: ____ (  )" with brackets for the register number, "Class: Primary 6 ____", the date, the
  number of questions and marks, and an optional "Parent's signature" line (document schema
  1.15.0). Paper 1 covers say "Total time for Booklets A and B: 1 h". The examiner's table has
  diagonal-split score cells and, on an exam-set paper, the set's rows: Booklet B shows A /20,
  B /25 and the Paper 1 total /45; Paper 2 shows Paper 1 /45, Paper 2 /55 and the total /100;
  Booklet A has none by default. "INSTRUCTIONS TO CANDIDATES" is underlined, a capitalised NOT
  in an instruction prints bold and underlined, and the templates use the standard instruction
  lines (OAS shading for Booklet A; pen, correction fluid and highlighter lines for Booklet B and
  Paper 2; "approved calculator ... expected" for Paper 2). The foot of the cover says "This
  booklet consists of N printed pages (and 1 blank page)." The templates add a blank back of the
  cover and pad each booklet to an even page count (a cover switch, `even_pages`).
- **Every printed page has its furniture, and pages end full (EXA-138).** Each question page now
  has a footer: the page number in the centre (the cover counts as page 1, as on real booklets),
  "(Go on to the next page)" at the right on all but the last page, and a small school · exam ·
  paper tag at the left when the cover names them. "End of Booklet A", "End of Booklet B" or
  "End of Paper" follows the last question. When the next question moves to a new page, the last
  working space on the page is stretched down to the footer, with its Ans: line at the bottom. A
  structured section (Paper 2's second half) gives each question a page of its own. The tally box
  is 12 mm and sits on the footer line; the marking margin is one strip per page, captioned once
  at the top. Answer-key pages are numbered too.
- **The editing page shows each question's marks as the paper prints them (EXA-152).** Question
  blocks used to show [n] by the paper-wide setting even inside a multiple-choice or short-answer
  section that prints none. Now every kind of block (generated, multiple choice, bank, multi-part,
  free-form and its parts) follows the section it sits in, and changes at once when a section's
  "Marks shown" or mode changes or a question moves to another section.
- **Section headers, marks and the Ans: line print as on real papers (EXA-139).** A section header
  is now a sentence built from its questions ("Questions 16 to 20 carry 1 mark each.", or for a
  structured section "The number of marks available is shown in brackets [ ] …"), then the
  instructions and "(5 marks)" at the right, then a rule; the "Section A" label and the grey
  "Questions 1–15 · 20 marks · Multiple choice" line are gone (a teacher's own title still prints).
  Booklet B is two sections, Q16–20 at 1 mark and Q21–30 at 2 marks. Each section chooses where
  its [n] marks print (new `marks_placement`, document schema 1.13.0): by default nowhere in
  multiple-choice and short-answer sections (the header gives them) and after the Ans: line in
  structured ones; the editor's section bar has a "Marks shown" choice. The Ans: line is short
  (55 mm) and right-aligned.
- **Papers print black on white, like a photocopied school paper (EXA-135).** Figures were blue
  line art with pale-blue fills, pie sectors differed only by blue/grey tone, marks were red,
  question numbers grey, working space a grey box and answer-key panels green. Now every figure
  (geometry, bar models, fractions, charts, solids, number lines, cube stacks) uses black lines
  and white or light-grey fills from one grey palette (`exam_engine/palette.py`, mirrored in
  `print.css`); pie sectors are white, outlined and labelled; bar series differ by grey tone and
  line series by dash pattern; numbers and marks print in black; the working space is plain
  white space; the key's panels are light grey with a black rule. The editor shows the same.

### Fixed

- **Web dev-tool advisories.** `npm audit` flagged cross-spawn 7.0.6 (critical, Windows only:
  GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh, GHSA-w3gc-668g-rf8f) and minimatch 11.0.9 (low,
  GHSA-3924-r96c-gp9w), both pulled in by eslint and neither shipped in the app. The lock now
  has cross-spawn 7.1.2 and minimatch 11.0.10.

- **Word export prints tick tables (EXA-177).** A True / False / Not possible to tell question
  exported to Word had no statements table and an "Ans:" line instead, so it could not be
  answered. The student paper now has the table with empty boxes and no "Ans:" line; both
  answer keys, and the key that leaves out the questions, tick the boxes, as the PDF does.

- **Dependency audit covers the project (EXA-176).** The CI job ran `uvx pip-audit` with no
  arguments, which audited pip-audit's own environment. It now audits a `uv export` of
  `uv.lock` (engine, api, cli and the dev group). That flagged anyio, certifi and
  opentelemetry-api, now bumped to fixed releases (anyio 4.14.2, certifi 2026.10.23,
  opentelemetry-api 1.45.2). The web side was already audited (`npm audit`, high and above).
- **A generated question's wording and figures are checked too (EXA-157).** Changing a generated
  question's text, a part, a table cell, its figure (a bar of a chart, an angle label), its worked
  steps or its marking scheme kept the "Engine-verified" claim, since only the answer, marks and
  the figures of cube, net and grid questions were re-derived. The server now rebuilds the
  question from its numbers and names, the same way generation and renaming do, and compares
  (spacing, the ℓ / l spelling and the bar model's grouped / sliced view aside; a hidden aid
  figure is fine). A multiple-choice option may be reworded, but one that reads as the answer
  or has its value in another form ("$344.00" beside "$344", 4/6 or 0.75 beside 2/3 or 3/4) is
  caught, as is a marking scheme that calls another option correct. A question that differs is
  saved and opened as **Not verified**, and the Question tab says what differs; the paper
  itself is never refused, so a paper saved before a blueprint's wording changed still opens,
  saves and prints. Renaming people or items still verifies. **For contributors:** changing a
  blueprint's wording, worked steps or marking scheme, or how a solver draws its figure (any
  change to the figure spec, even a label's position), marks that question "Not verified" in
  papers saved earlier ("question text", "worked steps", "figure", ...) until the teacher swaps
  it; say so in the change's CHANGELOG entry.
- **A school name put back during a save is kept (EXA-175).** On Settings, typing a new school
  name, leaving the field, then setting it back to the stored name before the first save
  returned lost the change: the page compared it with the stored name (still the old one), sent
  nothing, and the new name was saved. While a school name is on its way the page now compares
  with the name being sent (also by Try again), so going back is saved after it. The level,
  Marks shown and answer key style always save each choice, so they were not affected.
- **[ and ] work on keyboards that need AltGr or ⌥ for them (EXA-172).** On a German, French,
  Spanish or Swiss keyboard on Windows or Linux, [ and ] are AltGr+8 / AltGr+9 or similar, and
  on a German Mac ⌥5 / ⌥6; Make easier ([) and Make harder (]) on a selected question never
  fired there, and since EXA-171 the key did nothing at all. The two keys are now matched by
  the character they type, whatever the layout needs for it (AltGr, which Windows reports as
  Ctrl+Alt; ⌥ on a Mac; Shift). A real chord is still not one of them: Ctrl+[, Cmd+[, Ctrl+Alt+[
  without AltGr and Alt+[ off a Mac pass through as before, and any other AltGr character on a
  selected question is still dropped. For layouts with no brackets at all (Russian, Ukrainian),
  the minus key (-) also makes the question easier and = harder (not the keypad's, which
  types numbers); the shortcut sheet lists both as "[ or -" and "] or =". Inside a question's text these keys type as usual.
- **A key on a selected block never replaces it (EXA-171).** With a question selected as a
  block (by the arrow keys, or after a swap), a key that is not one of its shortcuts could take
  the question's place, and Shift+Enter put a line break in place of any selected block. Now:
  - A typed letter, digit or space on a selected question does nothing: there single keys are
    commands (R, L, [, ]), so the other letters do nothing too rather than turning half a word
    into text. The question's pill says once per selection "Press Enter to write below", then
    fades.
  - On a selected cover, section, blank page or figure a typed key starts a paragraph after
    the block, as before.
  - Enter and Shift+Enter on any selected top-level block, questions included, start a
    paragraph after it. On a block selected below the top level (a part of a question, a
    figure in its text) typing, Shift+Enter and pasted text do nothing; Enter there is
    unchanged (nothing happens on a part).
  - This holds however the text arrives: a key press (handled on keydown, ahead of the
    editor's input rules and hard break), or `beforeinput` from dictation or a keyboard that
    does not compose (on iOS the text is dropped on a question; Enter is left to ProseMirror's
    own replay, so it adds one paragraph, not two).
  - The exception is composition. An input method (IME) or a mobile keyboard that composes
    words (Android's Gboard) cannot be stopped, so once composition starts the caret moves
    into a new paragraph after the block and the composed text lands there, also on a
    question. A dead key alone moves nothing; only the composition it starts does.
  - Ctrl/Cmd+Enter with a block selected adds a question and changes nothing else (the
    editor's Mod-Enter hard break no longer reaches the block); inside a question it is the
    question's own.
  - Unchanged: text selections, keys in a control inside a block (a select's type-ahead), the
    block shortcuts, Alt+Enter on a section or cover, Del, a drop, a paste on a selected
    top-level block (it lands after the block), and a pasted picture alone, which the image
    upload inserts as a figure next to the selection, never over the block.

- **Web dependencies (Dependabot #207, re-applied on main).** Minor and patch bumps: TipTap
  3.34, Svelte 5.58, eslint-plugin-svelte, svelte-eslint-parser, globals, tslib, @tsconfig/svelte and raised floors
  for the dev tools the minimatch fix already moved. No version goes down; `npm audit` is clean.

- **minimatch advisory (GHSA-g3hv-75wg-m249).** `npm audit fix` moves the web dev tools'
  minimatch to a fixed release (11.0.9), so the Dependency audit check passes again. It also
  refreshes eslint, typescript-eslint, svelte-check, vite and vitest within their existing
  ranges (lockfile only).

- **A multiple-choice answer is no longer mostly the smallest or the largest option (EXA-156).**
  Options print smallest first, and 25 of the 42 blueprints that turn into multiple choice
  offered wrong answers mostly on one side of the right one, so their answer was rarely or
  never in one half of the list (`rate_easy`: always (3) or (4); `speed_hard`: always (1) or
  (2)). Their
  common wrong answers now include real slips on the other side too (carried tens added twice,
  "used 180° instead of 360°", "found 10% only", "used half the distance between them", ...),
  and the first wrong options are chosen to lie below, around or above the answer. Over 400
  seeds every one of them now puts the answer first or last under 35% of the time and in every
  place at least 5% of the time. Only multiple-choice copies change.
- **Answers and working print cm², × and − (EXA-142).** Keys printed "Answer: 60 cm^2", "in
  cm^3" in mark schemes, "speed x time", "30 - 20" and "51 degrees". Area and volume units now
  print with a superscript, multiplication as ×, minus as −, and angles as 51°, on the paper, the
  key, the multiple-choice options and the editor; a test sweeps every blueprint's printed text.
- **The editor and the Classic page show the engine's figures (EXA-151).** Bar models, shaded
  fractions and geometry figures were drawn in the browser by a TypeScript copy of the old
  renderer, so the editor still showed labels over the lines after the PDF was fixed (EXA-136).
  The web now fetches every figure except a raster image from `POST /render/diagram`, with the
  same loading and error states as charts and solids, and the TypeScript renderer is gone: one
  renderer and one label-collision test cover the screen and the paper.
- **Paper 1 Booklet B numbers on from Booklet A (EXA-134)**: Q16–30, as in every real P6 paper,
  instead of starting again at 1. A new paper setting, the first question number
  (`settings.number_from`, document schema 1.12.0, a "First Q" field in the editor), moves the
  section ranges, the student paper, the answer key and the editor's numbering; the Booklet B
  template sets it to 16. Older papers still number from 1.
- **Figure labels sit clear of the lines (EXA-136).** Side lengths printed over a rectangle's
  edge, a height's length over the height, and vertex letters over right-angle marks, angle arcs
  and their own corner. Geometry figures now put side lengths outside the edge (a height that has
  no room gets its length turned to run beside it), angle values inside the angle past the arc,
  and vertex letters outside the corner; the canvas grows to keep every label on it. A test reads
  every generated and hand-built figure and fails if any label touches a line or another label.
- **An empty placeholder never prints by accident (EXA-137).** A generated Booklet A printed
  two unwritten placeholders as grey boxes with `Ans:` lines. Exporting a paper with
  placeholders nobody has written is now refused with the question numbers; the editor lists
  them and offers *Fill them* (goes to the first) or *Print anyway*. Printed anyway, an empty
  placeholder in a multiple-choice section is a numbered blank gap with no `Ans:` line.
- **A fraction option never reads "4/1" (EXA-133)**, and **working steps typeset their maths**
  in the editor's answer key and on the Classic page (algebra showed raw `\\(3x\\)`, EXA-131).

- **The student paper no longer prints worked bar models (EXA-132).** A `bar_model` /
  `bar_model_before_after` figure is the worked solution: it showed units and values such as
  "1 unit = $36" and, on before–after ratio questions, the answer itself ("Devi = $216"). Found
  by comparing generated papers with real P6 prelims. Bar models now print only in the answer
  key (also when the key hides the question text); *Convert to free-form* puts them in the
  answer, not the question; the editor labels them "printed in the answer key only".
- **A selected block is never replaced (EXA-129).** One click on the cover selects the whole
  block; the toolbar's Section / Blank page / Page break then replaced it, and so did the first
  keystroke — after *Write my own* the selection could be left on the cover, so typing into the
  new placeholder wiped the cover. Toolbar inserts now go after a selected block, typing or
  Enter starts a paragraph after it, and a swap leaves the caret in the block it changed.
- **Maths prints in KaTeX's fonts again; ∠ and π in the paper's own faces (EXA-130).** Every
  inlined KaTeX `@font-face` carried `format("woff2")` twice, so the browser dropped its src
  and all maths (fractions, algebra) printed in the host's Times. ∠ and π are outside Inter's
  latin subset and fell back to the host's Noto fonts (boxes where none is installed). Now: the
  KaTeX faces load, π is a one-glyph face cut from Inter's greek subset and ∠ one from
  KaTeX_Main, all declared under the Inter family; a real-Chromium test asserts a PDF embeds
  only Inter and KaTeX fonts.

### Added

- **Booklet A fills all fifteen questions (P8e batch 3, EXA-145)** — five new 1-mark P5
  questions of the kinds real Booklet A papers open with: round a 4-digit number to the
  nearest ten, hundred or thousand; the greatest or smallest of four decimals; the greatest or
  smallest of four fractions; a km / kg / ℓ measurement in m / g / mℓ; and how many minutes
  between two clock times. Each has its own wrong-answer reasons, and in multiple choice the
  "which is the greatest" options are the four listed numbers. A generated P5 or P6 Paper 1
  Booklet A now has no placeholders (was 3 and 2). Two new topics, Measurement and Time. The
  five are not on a harder / easier ladder.
- **The + New wizard has four choices**: the *Template* choice made the same papers as *Single
  paper → Start it empty*, so it was dropped until other starters exist.
- **The + New wizard (O3, EXA-127)** — *+ New* on "Your papers" opens one dialog in place of
  the old *+ New paper* button, template buttons, generate form and *+ New folder* field. Pick
  *New folder*, *Exam set* (Booklet A, Booklet B and Paper 2 into a new or existing folder,
  generated at P5 / P6 or as empty starters, with progress for each paper; if one fails it says
  which, keeps the others and offers to try it again), *Single paper* (generated or empty,
  optionally in a folder), *Template* or *Blank paper*. Each folder has *+ New in folder*, which
  opens the wizard with that folder as the home for what it makes. Keyboard operable (arrow keys
  between options, Escape steps back or closes, focus stays in the dialog). Each listed paper now
  carries a `paper_part` read from its cover page, so the exam-set chips stay right after a
  rename.
- **Folders on "Your papers" (O2, web, EXA-126)** — the paper list is grouped by folder, then
  *Unfiled*. Each folder shows its papers and an exam-set chip for *Booklet A · Booklet B ·
  Paper 2*, filled when the folder holds that paper (read from the paper's title). Make a
  folder with *+ New folder*, rename it, or delete it (it asks first; its papers move to
  Unfiled, none is deleted). A paper's *Move* menu files it in a folder or back in Unfiled,
  by mouse or keyboard.
- **Folders (O2, API)** — papers can be kept in folders (one exam set, drafts, practice).
  `GET/POST /folders`, `PATCH /folders/{id}` (rename), `DELETE /folders/{id}` (its papers
  become unfiled, never deleted), `PATCH /documents/{id}` `{folder_id}` to move a paper (not an
  edit: content and version unchanged), and `folder_id` on `POST /documents`,
  `POST /documents/generate` and every listed paper. Owner-scoped (a foreign folder is a 404),
  names 1–80 characters, duplicates allowed. Stored in the document store on SQLite and
  Postgres; the `folder_id` column is added idempotently, so existing papers are unfiled.
  *Download my data* includes `folders.json`; deleting the account erases folders. The web UI
  follows.
  The SQLite upgrade (adding `documents.folder_id`) works going forward only: code from before
  O2 inserts 8 positional values and cannot create papers in an upgraded file; Postgres is
  unaffected.
- **Editor + SaaS (W1–W4)** — WYSIWYG document editor (ProseMirror-style document
  model, schema `1.5.0`), templated and free-form question blocks, question bank,
  assets, owner-scoped accounts with Google/Microsoft/GitHub OAuth, Postgres
  stores, per-account export quotas, production image and Fly launch config.
- **Server-drawn diagrams and answer types (T1–T7)** — `chart`, `solid`,
  `number_line`, `panels`, `expression` answers, `cube_stack`, and the
  `statistics_chart` and `volume` ladders (canonical schema now `1.12.0`).
- **Litres print as ℓ** (and millilitres as mℓ), as on PSLE papers: question text, working,
  answer key, Ans: line units, multiple-choice options and the editor's unit picker. The stored
  unit codes stay `l`/`ml` (no schema change; goldens unchanged); a paper saved with the old
  `18 l` option still verifies (and keeps printing `18 l` until that question is swapped or
  the paper regenerated: option text is stored). The glyph is a one-glyph Inter face cut from Inter's latin-ext
  subset (`inter-ell-*.woff2`), so the one-typeface rule holds.
- **Multi-part polish (P8c review)** — `speed_structured` asks about ~100 different trips
  (was 24): whole speeds 30–90 km/h, the journey back in whole or half hours; the
  `ratio_structured` working no longer repeats "1 unit = n" when the ratio difference is one unit.
- **Starter templates get a cover page** — starting a paper from an empty template
  (Paper 1 Booklet A/B, Paper 2) now adds the same prefilled cover a generated paper gets
  (subject, paper and instructions); the level is left blank for the teacher, since an empty
  template has none. A starter paper's student print therefore shows the cover in place of
  the sheet header, and the Preview counts the cover as page 1; its page list names cover,
  blank and rough-work pages.
- **Settings, and the Classic generator hidden by default (O1)** — a Settings page
  (`#/settings`, linked from Your papers) saved on the account (`GET/PUT /settings`, SQLite and
  Postgres, included in *Download my data* and erased with the account). Its first switch,
  *Show the Classic generator*, is off by default: the link is hidden and `#/classic` says the
  page is turned off, with a button to turn it on.
- **Better multiple-choice distractors (P8b follow-up)** — a solver may give its own
  "common wrong answers" (`distractors(params, solution)`: values in the answer's own
  quantity and unit, each with the reason pupils give it), and every one of the 39 ladder
  solvers does: forgot to divide, the mean of the two speeds, the capacity of the whole
  tank, worked left to right, the change instead of the total... The answer key's marking
  scheme says why each wrong option is tempting. The answer is never left guessable from
  the options (between two others evenly or by a factor, or the odd one out); money
  distractors keep their cents and whole wrong answers print without ".0".
- **Coverage growth (P8e, batch 2: 1-mark content)** — four new ladders, 1 / 2 / 3 marks
  each: `whole_numbers` (P5: order of operations; a remainder to interpret; excess and
  shortage), `decimals` (P5: × / ÷ by a whole number; unit cost; change from shopping),
  `rate` (P5: rate × time; unitary rate; tiered car-park / bicycle charges) and `algebra`
  (P6: evaluate an expression; a story expression in $; solve a simple equation from a
  story). Every answer is numeric, so all twelve convert to multiple choice. P6 Booklet B
  and Paper 2 now fill completely; Booklet A fills 13 / 15 (P6) and 12 / 15 (P5).
- **Coverage growth (P8e, batch 1)** — an `average` ladder at P5 (1 / 2 / 3 marks):
  the average of a set of numbers; a missing score or the money left from an average;
  the average when a child joins or leaves a group. Also in the web topic picker.
- **Paper format (P1–P7)** — icon toolbar, working space and `Ans: ____ unit`
  lines, marks placement, multi-part free-form questions, and paper structure:
  section blocks with derived question ranges / marks and an authored target, paper
  time, and Paper 1 Booklet A/B and Paper 2 starter templates; and answer-key options: hide the question text, omit the M/A
  breakdown, leave chosen questions out (numbers kept), mirrored in the editor's key
  view (document schema `1.7.0`); and the marking margin ("Do not write in this space")
  per section, on by default for short-answer and structured sections, plus the tally-box
  component (document schema `1.8.0`); and a tally box on every printed page of a paper
  with a marking section, summing the marks of the questions on that page (an inline paginator
  measures the paper and prints explicit pages, so the PDF and the Preview agree; a question
  taller than a page has its blank working space trimmed rather than clipped; a multi-part
  question may break between its parts); the editor's Preview shows the page count, each
  page's questions and tally, and any trimmed-space warning; and a cover page (school, exam,
  level, subject, paper, date, instructions to candidates, Name / Class / Register No. lines,
  and a "For examiner's use" table derived from the sections; it replaces the paper's header)
  and blank pages ("This page is intentionally left blank." or rough work), each on a page of
  its own and left out of the answer key (document schema `1.9.0`).
- **One-click paper generation (P8a)** — paper templates as engine content
  (`content/papers/*.yaml`: Paper 1 Booklet A/B, Paper 2, with their real slot layouts;
  the P4 starter templates now come from them via `GET /papers`), a pure, seeded
  `paper.generate_paper(template, level, seed)` (each blueprint once per paper, topics
  spread, every section exactly at its marks target, single-part stand-ins for Paper 2
  Section B, placeholders for what the content can't fill yet, an honest report),
  `POST /documents/generate`, the "Generate a whole paper" form on the papers list, the
  report banner and a placeholders-to-write count in the editor (document schema `1.10.0`:
  a question's `slot`). Also fixed: a paper opening on a cover or section block started
  with that block selected, so the first click and keystroke could replace it.
- **Multiple choice for Booklet A (P8b)** — `mcq.to_mcq` turns a generated question with a
  numeric or fraction answer into four-option multiple choice: the correct option is the
  engine's answer, the distractors are the worked solution's intermediate values (stopping a
  step early), near misses, halving/doubling and place-value slips (fractions: the unshaded
  part, shaded : unshaded, off-by-one). The paper generator fills Booklet A's slots this way
  (P6: 8 of 15, P5: 7 of 15 with today's content); `verify_snapshot` checks the correct option
  reads exactly as the re-solved answer, so these stay engine-proven. Options now print as a
  (1)–(4) grid after the figure, with real units (cm², °); edit ops are not offered on a
  multiple-choice copy.
- **Keep / swap / lock (P8d)** — per-question actions on a generated paper: "Another like
  this" (same slot and marks, same topic: a sibling blueprint or a new seed), "Another
  topic" (same marks, a topic the paper uses less), "Write my own" (an empty placeholder
  keeping the slot's marks), "Fill with a question" / "Another topic" on a placeholder, a
  lock toggle (Booklet A questions stay multiple choice through swaps), and
  "Regenerate unlocked" in the editor's top bar, which refills every unlocked generated
  question and empty placeholder and never touches locked questions, bank questions or
  anything the teacher wrote. Pure engine transforms (`paper_swap.swap_question`,
  `regenerate_unlocked`) that keep every P8a rule; `POST /documents/{id}/swap` and
  `POST /documents/{id}/regenerate` (owner-scoped, optimistic concurrency like PUT)
  (document schema `1.11.0`: a question's `locked`).
- **Multi-part blueprints (P8c, first three)** — a blueprint can now produce a shared stem
  with lettered parts, each with its own answer, marks, marking scheme and worked steps
  (YAML `parts:`; the solver returns `answers`, one per part; `BlueprintSpec.is_multipart` /
  `part_count`). Three Paper 2 Section B blueprints, each with (b) building on (a):
  `ratio_structured` (5 marks), `speed_structured` (4) and `volume_structured` (5).
  `document.verify_snapshot` re-solves and checks every part's label, answer and marks;
  a multi-part question is offered only whole-question edits (regenerate, edit names); the
  editor draws generated multi-part questions and their key entries with the engine's
  renderer. The paper generator fills Paper 2 Section B with these first (real multi-part
  questions, not stand-ins; P6 now 3 multi-part + 9 single-part stand-ins) and never puts them
  in short-answer or MCQ slots; the report counts them per section. Keep / swap / lock and
  "regenerate unlocked" follow the same order (multi-part first, then stand-ins). No schema change (the
  canonical schema already allowed parts).

## [0.1.0] — 2026-07-25

First tagged checkpoint: the **MVP is complete**. A deterministic,
blueprint-driven engine generates syllabus-aligned Singapore **P5–P6 Standard**
math questions with provably-correct step-by-step answer keys and accurate
diagrams — no LLM in the generation path. The schema-gated canonical question
object is the single source of truth. Delivered across vertical slices V1–V7
(see `docs/planning/mvp/SLICES.md`), plus a post-MVP polish wave.

### Added

- **Engine (V1–V3)** — pure, deterministic `generate(blueprint_code, seed)`
  pipeline (sample → validate → solve → validate → assemble → schema-validate,
  bounded retry); canonical object builder + JSON-Schema load gate; structured
  engine errors. Full **Ratio** ladder (`ratio_easy` / `medium` / `hard`).
- **Answer keys & diagrams (V2)** — typed answers, ordered M/A/B marking schemes,
  and `solution_steps` from solver intermediates; `bar_model` spec builder +
  consistency check + deterministic spec→SVG renderer.
- **Edit operations (V3)** — object→object, re-validated transforms:
  regenerate / make-harder / make-easier / change-to-decimals / toggle-diagram,
  driven by topic difficulty ladders.
- **Review gate + worksheet tray (V4)** — client-side (Svelte), ephemeral
  current-worksheet store with approve/discard, reorder, dedup, and total marks.
  No server state.
- **Preview + PDF export (V5)** — pure `render_worksheet_html` /
  `render_answer_key_html` (vendored self-contained KaTeX + inline SVG + print
  CSS); headless-Chromium `html_to_pdf` at the API boundary;
  `POST /export/{preview,worksheet,answer-key}`. Completes **L3 acceptance for
  Ratio**. Engine assets and content/schema data ship as package data (wheel).
- **Remaining topic ladders (V6)** — Fractions, Percentage, and Speed ladders
  (easy/medium/hard) with goldens; `shaded_fraction` mandatory figure; fully live
  topic × difficulty selector.
- **PSLE figure geometry (V6b)** — `geometry_angle` and `geometry_area` ladders on
  a general `geometry_figure` diagram system with strictly-PSLE curated parametric
  templates and auto-selected π (schema **v1.3.0**).
- **Headless CLI (V7)** — `mathgen generate/edit/export` driving the pure engine
  with no web/API (proves the engine is UI/HTTP-agnostic); own ~15-line Chromium
  PDF boundary with lazily-imported Playwright.
- **Sourced-object interchange (V7)** — hand-authored past-paper objects
  (`source_type:"sourced"`, `created_by:"ingested"`, `source`/`license`, `raster`
  data-URI figure) validate against the same schema and render in a mixed
  worksheet/answer-key alongside generated questions; wired the `raster` renderer
  branch (Python + TS mirror).
- **Verification** — every blueprint ships an independent seed-sweep invariant
  test (the correctness authority); hand-verified goldens are regression anchors.
  Verification graduated to Hypothesis (generative strategies + shrinking).
- **Foundation & CI/CD** — GitHub Actions merge gate (7 required checks),
  branch protection on `main`, secret scan + dependency audit + Dependabot,
  pre-push hook mirroring CI, ruff + mypy (Python) and eslint + svelte-check +
  vitest (web) quality gates, browser e2e.
- **Schema v1.4.0** — before/after bar-model `view_mode` + `parts`, and a
  `toggle-bar-view` edit op.

### Changed (post-MVP polish)

- Unified the crafting UI and print output with the landing-page design system
  (shared tokens, type roles, dark mode).
- `change-to-decimals` renders monetary/decimal values at 2 dp.
- Geometry figures label vertices with letters; running-track figure draws the
  semicircle radius as a dotted dimension line; rebalanced `geometry_area`
  difficulty rungs.
- `shaded_fraction` uses distinct outline vs fill colours so segment borders stay
  visible.

[0.1.0]: https://github.com/leejianrong/exam-paper-synthesis/releases/tag/v0.1.0
