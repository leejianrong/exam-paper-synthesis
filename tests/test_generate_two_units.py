"""Generation suite for the answers in two units (EXA-198, canonical schema 1.19.0): the
``compound`` answer's load gate, how it prints (key, Ans: line, Word, free-form copy), its
multiple-choice copy and ``verify_snapshot``, and the three blueprints that use it
(``speed_hmin``, ``time_add_hmin``, ``measure_left_mixed``): schema-valid, load-gated, tagged,
deterministic, off the ladders, renamable, goldens."""

from __future__ import annotations

import copy
import io
import json
import re
from fractions import Fraction
from pathlib import Path

import pytest
from documents import make_doc
from exam_engine import canonical, edits, generate
from exam_engine.blueprints.registry import get_solver, load_blueprint
from exam_engine.compound import check_compound_consistency
from exam_engine.convert import answer_inline, to_freeform
from exam_engine.document import verify_snapshot
from exam_engine.ladder import ladder_for
from exam_engine.mcq import _eval, answer_text, convertible, to_mcq
from exam_engine.paper import overlapping
from exam_engine.render import (
    _fmt_answer,
    render_answer_key_html,
    render_document_html,
    render_worksheet_html,
)
from exam_engine.schema import validate_object

GOLDEN = Path(__file__).parent / "golden"
SEEDS = [1, 2, 7, 42, 100, 999, 123456]
CASES = {
    # code: (level, topic, units)
    "speed_hmin": ("P6", "Speed", {("h", "min")}),
    "time_add_hmin": ("P5", "Time", {("h", "min")}),
    "measure_left_mixed": ("P5", "Measurement", {("kg", "g"), ("l", "ml"), ("km", "m")}),
}


def _compound(big: int, bu: str, small: int, su: str) -> dict:
    return {"type": "compound", "parts": [{"value": big, "unit": bu}, {"value": small, "unit": su}]}


# ------------------------------------------------------------------ the answer type


@pytest.mark.parametrize(
    ("answer", "failed"),
    [
        (_compound(2, "h", 35, "min"), set()),
        (_compound(3, "l", 250, "ml"), set()),
        (_compound(1, "m", 99, "cm"), set()),
        (_compound(3, "h", 0, "min"), set()),  # still the value; no blueprint asks for one
        (_compound(0, "h", 45, "min"), {"larger_part_at_least_1"}),  # 45 min is a quantity
        (_compound(2, "h", 60, "min"), {"smaller_part_below_base"}),
        (_compound(2, "kg", 1000, "g"), {"smaller_part_below_base"}),
        (_compound(2, "min", 35, "h"), {"known_unit_pair", "smaller_part_below_base"}),
        (_compound(2, "kg", 35, "min"), {"known_unit_pair", "smaller_part_below_base"}),
    ],
)
def test_the_load_gate(answer, failed):
    checks = check_compound_consistency(answer)
    assert {k for k, ok in checks.items() if not ok} == failed
    obj = generate("speed_hmin", 1)
    obj["question"]["parts"][0]["answer"] = answer
    if failed:
        with pytest.raises(canonical.CanonicalValidationError, match="compound inconsistent"):
            canonical.load(obj)
    else:
        canonical.load(obj)


def test_the_schema_holds_the_shape():
    obj = generate("speed_hmin", 1)
    bad = [
        {"type": "compound", "parts": [{"value": 2, "unit": "h"}]},  # one part
        _compound(-1, "h", 35, "min"),
        _compound(2, "h", 35, "s"),  # not a unit of any pair
        {**_compound(2, "h", 35, "min"), "unit": "h"},
    ]
    for answer in bad:
        obj["question"]["parts"][0]["answer"] = answer
        assert validate_object(obj), answer


def test_it_prints_as_two_numbers_with_their_units():
    assert _fmt_answer(_compound(2, "h", 35, "min")) == "2 h 35 min"
    assert _fmt_answer(_compound(3, "l", 250, "ml")) == "3 ℓ 250 mℓ"
    assert answer_text(_compound(2, "kg", 775, "g")) == "2 kg 775 g"
    assert answer_inline(_compound(4, "km", 50, "m")) == [{"type": "text", "text": "4 km 50 m"}]


