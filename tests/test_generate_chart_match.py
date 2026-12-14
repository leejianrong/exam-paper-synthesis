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
from exam_engine.diagram import render_svg
from exam_engine.document import verify_snapshot
from exam_engine.ladder import ladder_for
from exam_engine.paper import _fits, as_slot_question, candidates, generate_paper
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object
from svg_labels import collisions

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


def _width(svg: str) -> float:
    return float(svg.split('width="', 1)[1].split('"', 1)[0])


def test_small_charts_fit_the_option_grid():
    """Four charts sit in a 2 x 2 grid: drawn as options they are on a smaller canvas than a
    question's chart, so their text prints at a readable size. Drawn anywhere else (a sourced
    chart, the editor's figure endpoint without ``option``) they are as they always were."""
    for code in CASES:
        for seed in range(1, 21):
            for o in generate(code, seed)["question"]["parts"][0]["answer"]["options"]:
                assert _width(render_svg(o["diagram"], option=True)) <= 400, (code, seed)
                assert _width(render_svg(o["diagram"])) in (460, 560)
                assert render_svg(o["diagram"]) == render_svg(o["diagram"], option=False)
    paper = render_worksheet_html("P", [generate("chart_match_pie", 1)])
    assert paper.count('width="560"') == 0  # the paper draws its options small


SOURCED = {
    "long category names": {
        "type": "chart",
        "kind": "bar",
        "x_axis": {
            "title": "Club",
            "categories": ["Swimming club", "Chess club", "Drama club", "Robotics"],
        },
        "y_axis": {"title": "Number of members", "min": 0, "max": 50, "step": 10},
        "series": [{"name": "Members", "values": [30, 10, 40, 20]}],
    },
    "a titled pie of names only": {
        "type": "chart",
        "kind": "pie",
        "title": "Favourite colours of pupils in Class 5A",
        "sectors": [
            {"label": name, "value": v, "show_value": False}
            for name, v in (("Red", 3), ("Blue", 2), ("Green", 2), ("Yellow", 1))
        ],
    },
}


@pytest.mark.parametrize("case", SOURCED)
def test_a_sourced_chart_draws_clean_as_a_figure_and_as_an_option(case):
    """A teacher's chart: as a question figure it is drawn as before; as a picture option its
    small canvas still keeps every label clear of the others and inside the viewBox."""
    spec = SOURCED[case]
    canonical.load_diagram(spec)
    assert _width(render_svg(spec)) in (460, 560)
    for option in (False, True):
        assert collisions(render_svg(spec, option=option)) == [], (case, option)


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
