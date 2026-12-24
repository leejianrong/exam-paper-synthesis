"""P8d — keep / swap / lock on a paper (docs/planning/editor/P8-SHAPING.md).

Per-question actions on a (generated) paper and "regenerate unlocked", as pure
document → document transforms. They keep every P8a rule (``paper.generate_paper``):

- no blueprint twice in the paper;
- every question at or below the paper's level;
- each question keeps its slot's marks, so each section's total stays at its target.

``swap_question(doc, block_id, mode, seed, level)`` replaces one question:

- ``like``  — another question for the same slot: an unused blueprint of the same topic and
  marks, else a new seed of the same blueprint (a placeholder takes any unused blueprint that
  fits, the topic most under its weighted share first (EXA-200) — it is *filled*);
- ``topic`` — an unused blueprint with the same marks from another topic, preferring topics
  the paper doesn't use yet (on a placeholder: fills it from a topic the paper lacks);
- ``own``   — a free-form placeholder with the slot's marks and an empty body, for the
  teacher to write.

``bank_options`` / ``swap_from_bank`` (EXA-33, R6.4) put a question from the owner's bank in
its place instead: same marks and kind, at or below the paper's level, not already in the
paper; the block's topic first. The same blocks can be swapped (unlocked generated questions
and empty placeholders).

``regenerate_unlocked(doc, level, seed)`` refills every generated question and every
still-empty placeholder whose ``locked`` is not true. Locked questions, bank (sourced)
questions and anything the teacher wrote — free-form questions, placeholders with something
in them — are kept exactly as they are. So are the questions under a shared stem (EXA-90),
generated or placeholder: they were written or chosen for that stem, and a new question in their
place would not use it. Swapping one of them is still the teacher's call.

Every choice follows the generator's rung rule first (EXA-146, ``paper.rung_shortfall``): a
candidate whose rung fits the slot's marks beats one that falls short, whatever the order of
preference below, so a swap or a regenerate never makes a slot easier than the content allows.
And a swap or a regenerate never gives a topic more than ``paper.TOPIC_CAP`` (2) questions in
the paper (EXA-154): a candidate from a topic the rest of the paper already has twice is out.

Candidates are ``paper._fits`` for the slot's kind, so an ``mcq`` slot only takes blueprints
``mcq.to_mcq`` can convert, and its new question is converted like the generator's (P8b).

Multi-part questions (P8c) only ever fill ``structured`` slots, and there they come first, as
in ``generate_paper``: ``like`` on a multi-part question takes another multi-part question of
the same topic and marks, else a new seed of it, else a single-part one (a stand-in); ``like``
on a stand-in prefers a multi-part question of its topic; ``topic`` and placeholders try the
multi-part candidates before the single-part ones; ``regenerate_unlocked`` fills structured
slots with multi-part questions first, one a topic as the generator does (EXA-200: a second of
a topic only when no stand-in fits the slot), then stand-ins. A single-part question in a structured
slot is flagged ``stand_in``; a multi-part one is not.

A **worksheet** (``settings.worksheet``, EXA-226) has one topic and no slots to fill, so both
work the worksheet way (:mod:`worksheet`): ``like`` takes any blueprint of the sheet's topic and
the question's rung (a multi-part question stays multi-part), the same one included, with
parameters the sheet doesn't have, the blueprint least used in the sheet first. ``own``
records the position's rung and kind on the placeholder's slot, so filling it again keeps them
(a hand-added placeholder takes the rung its marks ask for, ``paper.min_rung``; a rung the
topic lacks, the nearest it has). ``topic`` is refused. ``regenerate_unlocked`` refills the
same way. A bank question fits a worksheet position when it is on the sheet's topic, at or
below its level, multi-part exactly where the position is, and not already in the sheet; its
marks may differ.

Pure and deterministic: the API chooses the seed and stamps ``created_at``.
"""

from __future__ import annotations

import copy
import random

from . import own_question, worksheet
from .document import (
    GROUP_STEM,
    QUESTION_TYPES,
    has_content,
    is_unfilled_placeholder,
    stem_members,
)
from .paper import (
    KINDS,
    LEVELS,
    RUNGS,
    TOPIC_CAP,
    Candidate,
    _fits,
    as_slot_question,
    candidates,
    min_rung,
    paper_levels_of,
    rung_shortfall,
    topic_priority,
    topic_starts,
    uses,
)
from .pipeline import generate, param_hash