def _line(html: str) -> str:
    return re.search(r'<div class="answer-line">.*?</div>', html).group(0)


def test_the_ans_line_has_two_blanks_unless_the_block_sets_a_unit():
    obj = generate("measure_left_mixed", 1)
    big, small = (p["unit"] for p in obj["question"]["parts"][0]["answer"]["parts"])
    block = {"type": "templatedQuestion", "attrs": {"block_id": "t_0001", "question": obj}}
    line = _line(render_document_html("P", make_doc(block), mode="student"))
    assert line.count('class="ans-blank"') == 2
    shown = re.findall(r'<span class="ans-unit">(.*?)</span>', line)
    assert shown == [{"l": "ℓ"}.get(big, big), {"ml": "mℓ"}.get(small, small)]
    assert line.endswith('<span class="marks">[2]</span></div>')
    block["attrs"]["ans_unit"] = "g"  # the teacher's own unit: one blank, as before
    line = _line(render_document_html("P", make_doc(block), mode="student"))
    assert line.count('class="ans-blank"') == 1 and '<span class="ans-unit">g</span>' in line


def test_word_export_prints_two_blanks():
    from app.docx_export import build_docx
    from docx import Document

    obj = generate("speed_hmin", 3)
    block = {"type": "templatedQuestion", "attrs": {"block_id": "t_0001", "question": obj}}
    data = build_docx("P", make_doc(block), mode="student", rasterise=lambda s: [None for _ in s])
    paras = [p.text for p in Document(io.BytesIO(data)).paragraphs]
    assert any(re.fullmatch(r"Ans: _+ h _+ min\s+\[2\]", p) for p in paras), paras
    key = build_docx("P", make_doc(block), mode="key", rasterise=lambda s: [None for _ in s])
    assert _fmt_answer(obj["question"]["parts"][0]["answer"]) in "\n".join(
        p.text for p in Document(io.BytesIO(key)).paragraphs
    ) + "\n".join(c.text for t in Document(io.BytesIO(key)).tables for r in t.rows for c in r.cells)


def test_a_free_form_copy_keeps_the_answer_text():
    obj = generate("time_add_hmin", 2)
    shown = _fmt_answer(obj["question"]["parts"][0]["answer"])
    answer = to_freeform(obj)["answer"]
    assert any(shown in json.dumps(b, ensure_ascii=False) for b in answer)


def test_multiple_choice_is_proven_and_tampering_is_caught():
    obj = generate("speed_hmin", 1)
    assert convertible(obj)
    m = to_mcq(obj, 3)
    assert verify_snapshot(m) == []
    answer = m["question"]["parts"][0]["answer"]
    right = next(o for o in answer["options"] if o["label"] == answer["correct"])
    assert right["text"] == _fmt_answer(obj["question"]["parts"][0]["answer"])
    moved = copy.deepcopy(m)
    a = moved["question"]["parts"][0]["answer"]
    a["correct"] = next(o["label"] for o in a["options"] if o["label"] != a["correct"])
    assert verify_snapshot(moved)
    # and a written answer changed by an hour is refused too
    forged = copy.deepcopy(obj)
    forged["question"]["parts"][0]["answer"]["parts"][0]["value"] += 1
    assert verify_snapshot(forged)


# ------------------------------------------------------------------ the blueprints


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_generate_is_valid_tagged_and_load_gated(code, seed):
    level, topic, pairs = CASES[code]
    obj = generate(code, seed)
    assert validate_object(obj) == []
    canonical.load(obj)
    assert obj["schema_version"] == "1.19.0"
    assert obj["syllabus"]["level"] == level and obj["syllabus"]["topic"] == topic
    parts = obj["question"]["parts"]
    assert len(parts) == 1 and obj["question"]["total_marks"] == 2
    assert sum(m["mark"] for m in parts[0]["marking_scheme"]) == 2
    answer = parts[0]["answer"]
    assert answer["type"] == "compound"
    assert tuple(p["unit"] for p in answer["parts"]) in pairs
    assert obj["validation"]["status"] == "pass"
    assert obj["provenance"]["llm_used"] is False
    assert obj["parameters"]["name"] in parts[0]["text"]
    assert load_blueprint(code).answer_types == ("compound",)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("code", CASES)
