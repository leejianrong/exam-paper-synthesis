"""P8a — independent seed-sweep invariants for one-click paper generation.

Re-derives every rule of docs/planning/editor/P8-SHAPING.md from the generated *document* (not
from the generator's report or internals): sections hit their targets, no blueprint repeats,
levels respected, every question engine-proven, fixed sections keep the real slot layout,
stand-ins add up, and the same seed gives the same paper.
"""

from __future__ import annotations

import copy
import json
from collections import Counter
from functools import cache

import pytest
import yaml
from exam_engine.blueprints.registry import content_dir
from exam_engine.document import paper_outline, validate_document
from exam_engine.paper import (
    LEVELS,
    generate_paper,
    generate_set,
    paper_templates,
    set_fill_order,
    set_topic_cap,
    template_document,
    unfilled_placeholders,
)

SEEDS = range(1, 41)
TEMPLATES = [t["code"] for t in paper_templates()]


def _blueprint_meta() -> dict[str, dict]:
    """Level and marks straight from the YAML (independent of the generator's pool)."""
    out = {}
    for path in (content_dir() / "blueprints").glob("*.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        out[data["code"]] = {
            "level": data["syllabus"]["level"],
            "marks": data["marks"],
            "parts": len(data.get("parts") or []) or 1,  # P8c multi-part blueprints
            "topic": data["syllabus"]["topic"],
            # every type its answers can have (EXA-155: a list when some are in terms of π)
            "answer_types": set(
                (data.get("answer") or {}).get("types") or [(data.get("answer") or {}).get("type")]
            ),
            "rung": data["cognitive"]["difficulty"],
            "overlaps": set(data.get("overlaps") or []),  # EXA-195
            # papers that may use it, when the YAML widens the default (EXA-217)
            "paper_levels": set(data.get("paper_levels") or []),
        }
    return out


META = _blueprint_meta()
for _code_, _m in list(META.items()):  # an overlap reads both ways (EXA-195)
    for _other in _m["overlaps"]:
        META[_other]["overlaps"].add(_code_)


def _overlapping(codes) -> list[tuple[str, str]]:
    """Pairs of blueprints in ``codes`` that ask the same problem (YAML ``overlaps``)."""
    return [(a, b) for a in codes for b in META[a]["overlaps"] if b in codes]


def _taken(codes) -> set[str]:
    """What ``codes`` use up in a paper: themselves and every blueprint they overlap."""
    codes = set(codes)
    return codes.union(*(META[c]["overlaps"] for c in codes))


SET_SEEDS = range(1, 31)


# The order a set's papers are filled in (EXA-153), written out: biggest slots first.
_FILL_ORDER = ["p2", "p1_booklet_b", "p1_booklet_a"]


def _topics_by_then(papers, code: str) -> Counter[str]:
    """A set's topics when ``code`` was filled: the papers filled before it, plus its own."""
    upto = _FILL_ORDER[: _FILL_ORDER.index(code) + 1]
    return _set_topics([papers[TEMPLATES.index(c)] for c in upto])


@cache
def _sets(level: str) -> dict[int, list[tuple[dict, dict]]]:
    """Exam sets (EXA-153): Booklet A, Booklet B and Paper 2, made as the wizard makes them."""
    return {s: generate_set(TEMPLATES, level, s) for s in SET_SEEDS}


def _set_topics(papers) -> Counter[str]:
    """Questions per topic over a whole set, counted from the documents."""
    return Counter(
        n["attrs"]["question"]["syllabus"]["topic"]
        for doc, _ in papers
        for n in _questions(doc)
        if n["type"] == "templatedQuestion"
    )


MULTIPART = {
    # a paper takes multi-part questions of its own level only (EXA-117), and those whose YAML
    # names its level in paper_levels (EXA-217: pattern_structured in a P6 paper too)
    level: [
        c
        for c, m in META.items()
        if m["parts"] > 1 and (m["level"] == level or level in m["paper_levels"])
    ]
    for level in LEVELS
}


# EXA-146: difficulty follows marks. The easiest rung a slot of m marks should take, written out
# from the rule (P8-SHAPING.md "Difficulty follows marks"), not imported from the generator.
_RUNG = {"easy": 0, "medium": 1, "hard": 2}


def _shortfall(code: str, marks: int) -> int:
    need = 0 if marks <= 1 else 1 if marks == 2 else 2
    return max(0, need - _RUNG[META[code]["rung"]])


def _capped(code: str, kind: str, topics: Counter) -> bool:
    """EXA-154: a structured stand-in never gives a topic its third question in a paper, so a
    blueprint of a topic the paper had twice when the stand-in was picked could not be taken."""
    return kind == "structured" and topics[META[code]["topic"]] >= 2


def _topics_at_pick(doc, node) -> Counter[str]:
    """The paper's topics when ``node`` (a structured stand-in) was picked, written out from the
    fill order: every section's multi-part questions first (EXA-154), then every earlier
    section, then this section's stand-ins biggest first (equal marks in print order, since the
    section is sorted stably)."""

    def multipart(n) -> bool:
        return META[n["attrs"]["question"]["blueprint_code"]]["parts"] > 1

    out: Counter[str] = Counter()
    sections = [
        [n for n in nodes if n["type"] == "templatedQuestion"] for _, nodes in _by_section(doc)
    ]
    for nodes in sections:
        out.update(_topic(n) for n in nodes if multipart(n))
    for _, nodes in _by_section(doc):
        if node not in nodes:
            out.update(
                _topic(n) for n in nodes if n["type"] == "templatedQuestion" and not multipart(n)
            )
            continue
        here = nodes.index(node)
        for i, n in enumerate(nodes):
            if n["type"] != "templatedQuestion" or n is node:
                continue
            bigger = _marks(n) > _marks(node) or (_marks(n) == _marks(node) and i < here)
            if bigger and not multipart(n):
                out[_topic(n)] += 1
        return out
    raise AssertionError("node not in the paper")