MODES = ("like", "topic", "own")
_LEVEL_BY_NAME = {"primary 5": "P5", "primary 6": "P6", "p5": "P5", "p6": "P6"}
_RESEED_TRIES = 12  # new seeds of the same blueprint tried for a visibly different question
# Attributes that belong to the position, not the question, and survive a swap.
_KEPT_ATTRS = ("block_id", "space_mm", "in_key", "remark", "locked")


class SwapNotPossible(ValueError):
    """The requested swap can't be made (the message says why, for the teacher)."""


class BlockNotFound(KeyError):
    """No question block with that id in the paper."""


# ---------------------------------------------------------------------------
# Reading the paper
# ---------------------------------------------------------------------------


def cover_level(doc: dict) -> str | None:
    """The level the paper's cover page states ("Primary 6" -> P6), if it has one."""
    blocks = doc["content"]["content"]
    if blocks and blocks[0]["type"] == "coverPage":
        name = str((blocks[0].get("attrs") or {}).get("level") or "").strip().lower()
        return _LEVEL_BY_NAME.get(name)
    return None


def paper_level(doc: dict, requested: str | None = None) -> str:
    """The level to fill for: the cover page's ("Primary 6") when the paper states one, else
    ``requested``, else the highest level of its generated questions, else P6."""
    stated = cover_level(doc) or requested
    if stated:
        if stated not in LEVELS:
            raise ValueError(f"level must be one of {LEVELS}, not {stated!r}")
        return stated
    blocks = doc["content"]["content"]
    seen = [
        n["attrs"]["question"].get("syllabus", {}).get("level")
        for n in blocks
        if n["type"] == "templatedQuestion"
    ]
    return max((lv for lv in seen if lv in LEVELS), key=LEVELS.index, default="P6")


def _blueprint(node: dict) -> str | None:
    if node["type"] != "templatedQuestion":
        return None
    return node["attrs"]["question"].get("blueprint_code")


def _topic(node: dict) -> str | None:
    if node["type"] != "templatedQuestion":
        return None
    return node["attrs"]["question"].get("syllabus", {}).get("topic")


def _marks(node: dict) -> int:
    if node["type"] == "templatedQuestion":
        return int(node["attrs"]["question"]["question"]["total_marks"])
    return int(node["attrs"].get("marks") or 0)


def _is_placeholder(node: dict) -> bool:
    return node["type"] == "freeformQuestion" and bool(
        ((node.get("attrs") or {}).get("slot") or {}).get("placeholder")
    )


def _is_generated(node: dict) -> bool:
    return (
        node["type"] == "templatedQuestion"
        and node["attrs"]["question"].get("source_type") == "generated"
        and bool(_blueprint(node))
    )


def _section_modes(blocks: list[dict]) -> list[str | None]:
    """The mode of the section each block sits in (``None`` outside any section)."""
    out, mode = [], None
    for n in blocks:
        if n["type"] == "section":
            mode = (n.get("attrs") or {}).get("mode")
        out.append(mode)
    return out


def _slot_of(node: dict, section_mode: str | None) -> dict:
    """What this position asks for: the generator's slot, or (for a hand-added question) its
    marks and the kind of its section (short answer outside any section)."""
    slot = (node.get("attrs") or {}).get("slot")
    if slot:
        return dict(slot)
    kind = section_mode if section_mode in KINDS else "short"
    return {"marks": _marks(node), "kind": kind}


