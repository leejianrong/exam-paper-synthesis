"""Generation suite for "which chart matches the table" (EXA-199): ``chart_match_bar`` (P5)
and ``chart_match_pie`` (P6).

Schema-valid, load-gated, tagged, deterministic, on no ladder, goldens (a person checks them,
see the PR); the table prints on the paper and the options are charts; they ask multiple
choice themselves, so they go into a paper's MCQ slots as they are, only there, and stay
engine-proven (a tampered option is caught).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from exam_engine import canonical, edits, generate
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.document import verify_snapshot
from exam_engine.ladder import ladder_for
from exam_engine.paper import _fits, as_slot_question, candidates, generate_paper
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {"chart_match_bar": ("P5", "bar"), "chart_match_pie": ("P6", "pie")}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    level, kind = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["syllabus"]["level"] == level
    assert obj["syllabus"]["strand"] == "Data Analysis"
    assert obj["syllabus"]["topic"] == "Statistics (Charts)"
    assert obj["cognitive"]["difficulty"] == "easy"
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == 1
    assert parts[0]["diagram"] is None  # the table is the question, the charts the options
    answer = parts[0]["answer"]
    assert answer["type"] == "choice"
    assert [o["label"] for o in answer["options"]] == ["1", "2", "3", "4"]
    assert all(o["text"] is None and o["diagram"]["kind"] == kind for o in answer["options"])
    assert all(not o["diagram"].get("title") for o in answer["options"])  # no captions
    table = obj["question"]["table"]
    assert len(table["rows"]) == 4 and len(table["headers"]) == 2
    assert obj["validation"]["status"] == "pass"
    assert verify_snapshot(obj) == []


@pytest.mark.parametrize("code", CASES)
def test_deterministic_and_varied(code):
    assert generate(code, 5) == generate(code, 5)
    tables = {json.dumps(generate(code, s)["question"]["table"]) for s in SEEDS}
    assert len(tables) >= len(SEEDS) - 1


@pytest.mark.parametrize("code", CASES)
def test_on_no_ladder_and_no_edits(code):
    assert ladder_for(code) is None
    assert edits.available_ops(generate(code, 3)) == set()


@pytest.mark.parametrize("code", CASES)
def test_worksheet_shows_the_table_and_charts_and_hides_the_answer(code):
    obj = generate(code, 3)
    paper = render_worksheet_html("P", [obj])
    key = render_answer_key_html("P", [obj])
    assert paper.count("<svg") >= 4 and "options-grid" in paper
    assert obj["question"]["table"]["rows"][0][0] in paper
    assert 'class="option option-correct"' not in paper
    assert 'class="option option-correct"' in key


def test_small_charts_fit_the_option_grid():
    """Four charts sit in a 2 x 2 grid: the option charts are drawn on a smaller canvas than a
    question's chart, so their text prints at a readable size."""
    from exam_engine.diagram import render_svg

    for code, widest in (("chart_match_bar", 360), ("chart_match_pie", 360)):
        for seed in range(1, 21):
            for o in generate(code, seed)["question"]["parts"][0]["answer"]["options"]:
                svg = render_svg(o["diagram"])
                width = float(svg.split('width="', 1)[1].split('"', 1)[0])
                assert width <= widest, (code, seed, width)


@pytest.mark.parametrize("code", CASES)
def test_a_tampered_choice_is_caught(code):
    obj = generate(code, 9)
    bad = copy.deepcopy(obj)
    answer = bad["question"]["parts"][0]["answer"]
    answer["correct"] = next(
        o["label"] for o in answer["options"] if o["label"] != answer["correct"]
    )
    assert verify_snapshot(bad) != []
    swapped = copy.deepcopy(obj)
    opts = swapped["question"]["parts"][0]["answer"]["options"]
    right = next(o for o in opts if o["label"] == obj["question"]["parts"][0]["answer"]["correct"])
    other = next(o for o in opts if o is not right)
    right["diagram"] = copy.deepcopy(other["diagram"])
    assert verify_snapshot(swapped) != []


@pytest.mark.parametrize("code", CASES)
def test_they_fill_mcq_slots_only_and_unchanged(code):
    level = CASES[code][0]
    c = next(c for c in candidates(level) if c.code == code)
    assert _fits(c, "mcq") and not _fits(c, "short") and not _fits(c, "structured")
    obj = generate(code, 4)
    assert as_slot_question(obj, "mcq", 1) is obj


@pytest.mark.parametrize("code", CASES)
def test_a_booklet_a_takes_them_as_they_are(code):
    level = CASES[code][0]
    seen = 0
    for seed in range(1, 41):
        doc, _ = generate_paper("p1_booklet_a", level, seed)
        for node in doc["content"]["content"]:
            q = (node.get("attrs") or {}).get("question")
            if q and q["blueprint_code"] == code:
                seen += 1
                assert q["question"]["parts"][0]["answer"]["type"] == "choice"
                assert verify_snapshot(q) == []
    assert seen > 0


@pytest.mark.parametrize("code", CASES)
def test_golden_fixtures(code):
    """Seed-picked params -> expected answer, checked by a person (ADR-0003)."""
    solver = get_solver(code)
    lines = [ln for ln in (GOLDEN / f"{code}.jsonl").read_text().splitlines() if ln.strip()]
    assert len(lines) == 3
    for ln in lines:
        rec = json.loads(ln)
        solution = solver.solve(rec["params"])
        assert solution["answer"] == rec["expected"]["answer"]
        assert solver.validate(rec["params"], solution)["ok"] is True
        assert load_blueprint(code).marks == rec["expected"]["total_marks"]