def _topic(node) -> str:
    return node["attrs"]["question"]["syllabus"]["topic"]


def _takes(code: str, kind: str, level: str) -> bool:
    """Whether a single-part blueprint could fill a slot of ``kind`` in a ``level`` paper."""
    m = META[code]
    if m["level"] not in LEVELS[: LEVELS.index(level) + 1] or m["parts"] != 1:
        return False
    if m["answer_types"] == {"choice"}:  # asks multiple choice itself (EXA-147): mcq slots only
        return kind == "mcq"
    return kind != "mcq" or m["answer_types"] <= _CONVERTIBLE


def _questions(doc):
    return [n for n in doc["content"]["content"] if n["type"].endswith("Question")]


def _marks(node) -> int:
    if node["type"] == "templatedQuestion":
        return node["attrs"]["question"]["question"]["total_marks"]
    return node["attrs"]["marks"]


def _by_section(doc):
    out, cur = [], None
    for n in doc["content"]["content"]:
        if n["type"] == "section":
            cur = (n["attrs"], [])
            out.append(cur)
        elif n["type"].endswith("Question"):
            assert cur is not None, "every generated question sits in a section"
            cur[1].append(n)
    return out


def test_templates_are_consistent():
    for t in paper_templates():
        for s in t["sections"]:
            assert sum(x["marks"] * x["count"] for x in s["slots"]) == s["marks_target"], (
                t["code"],
                s["title"],
            )
        assert validate_document(template_document(t["code"])) == []


