"""Independent correctness authority for "which chart matches the table" (EXA-199).

Every check reads the *printed table* and each option's *drawn SVG*, never the parameters, and
never calls ``solve()``:

* ``chart_match_bar`` — each bar's height is read off the SVG against the y-axis numbers drawn
  beside the gridlines, and its day or class from the name printed under it; exactly one
  graph has every bar at its table number, and it is the key's.
* ``chart_match_pie`` — each sector's angle is measured from its arc's end points and its name
  taken from the label drawn after it; exactly one pie gives every name its number's share
  of the table's total, and it is the key's.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from fractions import Fraction

import pytest
from exam_engine import canonical, generate
from exam_engine.diagram import render_svg

SWEEP = range(1, 301)
_NS = "{http://www.w3.org/2000/svg}"
_ARC = re.compile(
    r"M ([\d.]+) ([\d.]+) L ([\d.]+) ([\d.]+) A [\d.]+ [\d.]+ 0 ([01]) 1 ([\d.]+) ([\d.]+) Z"
)


def _table(obj: dict) -> dict[str, int]:
    rows = obj["question"]["table"]["rows"]
    return {name: int(value) for name, value in rows}


def read_bars(svg: str) -> dict[str, float]:
    """Each bar's value (read against the axis numbers), by the name printed under it."""
    root = ET.fromstring(svg)
    texts = [el for el in root.iter(f"{_NS}text") if el.get("transform") is None]
    ticks = [
        (float(el.get("y")) - 4, float(el.text)) for el in texts if el.get("text-anchor") == "end"
    ]
    (y0, v0), (y1, v1) = min(ticks, key=lambda t: t[1]), max(ticks, key=lambda t: t[1])
    middle = [el for el in texts if el.get("text-anchor") == "middle"]
    names_y = min(float(el.get("y")) for el in middle)  # the names, above the axis title
    names = [(float(el.get("x")), el.text) for el in middle if float(el.get("y")) == names_y]
    bars: dict[str, float] = {}
    for rect in root.iter(f"{_NS}rect"):
        x, y, w, h = (float(rect.get(k)) for k in ("x", "y", "width", "height"))
        assert abs(y + h - y0) < 0.01, "a bar does not stand on the axis"
        name = min(names, key=lambda n: abs(n[0] - (x + w / 2)))[1]
        assert name not in bars
        bars[name] = v0 + (y0 - y) / (y0 - y1) * (v1 - v0)
    return bars


def read_pie(svg: str) -> dict[str, float]:
    """Each sector's share of the circle (from its arc), by the name drawn after it."""
    shares: dict[str, float] = {}
    last = None
    for el in ET.fromstring(svg):
        if el.tag == f"{_NS}path":
            cx, cy, x0, y0, large, x1, y1 = (float(v) for v in _ARC.fullmatch(el.get("d")).groups())
            sweep = (math.atan2(y1 - cy, x1 - cx) - math.atan2(y0 - cy, x0 - cx)) % (2 * math.pi)
            assert (sweep > math.pi) == (large == 1)
            last = sweep / (2 * math.pi)
        elif el.tag == f"{_NS}text" and last is not None:
            assert not re.search(r"\d", el.text), "a pie option prints a number"
            shares[el.text.strip()] = last
            last = None
    return shares


def _options(obj: dict) -> tuple[dict, list[dict]]:
    canonical.load(obj)
    part = obj["question"]["parts"][0]
    answer = part["answer"]
    assert [o["label"] for o in answer["options"]] == ["1", "2", "3", "4"]
    assert all(o["text"] is None and o["diagram"]["type"] == "chart" for o in answer["options"])
    return answer, answer["options"]


def check_bar(obj: dict) -> None:
    answer, options = _options(obj)
    assert obj["question"]["parts"][0]["text"].endswith(
        "Which bar graph shows the information in the table?"
    )
    table = _table(obj)
    read = {o["label"]: read_bars(render_svg(o["diagram"], option=True)) for o in options}
    assert all(set(bars) == set(table) for bars in read.values())
    assert len({tuple(sorted((k, round(v)) for k, v in b.items())) for b in read.values()}) == 4
    near = 1e-4 * max(table.values())  # the drawing's coordinates are rounded to 0.001 px
    matching = [
        label
        for label, bars in read.items()
        if all(abs(bars[name] - n) < near for name, n in table.items())
    ]
    assert matching == [answer["correct"]]


def check_pie(obj: dict) -> None:
    answer, options = _options(obj)
    assert obj["question"]["parts"][0]["text"].endswith(
        "Which pie chart shows the information in the table?"
    )
    table = _table(obj)
    total = sum(table.values())
    read = {o["label"]: read_pie(render_svg(o["diagram"], option=True)) for o in options}
    assert all(set(shares) == set(table) for shares in read.values())

    def fits(shares: dict[str, float]) -> bool:
        return all(
            abs(shares[name] - float(Fraction(n, total))) < 1e-4 for name, n in table.items()
        )

    assert [label for label, shares in read.items() if fits(shares)] == [answer["correct"]]
    # every wrong pie is clearly wrong: some sector at least 25° off
    for label, shares in read.items():
        if label != answer["correct"]:
            off = max(abs(shares[name] - n / total) for name, n in table.items())
            assert off * 360 >= 25


CHECKS = {"chart_match_bar": check_bar, "chart_match_pie": check_pie}


@pytest.mark.parametrize("code", CHECKS)
def test_seed_sweep(code):
    for seed in SWEEP:
        CHECKS[code](generate(code, seed))


def test_the_readers_on_a_chart_known_by_hand():
    bar = {
        "type": "chart",
        "kind": "bar",
        "x_axis": {"title": "Day", "categories": ["Mon", "Tue", "Wed"]},
        "y_axis": {"title": "Books", "min": 0, "max": 50, "step": 10},
        "series": [{"name": "Books", "values": [30, 10, 40]}],
    }
    assert read_bars(render_svg(bar)) == pytest.approx({"Mon": 30, "Tue": 10, "Wed": 40})
    pie = {
        "type": "chart",
        "kind": "pie",
        "sectors": [
            {"label": "Bus", "value": 3, "show_value": False},
            {"label": "Car", "value": 1, "show_value": False},
        ],
    }
    assert read_pie(render_svg(pie)) == pytest.approx({"Bus": 0.75, "Car": 0.25})
