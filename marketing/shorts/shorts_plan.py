"""The pure half of the question-of-the-day short (EXA-209): which frames, how long, saying what.

Nothing here touches a browser, ffmpeg or the clock. Given one canonical question it returns the
frame plan (title card, question, a five-second countdown, one frame per worked step, the boxed
answer, the end card), the sound cues and the batch schedule, so the timings and captions are
tested without rendering a video.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

WIDTH, HEIGHT, FPS = 1080, 1920, 30
MIN_SECONDS, MAX_SECONDS = 20.0, 45.0

TITLE_SECONDS = 3.0
COUNTDOWN_FROM = 5
ANSWER_SECONDS = 3.5
END_SECONDS = 3.0
STEP_MIN, STEP_MAX = 2.5, 5.0
READ_MIN, READ_MAX = 3.0, 9.0

# Answers a short can show: a worked number, not a letter to circle or a table of ticks.
SUPPORTED_ANSWERS = ("integer", "decimal", "quantity", "fraction", "expression")

# The batch draws from these: single-part questions across the topics, about half with a figure.
BATCH_POOL: tuple[str, ...] = (
    "ratio_medium",
    "percentage_medium",
    "speed_medium",
    "fractions_medium",
    "average_medium",
    "geometry_angle_medium",
    "geometry_area_medium",
    "circles_medium",
    "volume_easy",
    "statistics_chart_easy",
    "rate_medium",
    "algebra_medium",
    "whole_numbers_medium",
    "decimals_medium",
    "pie_percent_more",
    "cubes_count",
)


@dataclass(frozen=True)
class Frame:
    """One still held on screen. ``reveal`` is how many solution items (steps, then the answer)
    show; ``count`` is the countdown number; ``sfx`` plays as the frame appears."""

    kind: str  # title | question | countdown | step | answer | end
    duration: float
    caption: str = ""
    reveal: int = 0
    count: int = 0
    sfx: str | None = None


class NotShortable(ValueError):
    """The question cannot be told as a short (multiple choice, ticks, too long)."""


def _words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def level_label(level: str) -> str:
    """``P5`` -> ``Primary 5 (P5)``."""
    m = re.fullmatch(r"P(\d)", level)
    return f"Primary {m.group(1)} ({level})" if m else level


def question_text(obj: dict) -> str:
    """Everything the viewer reads before the countdown (stem + every part)."""
    q = obj["question"]
    return " ".join([q.get("stem") or "", *(p["text"] for p in q["parts"])]).strip()


def answer_plain(answer: dict) -> str:
    """The answer as caption text, no LaTeX: ``$81``, ``3/4 kg``, ``95°``, ``12.5 cm²``."""
    from exam_engine.mcq import answer_text  # the format the MCQ options and keys share
    from exam_engine.units import printed_unit

    if answer["type"] == "fraction":
        frac = f"{answer['numerator']}/{answer['denominator']}"
        unit = answer.get("unit") or ""
        return f"${frac}" if unit == "$" else f"{frac} {printed_unit(unit)}".strip()
    if answer["type"] == "expression":
        return ""  # typeset in the box; the caption just says "Answer"
    return answer_text(answer)


def solution_items(obj: dict) -> list[tuple[str, str]]:
    """Revealed in order: each part's steps, then that part's answer (``(kind, text)``)."""
    items: list[tuple[str, str]] = []
    parts = obj["question"]["parts"]
    for part in parts:
        items.extend(("step", s["text"]) for s in part.get("solution_steps", []))
        label = f"({part['label']}) " if len(parts) > 1 and part.get("label") else ""
        items.append(("answer", label + answer_plain(part["answer"])))
    return items


def check_shortable(obj: dict) -> None:
    for part in obj["question"]["parts"]:
        if part["answer"]["type"] not in SUPPORTED_ANSWERS:
            raise NotShortable(
                f"{obj.get('blueprint_code')}: a {part['answer']['type']} answer does not make a"
                " short; pick a blueprint with a worked number answer"
            )


def plan_frames(obj: dict) -> list[Frame]:
    """The frame plan, fitted to 20–45 s. Reading and step holds scale with word count."""
    check_shortable(obj)
    read = _clamp(1.5 + 0.28 * _words(question_text(obj)), READ_MIN, READ_MAX)
    items = solution_items(obj)
    n_steps = sum(1 for kind, _ in items if kind == "step")
    step_holds = [_clamp(1.2 + 0.22 * _words(text), STEP_MIN, STEP_MAX) for _, text in items[:-1]]

    fixed = TITLE_SECONDS + COUNTDOWN_FROM + ANSWER_SECONDS + END_SECONDS
    total = fixed + read + sum(step_holds)
    if total > MAX_SECONDS and step_holds:  # squeeze the steps first, never below 2 s
        spare = MAX_SECONDS - fixed - read
        scale = spare / sum(step_holds)
        step_holds = [max(2.0, h * scale) for h in step_holds]
        total = fixed + read + sum(step_holds)
    if total > MAX_SECONDS + 1e-9:
        raise NotShortable(f"{obj.get('blueprint_code')}: too many steps for a 45 s short")
    answer_hold = ANSWER_SECONDS
    if total < MIN_SECONDS:  # a short question: let it breathe, half on reading, half on the answer
        gap = MIN_SECONDS - total
        read += gap / 2
        answer_hold += gap / 2

    frames = [Frame("title", TITLE_SECONDS, sfx="whoosh")]
    frames.append(Frame("question", read, caption="Read the question", sfx="pop"))
    for i, n in enumerate(range(COUNTDOWN_FROM, 0, -1)):
        frames.append(
            Frame("countdown", 1.0, f"Pause and try it · {n}", count=n, sfx=None if i else "click")
        )
    step_no = 0
    for k, ((kind, text), hold) in enumerate(zip(items[:-1], step_holds, strict=True), start=1):
        if kind == "step":
            step_no += 1
            caption = f"Step {step_no} of {n_steps}"
        else:
            caption = answer_caption(text)
        sfx = "whoosh" if k == 1 else "pop"
        frames.append(Frame("step", hold, caption, reveal=k, sfx=sfx))
    final = items[-1][1]
    frames.append(
        Frame(
            "answer",
            answer_hold,
            answer_caption(final),
            reveal=len(items),
            sfx="success-chime",
        )
    )
    frames.append(Frame("end", END_SECONDS, "More at examsmith.app", sfx="whoosh"))
    return [_snap(f) for f in frames]


SITE = "https://examsmith.app"


def plain_maths(text: str) -> str:
    """Inline LaTeX as a description can show it: ``\\(\\frac{k}{2} + 9\\)`` -> ``k/2 + 9``.
    The question texts use only ``\\(…\\)`` and ``\\frac`` (checked over every blueprint)."""
    text = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"\1/\2", text)
    return text.replace("\\(", "").replace("\\)", "")


def upload_text(obj: dict) -> str:
    """The YouTube Shorts title and description for a short, ready to paste. The title never
    gives the answer away; the description repeats the question and ends with hashtags."""
    s = obj["syllabus"]
    topic, level = s["topic"], s["level"]
    title = f"Can you solve this? 🤔 PSLE Maths {level} {topic} #Shorts"
    question = plain_maths(question_text(obj))
    if len(question) > 300:
        question = question[:297].rsplit(" ", 1)[0] + "…"
    tags = ["#PSLE", "#PSLEMaths", f"#{level}Maths", "#" + re.sub(r"[^A-Za-z0-9]", "", topic)]
    tags += ["#SingaporeMaths", "#MathsQuiz", "#Shorts"]
    return "\n".join(
        [
            "TITLE",
            title,
            "",
            "DESCRIPTION",
            f"Question of the day: {question}",
            "",
            "Pause the video and try it, then check the worked answer."
            " Drop your answer in the comments 👇",
            "",
            "Made with Examsmith: Singapore P5 and P6 maths papers with worked answer keys, where"
            " every answer is worked out by the program that wrote the question.",
            f"👉 {SITE}",
            "",
            " ".join(tags),
            "",
        ]
    )


def answer_caption(text: str) -> str:
    """ "Answer: $81", "Answer (a): $99.00", or "Answer" when the box holds typeset maths."""
    label, sep, rest = text.partition(") ")
    if text.startswith("(") and sep:
        # an expression answer is typeset in the box, so a part's caption is just "Answer (a)"
        return f"Answer {label}): {rest}" if rest else f"Answer {label})"
    return f"Answer: {text}" if text else "Answer"


def _snap(frame: Frame) -> Frame:
    """Round a hold to whole video frames, so the timeline adds up exactly."""
    d = round(frame.duration * FPS) / FPS
    return Frame(frame.kind, d, frame.caption, frame.reveal, frame.count, frame.sfx)


def total_seconds(frames: list[Frame]) -> float:
    return round(sum(f.duration for f in frames), 3)


def cues(frames: list[Frame]) -> list[tuple[str, float]]:
    """``(sfx, start seconds)`` for every frame that has a sound."""
    out: list[tuple[str, float]] = []
    t = 0.0
    for f in frames:
        if f.sfx:
            out.append((f.sfx, round(t, 3)))
        t += f.duration
    return out


def batch_schedule(count: int, seed: int) -> list[tuple[str, int]]:
    """``count`` ``(blueprint, seed)`` pairs, distinct blueprints, deterministic for ``seed``."""
    if not 1 <= count <= len(BATCH_POOL):
        raise ValueError(f"--batch takes 1 to {len(BATCH_POOL)}")
    rng = random.Random(seed)
    codes = list(BATCH_POOL)
    rng.shuffle(codes)
    return [(code, rng.randrange(1, 10_000)) for code in codes[:count]]