@pytest.mark.parametrize("code", TEMPLATES)
def test_a_starter_paper_has_the_generated_papers_cover_without_a_level(code):
    """An empty template starts with the same cover a generated paper gets; the level is left
    for the teacher (an empty template has none), so swaps fall back to the request's level."""
    starter = template_document(code)["content"]["content"]
    generated = generate_paper(code, "P6", 1)[0]["content"]["content"]
    assert starter[0]["type"] == generated[0]["type"] == "coverPage"
    assert "level" not in starter[0]["attrs"]
    assert {**starter[0]["attrs"], "level": "Primary 6"} == generated[0]["attrs"]
    # then the blank back of the cover (EXA-140) and the sections
    assert starter[1] == generated[1] == {"type": "blankPage", "attrs": {"kind": "blank"}}
    assert [n["type"] for n in starter[2:]] == ["section"] * (len(starter) - 2)


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("code", TEMPLATES)
def test_generated_papers_keep_every_rule(code, level):
    """Every rule, for a paper on its own and for the same paper made as part of an exam set
    (EXA-153)."""
    template = next(t for t in paper_templates() if t["code"] == code)
    allowed = set(LEVELS[: LEVELS.index(level) + 1])
    alone = ((s, *generate_paper(code, level, s), None) for s in SEEDS)
    in_sets = (
        (s, *papers[TEMPLATES.index(code)], _topics_by_then(papers, code))
        for s, papers in _sets(level).items()
    )
    for seed, doc, report, set_topics in (*alone, *in_sets):
        where = f"{code} {level} seed={seed}{'' if set_topics is None else ' in a set'}"
        # topics the set had filled by the time this paper was made (the papers filled before
        # it, plus its own): only those may excuse a better-rung blueprint left unused
        full = {t for t, n in (set_topics or {}).items() if n >= set_topic_cap(t, level)}

        # valid, and validate_document re-solves every generated question (engine-proven)
        assert validate_document(doc) == [], where
        assert doc["content"]["content"][0]["type"] == "coverPage", where

        # each section's marks equal its target (placeholders count), and its [n] print as on
        # real papers: in the header for MCQ and short answer, after the Ans: line in structured
        for info in paper_outline(doc):
            assert info["marks"] == info["marks_target"], (where, info)
            want = "answer" if info["mode"] == "structured" else "none"
            assert info["marks_placement"] == want, (where, info["title"])

        codes = [
            n["attrs"]["question"]["blueprint_code"]
            for n in _questions(doc)
            if n["type"] == "templatedQuestion"
        ]
        assert len(codes) == len(set(codes)), (where, Counter(codes))  # no repeats
        assert not _overlapping(codes), (where, _overlapping(codes))  # EXA-195
        for c in codes:
            assert META[c]["level"] in allowed, (where, c)

        for (sec, nodes), tsec in zip(_by_section(doc), template["sections"], strict=True):
            for n in nodes:
                slot = n["attrs"]["slot"]
                assert slot["marks"] == _marks(n), where
                assert slot["kind"] == sec["mode"], where
                if n["type"] == "freeformQuestion":
                    assert slot.get("placeholder") is True, where
                else:
                    blueprint = n["attrs"]["question"]["blueprint_code"]
                    assert META[blueprint]["marks"] == slot["marks"], where
            if sec["mode"] == "structured":
                # P8c: real multi-part questions (no stand-in flag, every part present), then
                # single-part stand-ins of 2+ marks; placeholders 3-5 marks unless tiny
                multipart = []
                for n in nodes:
                    if n["type"] == "templatedQuestion":
                        blueprint = n["attrs"]["question"]["blueprint_code"]
                        parts = n["attrs"]["question"]["question"]["parts"]
                        assert len(parts) == META[blueprint]["parts"], where
                        if META[blueprint]["parts"] > 1:
                            assert "stand_in" not in n["attrs"]["slot"], where
                            multipart.append(blueprint)
                        else:
                            assert n["attrs"]["slot"]["stand_in"] is True, where
                            assert _marks(n) >= 2, where
                assert [_marks(n) for n in nodes] == sorted(_marks(n) for n in nodes), where
                # one multi-part question a topic (EXA-200: a second of a topic gives way to a
                # stand-in; today's fit in any Section B). P5 takes every topic it has them for, or
                # all but one when that buys a section with no stand-in under 3 marks (EXA-228,
                # EXA-217's order); P6 at least 9 of its 10 (EXA-217: a floor, so a 5-mark one can
                # come in)
                mp_topics = [META[c]["topic"] for c in multipart]
                assert len(mp_topics) == len(set(mp_topics)), (where, multipart)
                all_topics = {META[c]["topic"] for c in MULTIPART[level]}
                if level == "P5":
                    assert set(mp_topics) <= all_topics, where
                    assert len(mp_topics) >= len(all_topics) - 1, (where, multipart)
                    if len(mp_topics) < len(all_topics):
                        stand_ins = [_marks(n) for n in nodes if n["attrs"]["slot"].get("stand_in")]
                        assert min(stand_ins) >= 3, (where, stand_ins)
                else:
                    assert set(mp_topics) <= all_topics and len(mp_topics) >= 9, (where, multipart)
                rep = next(s for s in report["sections"] if s["title"] == sec["title"])
                assert rep["multipart"] == len(multipart), where
                assert rep["stand_ins"] == rep["filled"] - len(multipart), where
                if level == "P6":
                    # EXA-217: 12 questions, as the real paper (so 17 in all), and no stand-in
                    # under 3 marks (real Section Bs have none); the 45 marks are checked above
                    stand_ins = [_marks(n) for n in nodes if n["attrs"]["slot"].get("stand_in")]
                    assert len(nodes) == 12 and len(_questions(doc)) == 17, where
                    assert min(stand_ins, default=3) >= 3, (where, stand_ins)
            else:
                # multi-part blueprints never go in short-answer or MCQ sections
                for n in nodes:
                    if n["type"] == "templatedQuestion":
                        assert META[n["attrs"]["question"]["blueprint_code"]]["parts"] == 1
                # fixed sections keep the real paper's slot layout, in order
                want = [x["marks"] for x in tsec["slots"] for _ in range(x["count"])]
                assert [_marks(n) for n in nodes] == want, where
                if sec["mode"] == "mcq":  # P8b: multiple choice, or a placeholder
                    for n in nodes:
                        if n["type"] == "templatedQuestion":
                            ans = n["attrs"]["question"]["question"]["parts"][0]["answer"]
                            assert ans["type"] == "choice" and len(ans["options"]) == 4, where
                else:
                    for n in nodes:
                        if n["type"] == "templatedQuestion":
                            ans = n["attrs"]["question"]["question"]["parts"][0]["answer"]
                            assert ans["type"] != "choice", where

        # difficulty follows marks (EXA-146): a question falls below its slot's rung only when
        # every blueprint that could have filled the slot at that rung is already in the paper
        # (or, in an exam set, its topic is full: EXA-153; or, for a stand-in, the paper had
        # two questions of its topic when the stand-in was picked: EXA-154)
        for sec, nodes in _by_section(doc):
            for n in nodes:
                if n["type"] != "templatedQuestion":
                    continue
                bp, marks = n["attrs"]["question"]["blueprint_code"], _marks(n)
                if META[bp]["parts"] > 1 or _shortfall(bp, marks) == 0:
                    continue
                better = [
                    c
                    for c, m in META.items()
                    if m["marks"] == marks
                    and _takes(c, sec["mode"], level)
                    and _shortfall(c, marks) < _shortfall(bp, marks)
                    and c not in _taken(codes)
                    and META[c]["topic"] not in full
                    and not _capped(c, sec["mode"], _topics_at_pick(doc, n))
                ]
                assert not better, (where, bp, better)

        # the report agrees with the document
        placeholders = [n for n in _questions(doc) if n["attrs"].get("slot", {}).get("placeholder")]
        assert report["placeholders"] == len(placeholders) == unfilled_placeholders(doc)
        assert report["placeholder_marks"] == sum(_marks(n) for n in placeholders)
        assert report["filled"] == len(codes)


@pytest.mark.parametrize("level", LEVELS)
def test_booklet_b_numbering_carries_on_from_booklet_a(level):
    """EXA-134: Paper 1 is one numbering across both booklets; Paper 2 starts again at 1."""
    for seed in SEEDS[:5]:
        a = generate_paper("p1_booklet_a", level, seed)[0]
        b = generate_paper("p1_booklet_b", level, seed)[0]
        p2 = generate_paper("p2", level, seed)[0]
        (sec_a,) = paper_outline(a)
        sec_b1, sec_b2 = paper_outline(b)  # 1-mark then 2-mark questions, as real papers (EXA-139)
        assert sec_a["first"] == 1 and sec_b1["first"] == sec_a["last"] + 1, (level, seed)
        assert (sec_b1["first"], sec_b1["last"], sec_b1["marks"]) == (16, 20, 5), (level, seed)
        assert (sec_b2["first"], sec_b2["last"], sec_b2["marks"]) == (21, 30, 20), (level, seed)
        assert paper_outline(p2)[0]["first"] == 1
        assert template_document("p1_booklet_b")["settings"] == b["settings"]


@pytest.mark.parametrize("code", TEMPLATES)
def test_the_same_seed_gives_the_same_paper_and_another_seed_another(code):
    a, _ = generate_paper(code, "P6", 11)
    b, _ = generate_paper(code, "P6", 11)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    others = {json.dumps(generate_paper(code, "P6", s)[0], sort_keys=True) for s in range(12, 17)}
    assert json.dumps(a, sort_keys=True) not in others


