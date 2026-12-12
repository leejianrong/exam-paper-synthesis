"""Generation suite for the growing-pattern blueprints and the ``pattern`` diagram (EXA-194,
schema 1.18.0): objects are schema-valid, load-gated and tagged for the paper generator, the
figure is drawn from the params, the load gate rejects an inconsistent figure, the snapshot check
catches a changed figure, the multiple-choice copy draws on the distractors hook, and the goldens
hold. The correctness authority is ``test_invariants_patterns.py``; the multi-part goldens run in
``test_multipart_blueprints.py``."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import pytest
from exam_engine import canonical, edits, generate, mcq
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.canonical import CanonicalValidationError
from exam_engine.document import verify_snapshot, wording_differences
from exam_engine.mcq import _eval
from exam_engine.pattern import check_pattern_consistency
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (level, difficulty, marks per part)
    "pattern_figure": ("P5", "easy", [1]),
    "pattern_general": ("P5", "medium", [2]),
    "pattern_reverse": ("P6", "medium", [2]),
    "pattern_structured": ("P5", "hard", [1, 1, 2]),
    "pattern_tiles_structured": ("P5", "hard", [2, 2]),
}
SINGLE = ["pattern_figure", "pattern_general", "pattern_reverse"]


def figure(obj: dict) -> dict:
    q = obj["question"]
    return q.get("diagram") or q["parts"][0]["diagram"]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_draws_its_pattern(code, seed):
    level, difficulty, marks = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["schema_version"] == "1.18.0"
    assert obj["syllabus"]["level"] == level
    assert obj["syllabus"]["topic"] == "Patterns"
    assert obj["cognitive"]["difficulty"] == difficulty
    assert [p["marks"] for p in obj["question"]["parts"]] == marks
    assert all(p["answer"]["type"] == "integer" for p in obj["question"]["parts"])
    assert figure(obj)["type"] == "pattern"
    assert verify_snapshot(obj) == [] and wording_differences(obj) == []


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_every_step_carries_an_exact_expr_ending_at_the_answer(code, seed):
    for part in generate(code, seed)["question"]["parts"]:
        values = [_eval(s["expr"] or "") for s in part["solution_steps"]]
        assert all(v is not None for v in values)
        assert values[-1] == part["answer"]["value"]


@pytest.mark.parametrize("code", CASES)
def test_deterministic_and_varied(code):
    assert generate(code, 5) == generate(code, 5)
    figures = {json.dumps(figure(generate(code, s))) for s in range(1, 30)}
    assert len(figures) > 1


@pytest.mark.parametrize("code", CASES)
def test_the_figures_print_on_the_worksheet_and_in_the_key(code):
    obj = generate(code, 3)
    for html in (render_worksheet_html("P", [obj]), render_answer_key_html("P", [obj])):
        assert html.count('data-figure="') >= 3
        assert "Figure 1" in html and "Figure 3" in html


def test_the_structured_table_is_blank_on_the_paper_and_filled_in_the_key():
    obj = generate("pattern_structured", 4)
    a = obj["question"]["parts"][0]["answer"]["value"]
    assert f"<td>{a}</td>" not in render_worksheet_html("P", [obj])
    assert f"<td>{a}</td>" in render_answer_key_html("P", [obj])


@pytest.mark.parametrize("code", CASES)
def test_rename_is_cosmetic(code):
    obj = next(o for s in range(1, 50) if (o := generate(code, s))["parameters"]["name"] != "Zara")
    child = edits.apply("set-cosmetic", obj, changes={"name": "Zara"})
    q = child["question"]
    printed = " ".join([q["stem"] or ""] + [p["text"] for p in q["parts"]])
    assert "Zara" in printed
    assert [p["answer"] for p in q["parts"]] == [p["answer"] for p in obj["question"]["parts"]]
    assert figure(child) == figure(obj)


@pytest.mark.parametrize("code", SINGLE)
def test_golden_fixtures(code):
    """Hand-verified params -> expected answer (ADR-0003)."""
    solver = get_solver(code)
    lines = [ln for ln in (GOLDEN / f"{code}.jsonl").read_text().splitlines() if ln.strip()]
    assert len(lines) == 3
    for ln in lines:
        rec = json.loads(ln)
        solution = solver.solve(rec["params"])
        assert solution["answer"] == rec["expected"]["answer"]
        assert solver.validate(rec["params"], solution)["ok"] is True
        assert load_blueprint(code).marks == rec["expected"]["total_marks"]


# ------------------------------------------------------------------ the figure and its gate


def _spec() -> dict:
    return json.loads(json.dumps(figure(generate("pattern_figure", 3))))


@pytest.mark.parametrize(
    ("change", "fails"),
    [
        (lambda s: s.update(figures=s["figures"][:1]), "figure_count_2_to_4"),
        (lambda s: s["figures"][1].update(label="Figure 1"), "labels_unique"),
        (lambda s: s["figures"][0].update(rods=[[0, 0, 3, 0]], dots=[], tiles=[]), "rods"),
        (lambda s: s["figures"][0].update(rods=[[0, 0, 1, 0], [1, 0, 0, 0]]), "rods_distinct"),
        (lambda s: s["figures"][0].update(dots=[[0, 0], [0, 0]]), "dots_distinct"),
        (lambda s: s["figures"][0].update(tiles=[{"col": 0, "row": 0}] * 2), "tiles_distinct"),
        (lambda s: s["figures"][0].update(rods=[], dots=[], tiles=[]), "figures_not_empty"),
    ],
)
def test_the_load_gate_rejects_an_inconsistent_pattern(change, fails):
    spec = _spec()
    change(spec)
    checks = check_pattern_consistency(spec)
    assert any(not ok for name, ok in checks.items() if name.startswith(fails)), checks


def test_tiles_need_the_square_lattice_and_triangle_rods_their_own_steps():
    tri = {"type": "pattern", "lattice": "triangle", "figures": []}
    tri["figures"] = [
        {"label": "Figure 1", "rods": [[0, 1, 2, 1], [0, 1, 1, 0], [1, 0, 2, 1]]},
        {"label": "Figure 2", "rods": [[0, 1, 1, 1]]},  # half a side: not a rod
    ]
    assert check_pattern_consistency(tri)["rods_one_unit_long"] is False
    tri["figures"][1] = {"label": "Figure 2", "tiles": [{"col": 0, "row": 0}]}
    checks = check_pattern_consistency(tri)
    assert checks["rods_one_unit_long"] and not checks["tiles_on_square_lattice"]


def test_a_changed_figure_fails_the_load_gate_and_the_snapshot_check():
    obj = generate("pattern_reverse", 5)
    bad = json.loads(json.dumps(obj))
    bad["question"]["parts"][0]["diagram"]["figures"][1]["label"] = "Figure 1"
    with pytest.raises(CanonicalValidationError, match="labels_unique"):
        canonical.load(bad)
    moved = json.loads(json.dumps(obj))
    fig = moved["question"]["parts"][0]["diagram"]["figures"][0]
    key = next(k for k in ("rods", "dots", "tiles") if fig.get(k))
    fig[key] = fig[key][:-1]  # one stick, dot or tile fewer: still a valid figure
    canonical.load(moved)
    assert verify_snapshot(moved) == [
        "the figure does not match the engine's figure for these parameters"
    ]


# ------------------------------------------------------------------ multiple choice


@pytest.mark.parametrize("code", SINGLE)
def test_the_multiple_choice_copy_is_proven_and_uses_the_hook(code):
    from_hook = 0
    for seed in range(1, 101):
        obj = generate(code, seed)
        hooked = mcq.common_wrong_answers(obj)
        assert hooked and all(why.strip() for _, why in hooked), seed
        answer = obj["question"]["parts"][0]["answer"]
        hook_texts = {mcq.answer_text(mcq._with_value(answer, v)) for v, _ in hooked}
        m = mcq.to_mcq(obj, seed)
        assert verify_snapshot(m) == [] and wording_differences(m) == [], seed
        assert m["question"]["parts"][0]["diagram"] == obj["question"]["parts"][0]["diagram"]
        choice = m["question"]["parts"][0]["answer"]
        wrong = [o["text"] for o in choice["options"] if o["label"] != choice["correct"]]
        from_hook += sum(t in hook_texts for t in wrong) >= 2
    assert from_hook >= 80


def test_a_named_mistake_is_rederived_from_the_printed_question():
    """Figure 1's count times the figure number: read Figure 1's count off the drawn figure."""
    for seed in range(1, 101):
        obj = generate("pattern_general", seed)
        text = obj["question"]["parts"][0]["text"]
        k = int(text.rsplit("Figure ", 1)[1].rstrip("?"))
        fig1 = figure(obj)["figures"][0]
        if "grey" in text:
            first = sum(t.get("shaded", False) for t in fig1["tiles"])
        elif "dots" in text:
            first = len(fig1["dots"])
        else:
            first = len(fig1.get("rods") or fig1.get("tiles"))
        reasons = [why for v, why in mcq.common_wrong_answers(obj) if v == Fraction(first * k)]
        assert any("Figure 1" in why for why in reasons), (seed, text, reasons)


@pytest.mark.parametrize("code", ["pattern_structured", "pattern_tiles_structured"])
def test_the_structured_questions_are_not_turned_into_multiple_choice(code):
    with pytest.raises(Exception, match="not applicable"):
        mcq.to_mcq(generate(code, 1), 1)
