"""Independent correctness authority for the EXA-228 (W3b) Area & Perimeter blueprints.

The figures are drawn to scale (figure units are cm), so every answer is **measured off the
figure's coordinates**, never taken from the solver:

1. Every fact the text states is true of the figure ("∠ABC = 90°", "D is a point on BC",
   "DBC is a straight line", "AD is perpendicular to BC", "ABCD is a rectangle / square",
   "E is a point on DC", "PQRS is a square of side 11 cm", "AB = 9 cm"), and every length
   label printed on the figure is the measured length of its segment.
2. ``triangle_area``: the area of triangle ABC by the shoelace formula on its drawn corners.
   The slanted side's label is a whole number that is not the height (the trap is real).
3. ``shaded_area``: every shaded region is traced from the figure and measured by the shoelace
   formula; "the unshaded part" is the drawn rectangle less that.
4. ``rectangle_missing_side``: the asked side ("?") or the square's perimeter, measured, and
   the stated perimeter or area is the measured one ("has the same perimeter as the square").

A sentence this test does not recognise fails it, so new wording cannot slip past.
"""

from __future__ import annotations

import math
import re
from fractions import Fraction

import pytest
from exam_engine import canonical, generate

SEEDS = range(1, 301)
TOL = 1e-6


def _fig(obj: dict) -> tuple[str, dict, dict[str, tuple[float, float]]]:
    part = obj["question"]["parts"][0]
    fig = part["diagram"]
    return part["text"], fig, {p["id"]: (p["x"], p["y"]) for p in fig["points"]}


def _answer(obj: dict) -> int:
    answer = obj["question"]["parts"][0]["answer"]
    assert answer["type"] == "integer"
    return answer["value"]


def _shoelace(poly: list[tuple[float, float]]) -> float:
    pairs = zip(poly, poly[1:] + poly[:1], strict=True)
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairs)) / 2


def _dist(pts: dict, a: str, b: str) -> float:
    return math.dist(pts[a], pts[b])


def _right(pts: dict, a: str, o: str, b: str) -> bool:
    (ax, ay), (ox, oy), (bx, by) = pts[a], pts[o], pts[b]
    return abs((ax - ox) * (bx - ox) + (ay - oy) * (by - oy)) < TOL


def _between(pts: dict, a: str, p: str, b: str) -> bool:
    return abs(_dist(pts, a, p) + _dist(pts, p, b) - _dist(pts, a, b)) < TOL


def _labels_measure(fig: dict, pts: dict) -> dict[str, float]:
    """Every numeric label is its segment's measured length; returns them by segment name."""
    out = {}
    for seg in fig["segments"]:
        label = seg.get("label")
        if label is None or label == "?":
            continue
        m = re.fullmatch(r"(\d+) cm", label)
        assert m, label
        length = _dist(pts, seg["from"], seg["to"])
        assert abs(length - int(m[1])) < TOL, (seg, length)
        out[seg["from"] + seg["to"]] = length
        out[seg["to"] + seg["from"]] = length
    return out


def _check_lengths(text: str, pts: dict) -> str:
    """Each "XY = n cm" the text states is the measured XY; returns the text without them."""
    for m in re.finditer(r"\b([A-Z])([A-Z]) = (\d+) cm", text):
        assert abs(_dist(pts, m[1], m[2]) - int(m[3])) < TOL, m[0]
    return re.sub(r"\b[A-Z]{2} = \d+ cm", "", text)


def _only_joins(rest: str) -> bool:
    """Nothing left but the commas, full stops and "and"s between the facts checked."""
    return re.fullmatch(r"(?:[\s,.]|\band\b)*", rest) is not None


def _rectangle(pts: dict, names: str) -> bool:
    a, b, c, d = names
    return all(_right(pts, *t) for t in ((d, a, b), (a, b, c), (b, c, d), (c, d, a)))


# --------------------------------------------------------------------------- triangle area


