"""Generation suite for the Money ladder (EXA-218): schema-valid, load-gated, tagged, money
printed as plain text, deterministic, cosmetic names editable, ladder wired, goldens."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest
from exam_engine import canonical, edits, generate
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.errors import EditNotApplicable
from exam_engine.ladder import ladder_for, sibling
from exam_engine.mcq import _eval
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (level, difficulty, cognitive_level, marks, steps, answer types)
    "money_coins": ("P5", "easy", "routine_procedural", 1, 2, {"decimal", "integer"}),
    "money_change": ("P5", "medium", "routine_procedural", 2, 2, {"decimal"}),
    "money_unit_price": ("P5", "medium", "complex_familiar", 2, 3, {"decimal"}),
    "money_least_cost": ("P6", "hard", "non_routine_heuristic", 3, 3, {"decimal"}),
}
RUNGS = ["money_coins", "money_change", "money_unit_price", "money_least_cost"]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    level, difficulty, cognitive, marks, steps, types = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["id"] == f"{code}:{seed}" and obj["blueprint_code"] == code
    assert obj["syllabus"]["level"] == level and obj["syllabus"]["topic"] == "Money"
    assert obj["syllabus"]["strand"] == "Measurement"
    assert obj["cognitive"]["difficulty"] == difficulty
    assert obj["cognitive"]["cognitive_level"] == cognitive
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == marks
    assert sum(m["mark"] for m in parts[0]["marking_scheme"]) == marks
    assert len(parts[0]["solution_steps"]) == steps
    assert parts[0]["diagram"] is None
    assert parts[0]["answer"]["type"] in types and parts[0]["answer"]["value"] > 0
    assert obj["validation"]["status"] == "pass"
    assert obj["provenance"]["llm_used"] is False
    if "name" in obj["parameters"]:
        assert obj["parameters"]["name"] in parts[0]["text"]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_every_step_carries_an_exact_expr_ending_at_the_answer(code, seed):
    part = generate(code, seed)["question"]["parts"][0]
    values = [_eval(s["expr"] or "") for s in part["solution_steps"]]
    assert all(v is not None for v in values)
    assert values[-1] == Fraction(str(part["answer"]["value"]))


@pytest.mark.parametrize("code", CASES)
def test_deterministic_and_varied(code):
    assert generate(code, 5) == generate(code, 5)
    texts = {generate(code, s)["question"]["parts"][0]["text"] for s in SEEDS}
    assert len(texts) > 1


@pytest.mark.parametrize("code", CASES)
def test_money_prints_as_plain_text_at_two_decimal_places(code):
    for seed in range(1, 21):
        obj = generate(code, seed)
        answer = obj["question"]["parts"][0]["answer"]
        sheet = render_worksheet_html("Money", [obj])
        key = render_answer_key_html("Money", [obj])
        assert "Answer:" not in sheet and "Answer:" in key
        part = obj["question"]["parts"][0]
        for text in [part["text"], *(s["text"] for s in part["solution_steps"])]:
            assert "\\(" not in text  # never KaTeX
        if answer["unit"] == "$":
            assert f"${answer['value']:.2f}" in key


@pytest.mark.parametrize("code", [c for c in CASES if "name" in load_blueprint(c).param_roles])
def test_rename_is_cosmetic(code):
    obj = generate(code, 4)
    old = obj["parameters"]["name"]
    child = edits.apply("set-cosmetic", obj, changes={"name": "Nurul Aini"})
    text = child["question"]["parts"][0]["text"]
    assert "Nurul Aini" in text and old not in text
    assert child["question"]["parts"][0]["answer"] == obj["question"]["parts"][0]["answer"]


def test_an_item_swap_that_does_not_suit_the_price_is_refused():
    """set-cosmetic re-solves, so "2 T-shirts at $4.80 each" would pass the maths: the solver's
    cosmetic_problem hook refuses it with a sentence naming items that do suit the price."""
    source = generate("money_change", 5613)
    assert source["parameters"]["price"] == 480
    with pytest.raises(EditNotApplicable, match=r"T-shirts at \$4\.80 each would not be"):
        edits.apply("set-cosmetic", source, changes={"item": "T-shirts"})
    child = edits.apply("set-cosmetic", source, changes={"item": "storybooks"})
    assert "storybooks at $4.80 each" in child["question"]["parts"][0]["text"]
    # validate is the final gate too
    params = {**source["parameters"], "item": "T-shirts"}
    solver = get_solver("money_change")
    assert solver.validate(params, solver.solve(params))["checks"]["price_suits_item"] is False


@pytest.mark.parametrize("code", CASES)
def test_golden_fixtures(code):
    """Params -> expected answer (ADR-0003); the owner checks them by hand (make goldens)."""
    solver = get_solver(code)
    lines = [ln for ln in (GOLDEN / f"{code}.jsonl").read_text().splitlines() if ln.strip()]
    assert lines
    for ln in lines:
        rec = json.loads(ln)
        solution = solver.solve(rec["params"])
        assert solution["answer"] == rec["expected"]["answer"]
        assert solver.validate(rec["params"], solution)["ok"] is True
        assert load_blueprint(code).marks == rec["expected"]["total_marks"]


def test_ladder_is_wired():
    assert ladder_for("money_change") == RUNGS
    for lower, higher in zip(RUNGS, RUNGS[1:], strict=False):
        assert sibling(lower, +1) == higher and sibling(higher, -1) == lower
    assert sibling(RUNGS[0], -1) is None and sibling(RUNGS[-1], +1) is None
    assert {"make-harder", "make-easier"} <= edits.available_ops(generate(RUNGS[1], 1))
    # each step up is harder or worth more marks
    marks = [load_blueprint(c).marks for c in RUNGS]
    assert marks == sorted(marks)
