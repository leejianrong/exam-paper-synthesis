"""EXA-226 (W1) — swap and regenerate on a worksheet keep to its topic and rungs."""

from __future__ import annotations

import copy
import json

import pytest
from exam_engine import generate
from exam_engine.document import validate_document, verify_snapshot
from exam_engine.paper_swap import (
    SwapNotPossible,
    bank_options,
    regenerate_unlocked,
    swap_from_bank,
    swap_question,
)
from exam_engine.worksheet import generate_worksheet


def _questions(doc: dict) -> list[dict]:
    return [n for n in doc["content"]["content"] if n["type"] == "templatedQuestion"]


def _kind(node: dict) -> tuple[str, str, bool]:
    q = node["attrs"]["question"]
    return (q["syllabus"]["topic"], q["cognitive"]["difficulty"], len(q["question"]["parts"]) > 1)


def _keys(doc: dict) -> list[tuple[str, str]]:
    return [
        (q["blueprint_code"], json.dumps(q["parameters"], sort_keys=True))
        for q in (n["attrs"]["question"] for n in _questions(doc))
    ]


def _sound(doc: dict) -> None:
    assert validate_document(doc) == []
    assert all(verify_snapshot(n["attrs"]["question"]) == [] for n in _questions(doc))
    keys = _keys(doc)
    assert len(set(keys)) == len(keys)  # never the same parameters twice


@pytest.mark.parametrize(("level", "topic"), [("P5", "Ratio"), ("P6", "Speed")])
def test_like_keeps_the_topic_rung_and_kind_with_new_numbers(level, topic):
    doc, _ = generate_worksheet(level, topic, "standard", 3)
    for i, node in enumerate(_questions(doc)):
        bid = node["attrs"]["block_id"]
        out, report = swap_question(doc, bid, "like", seed=i + 1)
        new = _questions(out)[i]
        assert new["attrs"]["block_id"] == bid
        assert _kind(new) == _kind(node)
        assert new["attrs"]["question"]["parameters"] != node["attrs"]["question"]["parameters"]
        assert report["topic"] == topic and report["placeholder"] is False
        _sound(out)


def test_like_can_repeat_the_blueprint_when_the_rung_has_one():
    doc, _ = generate_worksheet("P5", "Ratio", "short", 1)  # easy rung: ratio_easy only
    first = _questions(doc)[0]
    assert first["attrs"]["question"]["blueprint_code"] == "ratio_easy"
    out, report = swap_question(doc, first["attrs"]["block_id"], "like", seed=4)
    assert report["blueprint"] == "ratio_easy"
    _sound(out)


def test_topic_mode_is_refused_and_own_then_like_fills_from_the_topic():
    doc, _ = generate_worksheet("P5", "Fractions", "short", 2)
    bid = _questions(doc)[0]["attrs"]["block_id"]
    with pytest.raises(SwapNotPossible, match="topic"):
        swap_question(doc, bid, "topic", seed=1)
    own, report = swap_question(doc, bid, "own", seed=1)
    assert report["placeholder"] is True
    assert own["content"]["content"][0]["type"] == "freeformQuestion"
    filled, report = swap_question(own, bid, "like", seed=1)
    assert report["topic"] == "Fractions"
    assert _questions(filled)[0]["attrs"]["block_id"] == bid
    _sound(filled)


def test_regenerate_refills_unlocked_questions_the_worksheet_way():
    doc, _ = generate_worksheet("P6", "Ratio", "long", 5)
    blocks = doc["content"]["content"]
    blocks[0]["attrs"]["locked"] = True
    out, report = regenerate_unlocked(doc, None, seed=8)
    assert report == {"replaced": len(blocks) - 1, "placeholders": 0, "kept": 1}
    after = out["content"]["content"]
    assert after[0] == blocks[0]
    for old, new in zip(blocks[1:], after[1:], strict=True):
        assert _kind(new) == _kind(old)
        assert new["attrs"]["question"]["parameters"] != old["attrs"]["question"]["parameters"]
    assert out["settings"] == doc["settings"]
    _sound(out)


