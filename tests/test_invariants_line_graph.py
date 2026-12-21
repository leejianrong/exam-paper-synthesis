"""Independent correctness authority for ``line_graph_read`` (EXA-220).

The graph is read back out of the *drawn SVG*, never the spec or the solver's params: each
value label on the left is paired with the gridline it sits beside, which gives the pixel
scale of the value axis; each category label under the axis names the point plotted above
it. The question's two points ("from Week 2 to Week 4", "from 9 a.m. to 11 a.m.") are found
by their labels, and the answer must be the change between the two readings, in the
direction the question's wording asks for (grow / increase: the later reading is higher;
used / decrease: lower). Every plotted point must sit exactly on a gridline, so a pupil can
read it.

Two input sources: Hypothesis draws params from the blueprint's parameter space and builds
the object via :func:`strategies.build_object`; a seed sweep runs the real pipeline.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from fractions import Fraction

from exam_engine import generate
from exam_engine.diagram import render_svg
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
_NS = "{http://www.w3.org/2000/svg}"
# how the question names a point -> the label printed under the axis
_SHORT = {
    "January": "Jan",
    "February": "Feb",
    "March": "Mar",
    "April": "Apr",
    "May": "May",
    "Monday": "Mon",
    "Tuesday": "Tue",
    "Wednesday": "Wed",
    "Thursday": "Thu",
    "Friday": "Fri",
}
_QUESTIONS = [
    # (pattern, direction, unit)
    (r"By how many centimetres did the plant grow from (.+) to (.+)\?", "up", "cm"),
    (r"By how many kilograms did the puppy's mass increase from (.+) to (.+)\?", "up", "kg"),
    (r"How many litres of water were used from (.+) to (.+)\?", "down", "l"),
    (r"What was the (increase|decrease) in the number of visitors from (.+) to (.+)\?", None, ""),
]


def read_points(svg: str) -> dict[str, Fraction]:
    """Category label -> the value plotted above it, read off the drawing."""
    root = ET.fromstring(svg)
    horizontal = [float(e.get("y1")) for e in root.iter(f"{_NS}line") if e.get("y1") == e.get("y2")]
    ticks, cats = [], []
    for t in root.iter(f"{_NS}text"):
        text = (t.text or "").strip()
        if t.get("x") is None:  # the rotated axis title
            continue
        x, y = float(t.get("x")), float(t.get("y"))
        if t.get("text-anchor") == "end":  # a value label, left of its gridline
            near = min(horizontal, key=lambda g: abs(g - y))
            assert abs(near - y) < 8
            ticks.append((int(text), near))
        else:
            cats.append((text, x, y))
    (v0, p0), (v1, p1) = min(ticks), max(ticks)
    per = (Fraction(p1) - Fraction(p0)) / (v1 - v0)
    for v, p in ticks:  # evenly spaced (the drawing rounds to whole pixels)
        assert abs(Fraction(p0) + (v - v0) * per - Fraction(p)) <= 1
    label_row = min(y for _, _, y in cats)  # just under the axis; its title is lower down
    labels = {text: x for text, x, y in cats if y == label_row}
    (poly,) = list(root.iter(f"{_NS}polyline"))
    points = [tuple(Fraction(c) for c in pt.split(",")) for pt in poly.get("points").split()]
    out: dict[str, Fraction] = {}
    for text, x in labels.items():
        (px, py) = min(points, key=lambda p: abs(p[0] - Fraction(x)))
        assert abs(px - Fraction(x)) < 1, "a category label without its point"
        # each point sits on a gridline (so a pupil reads it exactly): the gridline's value
        on = [v for v, gy in ticks if abs(Fraction(gy) - py) < Fraction(1, 2)]
        assert len(on) == 1, "a point between gridlines"
        out[text] = Fraction(on[0])
    return out


def check(obj: dict) -> None:
    part = obj["question"]["parts"][0]
    text = part["text"]
    points = read_points(render_svg(part["diagram"]))
    assert all(v > 0 for v in points.values())
    found = None
    for pattern, direction, unit in _QUESTIONS:
        m = re.search(pattern, text)
        if m:
            if direction is None:
                direction = "up" if m[1] == "increase" else "down"
                start, end = m[2], m[3]
            else:
                start, end = m[1], m[2]
            found = (direction, unit, start, end)
    assert found, text
    direction, unit, start, end = found

    def label(name: str) -> str:
        return _SHORT.get(name) or name.removeprefix("Week ")

    a, b = points[label(start)], points[label(end)]
    order = list(points)
    assert order.index(label(start)) < order.index(label(end)), text  # forwards in time
    change = b - a
    assert (change > 0) if direction == "up" else (change < 0), text
    answer = single_part_answer(obj)
    assert answer["type"] == "integer" and answer["unit"] == unit, text
    assert answer["value"] == abs(change), (text, points)


@st.composite
def line_params(draw) -> dict:
    ctx, steps, trend = draw(
        st.sampled_from(
            [
                ("plant", (2, 5), "up"),
                ("puppy", (1, 2), "up"),
                ("tank", (10, 20, 50), "down"),
                ("visitors", (20, 50, 100), "any"),
            ]
        )
    )
    step = draw(st.sampled_from(steps))
    ks = draw(st.lists(st.integers(1, 9), min_size=5, max_size=5))
    if trend != "any":
        ks.sort(reverse=trend == "down")
    a, b = sorted(draw(st.lists(st.integers(0, 4), min_size=2, max_size=2, unique=True)))
    return {"context": ctx, "step": step, "values": [k * step for k in ks], "a": a, "b": b}


@given(params=line_params())
def test_answer_is_the_change_read_off_the_drawn_graph(params):
    check(build_object("line_graph_read", params))


def test_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("line_graph_read", seed)
        check(obj)
        seen.add(obj["parameters"]["context"])
    assert seen == {"plant", "puppy", "tank", "visitors"}
