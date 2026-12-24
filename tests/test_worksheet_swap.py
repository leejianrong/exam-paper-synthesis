"""EXA-226 (W1) — swap and regenerate on a worksheet keep to its topic and rungs."""

from __future__ import annotations

import json

import pytest
from exam_engine.document import validate_document, verify_snapshot
from exam_engine.paper_swap import SwapNotPossible, regenerate_unlocked, swap_question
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
