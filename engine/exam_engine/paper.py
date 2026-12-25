"""P8a — paper templates and one-click paper generation (docs/planning/editor/P8-SHAPING.md).

A **paper template** (``content/papers/*.yaml``) is a real paper's composition: time, cover
wording and sections, each a list of **slots** of ``{marks, count}``. ``template_document``
turns one into an empty starter paper (the P4 starter templates); ``generate_paper`` fills
its slots from the blueprints and returns a document plus an honest report.

Pure and deterministic like ``pipeline.generate``: the same ``(template, level, seed)`` always
gives the same paper. The API supplies the seed (where entropy enters) and stamps
``created_at``; nothing here reads a clock or global randomness.

Rules (owner's decisions, 2026-11-15):

- Each blueprint is used at most once per paper, and never alongside one it overlaps (a YAML
  ``overlaps`` list: the same problem asked two ways, EXA-195). A slot no unused blueprint
  fits becomes a **placeholder** (a free-form question with the slot's marks and an empty
  body for the teacher to write). The paper is never padded with repeats or off-topic questions.
- Each section's marks equal its target, counting placeholders.
- A ``structured`` section first takes real **multi-part** questions (P8c blueprints with
  ``parts``), each at most once and one a topic (EXA-200), chosen together so the stand-ins
  can make up the rest of its marks target exactly, then a section of the real paper's slot
  count, then no stand-in under 3 marks, then at least :data:`MULTIPART_FLOOR` multi-part
  questions (EXA-217, :func:`_exact_choice`). The rest of
  the target is filled with single-part **stand-ins** of 2 marks or more whose marks add up to
  it; the slot count may then differ from the real paper's. When no stand-in fits, second
  multi-part questions of topics come before any placeholder, chosen the same way; any
  shortfall left becomes placeholders of 3–5 marks. Multi-part blueprints are never used in
  ``short`` or ``mcq`` sections.
- ``mcq`` slots take a blueprint whose answer is numeric or a fraction and turn its question
  into four-option multiple choice (P8b, ``mcq.to_mcq``); the marks stay the blueprint's. A
  blueprint that asks multiple choice itself (picture options, EXA-147) goes in as it is, and
  only in ``mcq`` slots.
- A paper of level P6 may use P5 and P6 blueprints; a P5 paper only P5 ones. Multi-part
  blueprints go only in papers of their own level, unless their YAML ``paper_levels`` names
  more (EXA-217: ``pattern_structured`` in P5 and P6 papers).
- Difficulty follows marks (EXA-146): a slot prefers blueprints whose ladder rung is at least
  :func:`min_rung` of its marks (2 marks: medium; 3 or more: hard). When none is left it takes
  the closest rung below, so the rule never adds a placeholder.
- Topics are spread as real papers spread them (EXA-200): among the best-fitting rung, a slot
  takes a topic the paper has fewer than :data:`TOPIC_CAP` questions of while one is left,
  then the topic most under its share so far (:func:`topic_priority`: Sainte-Laguë over
  :data:`REAL_TOPIC_MEANS`, the real sets' questions per topic, each topic starting from a
  seeded point per paper so a light topic still gets its turn), ties broken by the seed. A
  multi-part question or a stand-in never gives a topic its third question in the paper
  (:data:`TOPIC_CAP`, EXA-154): every structured section's multi-part questions are picked
  before any other question, the biggest stand-ins are chosen first, and marks no topic under
  the cap can take become placeholders.
- In an exam set (EXA-153) topics are spread over the whole set: ``generate_paper`` takes the
  topic counts of the set's papers already made (``set_topics``; :func:`generate_set` and the
  web wizard pass them on, filling Paper 2 first: :func:`set_fill_order`). A topic's share
  then counts the set, and a topic with :func:`set_topic_cap` questions in the set (its
  target, :func:`topic_targets`, rounded) is **full**: among the blueprints of the
  best-fitting rung a slot takes a full topic only when every other one is full too (EXA-200:
  the rung comes first, so a light topic's small cap never costs a slot its rung). Without
  ``set_topics`` (a paper on its own) no topic is ever full.
- In an exam set a slot also prefers a blueprint the set's papers already made haven't used
  (EXA-219, ``set_blueprints``, passed on like ``set_topics``): once the rung and topic are
  chosen, an unused blueprint of them comes before one used elsewhere in the set. It is only a
  preference: when every blueprint of that rung and topic is used, the set repeats one, so it
  never costs a placeholder, a rung or the topic order.
"""

from __future__ import annotations

import copy
import itertools
import math
import random
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache

import yaml

from .blueprints.registry import content_dir, load_blueprint
from .document import (
    DOCUMENT_SCHEMA_VERSION,
    _part_of,
    new_key_options,
    paper_placement,
    unfilled_placeholder_numbers,
)
from .mcq import CONVERTIBLE, to_mcq
from .pipeline import generate

LEVELS = ("P5", "P6")
KINDS = ("mcq", "short", "structured")
SUBJECT = "Mathematics"
_LEVEL_NAMES = {"P5": "Primary 5", "P6": "Primary 6"}
_STAND_IN_MIN_MARKS = 2  # a 1-mark question doesn't belong in a structured section
_PLACEHOLDER_CHUNK = (3, 5)  # stand-in shortfall is split into placeholders of this size
MULTIPART_FLOOR = 9  # EXA-217: real Section Bs have 8-10 multi-part questions of 12
TOPIC_CAP = 2  # EXA-154: a stand-in or a swap never gives a topic more questions in one paper


