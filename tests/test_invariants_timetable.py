"""Independent correctness authority for ``bus_timetable`` (EXA-196).

The check reads the *printed* timetable (``question.table``) and the question text only. Each
cell is turned into minutes after midnight by a 12-hour-clock parser written here, then:

* duration — the bus is found as the column whose time at the first named stop is the printed
  time; its journey is counted forward minute by minute until the clock shows its time at the
  second stop;
* latest   — every bus whose time at the destination is not after the deadline could be
  taken; the answer is the latest of their times at the starting stop.

The correct option must read as that answer and no other option may. ``solve`` is never
called. Inputs: a seed sweep through the real pipeline, and Hypothesis-drawn timetables via
:func:`strategies.build_object`.
"""

from __future__ import annotations

import re

from exam_engine import generate
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)


def minutes(text: str) -> int:
    m = re.fullmatch(r"(\d{1,2})(?:\.(\d\d))? (a\.m\.|p\.m\.|noon)", text)
    assert m, text
    h, mi = int(m[1]), int(m[2] or 0)
    assert 1 <= h <= 12 and mi < 60
    if m[3] == "noon":
        assert (h, mi) == (12, 0)
        return 12 * 60
    return ((h % 12) + (12 if m[3] == "p.m." else 0)) * 60 + mi


def duration(text: str) -> int:
    m = re.fullmatch(r"(?:(\d+) h)? ?(?:(\d+) min)?", text)
    assert m and (m[1] or m[2]), text
    return int(m[1] or 0) * 60 + int(m[2] or 0)


def check(obj: dict) -> None:
    table = obj["question"]["table"]
    assert table["headers"][0] == "Bus stop" and len(table["headers"]) == 5
    rows = {r[0]: [minutes(c) for c in r[1:]] for r in table["rows"]}
    assert len(rows) == 4
    text = obj["question"]["parts"][0]["text"]
    answer = single_part_answer(obj)
    options = {o["label"]: o["text"] for o in answer["options"]}
    assert len(set(options.values())) == 4

    clock = r"\d{1,2}(?:\.\d\d)? (?:a\.m\.|p\.m\.|noon)"
    took = re.fullmatch(
        rf"\w[\w ]* took the bus that was at ([\w ]+) at ({clock})\.? "
        r"How long did the bus take to reach ([\w ]+)\?",
        text,
    )
    must = re.fullmatch(
        rf"\w[\w ]* must reach ([\w ]+) by ({clock})\.? What is the latest time to catch a bus "
        r"at ([\w ]+)\?",
        text,
    )
    assert took or must, text
    if took:
        start, end = rows[took[1]], rows[took[3]]
        (bus,) = [b for b in range(4) if start[b] == minutes(took[2])]
        now, count = start[bus], 0
        while now != end[bus]:  # count forward to the bus's time at the second stop
            now += 1
            count += 1
            assert count < 24 * 60
        read = [duration(t) for t in options.values()]
        assert duration(options[answer["correct"]]) == count
    else:
        deadline = minutes(must[2])
        dest, start = rows[must[1]], rows[must[3]]
        catchable = [b for b in range(4) if dest[b] <= deadline]
        assert catchable, text
        want = max(start[b] for b in catchable)
        read = [minutes(t) for t in options.values()]
        assert minutes(options[answer["correct"]]) == want
        count = want
    assert read.count(count) == 1
    assert read == sorted(read)  # times and durations listed in order


def test_seed_sweep_through_the_real_sampler():
    asks = {"took": 0, "must": 0}
    places = set()
    for seed in SWEEP:
        obj = generate("bus_timetable", seed)
        check(obj)
        asks["took" if " took " in obj["question"]["parts"][0]["text"] else "must"] += 1
        places.add(obj["question"]["parts"][0]["answer"]["correct"])
    assert min(asks.values()) >= len(SWEEP) // 3
    assert places == {"1", "2", "3", "4"}


@st.composite
def timetables(draw) -> dict:
    first = 5 * draw(st.integers(72, 190))  # 6 a.m. to 3.50 p.m.
    gaps = [5 * draw(st.integers(4, 9)) for _ in range(3)]
    legs = [draw(st.integers(6, 22)) for _ in range(3)]
    times = []
    for s in range(4):
        row = []
        dep = first
        for b in range(4):
            row.append(dep + sum(legs[:s]) + (draw(st.sampled_from([0, 2, 4])) if s and b else 0))
            dep += gaps[b] if b < 3 else 0
        times.append(row)
    ask = draw(st.sampled_from(["duration", "latest"]))
    frm = draw(st.integers(0, 1))
    to = draw(st.integers(frm + 2, 3))
    bus = draw(st.integers(0, 3))
    deadline = 0
    if ask == "latest":
        deadline = times[to][bus] + draw(st.integers(1, 40))
    return {
        "name": draw(st.sampled_from(["Aisha", "Ben", "Hui Ling"])),
        "stops": ["Cedar Park", "Maple Lane", "Pine Grove", "Riverside"],
        "times": times,
        "ask": ask,
        "bus": bus,
        "frm": frm,
        "to": to,
        "deadline": deadline,
        "below": draw(st.integers(0, 3)),
    }


@given(p=timetables())
def test_timetables_drawn_by_hypothesis(p):
    check(build_object("bus_timetable", p))