class _Paper:
    """What a paper already uses, besides the blocks being replaced."""

    def __init__(self, blocks: list[dict], level: str, skip: set[int]):
        self.pool = candidates(level)
        self.used: set[str] = set()
        self.topics: dict[str, int] = {}
        self.multipart_topics: set[str] = set()  # EXA-200: one multi-part question a topic
        multipart = {c.code for c in self.pool if c.kind == "multipart"}
        for i, n in enumerate(blocks):
            if i in skip:
                continue
            code, topic = _blueprint(n), _topic(n)
            if code:
                self.used |= uses(code)
            if topic:
                self.topics[topic] = self.topics.get(topic, 0) + 1
                if code in multipart:
                    self.multipart_topics.add(topic)

    def options(self, slot: dict, capped: bool = True) -> list[Candidate]:
        """Unused blueprints for ``slot``; with ``capped``, only from a topic the paper has
        fewer than ``TOPIC_CAP`` questions of (EXA-154)."""
        return [
            c
            for c in self.pool
            if c.code not in self.used
            and c.marks == slot["marks"]
            and _slot_takes(c, slot)
            and (not capped or self.topics.get(c.topic, 0) < TOPIC_CAP)
        ]

    def take(self, c: Candidate) -> None:
        self.used |= uses(c.code)
        self.topics[c.topic] = self.topics.get(c.topic, 0) + 1
        if c.kind == "multipart":
            self.multipart_topics.add(c.topic)

    def no_repeat(self, options: list[Candidate]) -> list[Candidate]:
        """``options`` without a multi-part question of a topic the paper already has one of
        (EXA-200), as ``generate_paper`` picks; all of them if that leaves none."""
        kept = [c for c in options if c.kind != "multipart" or c.topic not in self.multipart_topics]
        return kept or options


def _slot_takes(c: Candidate, slot: dict) -> bool:
    """``paper._fits``, plus multi-part blueprints for a structured slot (P8c)."""
    if slot["kind"] == "structured" and _fits(c, "multipart"):
        return True
    return _fits(c, slot["kind"])


def _tiers(options: list[Candidate]) -> list[list[Candidate]]:
    """The candidates in the generator's order of preference: multi-part, then the rest."""
    multi = [c for c in options if c.kind == "multipart"]
    return [multi, [c for c in options if c.kind != "multipart"]]


def _first(
    tiers: list[list[Candidate]], topics: dict[str, int], rng: random.Random, marks: int
) -> Candidate | None:
    """The candidate of the first tier that has any whose topic is most under its share
    (:func:`_least_used`), among the candidates of the best-fitting rung for ``marks``
    (EXA-146): the rung rule outranks the tiers."""
    shortfalls = [rung_shortfall(c.rung, marks) for tier in tiers for c in tier]
    if not shortfalls:
        return None
    best = min(shortfalls)
    for tier in tiers:
        choice = _least_used(
            [c for c in tier if rung_shortfall(c.rung, marks) == best], topics, rng, marks
        )
        if choice is not None:
            return choice
    return None


def _least_used(
    options: list[Candidate], topics: dict[str, int], rng: random.Random, marks: int
) -> Candidate | None:
    """The best-fitting rung for ``marks``, then the topic most under its share of the paper,
    weighted by the real papers as ``generate_paper`` weighs it (EXA-200:
    :func:`paper.topic_priority`, seeded starting points), seeded ties."""
    if not options:
        return None
    options = list(options)
    rng.shuffle(options)
    starts = topic_starts(rng, {c.topic for c in options})
    return min(
        options,
        key=lambda c: (
            rung_shortfall(c.rung, marks),
            topic_priority(c.topic, topics.get(c.topic, 0), starts[c.topic]),
        ),
    )


# ---------------------------------------------------------------------------
# Building replacement blocks
# ---------------------------------------------------------------------------


def _kept(node: dict) -> dict:
    return {k: node["attrs"][k] for k in _KEPT_ATTRS if node["attrs"].get(k) is not None}


def _filled_slot(slot: dict, multipart: bool) -> dict:
    out = {"marks": slot["marks"], "kind": slot["kind"]}
    # a single-part question in a structured section stands in for a multi-part one (P8a);
    # a real multi-part question (P8c) does not
    if not multipart and (slot["kind"] == "structured" or slot.get("stand_in")):
        out["stand_in"] = True
    return out


def _question_block(node: dict, obj: dict, slot: dict | None) -> dict:
    attrs = {**_kept(node), "question": obj}
    if slot is not None:
        attrs["slot"] = slot
    return {"type": "templatedQuestion", "attrs": attrs}


def _placeholder_block(node: dict, slot: dict) -> dict:
    attrs = _kept(node)
    attrs["marks"] = slot["marks"]
    attrs["slot"] = {"marks": slot["marks"], "kind": slot["kind"], "placeholder": True}
    if "rung" in slot:  # a worksheet position (EXA-226)
        attrs["slot"]["rung"] = slot["rung"]
    return {"type": "freeformQuestion", "attrs": attrs, "content": [{"type": "paragraph"}]}


