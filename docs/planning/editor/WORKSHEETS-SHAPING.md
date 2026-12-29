# Worksheets (P5–P6 first) — shaping

The first step of the levels epic (EXA-215/216). On 2026-12-24 the owner chose to start with
worksheets: they are not blocked on reference papers, and once they exist for P5–P6 the same
machinery extends to P3–P4 when the P3–P4 papers arrive (EXA-215).

## What a worksheet is

A practice sheet on **one topic** at **one level**, for homework or a tuition lesson. It
differs from a paper in four ways:

| | Paper (P8a) | Worksheet |
|---|---|---|
| Topics | every topic, weighted like real sets | one topic (mixed revision later, slice W4) |
| Blueprints | each at most once | may repeat with new numbers; practice needs volume |
| Order | the template's slots | easy to hard by rung, then multi-part questions last |
| Front | cover page, sections, booklets, time | the sheet header (title, Name / Class / Date) and a score box |

Things it keeps from a paper: working space and the `Ans:` line, marks in brackets, every
generated question re-verified on save, keep / swap / lock, regenerate unlocked, PDF and Word
export, and the answer key. A worksheet is a `document` like a paper, so the editor, bank,
folders and exports need no new code paths.

## Decisions (owner can overturn)

1. **Length**: short (8), standard (12, default), long (16) questions. Counting questions, not
   marks, matches how tutors describe a worksheet.
2. **Progression**: questions sorted by rung (easy, medium, hard), so the sheet gets harder
   down the page. A standard sheet takes roughly a third from each rung that exists for the
   topic; a topic with no hard rung fills from medium.
3. **Multi-part questions**: the topic's multi-part blueprints at the level close a standard
   or long sheet (at most 2), as the "challenge" end.
4. **Repeats**: a blueprint may appear more than once, never with the same parameters, and the
   generator cycles through every blueprint of a rung before repeating one.
5. **Multiple choice**: none. A worksheet is written work; the letter-choice blueprints that
   only fill MCQ slots (`choice` answers) are left out unless the topic has nothing else at
   that rung, in which case they print as multiple choice.
6. **Answer key**: worked solutions (`layout: full`, question repeated), because the reader is
   a parent or student checking the working, not a marker. The key options strip can still
   switch it to the school key.
7. **Title**: "P5 Ratio practice" (editable), sheet header, no cover page.
8. **Levels**: a P6 worksheet draws on the topic's P5 and P6 single-part blueprints, as a P6
   paper does, preferring P6 ones; multi-part questions come from its own level only.

## Content gaps a worksheet exposes

A 12-question sheet from a topic with 2–3 blueprints repeats each four or more times. Counts
per level (2026-12-24, all kinds; a P6 count includes the P5 single-part blueprints it may use):

- **P5, thin:** Solids 2, Statistics (Tables) 2, Volume 2, Measurement 3, Percentage 3, Rate 3,
  Time 3, Statistics (Charts) 3 (all 1 mark), Geometry (Area & Perimeter) 3.
- **P6, thin:** Nets 1 (fold into Solids for worksheets), Circles 3, Measurement 3, Rate 3,
  Time 3, Statistics (Tables) 2.

Slice W3 adds blueprints where a sheet would otherwise be mostly repeats. Until then the topic
picker shows how many kinds of question a topic has, and topics with fewer than 3 are offered
only as short sheets.

## Slices

- **W1 — engine + API.** `engine/exam_engine/worksheet.py`: `worksheet_topics(level)` (topics
  with their blueprint counts) and pure seeded `generate_worksheet(level, topic, length, seed)
  -> (document, report)`. The document records `settings.worksheet = {level, topic}` (document
  schema 1.19.0), which also tells swap and regenerate to work the worksheet way: `like` =
  same topic and rung, any blueprint including the same one with new numbers. Invariant test
  `tests/test_invariants_worksheet.py` (one topic, rungs never go down, no repeated parameters,
  every block verifies, marks add up, swap keeps the topic). API: `GET /worksheets/topics?level=`
  and `POST /documents/worksheet`. Score box in the sheet header (total marks, derived).
- **W2 — web.** The New wizard gets Worksheet next to Paper and Exam set: level, topic (with
  counts), length, folder. Opens in the editor; the side panel's Paper tab shows the topic
  instead of sections. e2e: make a worksheet, swap a question, export the PDF.
- **W3 — content.** New blueprints for the thin topics above, P5 first, each with an invariant
  test and goldens the owner checks.
- **W4 — mixed revision.** A worksheet over 2–4 chosen topics, interleaved by rung.
- **Later — P3–P4** (EXA-216, after EXA-215): ladders extended down a level, then P3–P4 papers.

## Not in scope

Answer-only worksheets for marking speed, timed drills, adaptive difficulty, and selling
worksheets separately (the payments epic decides plans).