@pytest.mark.parametrize(("level", "topic"), [("P5", "Ratio"), ("P6", "Ratio"), ("P6", "Speed")])
def test_own_then_like_or_regenerate_keeps_every_positions_rung_and_kind(level, topic):
    doc, _ = generate_worksheet(level, topic, "standard", 3)
    for i, node in enumerate(_questions(doc)):
        bid = node["attrs"]["block_id"]
        own, _ = swap_question(doc, bid, "own", seed=i + 1)
        slot = own["content"]["content"][i]["attrs"]["slot"]
        assert slot["rung"] == _kind(node)[1]
        assert validate_document(own) == []
        liked, _ = swap_question(own, bid, "like", seed=i + 1)
        regen, report = regenerate_unlocked(own, None, seed=i + 1)
        assert report["replaced"] == len(_questions(doc))
        for out in (liked, regen):
            assert _kind(out["content"]["content"][i]) == _kind(node)
            _sound(out)


def test_a_hand_added_placeholder_takes_the_rung_its_marks_ask_for():
    doc, _ = generate_worksheet("P5", "Ratio", "short", 1)
    own, _ = swap_question(doc, _questions(doc)[0]["attrs"]["block_id"], "own", seed=1)
    block = own["content"]["content"][0]
    del block["attrs"]["slot"]["rung"]  # as if the teacher had added it
    block["attrs"]["marks"] = block["attrs"]["slot"]["marks"] = 3
    out, _ = swap_question(own, block["attrs"]["block_id"], "like", seed=2)
    # 3 marks ask for hard; P5 Ratio's nearest single-part rung is medium
    assert _kind(out["content"]["content"][0]) == ("Ratio", "medium", False)
    _sound(out)


def test_report_names_the_sheets_topic():
    doc, _ = generate_worksheet("P6", "Solids", "standard", 1)
    bid = _questions(doc)[0]["attrs"]["block_id"]
    assert swap_question(doc, bid, "like", seed=1)[1]["topic"] == "Solids"


def test_bank_questions_follow_the_worksheet_rules():
    doc, _ = generate_worksheet("P5", "Ratio", "standard", 7)
    qs = _questions(doc)
    single, multi = qs[0]["attrs"]["block_id"], qs[-1]["attrs"]["block_id"]
    other_marks = generate("ratio_medium", 99)  # 3 marks where the position has 2: fine
    same_blueprint = generate("ratio_easy", 99)  # a blueprint already on the sheet: fine
    multipart = generate("transfer_structured", 99)
    off_topic = generate("percentage_easy", 99)
    too_high = generate("ratio_hard", 99)  # P6
    already = copy.deepcopy(qs[1]["attrs"]["question"])
    bank = [other_marks, same_blueprint, multipart, off_topic, too_high, already]

    assert {o["id"] for o in bank_options(doc, single, bank)} == {
        other_marks["id"],
        same_blueprint["id"],
    }
    assert [o["id"] for o in bank_options(doc, multi, bank)] == [multipart["id"]]
    out, report = swap_from_bank(doc, single, other_marks)
    assert report["locked"] is True and "slot" not in out["content"]["content"][0]["attrs"]
    assert validate_document(out) == []
    for obj, why in [
        (off_topic, "on Ratio"),
        (too_high, "P6 question"),
        (already, "already"),
        (multipart, "single-part"),
    ]:
        with pytest.raises(SwapNotPossible, match=why):
            swap_from_bank(doc, single, obj)


def test_a_net_question_from_the_bank_fits_a_solids_worksheet():
    doc, _ = generate_worksheet("P6", "Solids", "short", 1)
    net = generate("net_opposite", 3)
    bid = _questions(doc)[0]["attrs"]["block_id"]
    assert [o["id"] for o in bank_options(doc, bid, [net])] == [net["id"]]


def test_regenerate_counts_a_placeholder_it_cannot_fill(monkeypatch):
    from exam_engine import worksheet

    doc, _ = generate_worksheet("P5", "Ratio", "short", 1)
    own, _ = swap_question(doc, _questions(doc)[0]["attrs"]["block_id"], "own", seed=1)
    monkeypatch.setattr(worksheet, "pool", lambda *_a: [])
    out, report = regenerate_unlocked(own, None, seed=1)
    assert report == {"replaced": 0, "placeholders": 1, "kept": 7}
    assert out == own
