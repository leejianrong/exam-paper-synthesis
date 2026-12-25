"""Generation suite for the EXA-228 (W3b) P5 blueprints in Volume, Area & Perimeter and
Measurement: a cuboid's missing edge, the litres in a tank, the water level after pouring, the
area of a triangle, a shaded composite, a rectangle's missing side, sums in compound units and
a measurement as a decimal of the larger unit.

Schema-valid, load-gated, tagged as their YAML says, deterministic, on no difficulty ladder,
routed to the paper slots their marks allow, engine-proven as multiple choice (its wrong
options mostly the hook's named slips, the answer's place telling nothing within each question
form), a redrawn figure caught, overlaps declared, and the golden fixtures (regression anchors;
a person checks them, see the PR).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from exam_engine import canonical, edits, generate, mcq, paper
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.document import verify_snapshot, wording_differences
from exam_engine.ladder import ladder_for
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (topic, difficulty, marks, answer types, figure, the parameter picking the form)
    "volume_cuboid_edge": ("Volume", "medium", 2, {"integer"}, "solid", "unknown"),
    "volume_liquid": ("Volume", "medium", 2, {"integer", "decimal"}, "solid", "form"),
    "volume_pour": ("Volume", "hard", 3, {"integer"}, "panels", "form"),
    "triangle_area": (
        "Geometry (Area & Perimeter)",
        "easy",
        1,
        {"integer"},
        "geometry_figure",
        "shape",
    ),
    "shaded_area": (
        "Geometry (Area & Perimeter)",
        "hard",
        3,
        {"integer"},
        "geometry_figure",
        "template",
    ),
    "rectangle_missing_side": (
        "Geometry (Area & Perimeter)",
        "medium",
        2,
        {"integer"},
        "geometry_figure",
        "template",
    ),
    "measurement_compound": ("Measurement", "medium", 2, {"compound"}, None, "form"),
    "measurement_to_decimal": ("Measurement", "easy", 1, {"decimal"}, None, "pair"),
}
OVERLAPS = {
    "volume_liquid": {"volume_medium", "volume_structured"},
    "volume_pour": {"tap_tank_structured", "volume_hard", "volume_structured"},
    "triangle_area": {"geometry_area_easy"},
    "rectangle_missing_side": {"geometry_area_perimeter"},
    "measurement_compound": {"measure_left_mixed"},
    "measurement_to_decimal": {"measurement_conversion"},
}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    topic, difficulty, marks, atypes, figure, _ = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["id"] == f"{code}:{seed}" and obj["blueprint_code"] == code
    assert obj["syllabus"]["level"] == "P5" and obj["syllabus"]["topic"] == topic
    assert obj["cognitive"]["difficulty"] == difficulty
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == marks
    assert parts[0]["answer"]["type"] in atypes
    assert (parts[0]["diagram"] or {}).get("type") == figure
    assert obj["validation"]["status"] == "pass"
    assert obj["provenance"]["llm_used"] is False
    assert verify_snapshot(obj) == []


@pytest.mark.parametrize("code", CASES)
def test_deterministic_and_varied(code):
    assert generate(code, 5) == generate(code, 5)
    seen = {json.dumps(generate(code, s)["question"], sort_keys=True) for s in SEEDS}
    assert len(seen) >= len(SEEDS) - 1  # a small question space may repeat once


@pytest.mark.parametrize("code", CASES)
def test_every_question_form_appears(code):
    key = CASES[code][5]
    schema = load_blueprint(code).parameter_schema["properties"][key]
    forms = {generate(code, s)["parameters"][key] for s in range(1, 61)}
    assert forms == set(schema["enum"]), forms


@pytest.mark.parametrize("code", CASES)
def test_on_no_ladder_so_no_harder_or_easier(code):
    assert ladder_for(code) is None
    for seed in SEEDS:
        ops = edits.available_ops(generate(code, seed))
        assert "make-harder" not in ops and "make-easier" not in ops
        assert "toggle-diagram" not in ops  # every figure here is part of the question


@pytest.mark.parametrize("code", CASES)
def test_worksheet_hides_the_answer_and_the_key_shows_it(code):
    obj = generate(code, 3)
    assert "Answer:" not in render_worksheet_html("P", [obj])
    assert "Answer:" in render_answer_key_html("P", [obj])


def test_they_fill_p5_and_p6_slots_of_their_marks():
    for level in ("P5", "P6"):
        pool = {c.code: c for c in paper.candidates(level)}
        for code, case in CASES.items():
            c = pool[code]
            assert c.marks == case[2] and paper._fits(c, "short"), code
            assert paper._fits(c, "mcq"), code  # every answer type converts


@pytest.mark.parametrize("code", OVERLAPS)
def test_overlaps_are_declared_and_read_both_ways(code):
    assert set(load_blueprint(code).overlaps) == OVERLAPS[code]
    for other in OVERLAPS[code]:
        assert code in paper.overlapping(other), (code, other)


@pytest.mark.parametrize("code", CASES)
def test_multiple_choice_is_engine_proven_and_mostly_named_slips(code):
    from_hook = 0
    seeds = range(1, 61)
    for seed in seeds:
        obj = generate(code, seed)
        hooked = mcq.common_wrong_answers(obj)
        assert hooked and all(why.strip() for _, why in hooked), (code, seed)
        answer = obj["question"]["parts"][0]["answer"]
        hook_texts = {mcq.answer_text(mcq._with_value(answer, v)) for v, _ in hooked}
        m = mcq.to_mcq(obj, seed)
        assert verify_snapshot(m) == [], (code, seed)
        choice = m["question"]["parts"][0]["answer"]
        texts = [o["text"] for o in choice["options"]]
        assert len(set(texts)) == 4 and mcq.answer_text(answer) in texts
        wrong = [o["text"] for o in choice["options"] if o["label"] != choice["correct"]]
        from_hook += sum(t in hook_texts for t in wrong) >= 2
    assert from_hook >= 0.75 * len(seeds), (code, from_hook)


@pytest.mark.parametrize("code", CASES)
def test_the_answers_place_tells_nothing_within_each_question_form(code):
    """EXA-156 per form: over 300 seeds, the answer is the smallest or the largest option at
    most 45% of the time each, and sits in every place at least 3% of the time."""
    places: dict[str, list[int]] = {}
    for seed in range(1, 301):
        obj = generate(code, seed)
        form = obj["parameters"][CASES[code][5]]
        answer = mcq.to_mcq(obj, seed)["question"]["parts"][0]["answer"]
        places.setdefault(form, []).append(int(answer["correct"]))
    for form, seen in places.items():
        share = {p: seen.count(p) / len(seen) for p in (1, 2, 3, 4)}
        assert share[1] <= 0.45 and share[4] <= 0.45, (form, share)
        assert min(share.values()) >= 0.03, (form, share)


@pytest.mark.parametrize("code", [c for c, case in CASES.items() if case[4]])
def test_a_redrawn_figure_is_caught(code):
    """The figure is the question: a dimension changed is not what the engine prints, so the
    saved copy is marked "Not verified" (EXA-157)."""
    obj = generate(code, 6)
    moved = copy.deepcopy(obj)
    spec = moved["question"]["parts"][0]["diagram"]
    if spec["type"] == "panels":
        spec = spec["panels"][-1]["figure"]
    if spec["type"] == "solid":
        spec["dims"]["length"] += 5
    else:
        spec["points"][0]["x"] += 1
    assert wording_differences(obj) == []
    assert wording_differences(moved) == ["figure"]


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
