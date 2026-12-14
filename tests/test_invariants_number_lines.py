"""Independent correctness authority for the number-line blueprints (EXA-196):
``decimals_number_line`` and ``fractions_number_line``.

Every check reads the *drawn* figure: the question's ``number_line`` spec is rendered to SVG
and parsed as markup (tick strokes, the numbers printed under the long ticks, the arrows and
their letters). Nothing is taken from the spec, the params or ``solve``:

* the ticks must be evenly spaced (the line is drawn to scale);
* each tick's value is worked out from two printed labels by counting ticks between them;
* decimals — the tick under arrow P must hold the answer;
* fractions — the number in the stem (``\\(1\\frac{3}{4}\\)``) is read with its own parser, and
  exactly one lettered arrow sits on a tick of that value: the correct option's letter.

Two input sources: Hypothesis draws params straight from each blueprint's parameter space (not
the samplers) and builds the object via :func:`strategies.build_object`; a seed sweep runs the
real pipeline (``generate``).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from fractions import Fraction

from exam_engine import canonical, generate
from exam_engine.diagram import render_svg
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
_NS = "{http://www.w3.org/2000/svg}"


def read_line(svg: str) -> tuple[list[Fraction], dict[str, Fraction]]:
    """The value of every tick, left to right, and of every lettered arrow, read off the SVG."""
    root = ET.fromstring(svg)
    ticks: list[tuple[float, bool]] = []  # (x, long)
    for line in root.iter(f"{_NS}line"):
        x1, x2 = float(line.get("x1")), float(line.get("x2"))
        y1, y2 = float(line.get("y1")), float(line.get("y2"))
        if x1 == x2:
            ticks.append((x1, abs(y2 - y1) > 15))
    ticks.sort()
    xs = [x for x, _ in ticks]
    gaps = [b - a for a, b in zip(xs, xs[1:], strict=False)]
    assert max(gaps) - min(gaps) < 0.01, gaps  # evenly spaced: drawn to scale

    def tick_at(x: float) -> int:
        (i,) = [i for i, tx in enumerate(xs) if abs(tx - x) < 0.01]
        return i

    texts = [
        (float(t.get("x")), float(t.get("y")), t.text or "", t.get("font-weight"))
        for t in root.iter(f"{_NS}text")
    ]
    line_y = max(y for _, y, _, _ in texts) - 28  # the labels hang 28 px under the line
    labels = {tick_at(x): Fraction(s) for x, y, s, w in texts if w is None and y > line_y}
    assert all(ticks[i][1] for i in labels)  # a printed number sits on a long tick
    (i0, v0), (i1, v1) = sorted(labels.items())[:2]
    per_tick = (v1 - v0) / (i1 - i0)
    values = [v0 + (i - i0) * per_tick for i in range(len(xs))]
    assert all(values[i] == v for i, v in labels.items())  # every label agrees

    arrows: dict[str, Fraction] = {}
    apexes = []
    for poly in root.iter(f"{_NS}polygon"):
        pts = [tuple(map(float, p.split(","))) for p in poly.get("points").split()]
        apexes.append(max(pts, key=lambda p: p[1])[0])  # the point of the arrow
    letters = [(x, s) for x, y, s, w in texts if w == "600" and y < line_y]
    assert len(letters) == len(apexes)
    for x, s in letters:
        (apex,) = [a for a in apexes if abs(a - x) < 0.01]
        arrows[s] = values[tick_at(apex)]
    return values, arrows


def _svg(obj: dict) -> str:
    canonical.load(obj)
    spec = obj["question"]["parts"][0]["diagram"]
    assert spec["type"] == "number_line"
    return render_svg(spec)


# ------------------------------------------------------------------ decimals


def check_decimals(obj: dict) -> None:
    text = obj["question"]["parts"][0]["text"]
    assert text == "What number does the arrow P point to on the number line below?"
    values, arrows = read_line(_svg(obj))
    assert set(arrows) == {"P"}
    answer = single_part_answer(obj)
    assert answer["type"] == "decimal"
    assert Fraction(str(answer["value"])) == arrows["P"]
    assert arrows["P"].denominator != 1  # a decimal, between two ticks' labels
    assert values[0] < arrows["P"] < values[-1]


@st.composite
def decimal_params(draw) -> dict:
    span, divisions = draw(
        st.sampled_from([(100, 10), (100, 5), (500, 10), (1000, 10), (1000, 5), (1000, 4)])
    )
    return {
        "start": span * draw(st.integers(0, 8000 // span)),
        "span": span,
        "divisions": divisions,
        "point": draw(st.integers(1, divisions - 1)),
    }


@given(p=decimal_params())
def test_decimal_arrow_is_read_off_the_drawn_line(p):
    check_decimals(build_object("decimals_number_line", p))


def test_decimal_seed_sweep():
    steps = set()
    for seed in SWEEP:
        obj = generate("decimals_number_line", seed)
        check_decimals(obj)
        values, _ = read_line(_svg(obj))
        steps.add(values[1] - values[0])
    assert {Fraction(1, 100), Fraction(1, 50), Fraction(1, 10), Fraction(1, 5)} <= steps


# ------------------------------------------------------------------ fractions

_MIXED = re.compile(r"\\\((\d*)\\frac\{(\d+)\}\{(\d+)\}\\\)")


def check_fractions(obj: dict) -> None:
    part = obj["question"]["parts"][0]
    m = re.fullmatch(
        rf"Which letter on the number line below marks {_MIXED.pattern}\?", part["text"]
    )
    assert m, part["text"]
    whole, num, den = int(m[1] or 0), int(m[2]), int(m[3])
    assert 0 < num < den and Fraction(num, den).denominator == den  # proper, lowest terms
    asked = whole + Fraction(num, den)
    values, arrows = read_line(_svg(obj))
    assert sorted(arrows) == ["A", "B", "C", "D"]
    assert [arrows[k] for k in "ABCD"] == sorted(arrows.values())  # lettered left to right
    hits = [k for k, v in arrows.items() if v == asked]
    assert len(hits) == 1, (asked, arrows)
    assert all(v.denominator != 1 for v in arrows.values())  # no arrow on a whole number
    answer = single_part_answer(obj)
    assert answer["type"] == "choice"
    texts = {o["label"]: o["text"] for o in answer["options"]}
    assert list(texts.values()) == ["A", "B", "C", "D"]
    assert texts[answer["correct"]] == hits[0]


@st.composite
def fraction_params(draw) -> dict:
    units = draw(st.sampled_from([1, 2]))
    per = draw(st.sampled_from([4, 5, 6, 8, 10, 12]))
    return {
        "start": draw(st.integers(0, 4)),
        "units": units,
        "per": per,
        "target": draw(st.integers(1, units * per - 1)),
    }


@given(p=fraction_params())
def test_fraction_letter_is_read_off_the_drawn_line(p):
    check_fractions(build_object("fractions_number_line", p))


def test_fraction_seed_sweep():
    places, equivalent = set(), 0
    for seed in SWEEP:
        obj = generate("fractions_number_line", seed)
        check_fractions(obj)
        places.add(obj["question"]["parts"][0]["answer"]["correct"])
        values, _ = read_line(_svg(obj))
        den = int(re.search(r"\\frac\{\d+\}\{(\d+)\}", obj["question"]["parts"][0]["text"])[1])
        equivalent += Fraction(1, den) != values[1] - values[0]  # 3/4 on a line cut into eighths
    assert places == {"1", "2", "3", "4"}
    assert equivalent >= len(SWEEP) // 5