def _new_slot(node: dict, slot: dict, c: Candidate) -> dict | None:
    """The slot a filled block records: a generated position keeps (and fills) its slot; a
    hand-added question without one stays without one."""
    if not (node.get("attrs") or {}).get("slot"):
        return None
    return _filled_slot(slot, c.kind == "multipart")


def _fresh(code: str, kind: str, rng: random.Random, avoid: dict | None = None) -> dict:
    """A question from ``code`` for a slot of ``kind`` (multiple choice for an ``mcq`` slot,
    converted exactly as ``paper._Filler.question`` does); with ``avoid``, one whose
    parameters differ from it."""
    obj = generate(code, rng.randrange(1, 2**31))
    for _ in range(_RESEED_TRIES):
        if avoid is None or obj.get("parameters") != avoid.get("parameters"):
            break
        obj = generate(code, rng.randrange(1, 2**31))
    if kind == "mcq":
        obj = as_slot_question(obj, kind, rng.randrange(1, 2**31))
    return obj


def _describe(c: Candidate) -> dict:
    return {"blueprint": c.code, "topic": c.topic, "marks": c.marks}


# ---------------------------------------------------------------------------
# Worksheets (EXA-226)
# ---------------------------------------------------------------------------


def _worksheet(doc: dict) -> dict | None:
    return (doc.get("settings") or {}).get("worksheet")


def _position(node: dict) -> tuple[str, bool]:
    """A worksheet position's (rung, multi-part): its question's, else the rung and kind ``own``
    recorded on its placeholder, else (a hand-added placeholder) the rung its marks ask for."""
    if node["type"] == "templatedQuestion":
        q = node["attrs"]["question"]
        return q["cognitive"]["difficulty"], len(q["question"]["parts"]) > 1
    slot = node["attrs"].get("slot") or {}
    if slot.get("rung"):
        return slot["rung"], slot["kind"] == "structured"
    return min_rung(_marks(node)), False


def _worksheet_options(node: dict, ws: dict) -> list[Candidate]:
    """What may take ``node``'s place in the worksheet ``ws``: the sheet's topic, the position's
    kind and rung (:func:`_position`), else the single-part rung nearest it."""
    level, topic = ws["level"], ws["topic"]
    rung, multi = _position(node)
    if multi and (options := worksheet.pool(level, topic, None, True)):
        return options
    want = RUNGS.index(rung)
    for rung in sorted(RUNGS, key=lambda r: abs(RUNGS.index(r) - want)):
        if options := worksheet.pool(level, topic, rung, False):
            return options
    return []


def _sheet_params(blocks: list[dict], skip: set[int]) -> tuple[list[str], set[tuple[str, str]]]:
    """The blueprints of the sheet's generated questions outside ``skip``, and the parameters of
    all of them (a refilled question takes new numbers too)."""
    used = [b for i, n in enumerate(blocks) if i not in skip and (b := _blueprint(n))]
    seen = {(b, param_hash(n["attrs"]["question"])) for n in blocks if (b := _blueprint(n))}
    return used, seen


def _worksheet_fill(
    blocks: list[dict], i: int, ws: dict, used: list[str], seen: set, rng: random.Random
) -> Candidate | None:
    """Put a new worksheet question in ``blocks[i]``; None (unchanged) if nothing fits."""
    options = _worksheet_options(blocks[i], ws)
    if not options:
        return None
    try:
        c, obj = worksheet.fresh(options, used, seen, ws["level"], rng)
    except worksheet.NoNewQuestion:
        return None
    used.append(c.code)
    seen.add((c.code, param_hash(obj)))
    blocks[i] = _question_block(blocks[i], obj, None)
    return c


# ---------------------------------------------------------------------------
# Swap
# ---------------------------------------------------------------------------