def test_topics_are_spread_when_choice_allows():
    # Paper 2 Section A takes five 2-mark questions; seven 2-mark P6 blueprints cover seven
    # topics, so the five must come from five different topics.
    for seed in SEEDS:
        doc, _ = generate_paper("p2", "P6", seed)
        sec_a = _by_section(doc)[0][1]
        topics = [n["attrs"]["question"]["syllabus"]["topic"] for n in sec_a]
        assert len(set(topics)) == len(topics) == 5, topics


def _fit(doc) -> int:
    """Single-part questions at the rung their marks ask for (EXA-146)."""
    return sum(
        _shortfall(n["attrs"]["question"]["blueprint_code"], _marks(n)) == 0
        for n in _questions(doc)
        if n["type"] == "templatedQuestion"
        and META[n["attrs"]["question"]["blueprint_code"]]["parts"] == 1
    )


def _over_cap(counts: Counter[str], level: str) -> int:
    return sum(max(0, n - set_topic_cap(t, level)) for t, n in counts.items())


@pytest.mark.parametrize("level", LEVELS)
def test_an_exam_set_spreads_its_topics(level):
    """EXA-153: made as a set, the three papers spread their topics over the whole set: fewer
    questions sit over their topic's cap (EXA-200: set_topic_cap) than when the same seeds make
    the papers on their own. Paper 2 is filled first (set_fill_order), so its hard and medium
    slots keep the rungs they would have alone."""
    assert set_fill_order(TEMPLATES) == _FILL_ORDER
    over_together = over_apart = 0
    for seed, papers in _sets(level).items():
        together = _set_topics(papers)
        apart = _set_topics([generate_paper(code, level, seed) for code in TEMPLATES])
        where = (level, seed, dict(together))
        assert sum(together.values()) == sum(apart.values()), where  # no question lost
        over_together += _over_cap(together, level)
        over_apart += _over_cap(apart, level)
        # an absolute ceiling: no topic more than 2 past its cap in any set (today P5 reaches
        # +2 in most sets, P6 in a few), so a change can't quietly give a topic 7 or more
        for t, n in together.items():
            assert n <= set_topic_cap(t, level) + 2, (where, t)
        p2 = TEMPLATES.index("p2")
        assert _fit(papers[p2][0]) >= _fit(generate_paper("p2", level, seed)[0]), where
        # each report counts its own paper's topics, as the wizard adds them up
        assert sum((Counter(r["topics"]) for _, r in papers), Counter()) == together, where
    # the fill is greedy, paper by paper, so one set may sit a question or two further over the
    # caps than its papers made apart; over the seeds a set has clearly fewer
    assert over_together <= 0.9 * over_apart, (level, over_together, over_apart)


def _codes(doc) -> set[str]:
    return {
        n["attrs"]["question"]["blueprint_code"]
        for n in _questions(doc)
        if n["type"] == "templatedQuestion"
    }


def _set_repeats(papers) -> int:
    """Blueprints that appear in more than one paper of a set."""
    seen = Counter(code for doc, _ in papers for code in _codes(doc))
    return sum(n > 1 for n in seen.values())


@pytest.mark.parametrize("level", LEVELS)
def test_a_set_repeats_a_blueprint_only_when_its_topic_and_rung_have_no_other(level):
    """EXA-219: a question whose blueprint is already in a paper of the set filled before it
    (set_fill_order) is there only because no other blueprint could have taken its slot with
    the same topic and marks at as good a rung: every such blueprint is in an earlier paper or
    in this one (overlaps included, EXA-195). The topic is chosen first, so this says nothing
    about other topics."""
    for seed, papers in _sets(level).items():
        earlier: set[str] = set()
        for code in _FILL_ORDER:
            doc, report = papers[TEMPLATES.index(code)]
            here = _codes(doc)
            assert sorted(report["blueprints"]) == sorted(here), (level, seed, code)
            for node in _questions(doc):
                if node["type"] != "templatedQuestion":
                    continue
                b = node["attrs"]["question"]["blueprint_code"]
                if b not in _taken(earlier):
                    continue
                marks, kind = _marks(node), node["attrs"]["slot"]["kind"]
                multipart = META[b]["parts"] > 1
                others = [
                    c
                    for c, m in META.items()
                    if m["topic"] == META[b]["topic"]
                    and m["marks"] == marks
                    and (
                        c in MULTIPART[level]
                        if multipart
                        else _takes(c, kind, level) and _shortfall(c, marks) <= _shortfall(b, marks)
                    )
                ]
                unused = [c for c in others if c not in _taken(earlier) | _taken(here)]
                assert not unused, (level, seed, code, b, unused)
            earlier |= here


# EXA-219: blueprints in more than one paper of a set, on average over SET_SEEDS. Measured
# 8.53 (P5) and 5.40 (P6); 8.93 and 6.27 with topic counts alone. Most repeats left are forced:
# a topic the set weights heavily has one blueprint at the rung its slot needs (P5 Statistics
# (Charts): only statistics_chart_easy). Content changes may need these retuned.
_SET_REPEATS = {"P5": 9.0, "P6": 6.0}


