"""Independent correctness authority for the answers in two units (EXA-198): ``speed_hmin``,
``time_add_hmin`` and ``measure_left_mixed``.

Every check reads the numbers back out of the *printed question text* and re-derives the answer
a different way from ``solve()``, which it never calls:

* speed   — the time is distance ÷ speed in hours, as an exact fraction; its whole hours and the
            rest times 60 are the two parts (``solve`` works in whole minutes);
* time    — each printed duration is turned into hours as a fraction, added or subtracted as
            the question asks, then split back into hours and minutes;
* measure — the amounts are read as decimals of the larger unit (1 kg 350 g = 1.350 kg) and
            taken from the whole; the whole number and the decimal part × 1000 are the parts.

Each also checks the printed answer: the pair of units the question asks for, the smaller part
below its base and the larger at least 1, and the multiple-choice copy: four distinct options
in two units, in ascending order, the correct one exactly the answer key's text.

Two input sources: Hypothesis property tests draw params straight from each blueprint's
parameter space (not the solver's sampler) and build the object via
:func:`strategies.build_object`; a seed sweep runs the real pipeline (``generate``).
"""

from __future__ import annotations

import re
from decimal import Decimal
from fractions import Fraction

import pytest
from exam_engine import generate
from exam_engine.mcq import to_mcq
from hypothesis import assume, given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
_PRINTED = {"l": "ℓ", "ml": "mℓ"}


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


def _parts(obj: dict) -> tuple[int, str, int, str]:
    """The answer's two parts, checked well-formed: ``(2, "h", 35, "min")``."""
    answer = single_part_answer(obj)
    assert answer["type"] == "compound"
    (big, bu), (small, su) = ((p["value"], p["unit"]) for p in answer["parts"])
    base = 60 if bu == "h" else 1000
    assert big >= 1 and 0 < small < base, answer
    return big, bu, small, su


def _check_options(obj: dict, seed: int) -> None:
    """The multiple-choice copy: four distinct well-formed options in ascending order, the
    correct one the key's answer."""
    big, bu, small, su = _parts(obj)
    answer = to_mcq(obj, seed)["question"]["parts"][0]["answer"]
    texts = [o["text"] for o in answer["options"]]
    right = f"{big} {_PRINTED.get(bu, bu)} {small} {_PRINTED.get(su, su)}"
    assert next(o["text"] for o in answer["options"] if o["label"] == answer["correct"]) == right
    base = 60 if bu == "h" else 1000
    values = []
    for t in texts:
        m = re.fullmatch(
            rf"(\d+) {re.escape(_PRINTED.get(bu, bu))} (\d+) "
            rf"{re.escape(_PRINTED.get(su, su))}",
            t,
        )
        assert m, (seed, t)
        assert int(m[1]) >= 1 and 0 < int(m[2]) < base, (seed, t)
        values.append(int(m[1]) * base + int(m[2]))
    assert len(set(values)) == 4 and values == sorted(values), (seed, texts)


# ------------------------------------------------------------------ checks


def check_speed(obj: dict) -> None:
    m = re.fullmatch(
        r"(Mr|Mrs|Mdm) [A-Z][a-z]+ drove (\d+) km at an average speed of (\d+) km/h\. How long "
        r"did the journey take\? Give your answer in h and min\.",
        _text(obj),
    )
    assert m, _text(obj)
    hours = Fraction(int(m[2]), int(m[3]))
    whole = hours.numerator // hours.denominator
    minutes = (hours - whole) * 60
    assert minutes.denominator == 1 and minutes != 0 and whole >= 1  # whole minutes, by design
    assert _parts(obj) == (whole, "h", int(minutes), "min")


def _duration(text: str) -> Fraction:
    """``1 h 45 min`` / ``95 min`` / ``2 h`` in hours."""
    m = re.fullmatch(r"(?:(\d+) h)? ?(?:(\d+) min)?", text)
    assert m and (m[1] or m[2]), text
    return int(m[1] or 0) + Fraction(int(m[2] or 0), 60)