def _target(blocks: list[dict], block_id: str) -> int:
    """The index of the question ``block_id``, if a swap may replace it: a generated question
    or an empty placeholder, not locked."""
    idx = next(
        (
            i
            for i, n in enumerate(blocks)
            if n["type"] in QUESTION_TYPES and (n.get("attrs") or {}).get("block_id") == block_id
        ),
        None,
    )
    if idx is None:
        raise BlockNotFound(block_id)
    node = blocks[idx]
    if node["attrs"].get("locked"):
        raise SwapNotPossible("This question is locked. Unlock it to swap it.")
    if node["type"] == "templatedQuestion" and not _is_generated(node):
        raise SwapNotPossible(
            "A question from your bank is kept as it is; delete it to replace it."
        )
    if node["type"] == "freeformQuestion":
        if not _is_placeholder(node):
            raise SwapNotPossible("Only generated questions and placeholders can be swapped.")
        if has_content(node.get("content", [])):
            raise SwapNotPossible("You have started writing this question, so it is kept.")
    return idx


def swap_question(
    doc: dict, block_id: str, mode: str, seed: int, level: str | None = None
) -> tuple[dict, dict]:
    """Replace the question ``block_id`` (see the module docstring). Returns ``(document,
    report)``; ``doc`` itself is not changed. Raises ``SwapNotPossible`` with a message for
    the teacher when the paper's rules leave nothing to swap in, and ``KeyError`` when no
    question has that id (``BlockNotFound``). Bank (sourced) questions and teacher-written
    free-form questions are never swapped."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, not {mode!r}")
    ws = _worksheet(doc)
    if ws and mode == "topic":
        raise SwapNotPossible("A worksheet keeps to its topic: swap in another question like it.")
    level = ws["level"] if ws else paper_level(doc, level)
    out = copy.deepcopy(doc)
    blocks = out["content"]["content"]
    idx = _target(blocks, block_id)
    node = blocks[idx]
    if mode == "own" and node["type"] == "freeformQuestion":
        raise SwapNotPossible("This is already a question for you to write.")

    slot = _slot_of(node, _section_modes(blocks)[idx])
    rng = random.Random(f"swap|{block_id}|{mode}|{level}|{seed}")
    report: dict = {"block_id": block_id, "mode": mode, "marks": slot["marks"]}

    if mode == "own":
        if ws:  # the placeholder keeps the position's rung and kind for when it is filled again
            rung, multipart = _position(node)
            slot = {**slot, "kind": "structured" if multipart else "short", "rung": rung}
        blocks[idx] = _placeholder_block(node, slot)
        return out, {**report, "placeholder": True}
    if ws:
        used, seen = _sheet_params(blocks, {idx})
        c = _worksheet_fill(blocks, idx, ws, used, seen, rng)
        if c is None:
            raise SwapNotPossible("No other question of this kind fits this worksheet.")
        return out, {**report, **_describe(c), "topic": ws["topic"], "placeholder": False}

    paper = _Paper(blocks, level, skip={idx})

    current, topic = _blueprint(node), _topic(node)
    options = paper.options(slot)
    easier = False
    if node["type"] == "templatedQuestion":  # never swap in an easier rung than the slot had
        floor = rung_shortfall(node["attrs"]["question"]["cognitive"]["difficulty"], slot["marks"])
        kept = [c for c in options if rung_shortfall(c.rung, slot["marks"]) <= floor]
        easier, options = len(kept) < len(options), kept
    choice: Candidate | None
    if mode == "like":
        if node["type"] == "freeformQuestion":  # filling a placeholder
            choice = _first(_tiers(paper.no_repeat(options)), paper.topics, rng, slot["marks"])
        else:
            multi, single = _tiers([c for c in options if c.topic == topic])
            itself = [c for c in options if c.code == current]  # a new seed of it
            multi = [c for c in multi if c.code != current]
            single = [c for c in single if c.code != current]
            order: list[list[Candidate]]
            if itself and itself[0].kind == "multipart":  # keep it multi-part if at all possible
                order = [multi, itself, single]
            else:
                order = [multi, single, itself]
            choice = _first(order, {}, rng, slot["marks"])
    else:  # topic
        others = paper.no_repeat([c for c in options if c.topic != topic])
        order = []
        for tier in _tiers(others):
            fresh = [c for c in tier if not paper.topics.get(c.topic)]
            order += [fresh, tier]
        choice = _first(order, paper.topics, rng, slot["marks"])

    if choice is None:
        what = "another topic" if mode == "topic" else "this topic"
        if easier:
            why = "the ones left are easier than this one"
        elif len(paper.options(slot, capped=False)) > len(paper.options(slot)):
            why = "the ones left are from topics the paper already has two questions of"
        else:
            why = "each question is used once per paper"
        raise SwapNotPossible(
            f"No other {slot['marks']}-mark question from {what} fits this paper ({why})."
        )
    avoid = node["attrs"]["question"] if choice.code == current else None
    obj = _fresh(choice.code, slot["kind"], rng, avoid)
    blocks[idx] = _question_block(node, obj, _new_slot(node, slot, choice))
    return out, {**report, **_describe(choice), "placeholder": False}


# ---------------------------------------------------------------------------
# Swap from the bank (EXA-33, R6.4)
# ---------------------------------------------------------------------------

_KIND_WORDS = {
    "mcq": "multiple-choice",
    "short": "single-part, written-answer",
    "structured": "written-answer",
}


def _reviewed(obj: dict) -> bool:
    return bool(obj.get("validation", {}).get("checks", {}).get("human_reviewed"))


def _ids_in(blocks: list[dict]) -> set:
    """The ids of the questions in ``blocks`` (a teacher's own question: its bank id)."""
    return {
        n["attrs"]["question"]["id"]
        if n["type"] == "templatedQuestion"
        else n["attrs"].get("bank_id")
        for n in blocks
        if n["type"] in QUESTION_TYPES
    }


def _worksheet_bank_refusal(blocks: list[dict], idx: int, obj: dict, ws: dict) -> str | None:
    """Why the bank question ``obj`` can't take the place of ``blocks[idx]`` in the worksheet
    ``ws`` (None: it can). See the module docstring."""
    if obj["id"] in _ids_in(blocks):
        return "That question is already in this worksheet."
    if worksheet.topic_of(obj.get("syllabus", {}).get("topic", "")) != ws["topic"]:
        return f"This worksheet is on {ws['topic']}."
    obj_level = obj.get("syllabus", {}).get("level")
    if obj_level in LEVELS and LEVELS.index(obj_level) > LEVELS.index(ws["level"]):
        return f"That is a {obj_level} question and this is a {ws['level']} worksheet."
    multi = _position(blocks[idx])[1]
    if (len(obj["question"]["parts"]) > 1) != multi:
        return f"This place needs a {'multi-part' if multi else 'single-part'} question."
    return None


def _bank_refusal(blocks: list[dict], idx: int, slot: dict, obj: dict, level: str) -> str | None:
    """Why the bank question ``obj`` can't take the place of ``blocks[idx]`` (None: it can).
    The paper's rules hold: the slot's marks and kind, nothing above the paper's level (nor a
    generated question its blueprint keeps out of this level of paper, EXA-217), no
    question (or blueprint, or two that overlap) twice."""
    if obj["id"] in _ids_in(blocks):
        return "That question is already in this paper."
    code = obj.get("blueprint_code")
    if code and any(_blueprint(n) in uses(code) for i, n in enumerate(blocks) if i != idx):
        return "The paper already has a question of that kind."
    q = obj["question"]
    obj_level = obj.get("syllabus", {}).get("level")
    if obj_level in LEVELS and LEVELS.index(obj_level) > LEVELS.index(level):
        return f"That is a {obj_level} question and this is a {level} paper."
    # a generated question goes only in the papers its blueprint may fill (EXA-217: a P5
    # multi-part question stays out of a P6 paper unless its YAML paper_levels names P6)
    levels = paper_levels_of(code) if code else None
    if levels is not None and level not in levels:
        return (
            f"That question goes only in a {' or '.join(levels)} paper, and this is a {level} one."
        )
    parts = q["parts"]
    choice = [(p.get("answer") or {}).get("type") == "choice" for p in parts]
    kind = slot["kind"]
    fits = (
        len(parts) == 1 and all(choice)
        if kind == "mcq"
        else not any(choice) and (kind == "structured" or len(parts) == 1)
    )
    if int(q["total_marks"]) != slot["marks"] or not fits:
        return f"This place needs a {slot['marks']}-mark {_KIND_WORDS[kind]} question."
    return None


def _refusal(
    blocks: list[dict], idx: int, slot: dict, obj: dict, level: str, ws: dict | None
) -> str | None:
    if ws:
        return _worksheet_bank_refusal(blocks, idx, obj, ws)
    return _bank_refusal(blocks, idx, slot, obj, level)


def bank_options(
    doc: dict, block_id: str, bank: list[dict], level: str | None = None
) -> list[dict]:
    """The questions of ``bank`` (the owner's) that could replace ``block_id``, best first:
    the block's topic, then reviewed ones, then in bank order. Raises like ``swap_question``
    when the block can't be swapped at all."""
    ws = _worksheet(doc)
    level = ws["level"] if ws else paper_level(doc, level)
    blocks = doc["content"]["content"]
    idx = _target(blocks, block_id)
    slot = _slot_of(blocks[idx], _section_modes(blocks)[idx])
    topic = _topic(blocks[idx])
    fit = [o for o in bank if _refusal(blocks, idx, slot, o, level, ws) is None]
    return sorted(
        fit, key=lambda o: (o.get("syllabus", {}).get("topic") != topic, not _reviewed(o))
    )


def swap_from_bank(
    doc: dict, block_id: str, obj: dict, level: str | None = None
) -> tuple[dict, dict]:
    """Replace the question ``block_id`` with the bank question ``obj``, as the editor inserts
    one from the bank (its snapshot, unchanged). The position keeps its slot, layout and key
    setting; a generated one is locked, so regenerating the paper keeps it. Raises
    ``SwapNotPossible`` when ``obj`` doesn't fit (see ``_bank_refusal``)."""
    ws = _worksheet(doc)
    level = ws["level"] if ws else paper_level(doc, level)
    out = copy.deepcopy(doc)
    blocks = out["content"]["content"]
    idx = _target(blocks, block_id)
    node = blocks[idx]
    slot = _slot_of(node, _section_modes(blocks)[idx])
    why = _refusal(blocks, idx, slot, obj, level, ws)
    if why:
        raise SwapNotPossible(why)
    multipart = len(obj["question"]["parts"]) > 1
    # a worksheet has no slots to keep (a placeholder's goes with it)
    new_slot = _filled_slot(slot, multipart) if node["attrs"].get("slot") and not ws else None
    topic = obj.get("syllabus", {}).get("topic")
    report = {"block_id": block_id, "mode": "bank", "marks": slot["marks"], "bank_id": obj["id"]}
    if obj.get("freeform"):  # the teacher's own question goes back in as they wrote it (EXA-90)
        own = own_question.to_block(obj, block_id)
        # The place keeps its key setting, as a templated swap does; its working space and
        # remark fill in only where the teacher's question has none of its own.
        kept = _kept(node)
        own["attrs"].update({k: kept[k] for k in ("in_key",) if k in kept})
        for k in ("space_mm", "remark"):
            if k in kept and own["attrs"].get(k) is None:
                own["attrs"][k] = kept[k]
        if new_slot is not None:
            own["attrs"]["slot"] = new_slot
        blocks[idx] = own
        return out, {**report, "topic": topic, "placeholder": False, "locked": False}
    blocks[idx] = _question_block(node, copy.deepcopy(obj), new_slot)
    # A generated bank question would otherwise be refilled by the next "Regenerate unlocked"
    # (or R): the teacher picked it, so it is locked. Sourced ones are never refilled anyway.
    locked = obj.get("source_type") == "generated"
    if locked:
        blocks[idx]["attrs"]["locked"] = True
    return out, {**report, "topic": topic, "placeholder": False, "locked": locked}


# ---------------------------------------------------------------------------
# Regenerate unlocked
# ---------------------------------------------------------------------------


def _refillable(node: dict) -> bool:
    if node["type"] not in QUESTION_TYPES or node["attrs"].get("locked"):
        return False
    return _is_generated(node) or is_unfilled_placeholder(node)


def regenerate_unlocked(doc: dict, level: str | None, seed: int) -> tuple[dict, dict]:
    """Refill every unlocked generated question and empty placeholder (see the module
    docstring). Returns ``(document, report)``; ``doc`` itself is not changed."""
    ws = _worksheet(doc)
    level = ws["level"] if ws else paper_level(doc, level)
    out = copy.deepcopy(doc)
    blocks = out["content"]["content"]
    modes = _section_modes(blocks)
    # A question that shares a stem (EXA-90) was written or chosen for it: a new question in its
    # place would not use the stem, so regenerating keeps it, as if locked (placeholders too).
    grouped = {
        m for i, n in enumerate(blocks) if n["type"] == GROUP_STEM for m in stem_members(blocks, i)
    }
    targets = [i for i, n in enumerate(blocks) if _refillable(n) and i not in grouped]
    rng = random.Random(f"regenerate|{level}|{seed}")
    report = {"replaced": 0, "placeholders": 0, "kept": 0}
    report["kept"] = sum(1 for n in blocks if n["type"] in QUESTION_TYPES) - len(targets)
    if ws:
        used, seen = _sheet_params(blocks, set(targets))
        for i in targets:
            placeholder = blocks[i]["type"] == "freeformQuestion"
            if _worksheet_fill(blocks, i, ws, used, seen, rng) is not None:
                report["replaced"] += 1
            else:  # nothing fits: left as it is
                report["placeholders" if placeholder else "kept"] += 1
        return out, report
    paper = _Paper(blocks, level, skip=set(targets))

    # P8c: like generate_paper, structured slots take multi-part questions first, so a later
    # stand-in slot can't use up a multi-part blueprint an earlier slot could have had. The
    # slots are fixed here, so which slot gets which topic is a matching: as many structured
    # slots as possible, each a topic of its own (EXA-200). Slot by slot, in any order, a slot
    # took a topic another slot needed, which then repeated a topic or lost one. Every slot
    # keeps its marks, so the section's total is exact whatever the matching; the generator's
    # exact-fill choice (EXA-217, paper._exact_choice) is what sets those marks.
    def fresh(i: int) -> list[Candidate]:
        slot = _slot_of(blocks[i], modes[i])
        return [c for c in _tiers(paper.options(slot))[0] if c.topic not in paper.multipart_topics]

    def marks(i: int) -> int:
        return int(_slot_of(blocks[i], modes[i])["marks"])

    structured = sorted(
        (i for i in targets if _slot_of(blocks[i], modes[i])["kind"] == "structured"),
        key=lambda i: (-marks(i), i),
    )
    choices = {i: sorted({c.topic for c in fresh(i)}) for i in structured}
    for i in structured:
        rng.shuffle(choices[i])  # seeded: which matching, not how big it is
    holder: dict[str, int] = {}  # topic -> the slot it fills

    def place(i: int, tried: set[str]) -> bool:  # an augmenting path (Kuhn's algorithm)
        for t in choices[i]:
            if t not in tried:
                tried.add(t)
                if t not in holder or place(holder[t], tried):
                    holder[t] = i
                    return True
        return False

    for i in structured:
        place(i, set())
    chosen: dict[int, Candidate] = {}
    for t, i in sorted(holder.items(), key=lambda ti: (-marks(ti[1]), ti[1])):
        c = _least_used([c for c in fresh(i) if c.topic == t], paper.topics, rng, marks(i))
        if c is not None:
            paper.take(c)
            chosen[i] = c

    # then the rest in print order, except that structured stand-ins go biggest first, as in
    # generate_paper, so a 3-mark question claims a topic before a 2-mark one (EXA-154)
    def order(i: int) -> tuple[int, int]:
        slot = _slot_of(blocks[i], modes[i])
        return (-slot["marks"], i) if slot["kind"] == "structured" else (0, i)

    for i in sorted(targets, key=order):
        node = blocks[i]
        slot = _slot_of(node, modes[i])
        c = chosen.get(i) or _least_used(
            paper.no_repeat(paper.options(slot)), paper.topics, rng, slot["marks"]
        )
        if c is None:
            if node["type"] == "templatedQuestion":
                blocks[i] = _placeholder_block(node, slot)
            report["placeholders"] += 1
            continue
        if i not in chosen:
            paper.take(c)
        avoid = node["attrs"]["question"] if _blueprint(node) == c.code else None
        blocks[i] = _question_block(
            node, _fresh(c.code, slot["kind"], rng, avoid), _new_slot(node, slot, c)
        )
        report["replaced"] += 1
    return out, report
