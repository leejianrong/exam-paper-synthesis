"""Generation suite for the EXA-228 P5 blueprints (worksheets W3): a ratio in its simplest form,
sharing in a 3-term ratio, a percentage of a quantity, discount and GST, annual interest, a
fraction of a remainder, a bar graph and a table with a missing number.

Schema-valid, load-gated, tagged, deterministic, on no difficulty ladder, routed to the slots
their marks and answers fit, engine-proven as multiple choice (wrong options mostly the hook's
named slips, the answer's place telling nothing within each question form), overlaps read both
ways, a redrawn figure or table caught, and the golden fixtures (regression anchors; a person
checks them, see the PR).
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
    # code: (topic, strand, rung, marks, answer types, figure)
    "ratio_simplify": ("Ratio", "Ratio", "easy", 1, {"ratio"}, None),
    "ratio_share": ("Ratio", "Ratio", "medium", 2, {"quantity"}, "bar_model"),
    "percentage_of": ("Percentage", "Percentage", "easy", 1, {"integer"}, None),
    "percentage_discount": (
        "Percentage",
        "Percentage",
        "medium",
        2,
        {"quantity", "decimal", "integer"},
        None,
    ),
    "percentage_interest": (
        "Percentage",
        "Percentage",
        "medium",
        2,
        {"quantity", "decimal", "integer"},
        None,
    ),
    "fractions_remainder": ("Fractions", "Fractions", "medium", 2, {"quantity"}, None),
    "bar_graph_compare": (
        "Statistics (Charts)",
        "Data Analysis",
        "medium",
        2,
        {"integer", "fraction"},
        "chart",
    ),
    "table_complete": ("Statistics (Tables)", "Data Analysis", "easy", 1, {"integer"}, None),
}
OVERLAPS = {
    "ratio_share": {"ratio_medium"},
    "percentage_of": {"percentage_easy", "percentage_nearest"},
    "percentage_discount": {"percentage_medium"},
    "fractions_remainder": {
        "fractions_medium",
        "fraction_remainder_structured",
        "percentage_remainder",
    },
    "bar_graph_compare": {"statistics_chart_easy"},
}
# the parameter that picks each blueprint's question form
FORMS = {
    "ratio_simplify": "template",
    "ratio_share": "ask",
    "percentage_of": "ask",
    "percentage_discount": "ask",
    "percentage_interest": "ask",
    "fractions_remainder": "ask",
    "bar_graph_compare": "ask",
    "table_complete": "layout",
}


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    topic, strand, rung, marks, types, figure = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["id"] == f"{code}:{seed}" and obj["blueprint_code"] == code
    assert obj["syllabus"]["level"] == "P5" and obj["syllabus"]["topic"] == topic
    assert obj["syllabus"]["strand"] == strand
    assert obj["cognitive"]["difficulty"] == rung
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == marks
    assert parts[0]["answer"]["type"] in types
    assert (parts[0]["diagram"] or {}).get("type") == figure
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


def test_the_table_cell_and_the_bar_model_never_print_on_the_paper():
    table = generate("table_complete", 4)
    page = render_worksheet_html("P", [table])
    assert (
        "<td>?</td>" in page
        and f">{table['question']['parts'][0]['answer']['value']}<"
        not in (page.split("<table")[1].split("</table>")[0])
    )
    share = generate("ratio_share", 4)
    assert "1 unit =" not in render_worksheet_html("P", [share])  # worked model: key only
    assert "1 unit =" in render_answer_key_html("P", [share])


def test_they_fill_the_slots_their_marks_and_answers_fit():
    for level in ("P5", "P6"):
        pool = {c.code: c for c in paper.candidates(level)}
        for code, case in CASES.items():
            c = pool[code]
            assert c.marks == case[3] and paper._fits(c, "short"), code
            assert paper._fits(c, "mcq"), code


@pytest.mark.parametrize("code", OVERLAPS)
def test_overlaps_are_read_both_ways(code):
    assert paper.overlapping(code) == OVERLAPS[code]
    for other in OVERLAPS[code]:
        assert code in paper.overlapping(other)


@pytest.mark.parametrize("code", CASES)
def test_multiple_choice_is_engine_proven_and_mostly_named_slips(code):
    from_hook = 0
    seeds = range(1, 61)
    for seed in seeds:
        obj = generate(code, seed)
        answer = obj["question"]["parts"][0]["answer"]
        if answer["type"] == "ratio":  # its slips are ratios (EXA-228)
            ratios = mcq.ratio_wrong_answers(obj)
            assert len(ratios) >= 3 and all(why.strip() for _, why in ratios), (code, seed)
            hook_texts = {mcq.answer_text(e) for e, _ in ratios}
        else:
            hooked = mcq.common_wrong_answers(obj)
            assert hooked and all(why.strip() for _, why in hooked), (code, seed)
            hook_texts = {mcq.answer_text(mcq._with_value(answer, v)) for v, _ in hooked}
        m = mcq.to_mcq(obj, seed)
        assert verify_snapshot(m) == [], (code, seed)
        choice = m["question"]["parts"][0]["answer"]
        texts = [o["text"] for o in choice["options"]]
        assert len(set(texts)) == 4 and mcq.answer_text(answer) in texts
        wrong = [o["text"] for o in choice["options"] if o["label"] != choice["correct"]]
        from_hook += sum(t in hook_texts for t in wrong) >= 2
    assert from_hook >= 0.8 * len(seeds), (code, from_hook)


@pytest.mark.parametrize("code", CASES)
def test_the_answers_place_tells_nothing_within_each_question_form(code):
    """EXA-156 per form: within each ask or layout, over 300 seeds, the answer is the smallest
    or the largest option at most 40% of the time each, and sits in every place at least 3%
    of the time."""
    places: dict[str, list[int]] = {}
    for seed in range(1, 301):
        obj = generate(code, seed)
        form = obj["parameters"][FORMS[code]]
        answer = mcq.to_mcq(obj, seed)["question"]["parts"][0]["answer"]
        places.setdefault(form, []).append(int(answer["correct"]))
    for form, seen in places.items():
        share = {p: seen.count(p) / len(seen) for p in (1, 2, 3, 4)}
        assert share[1] <= 0.4 and share[4] <= 0.4, (form, share)
        assert min(share.values()) >= 0.03, (form, share)


def test_a_redrawn_bar_or_a_changed_table_is_caught():
    """The figure and the table are the question: a bar or a cell changed is not what the
    engine prints, so the saved copy is marked "Not verified" (EXA-157)."""
    obj = generate("bar_graph_compare", 6)
    moved = copy.deepcopy(obj)
    moved["question"]["parts"][0]["diagram"]["series"][0]["values"][0] += obj["parameters"]["step"]
    assert wording_differences(obj) == []
    assert wording_differences(moved) == ["figure"]
    obj = generate("table_complete", 6)
    changed = copy.deepcopy(obj)
    row = changed["question"]["table"]["rows"][0]
    row[1] = "?" if row[1] != "?" else 1
    assert wording_differences(changed) == ["table"]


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
