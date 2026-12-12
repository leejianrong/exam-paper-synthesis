"""EXA-200 — generated exam sets track the topic mix of real P6 exam sets.

A statistical invariant over a seed sweep, counted from the generated documents. The real
means are written out here from docs/planning/editor/REAL-PAPER-COMPARISON.md (2b, four real
school P6 sets), grouped as that table groups them, so the check does not lean on the
generator's own weight table (``paper.REAL_TOPIC_MEANS``).
"""

from __future__ import annotations

from collections import Counter
from functools import cache

import pytest
from exam_engine.paper import (
    candidates,
    generate_paper,
    generate_set,
    paper_templates,
    topic_targets,
)

TEMPLATES = [t["code"] for t in paper_templates()]
SEEDS = range(1, 25)

# Mean questions per real P6 exam set (47 questions), by the comparison's rows.
REAL_P6 = {
    "Whole Numbers": 3.3,
    "Fractions": 4.8,
    "Decimals": 1.8,
    "Percentage": 2.3,
    "Ratio": 2.3,
    "Rate": 1.5,
    "Speed": 1.3,
    "Average": 1.3,
    "Algebra": 2.0,
    "Geometry (Angles)": 4.0,
    "Geometry (Area & Perimeter)": 2.0,
    "Circles": 2.0,
    "Volume": 2.0,
    "Data": 3.8,
    "Nets and solids": 1.8,
    "Square Grids": 3.3,
    "Measurement": 2.8,
    "Time": 1.0,
    "Money": 3.0,
}
# our topics that the comparison counts as one row
_ROW = {
    "Statistics (Charts)": "Data",
    "Statistics (Tables)": "Data",
    "Solids": "Nets and solids",
    "Nets": "Nets and solids",
}

# A topic's mean per P6 set may exceed the real mean by at most this many questions. Real sets
# themselves vary by 1-3 questions a topic; before EXA-200 Average sat 1.1 over and Rate 0.9.
P6_TOLERANCE = 0.8
# P5 has no real sets to compare with: its targets are the P6 means shared over the topics P5
# has blueprints for (paper.topic_targets). A P5 paper uses nearly every P5 blueprint, so the
# pool, not the weights, sets much of its mix: a wider tolerance (before EXA-200: 2.1 over).
P5_TOLERANCE = 1.75


def _topics(papers) -> Counter[str]:
    return Counter(
        n["attrs"]["question"]["syllabus"]["topic"]
        for doc, _ in papers
        for n in doc["content"]["content"]
        if n["type"] == "templatedQuestion"
    )


@cache
def _means(level: str, together: bool) -> tuple[dict[str, float], int]:
    """Mean questions per topic per set, and the number of sets missing some topic."""
    total: Counter[str] = Counter()
    missing = 0
    for seed in SEEDS:
        if together:
            papers = generate_set(TEMPLATES, level, seed)
        else:
            papers = [generate_paper(code, level, seed) for code in TEMPLATES]
        counts = _topics(papers)
        total += counts
        missing += bool({c.topic for c in candidates(level)} - set(counts))
    return {t: n / len(SEEDS) for t, n in total.items()}, missing


def _by_row(means: dict[str, float]) -> dict[str, float]:
    rows: Counter[str] = Counter()
    for t, m in means.items():
        rows[_ROW.get(t, t)] += m
    return dict(rows)


def test_a_p6_set_tracks_the_real_sets():
    """No topic's mean per P6 set passes its real mean by more than P6_TOLERANCE, and every
    topic with a P6 blueprint appears in nearly every set."""
    means, missing = _means("P6", True)
    rows = _by_row(means)
    over = {t: round(rows.get(t, 0) - real, 2) for t, real in REAL_P6.items()}
    assert max(over.values()) <= P6_TOLERANCE, over
    assert set(means) == {c.topic for c in candidates("P6")}  # every topic appears
    assert missing <= len(SEEDS) // 10, missing


def test_a_p5_set_tracks_its_targets():
    means, missing = _means("P5", True)
    targets = topic_targets("P5")
    over = {t: round(means.get(t, 0) - v, 2) for t, v in targets.items()}
    assert max(over.values()) <= P5_TOLERANCE, over
    assert set(means) == {c.topic for c in candidates("P5")}
    assert missing <= len(SEEDS) // 10, missing


@pytest.mark.parametrize("level", ["P5", "P6"])
def test_a_set_is_closer_to_the_targets_than_its_papers_made_apart(level):
    """The set's running count steers each paper, so the set's mix is nearer the targets than
    three papers made on their own (whose mix is weighted too, but paper by paper)."""
    targets = topic_targets(level)

    def distance(means: dict[str, float]) -> float:
        return sum(abs(means.get(t, 0) - v) for t, v in targets.items())

    assert distance(_means(level, True)[0]) < distance(_means(level, False)[0])


def test_single_p6_papers_track_the_real_sets_too():
    """Papers made one at a time are weighted the same way: three of them, as a set, keep
    every real row within a looser tolerance (before EXA-200: Average 1.3 over)."""
    rows = _by_row(_means("P6", False)[0])
    over = {t: round(rows.get(t, 0) - real, 2) for t, real in REAL_P6.items()}
    assert max(over.values()) <= 1.2, over