def check_time(obj: dict) -> None:
    name = re.escape(obj["parameters"]["name"])
    m = re.fullmatch(
        rf"{name} spent (.+?) ([a-z ]+) on Saturday and (.+?) \2 on Sunday\. "
        rf"How much (more )?time did {name} spend \2 on "
        r"(the two days altogether|Sunday than on Saturday)\? Give your answer in h and min\.",
        _text(obj),
    )
    assert m, _text(obj)
    sat, sun = _duration(m[1]), _duration(m[3])
    more = bool(m[4])
    assert more == (m[5] == "Sunday than on Saturday")
    total = sun - sat if more else sat + sun
    whole = total.numerator // total.denominator
    minutes = (total - whole) * 60
    assert minutes.denominator == 1
    assert _parts(obj) == (whole, "h", int(minutes), "min")
    # the minutes carry (or borrow): the question is about changing 60 min into 1 h
    sat_min, sun_min = (int((t - int(t)) * 60) for t in (sat, sun))
    if more:
        assert sun_min < sat_min
    elif "h" in m[1]:
        assert sat_min + sun_min > 60
    else:
        assert sat + sun > 1


_LARGE = {"kg": ("g", "kg and g"), "ℓ": ("mℓ", "ℓ and mℓ"), "km": ("m", "km and m")}


def check_measure(obj: dict) -> None:
    text = _text(obj)
    m = re.search(r"(\d+) (kg|ℓ|km)\b", text)
    assert m, text
    whole, big = Decimal(m[1]), m[2]
    small, pair = _LARGE[big]
    amounts = re.findall(rf"(\d+) {big} (\d+) {small}\b|\b(\d+) {small}\b", text[m.end() :])
    assert len(amounts) == 2, (text, amounts)
    (b1, s1, _), (_, _, s2) = amounts
    assert b1 and s1 and s2 and int(s2) < 1000
    taken = Decimal(b1) + Decimal(s1) / 1000 + Decimal(s2) / 1000
    left = whole - taken
    assert text.endswith(f"Give your answer in {pair}.")
    parts = _parts(obj)
    units = {"kg": ("kg", "g"), "ℓ": ("l", "ml"), "km": ("km", "m")}[big]
    assert parts == (int(left), units[0], int((left - int(left)) * 1000), units[1])
    # the question's own words match its pair
    assert (" cycled " in text) == (big == "km") and ("juice" in text or "water" in text) == (
        big == "ℓ"
    )


CHECKS = {
    "speed_hmin": check_speed,
    "time_add_hmin": check_time,
    "measure_left_mixed": check_measure,
}


@pytest.mark.parametrize("code", CHECKS)
def test_seed_sweep(code):
    for seed in SWEEP:
        obj = generate(code, seed)
        CHECKS[code](obj)
        if seed <= 60:
            _check_options(obj, seed)


# ------------------------------------------------------------------ Hypothesis

_ADULTS = st.sampled_from(["Mr Tan", "Mrs Lim", "Mdm Siti", "Mr Kumar"])
_PUPILS = st.sampled_from(["Ravi", "Siti", "Daniel", "Priya"])


@st.composite
def speed_params(draw) -> dict:
    speed = draw(st.integers(40, 96))
    minutes = 5 * draw(st.integers(13, 59))
    assume(minutes % 60 != 0 and speed * minutes % 60 == 0)
    return {"name": draw(_ADULTS), "speed": speed, "minutes": minutes}


@st.composite
def time_params(draw) -> dict:
    kind = draw(st.sampled_from(["add", "subtract", "minutes"]))
    if kind == "minutes":
        a, b = (5 * draw(st.integers(6, 23)) for _ in range(2))
    else:
        a, b = (60 * draw(st.integers(1, 3)) + 5 * draw(st.integers(1, 11)) for _ in range(2))
    return {
        "name": draw(_PUPILS),
        "activity": draw(st.sampled_from(["reading", "swimming", "doing homework"])),
        "kind": kind,
        "first": a,
        "second": b,
    }


@st.composite
def measure_params(draw) -> dict:
    return {
        "name": draw(_PUPILS),
        "context": draw(st.sampled_from(["flour", "juice", "rice", "route", "water"])),
        "whole": draw(st.integers(3, 12)),
        "first": 1000 * draw(st.integers(1, 6)) + 5 * draw(st.integers(20, 199)),
        "second": 5 * draw(st.integers(20, 199)),
    }


@given(speed_params())
def test_speed_property(params):
    check_speed(build_object("speed_hmin", params))


@given(time_params())
def test_time_property(params):
    check_time(build_object("time_add_hmin", params))


@given(measure_params())
def test_measure_property(params):
    check_measure(build_object("measure_left_mixed", params))
