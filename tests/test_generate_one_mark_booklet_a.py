"""Generation suite for the EXA-220 one-mark blueprints in Fractions, Statistics (Charts) and
Geometry (Angles): a fraction of a set, equivalent fractions, one operation on fractions,
dividing fractions (P6), the change on a line graph, angles in a right angle and the angles of
a parallelogram, rhombus or trapezium.

Schema-valid, load-gated, tagged with 1 mark, deterministic, on no difficulty ladder, routed
to both multiple-choice and short-answer slots, engine-proven as multiple choice (its wrong
options mostly the hook's named slips), engine-proven against a redrawn figure, and the golden
fixtures (regression anchors; a person checks them, see the PR).
"""

from __future__ import annotations

import copy
import json
import re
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
    # code: (level, topic, strand, answer type, figure)
    "fractions_of_set": ("P5", "Fractions", "Fractions", "integer", None),
    "fractions_equivalent": ("P5", "Fractions", "Fractions", "integer", None),
    "fractions_compute": ("P5", "Fractions", "Fractions", "fraction", None),
    "fractions_divide": ("P6", "Fractions", "Fractions", "fraction", None),
    "line_graph_read": ("P5", "Statistics (Charts)", "Data Analysis", "integer", "chart"),
    "geometry_angle_right": ("P5", "Geometry (Angles)", "Geometry", "integer", "geometry_figure"),
    "geometry_angle_quadrilateral": (
        "P5",
        "Geometry (Angles)",
        "Geometry",
        "integer",
        "geometry_figure",
    ),
}
FIGURES = [c for c, case in CASES.items() if case[4]]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    level, topic, strand, atype, figure = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["id"] == f"{code}:{seed}" and obj["blueprint_code"] == code
    assert obj["syllabus"]["level"] == level and obj["syllabus"]["topic"] == topic
    assert obj["syllabus"]["strand"] == strand
    assert obj["cognitive"]["difficulty"] == "easy"
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == 1
    assert parts[0]["answer"]["type"] == atype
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


def test_they_fill_one_mark_multiple_choice_and_short_answer_slots():
    for level in ("P5", "P6"):
        pool = {c.code: c for c in paper.candidates(level)}
        for code, case in CASES.items():
            if level == "P5" and case[0] == "P6":
                assert code not in pool, code  # a P6 blueprint stays out of a P5 paper
                continue
            c = pool[code]
            assert c.marks == 1 and paper._fits(c, "mcq") and paper._fits(c, "short"), code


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
        hook_texts |= {mcq.mixed_text(v) for v, _ in hooked if v >= 1}  # mcq_mixed
        m = mcq.to_mcq(obj, seed)
        assert verify_snapshot(m) == [], (code, seed)
        choice = m["question"]["parts"][0]["answer"]
        texts = [o["text"] for o in choice["options"]]
        assert len(set(texts)) == 4 and mcq.answer_text(answer) in texts
        wrong = [o["text"] for o in choice["options"] if o["label"] != choice["correct"]]
        from_hook += sum(t in hook_texts for t in wrong) >= 2
    assert from_hook >= 0.8 * len(seeds), (code, from_hook)


def test_an_angle_option_never_reads_as_a_reflex_angle():
    for code in ("geometry_angle_right", "geometry_angle_quadrilateral"):
        for seed in range(1, 61):
            m = mcq.to_mcq(generate(code, seed), seed)
            for o in m["question"]["parts"][0]["answer"]["options"]:
                assert 0 < int(o["text"].rstrip("°")) < 180, (code, seed, o)


@pytest.mark.parametrize("code", FIGURES)
def test_a_redrawn_figure_is_caught(code):
    """The figure is the question: a reading or an angle changed is not what the engine
    prints, so the saved copy is marked "Not verified" (EXA-157)."""
    obj = generate(code, 6)
    moved = copy.deepcopy(obj)
    spec = moved["question"]["parts"][0]["diagram"]
    if spec["type"] == "chart":
        spec["series"][0]["values"][obj["parameters"]["b"]] += obj["parameters"]["step"]
    else:
        spec["angles"][0]["value_deg"] += 10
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


# the parameter that picks each blueprint's question form (None: one form)
FORMS = {
    "fractions_of_set": None,
    "fractions_equivalent": "template",
    "fractions_compute": "op",
    "fractions_divide": "kind",
    "line_graph_read": "context",
    "geometry_angle_right": "template",
    "geometry_angle_quadrilateral": "ask",
}


@pytest.mark.parametrize("code", CASES)
def test_the_answers_place_tells_nothing_within_each_question_form(code):
    """EXA-156 holds per form, not only over the blueprint: within each operation, template
    or context, over 300 seeds, the answer is the smallest or the largest option at most 40% of
    the time each, and sits in every place at least 3% of the time (a multiplication of
    fractions has few slips below its answer: 4% largest)."""
    places: dict[str, list[int]] = {}
    for seed in range(1, 301):
        obj = generate(code, seed)
        form = obj["parameters"][FORMS[code]] if FORMS[code] else "all"
        answer = mcq.to_mcq(obj, seed)["question"]["parts"][0]["answer"]
        places.setdefault(form, []).append(int(answer["correct"]))
    for form, seen in places.items():
        share = {p: seen.count(p) / len(seen) for p in (1, 2, 3, 4)}
        assert share[1] <= 0.4 and share[4] <= 0.4, (form, share)
        assert min(share.values()) >= 0.03, (form, share)


@pytest.mark.parametrize("code", ["fractions_compute", "fractions_divide"])
def test_no_wrong_option_is_a_number_from_the_question_and_big_ones_are_mixed(code):
    for seed in range(1, 201):
        obj = generate(code, seed)
        text = obj["question"]["parts"][0]["text"]
        assert text.endswith("Give your answer in its simplest form."), text
        printed = set(re.findall(r"\\frac\{(\d+)\}\{(\d+)\}", text))
        choice = mcq.to_mcq(obj, seed)["question"]["parts"][0]["answer"]
        for o in choice["options"]:
            m = re.fullmatch(r"\\\((\d*)\\frac\{(\d+)\}\{(\d+)\}\\\)|(\d+)", o["text"])
            assert m, o["text"]
            if m[2]:
                assert int(m[2]) < int(m[3]), o["text"]  # proper, or a mixed number
                wrong = o["label"] != choice["correct"]  # the answer may equal a fraction
                assert m[1] or not wrong or (m[2], m[3]) not in printed, (seed, text, o["text"])
