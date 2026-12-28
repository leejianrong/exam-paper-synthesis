"""Generation suite for the EXA-198 blueprints (stated answer formats, mixed units, bigger
numbers): schema-valid, load-gated, tagged, off the ladders, overlaps declared, a stated number
of decimal places printed exactly (paper, key, options), multiple choice engine-proven with
the solver's named slips, cosmetic edits, goldens."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from exam_engine import canonical, convert, edits, generate, mcq
from exam_engine.blueprints.base import round_half_up
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.document import verify_snapshot
from exam_engine.errors import EditNotApplicable
from exam_engine.ladder import ladder_for
from exam_engine.paper import overlapping
from exam_engine.pipeline import build_from_params
from exam_engine.render import _fmt_answer, render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object
from exam_engine.units import printed_number

GOLDEN = Path(__file__).parent / "golden"


def _build(code: str, params: dict) -> dict:
    return build_from_params(load_blueprint(code), get_solver(code), 1, params)


SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (level, topic, marks, steps, overlaps)
    "decimals_rounding": ("P5", "Decimals", 1, 2, {"whole_numbers_rounding"}),
    "percentage_nearest": ("P6", "Percentage", 2, 2, {"percentage_of"}),  # EXA-228
    "speed_1dp": ("P6", "Speed", 2, 3, {"speed_minutes", "speed_hmin"}),
    "average_mixed": ("P5", "Average", 2, 3, {"average_easy"}),
    "whole_numbers_large": ("P5", "Whole Numbers", 2, 2, set()),
}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    level, topic, marks, steps, _ = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["syllabus"]["level"] == level and obj["syllabus"]["topic"] == topic
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == marks
    assert sum(m["mark"] for m in parts[0]["marking_scheme"]) == marks
    assert len(parts[0]["solution_steps"]) == steps
    assert parts[0]["diagram"] is None
    assert obj["validation"]["status"] == "pass"
    for text in [parts[0]["text"], *(s["text"] for s in parts[0]["solution_steps"])]:
        assert "{" not in text and "\\(" not in text, text  # filled, and plain text


@pytest.mark.parametrize("code", CASES)
def test_deterministic_varied_off_the_ladders_and_overlaps_declared(code):
    assert generate(code, 5) == generate(code, 5)
    assert len({generate(code, s)["question"]["parts"][0]["text"] for s in SEEDS}) > 1
    assert ladder_for(code) is None
    assert not {"make-harder", "make-easier"} & edits.available_ops(generate(code, 1))
    assert overlapping(code) == CASES[code][4]
    for other in CASES[code][4]:
        assert code in overlapping(other)  # read both ways


def test_round_half_up_is_exact_and_rounds_a_half_up():
    from fractions import Fraction as F

    assert round_half_up(F("2.45"), 1) == F("2.5")
    assert round_half_up(F("2.449"), 1) == F("2.4")
    assert round_half_up(F("13.798"), 2) == F("13.8")
    assert round_half_up(F("0.5"), 0) == 1 and round_half_up(F("-2.5"), 0) == -3
    assert round_half_up(F(1, 3), 2) == F("0.33") and round_half_up(F(2, 3), 2) == F("0.67")


def test_a_stated_number_of_places_prints_exactly_everywhere():
    """dp is honoured: 12.0 and 3.50 keep their final zero on the paper's key, the options and
    a converted copy; money still prints at 2 places; a cm / cm² measure's dp 2 (circles)
    still means "at most 2 places"."""
    assert printed_number({"type": "decimal", "value": 11.0, "dp": 1, "unit": "km/h"}) == "11.0"
    assert printed_number({"type": "decimal", "value": 13.8, "dp": 2, "unit": ""}) == "13.80"
    assert printed_number({"type": "decimal", "value": 19.8, "dp": 2, "unit": "$"}) == "19.80"
    assert printed_number({"type": "decimal", "value": 78.5, "dp": 2, "unit": "cm^2"}) == "78.5"
    assert printed_number({"type": "decimal", "value": 2.5, "dp": None, "unit": ""}) == "2.5"
    # 21 km in 1 h 55 min: 10.956... -> 11.0 km/h
    speed = _build(
        "speed_1dp", {"name": "Ravi", "mode": "run", "distance": 21, "hours": 1, "minutes": 55}
    )
    assert _fmt_answer(speed["question"]["parts"][0]["answer"]) == "11.0 km/h"
    assert "Answer: 11.0 km/h" in render_answer_key_html("Speed", [speed])
    assert "11.0 km/h" not in render_worksheet_html("Speed", [speed])
    assert "11.0 km/h" in json.dumps(convert.to_freeform(speed), ensure_ascii=False)
    options = [o["text"] for o in mcq.to_mcq(speed, 1)["question"]["parts"][0]["answer"]["options"]]
    assert "11.0 km/h" in options
    rounding = _build("decimals_rounding", {"number": 13798, "places": 3, "dp": 2})
    assert _fmt_answer(rounding["question"]["parts"][0]["answer"]) == "13.80"


@pytest.mark.parametrize("code", CASES)
def test_multiple_choice_is_engine_proven_and_names_the_slips(code):
    from_hook = 0
    for seed in range(1, 61):
        obj = generate(code, seed)
        assert mcq.convertible(obj)
        hooked = mcq.common_wrong_answers(obj)
        assert len(hooked) >= 2 and all(why.strip() for _, why in hooked), (code, seed)
        m = mcq.to_mcq(obj, seed)
        assert verify_snapshot(m) == [], (code, seed)
        choice = m["question"]["parts"][0]["answer"]
        texts = [o["text"] for o in choice["options"]]
        assert len(set(texts)) == 4
        correct = next(o["text"] for o in choice["options"] if o["label"] == choice["correct"])
        assert correct == _fmt_answer(obj["question"]["parts"][0]["answer"])
        answer = obj["question"]["parts"][0]["answer"]
        hook_texts = {mcq.answer_text(mcq._with_value(answer, v)) for v, _ in hooked}
        if sum(t in hook_texts for t in texts if t != correct) >= 2:
            from_hook += 1
        assert all("…" not in t for t in texts)
    assert from_hook >= 0.8 * 60, (code, from_hook)


def test_rounding_options_show_a_slip_as_the_pupil_writes_it():
    """A slip with more places than asked prints them all (18.46 for "to 1 decimal place"),
    and a whole-number slip prints without ".0"."""
    seen_more, seen_whole = False, False
    for seed in range(1, 80):
        obj = generate("decimals_rounding", seed)
        dp = obj["parameters"]["dp"]
        if dp == 0:
            continue
        for o in mcq.to_mcq(obj, seed)["question"]["parts"][0]["answer"]["options"]:
            places = len(o["text"].split(".")[1]) if "." in o["text"] else 0
            seen_more |= places > dp
            seen_whole |= places == 0
    assert seen_more and seen_whole


def test_no_percentage_option_passes_100():
    """A share of the pupils cannot pass 100%, so no option does (``mcq_max``): the hook's
    slips and mcq's generic near misses and doubling alike."""
    for seed in range(1, 301):
        obj = generate("percentage_nearest", seed)
        for o in mcq.to_mcq(obj, seed)["question"]["parts"][0]["answer"]["options"]:
            assert float(o["text"].removesuffix("%")) <= 100, (seed, o["text"])