@pytest.mark.parametrize("level", LEVELS)
def test_a_set_prefers_blueprints_its_other_papers_have_not_used(level):
    """EXA-219: made as a set, the papers repeat fewer blueprints than when each is told only
    the set's topics so far (EXA-153), and no repeat costs a placeholder."""
    together = apart = 0
    for seed, papers in _sets(level).items():
        together += _set_repeats(papers)
        assert all(r["placeholders"] == 0 for _, r in papers), (level, seed)
        running: Counter[str] = Counter()
        alone = {}
        for code in _FILL_ORDER:
            alone[code] = generate_paper(code, level, seed, dict(running))
            running.update(alone[code][1]["topics"])
        apart += _set_repeats(alone.values())
    assert together < apart, (level, together, apart)
    assert together / len(SET_SEEDS) <= _SET_REPEATS[level], (level, together / len(SET_SEEDS))


def test_set_blueprints_change_only_which_blueprint_of_a_topic():
    """EXA-219: telling a paper of fixed slots the set's blueprints never changes its topics
    (each slot takes another blueprint of the same topic), and an empty list is a paper on its
    own's choice exactly. Seeds 7-11: an overlap across topics (EXA-228: fractions_remainder
    with percentage_remainder) can shift one, as in seeds 5 and 6, where avoiding
    percentage_remainder frees fractions_remainder, which then takes another topic's slot."""
    for seed in range(7, 12):
        plain = generate_paper("p1_booklet_b", "P5", seed, {})
        assert generate_paper("p1_booklet_b", "P5", seed, {}, []) == plain
        told = generate_paper("p1_booklet_b", "P5", seed, {}, plain[1]["blueprints"])
        assert told[1]["topics"] == plain[1]["topics"], seed


# a number, an answer in terms of π (EXA-155), or in two units (EXA-198): multiple choice
_CONVERTIBLE = {"integer", "decimal", "quantity", "fraction", "expression", "compound", "ratio"}


# A Booklet A's 15 questions span at least this many topics (EXA-200 weights them, so a heavy
# topic may take two: seeds 1-200 give 10-15, mostly 12-14; about 15 before the weights) ...
_BOOKLET_A_TOPICS = 9
# ... and leave out at most this many one-mark topics beyond what its slots force (seeds 1-200:
# at most 2 in P5, 1 in P6). Content changes may need these retuned.
_BOOKLET_A_MISSING = 3


@pytest.mark.parametrize("level", LEVELS)
def test_booklet_a_fills_every_slot_and_spreads_topics(level):
    """EXA-145: P5 and P6 Booklet A have no placeholders, and replaying the fill from the
    document shows each question came from the best-fitting rung for its marks (EXA-146), then
    a topic the paper has fewer than two questions of while one is free, among the blueprints
    still free for its slot. (Which of those topics is weighted by the real papers, EXA-200:
    see test_topic_balance.py.) The 2-mark slots choose first (their rung rule leaves the
    fewest blueprints), then the 1-mark ones, each group in print order. Each paper has at
    least _BOOKLET_A_TOPICS topics and leaves out at most _BOOKLET_A_MISSING more of the topics
    with a one-mark multiple-choice blueprint than its one-mark slots force, and over the seeds
    every such topic gets a question in some paper."""
    allowed = LEVELS[: LEVELS.index(level) + 1]
    eligible = {
        m["topic"]
        for m in META.values()
        if m["level"] in allowed
        and m["marks"] == 1
        and m["parts"] == 1
        and (m["answer_types"] <= _CONVERTIBLE or m["answer_types"] == {"choice"})
    }
    seen = set()
    for seed in SEEDS:
        doc, report = generate_paper("p1_booklet_a", level, seed)
        assert report["placeholders"] == unfilled_placeholders(doc) == 0, seed
        used: set[str] = set()
        counts: Counter[str] = Counter()
        codes = [n["attrs"]["question"]["blueprint_code"] for n in _questions(doc)]
        for code in sorted(codes, key=lambda c: -META[c]["marks"]):  # stable: print order
            marks = META[code]["marks"]
            free = [
                c
                for c, m in META.items()
                if c not in _taken(used) and m["marks"] == marks and _takes(c, "mcq", level)
            ]
            assert code in free, (seed, code)
            fit = min(_shortfall(c, marks) for c in free)
            assert _shortfall(code, marks) == fit, (seed, code)
            least = min(counts[META[c]["topic"]] for c in free if _shortfall(c, marks) == fit)
            assert counts[META[code]["topic"]] < max(2, least + 1), (seed, code, dict(counts))
            used.add(code)
            counts[META[code]["topic"]] += 1
            seen.add(META[code]["topic"])
        topics = {META[c]["topic"] for c in codes}
        assert len(topics) >= _BOOKLET_A_TOPICS, (seed, len(topics))
        # P6 has 14 such topics for its 10 one-mark slots, so 4 must go; P5 has 11
        one_mark = sum(1 for c in codes if META[c]["marks"] == 1)
        forced = max(0, len(eligible) - one_mark)
        assert len(eligible - topics) <= forced + _BOOKLET_A_MISSING, (seed, eligible - topics)
    assert eligible <= seen, eligible - seen


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("code", TEMPLATES)
def test_difficulty_follows_marks_without_costing_a_question(code, level):
    """EXA-146: in each group of slots of the same marks and kind, either every single-part
    question has the rung its marks ask for (2 marks: medium or harder; 3+: hard) or every
    blueprint that has it is already in the paper. And one topic never takes more than two
    questions of a paper. (No placeholder is added: see test_what_todays_content_fills.)"""
    for seed in SEEDS:
        doc, _ = generate_paper(code, level, seed)
        qs = [
            (n["attrs"]["slot"], n["attrs"]["question"])
            for n in _questions(doc)
            if n["type"] == "templatedQuestion"
        ]
        used = _taken(q["blueprint_code"] for _, q in qs)
        topics = Counter(q["syllabus"]["topic"] for _, q in qs)
        groups: dict[tuple[int, str], list[dict]] = {}
        for n in _questions(doc):
            if (
                n["type"] == "templatedQuestion"
                and META[n["attrs"]["question"]["blueprint_code"]]["parts"] == 1
            ):
                slot = n["attrs"]["slot"]
                groups.setdefault((slot["marks"], slot["kind"]), []).append(n)
        for (marks, kind), nodes in groups.items():
            low = [
                n for n in nodes if _shortfall(n["attrs"]["question"]["blueprint_code"], marks) > 0
            ]
            if not low:
                continue
            fitting = {
                c
                for c, m in META.items()
                if m["marks"] == marks
                and _takes(c, kind, level)
                and _shortfall(c, marks) == 0
                and not all(_capped(c, kind, _topics_at_pick(doc, n)) for n in low)
            }
            assert fitting <= used, (code, level, seed, marks, kind, fitting - used)
        assert max(topics.values()) <= 2, (code, level, seed, topics)


