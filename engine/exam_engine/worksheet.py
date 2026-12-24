"""EXA-226 (W1) — topic worksheets (docs/planning/editor/WORKSHEETS-SHAPING.md).

A worksheet is a practice sheet on **one topic** at **one level**: a ``document`` like a paper,
with ``settings.worksheet = {level, topic}`` (document schema 1.19.0), no cover page and no
sections. ``generate_worksheet`` fills one, pure and seeded like ``paper.generate_paper``:

- ``short`` 8, ``standard`` 12 or ``long`` 16 questions;
- single-part questions sorted by rung (easy, medium, hard), about a third from each rung the
  topic has (fewer marks first within a rung); then up to :data:`MULTIPART_MAX` multi-part
  questions of the sheet's own level close a standard or long sheet;
- a blueprint may repeat, never with the same parameters, and every blueprint of a rung is
  used before one repeats (:func:`pick`: least used first); one that overlaps a blueprint
  already in the sheet (``paper.overlapping``), and for a P6 sheet a P5 one, comes later;
- no multiple choice: a ``choice``-answer blueprint is used only when its rung has nothing else;
- a P6 sheet draws on P5 and P6 single-part blueprints, as a P6 paper does (``paper.candidates``).

The key is worked solutions (``document.new_key_options("worked")``). Swap and regenerate on a
worksheet work from :func:`pool` and :func:`pick` too (``paper_swap``).
"""

from __future__ import annotations

import random

from .document import new_key_options
from .paper import LEVELS, RUNGS, Candidate, _empty_doc, candidates, overlapping
from .pipeline import generate, param_hash

LENGTHS = {"short": 8, "standard": 12, "long": 16}
MULTIPART_MAX = 2
_ALIASES = {"Nets": "Solids"}  # one blueprint alone is no worksheet (shaping doc)
_PARAM_TRIES = 40  # seeds of one blueprint tried for parameters the sheet doesn't have yet


class UnknownTopic(KeyError):
    """No worksheet topic of that name at that level."""


class NoNewQuestion(RuntimeError):
    """Every blueprint offered has run out of parameters the sheet doesn't have."""


def topic_of(topic: str) -> str:
    """The worksheet topic a blueprint's (or bank question's) syllabus topic belongs to."""
    return _ALIASES.get(topic, topic)


def _usable(level: str) -> list[Candidate]:
    """Single-part blueprints a paper of ``level`` may use, and multi-part ones of ``level``."""
    return [c for c in candidates(level) if c.kind != "multipart" or c.level == level]


def worksheet_topics(level: str) -> list[dict]:
    """The topics a worksheet of ``level`` can take, with how many blueprints its sheets draw
    on (:func:`pool`: a ``choice`` blueprint only counts where its rung has nothing else)."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    out = []
    for t in sorted({topic_of(c.topic) for c in _usable(level)}):
        drawn = [*(pool(level, t, r, False) for r in RUNGS), pool(level, t, None, True)]
        out.append({"topic": t, "blueprints": len({c.code for p in drawn for c in p})})
    return out


def pool(level: str, topic: str, rung: str | None, multipart: bool) -> list[Candidate]:
    """The blueprints a worksheet question of this rung (None: any) and kind may come from: the
    topic's, without ``choice``-answer ones unless the rung has nothing else."""
    found = [
        c
        for c in _usable(level)
        if topic_of(c.topic) == topic
        and rung in (None, c.rung)
        and (c.kind == "multipart") == multipart
    ]
    written = [c for c in found if "choice" not in c.answer_types]
    return written or found


def pick(
    options: list[Candidate], used: list[str], level: str, rng: random.Random
) -> list[Candidate]:
    """``options`` best first for a sheet that already has the blueprints ``used``: the least
    used, then one overlapping nothing in the sheet, then one of the sheet's level, seeded ties."""
    options = list(options)
    rng.shuffle(options)
    near = {o for code in used for o in overlapping(code)}
    return sorted(options, key=lambda c: (used.count(c.code), c.code in near, c.level != level))


def fresh(
    options: list[Candidate],
    used: list[str],
    seen: set[tuple[str, str]],
    level: str,
    rng: random.Random,
) -> tuple[Candidate, dict]:
    """A new question from the best of ``options`` (:func:`pick`) whose parameters the sheet
    doesn't have (``seen``: (blueprint, param_hash) pairs); the next blueprint when one has
    none left. A ``choice`` blueprint prints as the multiple choice it asks itself."""
    for c in pick(options, used, level, rng):
        for _ in range(_PARAM_TRIES):
            obj = generate(c.code, rng.randrange(1, 2**31))
            if (c.code, param_hash(obj)) not in seen:
                return c, obj
    raise NoNewQuestion(f"no new parameters left among {[c.code for c in options]}")


def _rung_counts(n: int, rungs: list[str]) -> dict[str, int]:
    base, extra = divmod(n, len(rungs))
    return {r: base + (i < extra) for i, r in enumerate(rungs)}  # the easier rungs take extras


def generate_worksheet(level: str, topic: str, length: str, seed: int) -> tuple[dict, dict]:
    """A worksheet on ``topic`` at ``level`` (see the module docstring). Returns ``(document,
    report)``; raises ``UnknownTopic`` for a topic the level has no blueprints of."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    if length not in LENGTHS:
        raise ValueError(f"length must be one of {tuple(LENGTHS)}, not {length!r}")
    if topic not in {t["topic"] for t in worksheet_topics(level)}:
        raise UnknownTopic(topic)
    rng = random.Random(f"worksheet|{level}|{topic}|{length}|{seed}")
    rungs = [r for r in RUNGS if pool(level, topic, r, False)]
    multis = 0 if length == "short" else min(MULTIPART_MAX, len(pool(level, topic, None, True)))
    counts = _rung_counts(LENGTHS[length] - multis, rungs)
    plan = [(r, False) for r in rungs for _ in range(counts[r])] + [(None, True)] * multis

    used: list[str] = []
    seen: set[tuple[str, str]] = set()
    made = []
    for rung, multipart in plan:
        c, obj = fresh(pool(level, topic, rung, multipart), used, seen, level, rng)
        used.append(c.code)
        seen.add((c.code, param_hash(obj)))
        made.append((c, obj))
    # within a rung, fewer marks first: the sheet gets harder down the page
    made.sort(key=lambda m: (m[0].kind == "multipart", RUNGS.index(m[0].rung), m[0].marks))
    blocks = [
        {
            "type": "templatedQuestion",
            "attrs": {"block_id": f"wq{i:03d}{rng.getrandbits(24):06x}", "question": obj},
        }
        for i, (_, obj) in enumerate(made, 1)
    ]
    questions = [
        {"blueprint": c.code, "rung": c.rung, "marks": obj["question"]["total_marks"]}
        for c, obj in made
    ]

    title = f"{level} {topic} practice"
    settings = {
        "worksheet": {"level": level, "topic": topic},
        "key_options": new_key_options("worked"),
    }
    report = {
        "level": level,
        "topic": topic,
        "length": length,
        "seed": seed,
        "title": title,
        "questions": questions,
        "marks": sum(q["marks"] for q in questions),
    }
    return _empty_doc(title, settings, blocks), report