@pytest.mark.parametrize("seed", SEEDS)
def test_triangle_area_is_the_drawn_triangles_area(seed):
    obj = generate("triangle_area", seed)
    canonical.load(obj)
    text, fig, pts = _fig(obj)
    labels = _labels_measure(fig, pts)
    rest = _check_lengths(text, pts)
    assert rest.endswith("Find the area of triangle ABC."), text
    rest = rest[: -len("Find the area of triangle ABC.")]
    if m := re.match(r"In triangle ABC, ∠A(B|C)(C|B) = 90°", rest):
        at, far = m[1], m[2]
        assert {at, far} == {"B", "C"}
        assert _right(pts, "A", at, far)
        assert _only_joins(rest[m.end() :]), rest
        height, slant = labels["A" + at], labels["A" + far]
    else:
        acute = "D is a point on BC and AD is perpendicular to BC" in rest
        fact = (
            "D is a point on BC and AD is perpendicular to BC"
            if acute
            else "DBC is a straight line and AD is perpendicular to DC"
        )
        if acute:
            assert _between(pts, "B", "D", "C")
        else:
            assert _between(pts, "D", "B", "C")  # the height falls outside the triangle
        assert _right(pts, "A", "D", "C" if acute else "B")
        assert _only_joins(rest.replace(f"In the figure, {fact}", "")), rest
        height, slant = labels["AD"], labels["AB"]
    measured = _shoelace([pts["A"], pts["B"], pts["C"]])
    assert abs(measured - _answer(obj)) < TOL, (text, measured)
    assert abs(measured - labels["BC"] * height / 2) < TOL
    assert slant > height  # the slanted side is longer than the height: a real trap
    assert obj["question"]["parts"][0]["answer"]["unit"] == "cm^2"


# --------------------------------------------------------------------------- shaded area

SHADED_HEAD = re.compile(
    r"ABCD is (?:a rectangle|a square of side (\d+) cm)\. E is a point on DC and F is a point "
    r"on BC\. (.*)\. Find the area of (the shaded triangle AEF|the unshaded part of the figure)\."
)


@pytest.mark.parametrize("seed", SEEDS)
def test_shaded_area_is_the_traced_shaded_region(seed):
    obj = generate("shaded_area", seed)
    canonical.load(obj)
    text, fig, pts = _fig(obj)
    _labels_measure(fig, pts)
    m = SHADED_HEAD.fullmatch(text)
    assert m, text
    assert _rectangle(pts, "ABCD")
    if m[1]:  # a square of side n
        sides = {round(_dist(pts, *s), 9) for s in ("AB", "BC", "CD", "DA")}
        assert sides == {int(m[1])}
    assert _between(pts, "D", "E", "C") and _between(pts, "B", "F", "C")
    assert _only_joins(_check_lengths(m[2], pts)), text
    shaded = sum(_shoelace([pts[p] for p in r["boundary"]]) for r in fig["shaded"])
    whole = _shoelace([pts[p] for p in "ABCD"])
    if m[3] == "the shaded triangle AEF":
        assert [r["boundary"] for r in fig["shaded"]] == [["A", "E", "F"]]
        measured = shaded
    else:
        assert len(fig["shaded"]) == 2
        measured = whole - shaded
    assert abs(measured - _answer(obj)) < TOL, (text, measured)


# --------------------------------------------------------------------------- missing side


def _perimeter(pts: dict, names: str) -> float:
    return sum(_dist(pts, names[i], names[(i + 1) % 4]) for i in range(4))