def test_what_todays_content_fills():
    """Regression anchor for the shaping doc's coverage table (changes when content grows)."""

    def fill(code, level):
        _, r = generate_paper(code, level, 1)
        return r["filled"], r["placeholders"]

    assert fill("p1_booklet_a", "P6") == (15, 0)  # 13 one-mark MCQ-able (P8e batch 3)
    assert fill("p1_booklet_a", "P5") == (15, 0)  # 13 one-mark at P5 (cubes_count, EXA-147)
    assert fill("p1_booklet_b", "P6") == (15, 0)
    assert fill("p1_booklet_b", "P5") == (15, 0)  # all 10 P5 two-mark mediums (EXA-147, 148, 154)
    # Section B: 9 or 10 multi-part, one a topic (12 blueprints, pattern_structured among them
    # since EXA-217, but Ratio and Money have two each: EXA-200), and 3-mark or 4-mark stand-ins
    # to 12 questions (every seed: test_generated_papers_keep_every_rule)
    assert fill("p2", "P6") == (17, 0)
    _, r = generate_paper("p2", "P6", 1)
    assert [(s["multipart"], s["stand_ins"]) for s in r["sections"]] in (
        [(0, 0), (9, 3)],
        [(0, 0), (10, 2)],
    )
    # Section B: one question of each of the 6 P5 multi-part topics (the 3 of EXA-117, the
    # Patterns ones of EXA-194, the Whole Numbers and Ratio ones of EXA-195) + 8 stand-ins, one
    # of 2 marks; or, when nine 3-mark stand-ins are free (EXA-228, 61 of seeds 1-200), 5 of
    # the topics + 9 stand-ins of 3 marks. Seed 1 is the first kind. No placeholder.
    assert fill("p2", "P5") == (19, 0)
    _, r = generate_paper("p2", "P5", 1)
    assert [(s["multipart"], s["stand_ins"]) for s in r["sections"]] == [(0, 0), (6, 8)]


@pytest.mark.parametrize("seed", [1, 2, 4])
def test_a_multipart_question_gives_way_only_for_a_full_three_mark_section(seed):
    """EXA-228: on these seeds the 3-mark stand-ins counted when the multi-part questions were
    chosen are not all there when Section B is filled (Section A or the topic cap took some), so
    the paper falls back to the choice with a multi-part question of every topic."""
    _, report = generate_paper("p2", "P5", seed)
    section_b = report["sections"][1]
    topics = {META[c]["topic"] for c in section_b["blueprints"] if META[c]["parts"] > 1}
    assert topics == {META[c]["topic"] for c in MULTIPART["P5"]}, seed
    assert section_b["filled"] == 14 and section_b["placeholders"] == 0, seed


_EXA_228_TWO_MARK = (
    "ratio_share",
    "percentage_discount",
    "percentage_interest",
    "fractions_remainder",
    "bar_graph_compare",
)


def test_a_shortfall_the_content_cannot_fill_becomes_placeholders(monkeypatch):
    """Every template fills since EXA-117, so the placeholder fallback is driven here by taking
    the multi-part blueprints away: a P5 Section B then falls short again (as it did before).
    The single-part Money blueprints go too (EXA-218), the two-unit ones (EXA-198) and the P5
    ones of EXA-228 with 2- and 3-mark stand-ins: with them a P5 Section B fills even without
    multi-part questions."""
    from exam_engine import paper

    real = paper.candidates
    monkeypatch.setattr(
        paper,
        "candidates",
        lambda level: [
            c
            for c in real(level)
            if c.kind != "multipart"
            and not c.code.startswith("money_")
            and not c.code.startswith("volume_")
            and c.code not in ("time_add_hmin", "measure_left_mixed", "measurement_compound")
            and c.code not in _EXA_228_TWO_MARK
        ],
    )
    for seed in range(1, 11):
        doc, report = generate_paper("p2", "P5", seed)
        assert validate_document(doc) == [], seed
        section_b = report["sections"][1]
        assert section_b["multipart"] == 0 and section_b["placeholders"] >= 1, seed
        assert report["placeholders"] == unfilled_placeholders(doc) == section_b["placeholders"]
        for info in paper_outline(doc):  # placeholders keep every section at its target
            assert info["marks"] == info["marks_target"], (seed, info)
        for n in _questions(doc):
            slot = n["attrs"].get("slot", {})
            if slot.get("placeholder"):
                # 3-5 marks, or one smaller chunk when the shortfall is tiny (EXA-194: a
                # 2-mark one since pattern_general joined the P5 stand-ins)
                assert n["type"] == "freeformQuestion" and 1 <= slot["marks"] <= 5, seed


def _multipart_topics(doc) -> list[str]:
    return [
        META[c]["topic"]
        for n in _questions(doc)
        if n["type"] == "templatedQuestion"
        and META[c := n["attrs"]["question"]["blueprint_code"]]["parts"] > 1
    ]