def test_rounding_options_are_real_slips_not_near_misses():
    """Every wrong option of a rounding question is a named slip (the wrong way, one digit at a
    time, another place, not rounded), never mcq's generic fallback, in nearly every copy."""
    generic = ("a near miss", "doubled", "halved", "a place-value slip", "stopped after")
    weak = 0
    for seed in range(1, 201):
        obj = generate("decimals_rounding", seed)
        scheme = mcq.to_mcq(obj, seed)["question"]["parts"][0]["marking_scheme"][0]
        weak += any(g in scheme["description"] for g in generic)
    assert weak <= 20, weak  # 17 today: a few short of three slips that are not a give-away


def test_drivers_are_grown_ups():
    for seed in range(1, 101):
        p = generate("speed_1dp", seed)["parameters"]
        if p["mode"] == "drive":
            assert p["name"].startswith(("Mr ", "Mrs ", "Ms ")), p


def test_speed_rename_is_cosmetic():
    obj = generate("speed_1dp", 4)
    old = obj["parameters"]["name"]
    child = edits.apply("set-cosmetic", obj, changes={"name": "Nurul Aini"})
    text = child["question"]["parts"][0]["text"]
    assert text.count("Nurul Aini") == 2 and old not in text
    assert child["question"]["parts"][0]["answer"] == obj["question"]["parts"][0]["answer"]


def test_an_item_that_does_not_suit_the_measure_is_refused():
    source = generate("average_mixed", 9)  # four parcels, in kg and g
    with pytest.raises(EditNotApplicable, match="Choose one of: parcels"):
        edits.apply("set-cosmetic", source, changes={"item": "ribbons"})
    child = edits.apply("set-cosmetic", source, changes={"item": "watermelons"})
    assert child["question"]["parts"][0]["text"].startswith("Four watermelons weigh")


@pytest.mark.parametrize("code", CASES)
def test_golden_fixtures(code):
    """Params -> expected answer (ADR-0003); checked by hand (make goldens G=...)."""
    solver = get_solver(code)
    lines = [ln for ln in (GOLDEN / f"{code}.jsonl").read_text().splitlines() if ln.strip()]
    assert len(lines) == 3
    for ln in lines:
        rec = json.loads(ln)
        solution = solver.solve(rec["params"])
        assert solution["answer"] == rec["expected"]["answer"]
        assert solver.validate(rec["params"], solution)["ok"] is True
        assert load_blueprint(code).marks == rec["expected"]["total_marks"]