def test_every_step_carries_an_exact_expr_ending_at_the_total(code, seed):
    part = generate(code, seed)["question"]["parts"][0]
    values = [_eval(s["expr"] or "") for s in part["solution_steps"]]
    assert all(v is not None for v in values)
    big, small = part["answer"]["parts"]
    base = 60 if big["unit"] == "h" else 1000
    assert values[-1] == Fraction(big["value"] * base + small["value"])
    assert part["solution_steps"][-1]["text"].endswith(_fmt_answer(part["answer"]) + ".")


@pytest.mark.parametrize("code", CASES)
def test_deterministic_varied_and_printed(code):
    assert generate(code, 5) == generate(code, 5)
    texts = {generate(code, s)["question"]["parts"][0]["text"] for s in SEEDS}
    assert len(texts) > 1
    obj = generate(code, 5)
    shown = _fmt_answer(obj["question"]["parts"][0]["answer"])
    assert shown not in render_worksheet_html("W", [obj])
    assert f"Answer: {shown}" in render_answer_key_html("W", [obj])


@pytest.mark.parametrize("code", CASES)
def test_off_the_ladders_with_regenerate_only(code):
    assert ladder_for(code) is None
    assert edits.available_ops(generate(code, 1)) == {"regenerate"}


@pytest.mark.parametrize("code", CASES)
def test_rename_is_cosmetic(code):
    obj = generate(code, 4)
    old = obj["parameters"]["name"]
    child = edits.apply("set-cosmetic", obj, changes={"name": "Nurul Aini"})
    text = child["question"]["parts"][0]["text"]
    assert "Nurul Aini" in text and old not in text
    assert child["question"]["parts"][0]["answer"] == obj["question"]["parts"][0]["answer"]


def test_overlaps():
    assert "speed_minutes" in overlapping("speed_hmin")
    assert "speed_hmin" in overlapping("speed_minutes")
    # speed_1dp prints a journey's time in h and min too (EXA-198 part 1)
    assert "speed_1dp" in overlapping("speed_hmin")
    assert "speed_hmin" in overlapping("speed_1dp")
    # another skill than the clock-time duration, the 1-mark conversion or change from a note
    assert overlapping("time_add_hmin") == frozenset()
    # measurement_compound works the same two-unit amounts (EXA-228)
    assert overlapping("measure_left_mixed") == frozenset({"measurement_compound"})


@pytest.mark.parametrize("code", CASES)
def test_golden_fixtures(code):
    """Params -> expected answer (ADR-0003); the owner checks them by hand (make goldens)."""
    solver = get_solver(code)
    lines = [ln for ln in (GOLDEN / f"{code}.jsonl").read_text().splitlines() if ln.strip()]
    assert len(lines) == 3
    for ln in lines:
        rec = json.loads(ln)
        solution = solver.solve(rec["params"])
        assert solution["answer"] == rec["expected"]["answer"]
        assert solver.validate(rec["params"], solution)["ok"] is True
        assert load_blueprint(code).marks == rec["expected"]["total_marks"]


@pytest.mark.parametrize("code", CASES)
def test_the_answer_is_in_every_place_of_the_options(code):
    """EXA-156 for these three, tighter than the shared 5-40% check: over 1000 seeds the answer
    is option (1), (2), (3) and (4) each 15-35% of the time, so neither "pick (2)" nor "never
    pick (4)" beats chance by much. By design the shares are about 1/6, 1/3, 1/3, 1/6 (two
    slips both below, one each side or both above, then the last option either side): each
    sampler draws only questions with two slips each side of the answer."""
    places = [
        int(to_mcq(generate(code, s), s)["question"]["parts"][0]["answer"]["correct"])
        for s in range(1, 1001)
    ]
    share = {p: places.count(p) / len(places) for p in (1, 2, 3, 4)}
    assert all(0.15 <= v <= 0.35 for v in share.values()), share
