"""Independent correctness authority for ``bar_graph_compare`` and ``table_complete``
(EXA-228).

* bar_graph_compare — the bars are read back out of the **drawn SVG**, never the spec or the
  solver's params: each value label on the left is paired with its gridline (the pixel scale),
  each bar's top must sit exactly on a gridline, and each category label under the axis names
  the bar above it. The question's bars are found by name; the answer must be their total,
  the tallest less the shortest, or the named bar's share of all the bars (as a fraction in
  lowest terms, or a whole percentage).
* table_complete    — reads the **printed table**: the "?" cell is filled with the number that
  makes its row add up to the Total column (or its column add up to the Total row), found by
  trying every whole number; the question must name the "?" cell's row and column.

Seed sweeps run the real pipeline.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from fractions import Fraction
from math import gcd

from exam_engine import generate
from exam_engine.diagram import render_svg
from invariants import single_part_answer

SWEEP = range(1, 301)
_NS = "{http://www.w3.org/2000/svg}"
_FULL = {
    "Monday": "Mon",
    "Tuesday": "Tue",
    "Wednesday": "Wed",
    "Thursday": "Thu",
    "Friday": "Fri",
    "Saturday": "Sat",
    "July": "Jul",
    "August": "Aug",
    "September": "Sep",
    "October": "Oct",
    "November": "Nov",
    "December": "Dec",
    "apples": "Apple",
    "pears": "Pear",
    "mangoes": "Mango",
    "kiwis": "Kiwi",
}


def read_bars(svg: str) -> dict[str, int]:
    """Category label -> the value of the bar drawn above it."""
    root = ET.fromstring(svg)
    grid = [float(e.get("y1")) for e in root.iter(f"{_NS}line") if e.get("y1") == e.get("y2")]
    ticks: dict[float, int] = {}
    labels: list[tuple[str, float, float]] = []
    for t in root.iter(f"{_NS}text"):
        if t.get("x") is None:  # the rotated axis title
            continue
        x, y, text = float(t.get("x")), float(t.get("y")), (t.text or "").strip()
        if t.get("text-anchor") == "end":  # a value label, beside its gridline
            near = min(grid, key=lambda g: abs(g - y))
            assert abs(near - y) < 8
            ticks[near] = int(text)
        else:
            labels.append((text, x, y))
    row = min(y for _, _, y in labels)  # category labels sit just under the axis
    cats = {text: x for text, x, y in labels if y == row}
    out: dict[str, int] = {}
    for rect in root.iter(f"{_NS}rect"):
        x, top, w = (float(rect.get(k)) for k in ("x", "y", "width"))
        base = top + float(rect.get("height"))
        assert ticks.get(min(ticks, key=lambda g: abs(g - base))) == 0  # bars stand on 0
        on = [v for g, v in ticks.items() if abs(g - top) < 0.5]
        assert len(on) == 1, "a bar top between gridlines"
        (name,) = [c for c, cx in cats.items() if x < cx < x + w]
        out[name] = on[0]
    assert set(out) == set(cats)
    return out


def _bars_named(text: str, bars: dict[str, int]) -> list[str]:
    """The categories a question names, as printed under the axis."""
    found = []
    for word in re.findall(r"[A-Za-z]+", text.split("?")[0].split(". ", 1)[1]):
        cat = _FULL.get(word, word)
        if cat in bars and cat not in found:
            found.append(cat)
    return found


def check_bar(obj: dict) -> None:
    part = obj["question"]["parts"][0]
    text = part["text"]
    bars = read_bars(render_svg(part["diagram"]))
    assert 4 <= len(bars) <= 6 and len(set(bars.values())) == len(bars), bars
    answer = single_part_answer(obj)
    named = _bars_named(text, bars)
    if "difference between" in text:
        assert named == [], text
        assert answer["value"] == max(bars.values()) - min(bars.values()), (text, bars)
    elif "altogether" in text or "total amount" in text:
        assert 2 <= len(named) <= 3, text
        assert answer["value"] == sum(bars[c] for c in named), (text, bars)
    else:
        (cat,) = named
        share = Fraction(bars[cat], sum(bars.values()))
        if "What fraction" in text:
            assert answer["type"] == "fraction", text
            n, d = answer["numerator"], answer["denominator"]
            assert gcd(n, d) == 1 and n * sum(bars.values()) == bars[cat] * d, (text, bars)
        else:
            assert "What percentage" in text, text
            assert answer == {"type": "integer", "value": 100 * share, "unit": "%"}, text
        return
    unit = "mm" if "rainfall" in text else ""
    assert answer["type"] == "integer" and answer["unit"] == unit, text


def test_bar_graph_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("bar_graph_compare", seed)
        check_bar(obj)
        seen.add((obj["parameters"]["context"], obj["parameters"]["ask"]))
    assert len(seen) == 14  # every ask in every context that takes it


# --------------------------------------------------------------------------- table


def check_table(obj: dict) -> None:
    text = obj["question"]["parts"][0]["text"]
    table = obj["question"]["table"]
    headers, rows = table["headers"], table["rows"]
    (where,) = [(i, j) for i, row in enumerate(rows) for j, cell in enumerate(row) if cell == "?"]
    r, c = where
    assert c >= 1, "the row labels are never missing"

    def filled(x: int) -> list[list]:
        return [
            [x if (i, j) == where else cell for j, cell in enumerate(row)]
            for i, row in enumerate(rows)
        ]

    def adds_up(grid: list[list]) -> bool:
        if headers[-1] == "Total":  # each row's two counts add up to its Total
            return all(row[1] + row[2] == row[3] for row in grid)
        assert rows[-1][0] == "Total"  # each column's four counts add up to the Total row
        return all(sum(row[j] for row in grid[:-1]) == grid[-1][j] for j in (1, 2))

    found = [x for x in range(1, 2000) if adds_up(filled(x))]
    assert len(found) == 1, (text, rows)
    assert single_part_answer(obj) == {"type": "integer", "value": found[0], "unit": ""}, text
    # the question asks for the "?" cell: its row (unless a total row) and its column
    label = rows[r][0]
    if label != "Total":
        assert re.search(rf"\b{re.escape(label)}(?: altogether)?\?", text), (text, label)
    header = headers[c]
    if header != "Total":
        assert f"How many {header.lower()}" in text, (text, header)
    else:
        assert "altogether" in text, text


def test_table_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("table_complete", seed)
        check_table(obj)
        p = obj["parameters"]
        seen.add((p["context"], p["layout"], p["missing"][1] == 2 or p["missing"][0] == 4))
    assert len(seen) == 12  # every context, layout, and a total or a count missing