@pytest.mark.parametrize("level", LEVELS)
def test_one_multipart_question_a_topic_while_anything_else_fits(level):
    """EXA-200: a paper never has two multi-part questions of one topic while a stand-in or a
    multi-part question of another topic could take the place. P6 has two Ratio and two Money
    multi-part blueprints (and EXA-194 adds two Patterns ones at P5, one of them at P6 too,
    EXA-217); stand-ins always fit
    today's Section B, so no Paper 2, alone or in a set, repeats a topic."""
    papers = [generate_paper("p2", level, s)[0] for s in SEEDS]
    papers += [ps[TEMPLATES.index("p2")][0] for ps in _sets(level).values()]
    for doc in papers:
        topics = _multipart_topics(doc)
        assert len(topics) == len(set(topics)), Counter(topics)


def test_every_p6_multipart_blueprint_reaches_a_paper_2():
    """EXA-217: the 9-question floor (not a maximum) lets a 5-mark Ratio or Money question in, so
    over the seeds every P6 multi-part blueprint is in some Paper 2, alone and in sets."""
    papers = [generate_paper("p2", "P6", s)[0] for s in SEEDS]
    papers += [ps[TEMPLATES.index("p2")][0] for ps in _sets("P6").values()]
    seen = Counter(
        n["attrs"]["question"]["blueprint_code"]
        for doc in papers
        for n in _questions(doc)
        if n["type"] == "templatedQuestion"
    )
    assert {c: seen[c] for c in MULTIPART["P6"] if seen[c] < 3} == {}


def test_a_second_multipart_question_of_a_topic_beats_a_placeholder(monkeypatch):
    """When nothing else fits (no single-part blueprint of 2 marks or more is left to stand in),
    a second multi-part question of a topic fills the marks rather than a placeholder, and the
    section still hits its target."""
    from exam_engine import paper

    real = paper.candidates
    monkeypatch.setattr(
        paper,
        "candidates",
        lambda level: [c for c in real(level) if c.kind == "multipart" or c.marks < 2],
    )
    for seed in range(1, 11):
        doc, report = generate_paper("p2", "P6", seed)
        assert validate_document(doc) == [], seed
        topics = _multipart_topics(doc)
        assert len(topics) > len(set(topics)), (seed, topics)  # a topic repeats ...
        section_b = report["sections"][1]
        # ... and the multi-part questions make up the 45 marks exactly, with no placeholder
        # (EXA-217: the 12 P6 ones come to 49, so which ones are taken matters)
        assert section_b["stand_ins"] == section_b["placeholders"] == 0, (seed, section_b)
        assert sum(META[c]["marks"] for c in section_b["blueprints"]) == 45, seed
        for info in paper_outline(doc):
            assert info["marks"] == info["marks_target"], (seed, info)


def test_multipart_questions_are_chosen_to_fill_the_section_exactly():
    """EXA-217: taking the topics in order of preference while they fit can leave a 1-mark hole
    no stand-in fills (3, then 4 does not fit 6, then 2: 5 of 6). The choice looks ahead and
    skips the first topic for 4 + 2. Among choices the stand-ins can complete: a section nearest
    its slot count, then the fewest stand-ins under 3 marks, then at least ``floor`` multi-part
    questions (or as many as any completable choice has), then the order of preference.
    """
    from exam_engine.paper import Candidate, _exact_choice

    def mp(code, marks):
        return Candidate(code, code, "P6", marks, "multipart")

    def pick(groups, target, slots, fillable):
        return [c.code for c in _exact_choice(groups, target, slots, fillable)]

    three = [[mp("a", 3)], [mp("b", 4)], [mp("c", 2)]]
    none = {0: {(0, 0)}}  # fillable: marks -> (stand-ins, of them under 3 marks)
    assert pick(three, 6, 3, none) == ["b", "c"]  # no stand-ins: exactly 6
    # a 1-mark stand-in: 3 + 2 + 1 fills the 3 slots, 4 + 2 leaves one empty
    assert pick(three, 6, 3, {**none, 1: {(1, 1)}}) == ["a", "c"]
    # one multi-part question either way: the one whose stand-ins make 3 questions
    two = [[mp("a", 3)], [mp("b", 4)]]
    assert pick(two, 6, 3, {**none, 3: {(2, 2)}, 2: {(1, 1)}}) == ["a"]
    assert pick(two, 6, 3, {**none, 3: {(1, 0)}, 2: {(2, 2)}}) == ["b"]
    # as many questions either way: the one whose stand-ins are 3 marks or more (2 + 3 leaves a
    # 2-mark one, 3 + 3 none), though it comes second in order of preference
    assert pick([[mp("b", 4)], [mp("a", 3)]], 9, 3, {**none, 5: {(2, 1)}, 6: {(2, 0)}}) == ["a"]
    # nothing completes the section: the fewest marks left
    assert pick([[mp("a", 5)], [mp("b", 4)]], 6, 3, none) == ["a"]
    # one a topic: a topic's second blueprint is never taken alongside its first
    assert pick([[mp("a", 3), mp("a2", 3)]], 6, 3, none) == ["a"]
    # the floor: one 6-mark question and two stand-ins, or two 4-mark questions and one; both
    # make 3 questions with no 2-marker, so the order of preference decides, unless a floor of
    # 2 does; a floor no choice reaches falls back to the most one does
    six = [[mp("p", 6)], [mp("q", 4)], [mp("r", 4)]]
    stand = {**none, 6: {(2, 0)}, 4: {(1, 0)}}
    assert pick(six, 12, 3, stand) == ["p"]
    assert [c.code for c in _exact_choice(six, 12, 3, stand, floor=2)] == ["q", "r"]
    assert [c.code for c in _exact_choice(six, 12, 3, stand, floor=9)] == ["q", "r"]


