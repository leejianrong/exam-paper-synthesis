"""Generation suite for the EXA-196 one-mark Booklet A blueprints: numerals and words, place
value, number lines, a bus timetable and ordering mixed units.

Schema-valid, load-gated, tagged at P5 with 1 mark, deterministic, on no difficulty ladder,
routed to the right paper slots (a blueprint that asks multiple choice itself goes only in
multiple-choice slots), engine-proven against tampering, and the golden fixtures (regression
anchors; a person checks them, see the PR).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from exam_engine import canonical, edits, generate, mcq, paper
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.document import verify_snapshot
from exam_engine.ladder import ladder_for
from exam_engine.render import render_answer_key_html, render_worksheet_html
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (topic, strand, answer type, figure)
    "whole_numbers_numerals": ("Whole Numbers", "Number and Algebra", "choice", None),
    "whole_numbers_place_value": ("Whole Numbers", "Number and Algebra", "choice", None),
    "decimals_place_value": ("Decimals", "Number and Algebra", "choice", None),
    "decimals_number_line": ("Decimals", "Number and Algebra", "decimal", "number_line"),
    "fractions_number_line": ("Fractions", "Fractions", "choice", "number_line"),
    "bus_timetable": ("Time", "Measurement", "choice", None),
    "measurement_order": ("Measurement", "Measurement", "choice", None),
}
OWN_CHOICE = [c for c, case in CASES.items() if case[2] == "choice"]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    topic, strand, atype, figure = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["id"] == f"{code}:{seed}" and obj["blueprint_code"] == code
    assert obj["syllabus"]["level"] == "P5" and obj["syllabus"]["topic"] == topic
    assert obj["syllabus"]["strand"] == strand
    assert obj["cognitive"]["difficulty"] == "easy"
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == 1
    assert parts[0]["answer"]["type"] == atype
    assert (parts[0]["diagram"] or {}).get("type") == figure
    assert ("table" in obj["question"]) == (code == "bus_timetable")
    assert obj["validation"]["status"] == "pass"
    assert obj["provenance"]["llm_used"] is False
    assert verify_snapshot(obj) == []


@pytest.mark.parametrize("code", CASES)
def test_deterministic_and_varied(code):
    assert generate(code, 5) == generate(code, 5)
    seen = {json.dumps(generate(code, s)["question"], sort_keys=True) for s in SEEDS}
    assert len(seen) == len(SEEDS)


@pytest.mark.parametrize("code", CASES)
def test_on_no_ladder_so_no_harder_or_easier(code):
    assert ladder_for(code) is None
    for seed in SEEDS:
        ops = edits.available_ops(generate(code, seed))
        assert "make-harder" not in ops and "make-easier" not in ops


@pytest.mark.parametrize("code", CASES)
def test_worksheet_hides_the_answer_and_the_key_shows_it(code):
    obj = generate(code, 3)
    assert "Answer:" not in render_worksheet_html("P", [obj])
    assert "Answer:" in render_answer_key_html("P", [obj])


def test_choice_blueprints_go_only_in_multiple_choice_slots():
    pool = {c.code: c for c in paper.candidates("P5")}
    for code in CASES:
        c = pool[code]
        assert paper._fits(c, "mcq"), code
        assert paper._fits(c, "short") == (code == "decimals_number_line"), code


@pytest.mark.parametrize("seed", range(1, 41))
def test_the_number_line_converts_to_engine_proven_multiple_choice(seed):
    obj = generate("decimals_number_line", seed)
    m = mcq.to_mcq(obj, seed)
    assert verify_snapshot(m) == []
    texts = [o["text"] for o in m["question"]["parts"][0]["answer"]["options"]]
    assert len(set(texts)) == 4 and mcq.answer_text(obj["question"]["parts"][0]["answer"]) in texts


@pytest.mark.parametrize("code", OWN_CHOICE)
def test_a_changed_option_or_correct_label_is_caught(code):
    obj = generate(code, 4)
    answer = obj["question"]["parts"][0]["answer"]
    moved = copy.deepcopy(obj)
    other = next(o["label"] for o in answer["options"] if o["label"] != answer["correct"])
    moved["question"]["parts"][0]["answer"]["correct"] = other
    assert verify_snapshot(moved) != []
    reworded = copy.deepcopy(obj)
    reworded["question"]["parts"][0]["answer"]["options"][0]["text"] += " 0"
    assert verify_snapshot(reworded) != []


@pytest.mark.parametrize("code", ["decimals_number_line", "fractions_number_line"])
def test_a_redrawn_number_line_is_caught(code):
    """The number line is the question: an arrow moved to another tick loses the proof."""
    obj = generate(code, 6)
    moved = copy.deepcopy(obj)
    spec = moved["question"]["parts"][0]["diagram"]
    step = (spec["end"] - spec["start"]) / spec["divisions"]
    spec["marked_points"][0]["at"] = round(spec["marked_points"][0]["at"] - step, 6)
    assert verify_snapshot(moved) != []


def test_a_renamed_timetable_passenger_keeps_the_options():
    obj = generate("bus_timetable", 2)
    renamed = edits.apply("set-cosmetic", obj, changes={"name": "Zara"})
    assert renamed["question"]["parts"][0]["text"].startswith("Zara ")
    assert renamed["question"]["parts"][0]["answer"] == obj["question"]["parts"][0]["answer"]
    assert verify_snapshot(renamed) == []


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


# --- the answer cannot be guessed from the options (PR #306 review) -------------------------


def _places(code: str, seeds: range) -> dict[str, float]:
    got = [generate(code, s)["question"]["parts"][0]["answer"]["correct"] for s in seeds]
    return {p: got.count(p) / len(got) for p in ("1", "2", "3", "4")}


def test_the_answer_is_in_every_place_about_as_often():
    """Options print in order of size, so the slips are chosen to put the answer in each
    place about a quarter of the time: over 800 seeds each place holds 15-35%."""
    share = _places("whole_numbers_numerals", range(1, 801))
    assert all(0.15 <= v <= 0.35 for v in share.values()), share


def test_the_timetable_answer_is_in_every_place_for_each_question_type():
    """Options print in time order. Within each question type (how long; the latest bus) the
    answer is in each place 15-35% of the time, so "the earliest time" or "the longest" is no
    shortcut; the two types come about equally often. Nor is "of the options in the starting
    stop's row, the earliest" (latest-bus questions): it scores at most 40%."""
    seen: dict[str, list[str]] = {"duration": [], "latest": []}
    row_right = 0
    for seed in range(1, 801):
        obj = generate("bus_timetable", seed)
        part = obj["question"]["parts"][0]
        seen[obj["parameters"]["ask"]].append(part["answer"]["correct"])
        if obj["parameters"]["ask"] == "latest":
            text = json.dumps(obj["question"])
            row = next(r for r in obj["question"]["table"]["rows"] if f"bus at {r[0]}" in text)
            in_row = [o["label"] for o in part["answer"]["options"] if o["text"] in row[1:]]
            row_right += bool(in_row) and in_row[0] == part["answer"]["correct"]
    assert all(0.4 <= len(got) / 800 <= 0.6 for got in seen.values())
    assert row_right <= 0.4 * len(seen["latest"]), row_right / len(seen["latest"])
    for ask, got in seen.items():
        share = {p: got.count(p) / len(got) for p in ("1", "2", "3", "4")}
        assert all(0.15 <= v <= 0.35 for v in share.values()), (ask, share)


