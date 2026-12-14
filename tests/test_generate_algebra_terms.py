"""Generation suite for the algebra blueprints answered in terms of a letter (EXA-197):
schema-valid, load-gated, tagged at P6 Algebra, deterministic, on no ladder, an ``expression``
answer in one letter (so multiple choice works), letters typeset in KaTeX, the figure drawn,
names cosmetic, and the goldens (regression anchors awaiting the owner's check)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from exam_engine import canonical, edits, generate
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.document import verify_snapshot
from exam_engine.expression import letter_parts
from exam_engine.ladder import ladder_for
from exam_engine.mcq import convertible, to_mcq
from exam_engine.pipeline import build_from_params
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (difficulty, cognitive_level, marks, worked steps, figure)
    "algebra_in_terms": ("easy", "routine_procedural", 1, 1, False),
    "algebra_simplify": ("easy", "routine_procedural", 1, 2, False),
    "algebra_terms_story": ("medium", "complex_familiar", 2, 2, False),
    "algebra_terms_figure": ("medium", "complex_familiar", 2, 2, True),
}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    difficulty, level, marks, n_steps, figure = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["id"] == f"{code}:{seed}" and obj["blueprint_code"] == code
    assert obj["syllabus"]["level"] == "P6" and obj["syllabus"]["topic"] == "Algebra"
    assert obj["cognitive"]["difficulty"] == difficulty
    assert obj["cognitive"]["cognitive_level"] == level
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == marks
    assert sum(m["mark"] for m in parts[0]["marking_scheme"]) == marks
    assert len(parts[0]["solution_steps"]) == n_steps
    assert all(s["text"].strip() for s in parts[0]["solution_steps"])
    assert (parts[0]["diagram"] is not None) == figure
    answer = parts[0]["answer"]
    assert answer["type"] == "expression"
    letter = letter_parts(answer)
    assert letter is not None and letter[1] >= 1 and letter[1].denominator == 1
    assert letter[0] == obj["parameters"]["letter"]
    assert convertible(obj)
    assert obj["validation"]["status"] == "pass"
    assert obj["provenance"]["llm_used"] is False
    text = parts[0]["text"]
    assert rf"\({letter[0]}\)" in text or code == "algebra_simplify"
    assert text.count(r"\(") == text.count(r"\)")
    assert " × " not in text and r"\times" not in text  # 5n, never 5 × n


@pytest.mark.parametrize("code", CASES)
def test_every_answer_unit_is_declared(code):
    declared = load_blueprint(code).answer
    units = declared.get("units") or [declared["unit"]]
    got = {generate(code, s)["question"]["parts"][0]["answer"]["unit"] for s in range(1, 61)}
    assert got <= set(units), (code, got, units)
    if code == "algebra_terms_figure":
        assert got == {"cm", "cm^2"}


@pytest.mark.parametrize("code", CASES)
def test_deterministic_and_varied(code):
    assert generate(code, 5) == generate(code, 5)
    texts = {generate(code, s)["question"]["parts"][0]["text"] for s in SEEDS}
    assert len(texts) > 1


@pytest.mark.parametrize("code", CASES)
def test_the_key_prints_the_expression_and_the_paper_does_not(code):
    obj = generate(code, 3)
    sheet = render_worksheet_html("Algebra", [obj])
    key = render_answer_key_html("Algebra", [obj])
    assert "Answer:" not in sheet and "Answer:" in key
    if CASES[code][4]:
        assert "<svg" in sheet  # the figure is on the paper


@pytest.mark.parametrize("code", CASES)
def test_on_no_ladder(code):
    assert ladder_for(code) is None
    assert not {"make-harder", "make-easier"} & edits.available_ops(generate(code, 1))


def test_rename_is_cosmetic():
    obj = generate("algebra_in_terms", 4)
    old = obj["parameters"]["names"]
    child = edits.apply("set-cosmetic", obj, changes={"names": ["Nurul Aini", "Wei Ming"]})
    text = child["question"]["parts"][0]["text"]
    assert "Nurul Aini" in text and "Wei Ming" in text
    assert all(n not in text for n in old)
    assert child["question"]["parts"][0]["answer"] == obj["question"]["parts"][0]["answer"]


@pytest.mark.parametrize("code", CASES)
def test_golden_fixtures(code):
    """Params -> expected answer (ADR-0003); regression anchors awaiting the owner's check."""
    solver = get_solver(code)
    lines = [ln for ln in (GOLDEN / f"{code}.jsonl").read_text().splitlines() if ln.strip()]
    assert len(lines) == 3
    for ln in lines:
        rec = json.loads(ln)
        solution = solver.solve(rec["params"])
        assert solution["answer"] == rec["expected"]["answer"]
        assert solver.validate(rec["params"], solution)["ok"] is True
        assert load_blueprint(code).marks == rec["expected"]["total_marks"]


def test_multiple_choice_golden_fixtures():
    """One Booklet A multiple-choice copy of each: the four options exactly as printed, and
    which is correct (regression anchors awaiting the owner's check)."""
    lines = [ln for ln in (GOLDEN / "mcq" / "algebra_terms.jsonl").read_text().splitlines() if ln]
    assert len(lines) == len(CASES)
    for ln in lines:
        rec = json.loads(ln)
        code = rec["code"]
        obj = build_from_params(load_blueprint(code), get_solver(code), rec["seed"], rec["params"])
        m = to_mcq(obj, rec["mcq_seed"])
        answer = m["question"]["parts"][0]["answer"]
        assert [o["text"] for o in answer["options"]] == rec["expected"]["options"]
        assert answer["correct"] == rec["expected"]["correct"]
        assert verify_snapshot(m) == []
