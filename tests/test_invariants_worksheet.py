"""EXA-226 (W1) — independent seed-sweep invariants for topic worksheets.

Re-derives the rules of docs/planning/editor/WORKSHEETS-SHAPING.md from the generated
*document* and the blueprint YAML, not from the generator's pool or report: one topic, rungs
never go down and multi-part questions come last, the length, about a third per rung, every
blueprint of a rung before a repeat, no repeated parameters, no multiple choice while a rung
has a written-answer blueprint, every question engine-proven, marks add up, the document is
valid, and the same seed gives the same sheet.
"""

from __future__ import annotations

import json
from collections import Counter

import pytest
import yaml
from exam_engine.blueprints.registry import content_dir
from exam_engine.document import total_marks, validate_document, verify_snapshot
from exam_engine.render import render_document_html
from exam_engine.worksheet import LENGTHS, generate_worksheet, worksheet_topics

SEEDS = range(1, 4)
RUNG_ORDER = {"easy": 0, "medium": 1, "hard": 2}
ALIAS = {"Nets": "Solids"}
LEVELS = ("P5", "P6")


def _meta() -> dict[str, dict]:
    out = {}
    for path in (content_dir() / "blueprints").glob("*.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        answer = data.get("answer") or {}
        out[data["code"]] = {
            "level": data["syllabus"]["level"],
            "topic": ALIAS.get(data["syllabus"]["topic"], data["syllabus"]["topic"]),
            "rung": data["cognitive"]["difficulty"],
            "multipart": bool(data.get("parts")),
            "choice": "choice" in set(answer.get("types") or [answer.get("type")]),
            "paper_levels": set(data.get("paper_levels") or []),
        }
    return out


META = _meta()


def _may_use(code: str, level: str) -> bool:
    """A sheet's blueprints: single-part ones of its level or below (unless the YAML narrows
    the papers it fills), multi-part ones of its own level."""
    m = META[code]
    if m["multipart"]:
        return m["level"] == level
    allowed = m["paper_levels"] or {lv for lv in LEVELS if lv >= m["level"]}
    return level in allowed


def _rung_options(level: str, topic: str, rung: str) -> set[str]:
    """The single-part blueprints a rung of the sheet may draw on, by the no-MCQ rule."""
    found = {
        c
        for c, m in META.items()
        if m["topic"] == topic and m["rung"] == rung and not m["multipart"] and _may_use(c, level)
    }
    return {c for c in found if not META[c]["choice"]} or found


CASES = [
    (level, t["topic"], length)
    for level in LEVELS
    for t in worksheet_topics(level)
    for length in LENGTHS
]


def test_topics_are_every_topic_the_level_has():
    for level in LEVELS:
        topics = {META[c]["topic"] for c in META if _may_use(c, level)}
        want = {
            t: len(
                set().union(*(_rung_options(level, t, r) for r in RUNG_ORDER))
                | {c for c, m in META.items() if m["multipart"] and m["topic"] == t}
                & {c for c in META if _may_use(c, level)}
            )
            for t in topics
        }
        got = {t["topic"]: t["blueprints"] for t in worksheet_topics(level)}
        assert got == want
        assert got["Solids"] == 2  # the picture MCQs (and the net) do not count


@pytest.mark.parametrize(("level", "topic", "length"), CASES)
def test_worksheet_invariants(level, topic, length):
    first = None
    for seed in SEEDS:
        doc, report = generate_worksheet(level, topic, length, seed)
        first = first or doc
        assert validate_document(doc) == []
        assert doc["settings"]["worksheet"] == {"level": level, "topic": topic}
        assert doc["title"] == f"{level} {topic} practice"
        blocks = doc["content"]["content"]
        assert all(b["type"] == "templatedQuestion" for b in blocks)  # no cover, no sections
        objs = [b["attrs"]["question"] for b in blocks]
        codes = [o["blueprint_code"] for o in objs]
        assert len(objs) == LENGTHS[length]

        for o in objs:
            assert verify_snapshot(o) == [], o["blueprint_code"]
            assert META[o["blueprint_code"]]["topic"] == topic
            assert _may_use(o["blueprint_code"], level)

        # single-part by rung, never going down; then the multi-part questions
        multi = [META[c]["multipart"] for c in codes]
        assert multi == sorted(multi)
        singles = [c for c in codes if not META[c]["multipart"]]
        ranks = [RUNG_ORDER[META[c]["rung"]] for c in singles]
        assert ranks == sorted(ranks)
        n_multi = sum(multi)
        own_multis = {c for c, m in META.items() if m["multipart"] and m["topic"] == topic}
        own_multis = {c for c in own_multis if META[c]["level"] == level}
        assert n_multi == (0 if length == "short" else min(2, len(own_multis)))

        # about a third per rung the topic has, and every blueprint of a rung before a repeat
        rungs = [r for r in RUNG_ORDER if _rung_options(level, topic, r)]
        per_rung = Counter(META[c]["rung"] for c in singles)
        assert set(per_rung) == set(rungs)
        assert max(per_rung.values()) - min(per_rung.values()) <= 1
        for r in rungs:
            options = _rung_options(level, topic, r)
            used = Counter(c for c in singles if META[c]["rung"] == r)
            assert set(used) <= options  # no multiple choice while the rung has written ones
            counts = [used.get(c, 0) for c in options]
            assert max(counts) - min(counts) <= 1, (r, used)

        # never the same parameters twice
        keys = [(o["blueprint_code"], json.dumps(o["parameters"], sort_keys=True)) for o in objs]
        assert len(set(keys)) == len(keys)

        marks = sum(o["question"]["total_marks"] for o in objs)
        assert total_marks(doc) == marks == report["marks"]
        assert [q["blueprint"] for q in report["questions"]] == codes

    assert generate_worksheet(level, topic, length, SEEDS[0])[0] == first


def test_the_student_sheet_has_a_score_box_and_the_key_is_worked():
    doc, report = generate_worksheet("P5", "Ratio", "standard", 7)
    student = render_document_html(doc["title"], doc, mode="student")
    assert f"Score: ______ / {report['marks']}" in student
    assert "Class: ________" in student and "Date: ____________" in student
    assert "Total:" not in student
    key = render_document_html(doc["title"], doc, mode="key")
    assert "Score:" not in key
    assert doc["settings"]["key_options"]["layout"] == "full"
    assert doc["settings"]["key_options"]["show_question"] is True


def test_unknown_topic_level_or_length_is_refused():
    from exam_engine.worksheet import UnknownTopic

    with pytest.raises(UnknownTopic):
        generate_worksheet("P5", "Speed", "short", 1)  # Speed is a P6 topic
    with pytest.raises(ValueError):
        generate_worksheet("P4", "Ratio", "short", 1)
    with pytest.raises(ValueError):
        generate_worksheet("P5", "Ratio", "huge", 1)