def _groups_apart(a: int, b: int) -> int:
    x, y = str(a).zfill(9), str(b).zfill(9)
    return sum(x[i : i + 3] != y[i : i + 3] for i in range(0, 9, 3))


def test_the_answer_is_not_the_option_one_group_from_all_the_others():
    """Every slip changes one or two groups of the answer, so if the options were the answer
    and three one-group slips, the answer alone would be one group away from all three others
    and could be picked without reading the number. Picking that lone "hub" must do no better
    than chance."""
    seeds, hub_right, lone_hubs = range(1, 801), 0, 0
    for seed in seeds:
        answer = generate("whole_numbers_numerals", seed)["question"]["parts"][0]["answer"]
        texts = {o["label"]: o["text"] for o in answer["options"]}
        if not texts["1"][0].isdigit():
            continue  # the options are words
        values = {k: int(t.replace(" ", "")) for k, t in texts.items()}
        hubs = [
            k
            for k, v in values.items()
            if all(_groups_apart(v, w) == 1 for j, w in values.items() if j != k)
        ]
        if len(hubs) == 1:
            lone_hubs += 1
            hub_right += hubs[0] == answer["correct"]
    assert hub_right <= 0.4 * max(lone_hubs, 1) and hub_right <= 0.1 * len(seeds)


def test_the_answer_is_not_the_option_nearest_all_the_others():
    """A looser shortcut: pick the option that differs from the other three in the fewest
    groups in all (a guess among ties). It must score at most about 35%."""
    seeds, score, asked = range(1, 801), 0.0, 0
    for seed in seeds:
        answer = generate("whole_numbers_numerals", seed)["question"]["parts"][0]["answer"]
        texts = {o["label"]: o["text"] for o in answer["options"]}
        if not texts["1"][0].isdigit():
            continue  # the options are words
        asked += 1
        values = {k: int(t.replace(" ", "")) for k, t in texts.items()}
        far = {k: sum(_groups_apart(v, w) for w in values.values()) for k, v in values.items()}
        nearest = [k for k in far if far[k] == min(far.values())]
        score += (answer["correct"] in nearest) / len(nearest)
    assert score <= 0.35 * asked, score / asked


def test_an_order_and_its_reverse_are_not_a_clue():
    """Two options that are each other's reverse would tell a pupil the answer is one of them.
    When such a pair shows, the answer is in it at most half the time."""
    pairs, in_pair = 0, 0
    for seed in range(1, 801):
        answer = generate("measurement_order", seed)["question"]["parts"][0]["answer"]
        orders = {o["label"]: o["text"].split(", ") for o in answer["options"]}
        found = [(a, b) for a in orders for b in orders if a < b and orders[a] == orders[b][::-1]]
        if found:
            pairs += 1
            in_pair += any(answer["correct"] in pair for pair in found)
    assert in_pair <= 0.5 * max(pairs, 1), (in_pair, pairs)