def test_stand_in_sums_leave_room_for_the_multipart_questions():
    """EXA-217: the sums the choice counts on take one stand-in fewer from a topic a multi-part
    candidate would take (the cap of two a topic), and none that overlaps a candidate."""
    from types import SimpleNamespace

    from exam_engine.paper import Candidate, _stand_in_sums

    one, two = (
        Candidate("s1", "A", "P6", 3, "constructed"),
        Candidate("s2", "A", "P6", 3, "constructed"),
    )
    mp = Candidate("m", "A", "P6", 4, "multipart")
    f = SimpleNamespace(pool=[one, two, mp], used=set(), topics={})
    assert 6 in _stand_in_sums(f, 6, [])
    assert 6 not in _stand_in_sums(f, 6, [mp]) and 3 in _stand_in_sums(f, 6, [mp])
    # whole_numbers_hard asks what excess_shortage_structured asks (EXA-195)
    wn = Candidate("whole_numbers_hard", "Whole Numbers", "P5", 3, "constructed", rung="hard")
    es = Candidate("excess_shortage_structured", "Whole Numbers", "P5", 3, "multipart")
    f = SimpleNamespace(pool=[wn, es], used=set(), topics={})
    assert 3 in _stand_in_sums(f, 6, []) and 3 not in _stand_in_sums(f, 6, [es])


def test_stand_ins_counted_on_can_be_taken_later_and_the_section_still_fills():
    """EXA-217: Section A is filled after the multi-part questions are chosen and takes 2-mark
    blueprints the choice may have counted on. Section B avoids 2-mark stand-ins, so even with
    every 2-mark one gone it fills as planned, with no placeholder. When stand-ins it counted on
    are gone (here, every 3-mark one), it plans again from what is left: other stand-ins, a
    second multi-part question of a topic, and only then a placeholder for what no question
    makes up; the section keeps its 45 marks either way."""
    from exam_engine import paper

    template = paper.paper_template("p2")
    section = template["sections"][1]

    def fill(seed, gone_marks):
        f = paper._Filler(template, "P6", seed)
        multiparts = paper._pick_multiparts(f, section)
        f.used |= {c.code for c in f.pool if c.marks == gone_marks and c.kind == "constructed"}
        report = {k: 0 for k in ("filled", "multipart", "stand_ins", "placeholders")}
        report |= {"placeholder_marks": 0, "blueprints": []}
        blocks = paper._fill_structured(f, section, report, multiparts)
        assert sum(b["attrs"]["slot"]["marks"] for b in blocks) == 45, seed
        return report

    for seed in range(1, 11):
        assert fill(seed, 2)["placeholders"] == 0, seed
        report = fill(seed, 3)
        assert report["placeholder_marks"] <= 5, (seed, report)


def test_paper_levels_must_name_known_levels_including_its_own():
    """EXA-217: ``paper_levels`` widens which papers may use a blueprint, never drops its own."""
    from exam_engine.blueprints.base import check_paper_levels
    from exam_engine.blueprints.registry import load_blueprint
    from exam_engine.paper import candidates

    assert "pattern_structured" in {c.code for c in candidates("P6")}
    assert "pattern_tiles_structured" not in {c.code for c in candidates("P6")}
    spec = copy.deepcopy(load_blueprint("pattern_structured"))
    spec.paper_levels = ["P6", "P7"]
    assert len(check_paper_levels("pattern_structured", spec)) == 2


def test_unknown_template_and_level_are_refused():
    from exam_engine.paper import UnknownPaperTemplate

    with pytest.raises(UnknownPaperTemplate):
        generate_paper("p3", "P6", 1)
    with pytest.raises(ValueError):
        generate_paper("p2", "P4", 1)


def test_a_placeholder_counts_as_written_once_anything_is_in_it():
    from exam_engine.paper_swap import swap_question

    doc, _ = generate_paper("p1_booklet_b", "P6", 3)
    # make three placeholders the teacher could write (content may fill every slot)
    for q in [n for n in _questions(doc) if n["type"] == "templatedQuestion"][:3]:
        doc, _ = swap_question(doc, q["attrs"]["block_id"], "own", 1)
    before = unfilled_placeholders(doc)
    phs = [n for n in _questions(doc) if n["attrs"].get("slot", {}).get("placeholder")]
    phs[0]["content"] = [
        {"type": "paragraph"},
        {
            "type": "freeformPart",
            "attrs": {"marks": phs[0]["attrs"]["marks"]},
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Find x."}]}],
        },
    ]
    phs[1]["content"] = [
        {"type": "paragraph", "content": [{"type": "math", "attrs": {"latex": "x"}}]}
    ]
    phs[2]["content"] = [{"type": "paragraph", "content": [{"type": "text", "text": "   "}]}]
    assert unfilled_placeholders(doc) == before - 2


def test_the_stand_in_plan_stays_fast_and_exact_as_content_grows():
    import time

    from exam_engine import paper
    from exam_engine.paper import Candidate

    class _F:
        used: set = set()
        topics: dict = {}
        pool = [
            Candidate(f"b{m}_{i}", "T", "P6", m, "constructed")
            for m in range(2, 9)
            for i in range(15)
        ]

    t = time.perf_counter()
    plan = paper._stand_in_plan(_F(), 45, 12)
    assert time.perf_counter() - t < 0.5
    assert sum(plan) == 45 and len(plan) == 12 and min(plan) >= 2