# EXA-200: questions on each topic in one real P6 exam set (Booklet A + Booklet B + Paper 2,
# 47 questions), the mean of four school sets (docs/planning/editor/REAL-PAPER-COMPARISON.md,
# 2b), under our blueprints' topic names. The comparison's "Data" row (3.8) is split 2.5 / 1.3
# between charts and tables (charts are the commoner), "Nets / solids" (1.8) evenly between
# Solids and Nets. A topic missing from the table (a new one) weighs DEFAULT_TOPIC_MEAN;
# a topic with no blueprint at a level just takes no share there (topic_targets).
REAL_TOPIC_MEANS: dict[str, float] = {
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
    "Statistics (Charts)": 2.5,
    "Statistics (Tables)": 1.3,
    "Solids": 0.9,
    "Nets": 0.9,
    "Square Grids": 3.3,
    "Measurement": 2.8,
    "Time": 1.0,
    "Patterns": 1.3,
    "Money": 3.0,
}
DEFAULT_TOPIC_MEAN = 1.5


class UnknownPaperTemplate(KeyError):
    """No paper template with that code."""


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def _papers_dir():
    return content_dir() / "papers"


@cache
def _load_all() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for path in sorted(_papers_dir().glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data.get("code") != path.stem:
            raise ValueError(f"{path.name}: code {data.get('code')!r} must match the file name")
        out[data["code"]] = data
    return out


def paper_templates() -> list[dict]:
    """Every paper template (deep copies), in display order."""
    return [copy.deepcopy(t) for t in sorted(_load_all().values(), key=lambda t: t["order"])]


def paper_template(code: str) -> dict:
    try:
        return copy.deepcopy(_load_all()[code])
    except KeyError:
        raise UnknownPaperTemplate(code) from None


def _section_node(section: dict) -> dict:
    return {
        "type": "section",
        "attrs": {
            "title": section["title"],
            "instructions": section.get("instructions"),
            "mode": section["mode"],
            "marks_target": section["marks_target"],
        },
    }


def _empty_doc(title: str, settings: dict, blocks: list[dict]) -> dict:
    return {
        "schema_version": DOCUMENT_SCHEMA_VERSION,
        "title": title,
        "settings": settings,
        "content": {"type": "doc", "content": blocks},
    }


def _settings(t: dict) -> dict:
    """A template's paper settings: its time, where its numbering starts when that is not 1
    (Booklet B carries on from Booklet A, EXA-134), and the school key (EXA-159)."""
    start = t.get("number_from", 1)
    return {
        "time_min": t["time_min"],
        **({"number_from": start} if start != 1 else {}),
        "key_options": new_key_options(),
    }


_COVER_SWITCHES = ("examiner_table", "parent_signature", "even_pages")


def _cover_node(t: dict, level: str | None) -> dict:
    """The template's cover page (P7): subject, paper, instructions and the template's cover
    switches prefilled. The level is stated only when known (a generated paper); school, exam
    and date are the teacher's."""
    attrs = {
        "subject": t["cover"].get("subject", SUBJECT),
        "paper": t["cover"]["paper"],
        "instructions": t["cover"].get("instructions"),
        **{k: t["cover"][k] for k in _COVER_SWITCHES if k in t["cover"]},
    }
    if level is not None:
        attrs = {"level": _LEVEL_NAMES[level], **attrs}
    return {"type": "coverPage", "attrs": attrs}


def _cover_blocks(t: dict, level: str | None) -> list[dict]:
    """The cover, then a blank back of the cover when the template asks for one (EXA-140): real
    booklets are printed double-sided, so the questions start on a right-hand page."""
    back = (
        [{"type": "blankPage", "attrs": {"kind": "blank"}}] if t["cover"].get("blank_back") else []
    )
    return [_cover_node(t, level), *back]


def standard_paper_marks() -> dict[str, int]:
    """The standard marks of each exam-set paper (``document.paper_part``), from the templates'
    section targets: Booklet A 20, Booklet B 25, Paper 2 55. The cover's examiner's table uses
    them for the papers of the set that are not in the document (EXA-140)."""
    out: dict[str, int] = {}
    for t in _load_all().values():
        part = _part_of(t["cover"]["paper"])
        if part:
            out[part] = sum(s["marks_target"] for s in t["sections"])
    return out


def template_document(code: str, level: str | None = None) -> dict:
    """The empty starter paper for a template (P4): the cover page, its sections and time, no
    questions. The cover states ``level`` when given (the teacher's default, EXA-169), else
    leaves it blank."""
    if level is not None and level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    t = paper_template(code)
    return _empty_doc(
        t["title"],
        _settings(t),
        [*_cover_blocks(t, level), *(_section_node(s) for s in t["sections"])],
    )


def with_paper_defaults(doc: dict, school: str = "", marks_placement: str | None = None) -> dict:
    """``doc`` (a new paper) with the teacher's defaults for new papers (EXA-169): ``school``
    on its cover's school field when it has a cover and the field is empty, and the paper-wide
    ``marks_placement`` when the paper would not print that already. An empty or absent value
    leaves the paper as it is. The caller (the API) reads the account's settings; nothing here
    does."""
    if marks_placement is not None and marks_placement not in ("question", "answer", "both"):
        raise ValueError(f"unknown marks placement {marks_placement!r}")
    out = copy.deepcopy(doc)
    blocks = out["content"]["content"]
    if school and blocks and blocks[0]["type"] == "coverPage":
        attrs = blocks[0].setdefault("attrs", {})
        if not attrs.get("school"):
            attrs["school"] = school
    if marks_placement and marks_placement != paper_placement(out):
        out["settings"] = {**(out.get("settings") or {}), "marks_placement": marks_placement}
    return out


# ---------------------------------------------------------------------------
# Blueprint pool
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Candidate:
    code: str
    topic: str
    level: str
    marks: int
    kind: str  # "constructed" (single-part) or "multipart" (P8c: a stem with parts)
    # every answer type the blueprint can give (EXA-155: BlueprintSpec.answer_types)
    answer_types: tuple[str, ...] = ()
    rung: str = "easy"  # the blueprint's cognitive.difficulty: easy / medium / hard
    # levels of paper that may use it (EXA-217: the YAML ``paper_levels``, else
    # :func:`default_paper_levels`)
    levels: tuple[str, ...] = LEVELS


RUNGS = ("easy", "medium", "hard")


def min_rung(marks: int) -> str:
    """The easiest rung a slot of ``marks`` should take (EXA-146): real papers spend 2 marks on
    a multi-step problem and 3–5 on a heuristic one, so a 1-mark slot takes any rung, a 2-mark
    slot medium or harder, and a slot of 3 marks or more a hard one."""
    return RUNGS[min(max(marks - 1, 0), 2)]


def rung_shortfall(rung: str, marks: int) -> int:
    """How many rungs ``rung`` falls below what a slot of ``marks`` should take (0 = it fits)."""
    return max(0, RUNGS.index(min_rung(marks)) - RUNGS.index(rung))


def default_paper_levels(level: str, multipart: bool) -> tuple[str, ...]:
    """Papers that may use a blueprint of ``level`` unless its YAML says otherwise: its level
    and above, but a multi-part one only its own (EXA-117: a P6 Section B keeps its P6
    multi-part questions, as real papers do)."""
    return (level,) if multipart else LEVELS[LEVELS.index(level) :]


@cache
def _pool() -> tuple[Candidate, ...]:
    out = []
    for path in sorted((content_dir() / "blueprints").glob("*.yaml")):
        spec = load_blueprint(path.stem)
        level = spec.syllabus.get("level", "P6")
        out.append(
            Candidate(
                code=spec.code,
                topic=spec.syllabus.get("topic", spec.code),
                level=level,
                marks=spec.marks,
                kind="multipart" if spec.is_multipart else "constructed",
                answer_types=spec.answer_types,
                rung=str(spec.cognitive.get("difficulty", "easy")),
                levels=tuple(spec.paper_levels) or default_paper_levels(level, spec.is_multipart),
            )
        )
    return tuple(out)


@cache
def _overlaps() -> dict[str, frozenset[str]]:
    pairs: dict[str, set[str]] = {}
    for path in (content_dir() / "blueprints").glob("*.yaml"):
        for other in load_blueprint(path.stem).overlaps:
            pairs.setdefault(path.stem, set()).add(other)
            pairs.setdefault(other, set()).add(path.stem)
    return {code: frozenset(others) for code, others in pairs.items()}


def overlapping(code: str) -> frozenset[str]:
    """Blueprints that ask the same problem as ``code`` (a YAML ``overlaps`` list, read both
    ways, EXA-195): a paper never has both, so using one uses up the others too."""
    return _overlaps().get(code, frozenset())


def uses(code: str) -> set[str]:
    """What putting ``code`` in a paper uses up: itself and every blueprint it overlaps."""
    return {code, *overlapping(code)}


def candidates(level: str) -> list[Candidate]:
    """Blueprints a paper of ``level`` may use: its level and below, but multi-part ones only at
    its own level (:func:`default_paper_levels`), unless a blueprint's ``paper_levels`` names
    more (EXA-217: ``pattern_structured`` also goes in a P6 Paper 2). A P5 single-part
    blueprint may still fill a P6 paper's slots, stand-ins included."""
    return [c for c in _pool() if _allowed(c, level)]


def paper_levels_of(code: str) -> tuple[str, ...] | None:
    """The levels of paper that may use blueprint ``code`` (EXA-217); None if no such one."""
    return next((c.levels for c in _pool() if c.code == code), None)


def _allowed(c: Candidate, level: str) -> bool:
    return level in c.levels


def _fits(c: Candidate, kind: str) -> bool:
    if kind == "mcq":  # P8b: converted to multiple choice, so every answer it can give must be
        # convertible (EXA-155: not just the main declared type), or the blueprint asks multiple
        # choice itself (EXA-147: picture options)
        types = c.answer_types
        return c.kind == "constructed" and (
            types == ("choice",) or (bool(types) and all(t in CONVERTIBLE for t in types))
        )
    if kind == "multipart":  # P8c: only structured sections ask for these
        return c.kind == "multipart"
    # short-answer and (stand-in) structured slots take constructed-response questions.
    return (
        kind in ("short", "structured")
        and c.kind == "constructed"
        and "choice" not in c.answer_types
    )


def topic_weight(topic: str) -> float:
    """How many questions a real P6 exam set gives ``topic`` (EXA-200): its weight."""
    return REAL_TOPIC_MEANS.get(topic, DEFAULT_TOPIC_MEAN)


@cache
def set_questions() -> int:
    """Questions in one exam set of every template, as the real papers' slots count them."""
    return sum(
        s["count"] for t in _load_all().values() for sec in t["sections"] for s in sec["slots"]
    )


@cache
def topic_targets(level: str) -> dict[str, float]:
    """Questions an exam set of ``level`` aims to give each topic it has blueprints for
    (EXA-200): the set's questions shared out by :func:`topic_weight`. A topic with no blueprint
    at the level takes no share, so the others grow a little to fill the set."""
    topics = {c.topic for c in _pool() if _allowed(c, level)}  # not candidates(): a test
    # may narrow that, and this is cached
    total = sum(topic_weight(t) for t in topics)
    return {t: topic_weight(t) * set_questions() / total for t in sorted(topics)}


def set_topic_cap(topic: str, level: str) -> int:
    """Questions of ``topic`` an exam set of ``level`` takes before it is **full** (EXA-200):
    its target rounded to the nearest whole question, at least 1. One more would put the topic
    over its target by more than half a question."""
    return max(1, math.floor(topic_targets(level).get(topic, 1.0) + 0.5))


def topic_priority(topic: str, load: int, start: float = 0.5) -> float:
    """Sainte-Laguë apportionment (EXA-200): the topic with the lowest value is the most under
    its share, so it takes the next question. A topic weighing twice as much is picked about
    twice as often; with equal weights this is plain least-used first. ``start`` in [0, 1) is
    where the topic's count starts for one paper (0.5 is plain Sainte-Laguë): drawn per paper
    (:func:`topic_starts`), it lets a light topic come first in some papers, so a paper on its
    own has each topic about as often as its share, not the heavy topics every time."""
    return (2 * load + 2 * start) / topic_weight(topic)


def topic_starts(rng: random.Random, topics) -> dict[str, float]:
    """A seeded starting point per topic for :func:`topic_priority` (EXA-200)."""
    return {t: rng.random() for t in sorted(topics)}


def as_slot_question(obj: dict, kind: str, seed: int) -> dict:
    """``obj`` as an ``kind`` slot prints it: multiple choice for an ``mcq`` slot (P8b), unless
    the blueprint already asks multiple choice (EXA-147)."""
    if kind == "mcq" and obj["question"]["parts"][0]["answer"].get("type") != "choice":
        return to_mcq(obj, seed)
    return obj


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


class _Filler:
    """Shared state while filling one paper: what's used, topic counts, the seeded RNG."""

    def __init__(
        self,
        template: dict,
        level: str,
        seed: int,
        set_topics: dict[str, int] | None = None,
        set_blueprints: Iterable[str] = (),
        multipart_first: bool = False,
    ):
        self.rng = random.Random(f"paper|{template['code']}|{level}|{seed}")
        # EXA-228: rank the multi-part count above "no stand-in under 3 marks" (the fallback
        # of :func:`generate_paper` when that plan could not be filled)
        self.multipart_first = multipart_first
        self.pool = candidates(level)
        self.used: set[str] = set()
        self.topics: dict[str, int] = {}  # this paper's (the report's)
        # EXA-153: None = a paper on its own; a dict (even empty) = one paper of an exam set.
        self.set_topics = None if set_topics is None else dict(set_topics)
        # EXA-219: what the set's papers already made have used (overlaps included)
        self.set_used: frozenset[str] = frozenset().union(*(uses(b) for b in set_blueprints))
        self.level = level
        self.multipart_topics: set[str] = set()  # EXA-200: one multi-part question a topic
        self.n = 0
        # EXA-200: this paper's starting points, from their own seeded stream
        self.starts = topic_starts(
            random.Random(f"topics|{template['code']}|{level}|{seed}"),
            {c.topic for c in self.pool},
        )

    def topic_load(self, c: Candidate) -> int:
        """How often ``c``'s topic is already in the set: earlier papers plus this one."""
        return (self.set_topics or {}).get(c.topic, 0) + self.topics.get(c.topic, 0)

    def topic_full(self, c: Candidate) -> bool:
        """In an exam set, ``c``'s topic has reached :func:`set_topic_cap` (EXA-153, EXA-200)."""
        return self.set_topics is not None and self.topic_load(c) >= set_topic_cap(
            c.topic, self.level
        )

    def priority(self, c: Candidate) -> float:
        """How far ``c``'s topic is under its share so far (lower first, :func:`topic_priority`)."""
        return topic_priority(c.topic, self.topic_load(c), self.starts[c.topic])

    def set_repeat(self, c: Candidate) -> bool:
        """``c`` (or one it overlaps) is already in another paper of the set (EXA-219)."""
        return c.code in self.set_used

    def block_id(self) -> str:
        self.n += 1
        return f"gq{self.n:03d}{self.rng.getrandbits(24):06x}"

    def pick(self, marks: int, kind: str, cap: int | None = None) -> Candidate | None:
        """An unused blueprint with these marks: the best-fitting rung (:func:`rung_shortfall`),
        then a topic the set has not filled (EXA-153, EXA-200), then a topic under
        :data:`TOPIC_CAP` in this paper, then the topic most under its share (:meth:`priority`),
        then a blueprint the set hasn't used (EXA-219, :meth:`set_repeat`), seeded ties. With
        ``cap`` (EXA-154), only from a topic this paper has fewer than ``cap`` questions of."""
        options = [
            c
            for c in self.pool
            if c.code not in self.used
            and c.marks == marks
            and _fits(c, kind)
            and (cap is None or self.topics.get(c.topic, 0) < cap)
        ]
        if not options:
            return None
        self.rng.shuffle(options)
        best = min(
            options,
            key=lambda c: (
                rung_shortfall(c.rung, marks),
                self.topic_full(c),
                self.topics.get(c.topic, 0) >= TOPIC_CAP,
                self.priority(c),
                self.set_repeat(c),
            ),
        )
        self.used |= uses(best.code)
        self.topics[best.topic] = self.topics.get(best.topic, 0) + 1
        return best

    def pick_multiparts(
        self, target: int, slots: int, repeat: bool = False, floor: int = 0
    ) -> list[Candidate]:
        """Unused multi-part blueprints for a structured section of ``target`` marks and
        ``slots`` questions, at most one a topic, chosen so the section fills exactly (EXA-217):
        the marks they leave must be a sum the unused stand-ins can make (:func:`_stand_in_sums`),
        then a section nearest ``slots`` questions, then the fewest stand-ins under 3 marks,
        then at least ``floor`` multi-part questions (:data:`MULTIPART_FLOOR` for a section's
        first choice). Among the choices that do that best,
        the one :meth:`pick` would make topic by topic: the topic most under its share first
        (seeded ties), each topic's blueprints the set hasn't used first (EXA-219), then in
        seeded order (:func:`_exact_choice`).

        Only from topics the paper has no multi-part question of yet (EXA-200), unless
        ``repeat``: a second one of a topic is the last resort before a placeholder
        (:func:`_fill_structured`)."""
        options = [
            c
            for c in self.pool
            if c.code not in self.used
            and _fits(c, "multipart")
            and self.topics.get(c.topic, 0) < TOPIC_CAP
            and (repeat or c.topic not in self.multipart_topics)
        ]
        if not options or slots <= 0:
            return []
        self.rng.shuffle(options)
        options.sort(key=lambda c: (self.topic_full(c), self.priority(c), self.set_repeat(c)))
        groups: dict[str, list[Candidate]] = {}
        for c in options:
            groups.setdefault(c.topic, []).append(c)
        chosen = []
        fillable = _stand_in_sums(self, target, options)
        choice = _exact_choice(
            list(groups.values()), target, slots, fillable, floor, self.multipart_first
        )
        for c in choice:
            if c.code in self.used:  # two multi-part blueprints that overlap (none today)
                continue
            self.used |= uses(c.code)
            self.topics[c.topic] = self.topics.get(c.topic, 0) + 1
            self.multipart_topics.add(c.topic)
            chosen.append(c)
        return chosen

    def question(self, c: Candidate, slot: dict) -> dict:
        obj = generate(c.code, self.rng.randrange(1, 2**31))
        if slot["kind"] == "mcq":
            obj = as_slot_question(obj, "mcq", self.rng.randrange(1, 2**31))
        return {
            "type": "templatedQuestion",
            "attrs": {"block_id": self.block_id(), "question": obj, "slot": slot},
        }

    def placeholder(self, marks: int, kind: str) -> dict:
        return {
            "type": "freeformQuestion",
            "attrs": {
                "block_id": self.block_id(),
                "marks": marks,
                "slot": {"marks": marks, "kind": kind, "placeholder": True},
            },
            "content": [{"type": "paragraph"}],
        }


def _stand_in_sums(
    f: _Filler, target: int, multiparts: list[Candidate]
) -> dict[int, set[tuple[int, int]]]:
    """Marks up to ``target`` that unused single-part stand-ins (2 marks or more) add up to
    exactly, each with every way of making them as (questions, questions under 3 marks); 0
    marks always (with none). Used before the multi-part questions are chosen, so it counts as
    if every topic of ``multiparts`` (the candidates) gets one: such a topic takes one stand-in
    fewer under :data:`TOPIC_CAP`, and no stand-in that overlaps a candidate counts.

    Section A's 2-mark questions are chosen later and may still take a blueprint counted here.
    Then :func:`_fill_structured` plans again from what is left: the nearest sum below, a
    second multi-part question of a topic, then a placeholder for the shortfall
    (``tests/test_invariants_paper.py`` drives that fallback).

    A subset-sum topic by topic (at most :data:`TOPIC_CAP` from one), so the work is bounded
    by pool size x target x questions, never exponential."""
    mp_topics = {c.topic for c in multiparts}
    blocked = set().union(*(uses(c.code) for c in multiparts))
    by_topic: dict[str, list[int]] = {}
    for c in f.pool:
        if (
            c.code not in f.used
            and c.code not in blocked
            and c.marks >= _STAND_IN_MIN_MARKS
            and _fits(c, "structured")
        ):
            by_topic.setdefault(c.topic, []).append(c.marks)
    states = {(0, 0, 0)}  # (marks, questions, questions under 3 marks)
    for topic, marks in by_topic.items():
        room = TOPIC_CAP - f.topics.get(topic, 0) - (topic in mp_topics)
        picks = {
            (sum(combo), len(combo), sum(m < 3 for m in combo))
            for r in range(1, max(room, 0) + 1)
            for combo in itertools.combinations(sorted(marks), r)
        }
        states |= {
            (s + ps, k + pk, small + psmall)
            for s, k, small in states
            for ps, pk, psmall in picks
            if s + ps <= target
        }
    out: dict[int, set[tuple[int, int]]] = {}
    for s, k, small in states:
        out.setdefault(s, set()).add((k, small))
    return out


def _exact_choice(
    groups: list[list[Candidate]],
    target: int,
    slots: int,
    fillable: dict[int, set[tuple[int, int]]],
    floor: int = 0,
    multipart_first: bool = False,
) -> list[Candidate]:
    """At most one candidate from each group (a topic), groups and their candidates in order of
    preference, at most ``slots`` of them and ``target`` marks (EXA-217). The best choices, in
    this order:

    1. leave marks the stand-ins can make up (``fillable``: marks -> the ways stand-ins make
       them, as (questions, questions under 3 marks));
    2. leave the section closest to ``slots`` questions in all, as the real paper has;
    3. need the fewest stand-ins under 3 marks (a real Section B has only 3-, 4- and 5-mark
       questions, as :func:`_stand_in_plan` prefers);
    4. have at least ``floor`` candidates, or as close to it as any completable choice gets:
       a floor, not a maximum, so a section may take fewer multi-part questions where that
       lets a 5-mark one in.

    ``multipart_first`` swaps 3 and 4 (EXA-228: the fallback when the stand-ins counted in 1
    cannot all be found when the section is filled, :func:`generate_paper`).

    With no choice the stand-ins can complete, the fewest marks left, then the most candidates.
    Of the best, the first in order of preference: walking the groups, the first candidate that
    still lets a best choice be completed, else none from that group.

    A dynamic programme over the groups: ``reach[i]`` is every (marks, count) the groups from
    ``i`` on can add, at most (target + 1) x (slots + 1) pairs, so the work is groups x
    candidates x pairs, never exponential."""
    reach: list[set[tuple[int, int]]] = [set() for _ in groups] + [{(0, 0)}]
    for i in range(len(groups) - 1, -1, -1):
        reach[i] = set(reach[i + 1])
        for c in groups[i]:
            reach[i] |= {
                (m + c.marks, n + 1) for m, n in reach[i + 1] if m + c.marks <= target and n < slots
            }
    # the floor no completable choice reaches falls back to the most one does
    floor = min(floor, max((n for m, n in reach[0] if target - m in fillable), default=0))

    def quality(m: int, n: int) -> tuple[int, ...]:
        rest = target - m
        if rest in fillable:
            dist, small = min((abs(n + k - slots), small) for k, small in fillable[rest])
            short = max(0, floor - n)
            return (0, dist, short, small) if multipart_first else (0, dist, small, short)
        return (1, rest, -n)

    def best_from(i: int, m: int, n: int) -> tuple[int, ...]:
        return min(
            quality(m + m2, n + n2) for m2, n2 in reach[i] if m + m2 <= target and n + n2 <= slots
        )

    best = best_from(0, 0, 0)
    out: list[Candidate] = []
    m = n = 0
    for i, group in enumerate(groups):
        for c in group:
            if m + c.marks <= target and n < slots and best_from(i + 1, m + c.marks, n + 1) == best:
                out.append(c)
                m, n = m + c.marks, n + 1
                break
    return out


def _stand_in_plan(f: _Filler, target: int, slots: int) -> list[int]:
    """Marks of the single-part stand-ins for a structured section: an exact sum to ``target``
    if the unused pool allows, else as close below as possible. Among equal sums, prefer the
    count closest to the real paper's ``slots`` and fewer small questions. Only blueprints of
    a topic the paper has fewer than :data:`TOPIC_CAP` questions of count (EXA-154); two of one
    topic may both count, so :func:`_fill_structured` re-plans after every pick."""
    have: dict[int, int] = {}
    for c in f.pool:
        if (
            c.code not in f.used
            and c.marks >= _STAND_IN_MIN_MARKS
            and _fits(c, "structured")
            and f.topics.get(c.topic, 0) < TOPIC_CAP
        ):
            have[c.marks] = have.get(c.marks, 0) + 1
    values = sorted(have)
    # Dynamic programme over (marks so far, questions so far) -> the counts per mark value that
    # reach it with the fewest of the smallest value. Bounded by target x count x pool size, so
    # it stays fast however much content grows (an exhaustive product would not).
    states: dict[tuple[int, int], tuple[int, ...]] = {(0, 0): ()}
    for v in values:
        nxt: dict[tuple[int, int], tuple[int, ...]] = {}
        for (total, n), counts in states.items():
            for k in range(have[v] + 1):
                t = total + k * v
                if t > target:
                    break
                key = (t, n + k)
                cand = (*counts, k)
                if key not in nxt or cand[:1] < nxt[key][:1]:  # fewer of the smallest value
                    nxt[key] = cand
        states = nxt
    (total, n), counts = max(
        states.items(),
        key=lambda kv: (kv[0][0], -abs(kv[0][1] - slots), -(kv[1][0] if kv[1] else 0)),
    )
    return [v for v, k in zip(values, counts, strict=True) for _ in range(k)]


def _placeholder_chunks(shortfall: int) -> list[int]:
    """Split a shortfall into placeholders of 3–5 marks (one smaller chunk if it is tiny)."""
    if shortfall <= 0:
        return []
    lo, hi = _PLACEHOLDER_CHUNK
    if shortfall <= hi:
        return [shortfall]
    k = -(-shortfall // hi)  # ceil
    base, extra = divmod(shortfall, k)
    chunks = [base + 1] * extra + [base] * (k - extra)
    assert all(lo <= c <= hi for c in chunks), chunks
    return sorted(chunks)


def _fill_fixed(f: _Filler, section: dict, report: dict) -> list[dict]:
    """Fill the slots in print order, but choose for the higher-mark slots first: their rung
    rule leaves fewer blueprints to pick from, and the 1-mark slots then spread around the
    topics those took (EXA-146)."""
    mode = section["mode"]
    marks = [s["marks"] for s in section["slots"] for _ in range(s["count"])]
    order = sorted(range(len(marks)), key=lambda i: -marks[i])
    chosen = {i: f.pick(marks[i], mode) for i in order}
    blocks = []
    for i, m in enumerate(marks):
        c = chosen[i]
        if c is None:
            blocks.append(f.placeholder(m, mode))
            report["placeholders"] += 1
            report["placeholder_marks"] += m
        else:
            blocks.append(f.question(c, {"marks": m, "kind": mode}))
            report["filled"] += 1
            report["blueprints"].append(c.code)
    return blocks


def _pick_multiparts(f: _Filler, section: dict) -> list[dict]:
    """A structured section's real multi-part questions (P8c), one a topic (EXA-200: a second
    of a topic gives way to a stand-in), chosen so the stand-ins can make up the rest of its
    marks exactly (EXA-217, :meth:`_Filler.pick_multiparts`). :func:`generate_paper` picks
    these before any other question of the paper (EXA-154): they are scarce, so they claim
    their topics before a short question can fill one to :data:`TOPIC_CAP`."""
    n_slots = sum(s["count"] for s in section["slots"])
    return [
        f.question(mp, {"marks": mp.marks, "kind": "structured"})
        for mp in f.pick_multiparts(section["marks_target"], n_slots, floor=MULTIPART_FLOOR)
    ]


def _fill_structured(f: _Filler, section: dict, report: dict, multiparts: list[dict]) -> list[dict]:
    """The section's ``multiparts`` (:func:`_pick_multiparts`), then single-part stand-ins for
    the rest of the marks target, then placeholders for any shortfall. Questions are ordered by
    marks (stable), so the section reads from shorter to longer questions."""
    target = section["marks_target"]
    n_slots = sum(s["count"] for s in section["slots"])
    blocks = list(multiparts)
    for b in blocks:
        report["filled"] += 1
        report["multipart"] += 1
        report["blueprints"].append(b["attrs"]["question"]["blueprint_code"])
    rest = target - sum(b["attrs"]["slot"]["marks"] for b in blocks)
    # EXA-154: the biggest stand-in first, so it claims a topic before a 2-marker does; after
    # each pick the plan is made again, because that pick may have filled its topic
    while rest > 0:
        plan = _stand_in_plan(f, rest, n_slots - len(blocks))
        if not plan:
            # EXA-200: second multi-part questions of topics, before a placeholder, chosen to
            # make up the rest exactly if they can (EXA-217)
            mps = f.pick_multiparts(rest, n_slots - len(blocks), repeat=True)
            if not mps:
                break
            for mp in mps:
                blocks.append(f.question(mp, {"marks": mp.marks, "kind": "structured"}))
                report["filled"] += 1
                report["multipart"] += 1
                report["blueprints"].append(mp.code)
                rest -= mp.marks
            continue
        marks = max(plan)
        c = f.pick(marks, "structured", cap=TOPIC_CAP)
        assert c is not None  # the plan counts only unused blueprints of topics under the cap
        blocks.append(f.question(c, {"marks": marks, "kind": "structured", "stand_in": True}))
        report["filled"] += 1
        report["stand_ins"] += 1
        report["blueprints"].append(c.code)
        rest -= marks
    blocks.sort(key=lambda b: b["attrs"]["slot"]["marks"])
    for marks in _placeholder_chunks(rest):
        blocks.append(f.placeholder(marks, "structured"))
        report["placeholders"] += 1
        report["placeholder_marks"] += marks
    return blocks


def generate_paper(
    template_code: str,
    level: str,
    seed: int,
    set_topics: dict[str, int] | None = None,
    set_blueprints: Iterable[str] = (),
) -> tuple[dict, dict]:
    """Fill a paper template's slots for ``level`` (``P5``/``P6``). Returns ``(document,
    report)``; the document validates (``document.validate_document``) and every generated
    question is engine-proven. The report says, per section, what was filled and what is left
    for the teacher, and ``topics`` counts this paper's questions per topic.

    ``set_topics`` (EXA-153) is the topic count of the exam set's papers already made (the sum
    of their reports' ``topics``): topics are then spread over the whole set, not just this
    paper, and a topic past :func:`set_topic_cap` gives way. Without it the paper is weighted
    on its own (EXA-200) and no topic is ever full.

    ``set_blueprints`` (EXA-219) are the blueprints of the set's papers already made (their
    reports' ``blueprints``): among the blueprints of the rung and topic a slot chooses, one
    the set hasn't used comes first. Empty (the default) = no preference."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    t = paper_template(template_code)
    first = _generate(t, level, seed, set_topics, set_blueprints, multipart_first=False)
    if not any(_structured_falls_short(s) for s in first[1]["sections"]):
        return first
    # EXA-228: the multi-part questions were chosen for stand-ins the fill could not all find
    # (Section A, the topic cap or an overlap took some), so a stand-in under 3 marks or a
    # placeholder came in after all; then the choice with the most multi-part questions, if
    # that section comes out better by EXA-217's rules
    second = _generate(t, level, seed, set_topics, set_blueprints, multipart_first=True)
    ranks = [
        (_structured_rank(a), _structured_rank(b))
        for a, b in zip(first[1]["sections"], second[1]["sections"], strict=True)
    ]
    better = all(rb <= ra for ra, rb in ranks) and any(rb < ra for ra, rb in ranks)
    return second if better else first


def _small_stand_ins(section: dict) -> int:
    """A structured section's stand-ins under 3 marks (from its report's blueprints)."""
    return sum(
        load_blueprint(c).marks < 3 and not load_blueprint(c).is_multipart
        for c in section["blueprints"]
    )


def _structured_falls_short(section: dict) -> bool:
    """A structured section with a stand-in under 3 marks or a placeholder."""
    return section["mode"] == "structured" and bool(
        section["placeholders"] or _small_stand_ins(section)
    )


def _structured_rank(section: dict) -> tuple[int, ...]:
    """How well a section meets EXA-217's rules, lower better: no placeholder, the question
    count nearest its slots, fewest stand-ins under 3 marks, then the most multi-part ones."""
    if section["mode"] != "structured":
        return (0,)
    questions = section["filled"] + section["placeholders"]
    return (
        section["placeholder_marks"],
        abs(questions - section["slots"]),
        _small_stand_ins(section),
        -section["multipart"],
    )


def _generate(
    t: dict,
    level: str,
    seed: int,
    set_topics: dict[str, int] | None,
    set_blueprints: Iterable[str],
    multipart_first: bool,
) -> tuple[dict, dict]:
    """One go at :func:`generate_paper`."""
    f = _Filler(t, level, seed, set_topics, set_blueprints, multipart_first)

    multiparts = {
        i: _pick_multiparts(f, sec)
        for i, sec in enumerate(t["sections"])
        if sec["mode"] == "structured"
    }
    blocks: list[dict] = _cover_blocks(t, level)
    sections_report = []
    for i, section in enumerate(t["sections"]):
        rep = {
            "title": section["title"],
            "mode": section["mode"],
            "marks_target": section["marks_target"],
            "slots": sum(s["count"] for s in section["slots"]),
            "filled": 0,
            "multipart": 0,
            "stand_ins": 0,
            "placeholders": 0,
            "placeholder_marks": 0,
            "blueprints": [],
        }
        blocks.append(_section_node(section))
        if section["mode"] == "structured":
            blocks += _fill_structured(f, section, rep, multiparts[i])
        else:
            blocks += _fill_fixed(f, section, rep)
        sections_report.append(rep)

    title = f"{level} {t['title']}"
    doc = _empty_doc(title, _settings(t), blocks)
    report = {
        "template": t["code"],
        "level": level,
        "seed": seed,
        "title": title,
        "sections": sections_report,
        "filled": sum(s["filled"] for s in sections_report),
        "placeholders": sum(s["placeholders"] for s in sections_report),
        "placeholder_marks": sum(s["placeholder_marks"] for s in sections_report),
        "topics": dict(sorted(f.topics.items())),
        # EXA-219: every blueprint in the paper, for the next paper of a set
        "blueprints": sorted(b for s in sections_report for b in s["blueprints"]),
    }
    return doc, report


def set_fill_order(template_codes: list[str]) -> list[str]:
    """The order to fill an exam set's papers in (EXA-153): the paper with the biggest slots
    first, then the most marks (Paper 2, Booklet B, Booklet A). Big slots need hard and medium
    rungs, which few blueprints have, so they choose while every topic is still free; 1-mark
    slots take any rung, so Booklet A copes best with full topics."""

    def size(code: str) -> tuple[int, int]:
        sections = paper_template(code)["sections"]
        biggest = max(s["marks"] for sec in sections for s in sec["slots"])
        return (-biggest, -sum(sec["marks_target"] for sec in sections))

    return sorted(template_codes, key=size)


def generate_set(template_codes: list[str], level: str, seed: int) -> list[tuple[dict, dict]]:
    """An exam set (EXA-153), returned in the given (printed) order. The papers are filled in
    :func:`set_fill_order`, each told the topics of those filled before it, so the set spreads
    its topics as one paper does, and the blueprints they used, so a later paper prefers others
    (EXA-219). The web's "+ New" wizard does the same one paper per request, in the same order,
    passing the running count as ``set_topics`` and the blueprints as ``set_blueprints``."""
    made: dict[str, tuple[dict, dict]] = {}
    running: dict[str, int] = {}
    used: set[str] = set()
    for code in set_fill_order(template_codes):
        doc, report = generate_paper(code, level, seed, running, sorted(used))
        for topic, n in report["topics"].items():
            running[topic] = running.get(topic, 0) + n
        used.update(report["blueprints"])
        made[code] = (doc, report)
    return [made[code] for code in template_codes]


def unfilled_placeholders(doc: dict) -> int:
    """Placeholders the teacher hasn't written yet: nothing in the stem or any part."""
    return len(unfilled_placeholder_numbers(doc))