@pytest.mark.parametrize("seed", SEEDS)
def test_missing_side_is_measured_off_the_figure(seed):
    obj = generate("rectangle_missing_side", seed)
    canonical.load(obj)
    text, fig, pts = _fig(obj)
    _labels_measure(fig, pts)
    ans = Fraction(_answer(obj))
    asked = [s for s in fig["segments"] if s.get("label") == "?"]
    if m := re.fullmatch(
        r"ABCD is a rectangle\. Its perimeter is (\d+) cm and AB = (\d+) cm\. Find BC\.", text
    ):
        assert _rectangle(pts, "ABCD") and abs(_perimeter(pts, "ABCD") - int(m[1])) < TOL
        _check_lengths(text, pts)
        assert [(s["from"], s["to"]) for s in asked] == [("B", "C")]
        assert abs(_dist(pts, "B", "C") - ans) < TOL
    elif m := re.fullmatch(
        r"ABCD is a square\. Its area is (\d+) cm²\. Find its perimeter\.", text
    ):
        assert (
            _rectangle(pts, "ABCD") and abs(_shoelace([pts[p] for p in "ABCD"]) - int(m[1])) < TOL
        )
        assert abs(_dist(pts, "A", "B") - _dist(pts, "B", "C")) < TOL
        assert abs(_perimeter(pts, "ABCD") - ans) < TOL
    elif m := re.fullmatch(
        r"Rectangle ABCD is made up of (two|three|four) identical squares\. The area of each "
        r"square is (\d+) cm²\. Find the perimeter of ABCD\.",
        text,
    ):
        k = {"two": 2, "three": 3, "four": 4}[m[1]]
        assert _rectangle(pts, "ABCD")
        # the dividing lines cut ABCD into k squares, each of the stated area
        xs = sorted({pts["A"][0], pts["B"][0]} | {p[0] for n, p in pts.items() if n[0] == "T"})
        assert len(xs) == k + 1
        side = _dist(pts, "B", "C")
        assert all(abs((x2 - x1) - side) < TOL for x1, x2 in zip(xs, xs[1:], strict=False))
        assert abs(side * side - int(m[2])) < TOL
        assert abs(_perimeter(pts, "ABCD") - ans) < TOL
    elif m := re.fullmatch(
        r"PQRS is a square of side (\d+) cm\. Rectangle ABCD has the same area as the square, "
        r"and AB = (\d+) cm\. Find the perimeter of ABCD\.",
        text,
    ):
        assert _rectangle(pts, "PQRS") and _rectangle(pts, "ABCD")
        _check_lengths(text, pts)
        assert {round(_dist(pts, *s), 9) for s in ("PQ", "QR", "RS", "SP")} == {int(m[1])}
        area = _shoelace([pts[p] for p in "PQRS"])
        assert abs(_shoelace([pts[p] for p in "ABCD"]) - area) < TOL
        assert abs(_perimeter(pts, "ABCD") - ans) < TOL
    elif m := re.fullmatch(
        r"PQRS is a square of side (\d+) cm\. Rectangle ABCD has the same perimeter as the "
        r"square, and AB = (\d+) cm\. Find BC\.",
        text,
    ):
        assert _rectangle(pts, "PQRS") and _rectangle(pts, "ABCD")
        assert {round(_dist(pts, *s), 9) for s in ("PQ", "QR", "RS", "SP")} == {int(m[1])}
        assert abs(_perimeter(pts, "PQRS") - _perimeter(pts, "ABCD")) < TOL
        _check_lengths(text, pts)
        assert [(s["from"], s["to"]) for s in asked] == [("B", "C")]
        assert abs(_dist(pts, "B", "C") - ans) < TOL
    else:
        m = re.fullmatch(
            r"Rectangle ABCD is (\d+) cm long and (\d+) cm wide\. Square PQRS has the same area "
            r"as the rectangle\. Find the perimeter of the square\.",
            text,
        )
        assert m, text
        assert _rectangle(pts, "PQRS") and _rectangle(pts, "ABCD")
        assert abs(_dist(pts, "A", "B") - int(m[1])) < TOL
        assert abs(_dist(pts, "B", "C") - int(m[2])) < TOL
        area = _shoelace([pts[p] for p in "ABCD"])
        assert abs(_shoelace([pts[p] for p in "PQRS"]) - area) < TOL
        assert abs(_dist(pts, "P", "Q") - _dist(pts, "Q", "R")) < TOL
        assert abs(_perimeter(pts, "PQRS") - ans) < TOL
    assert obj["question"]["parts"][0]["answer"]["unit"] == "cm"
