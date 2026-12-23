"""Independent correctness authority for the EXA-220 one-mark angle blueprints.

These figures are drawn to scale, so the answer can be read off the drawing. Each check
works only from the **printed question text** and the **figure's point coordinates**, never
from the solver's formulas:

1. Every fact the text states is true of the figure: "∠AOC is a right angle", "ABCD is a
   rectangle" (four right angles), "E is a point on DC", "ABCD is a parallelogram" (opposite
   sides parallel), "a rhombus" (and four equal sides), "a trapezium with AB parallel to DC"
   (and AD not parallel to BC), "∠AOB = 62°" (the angle measured at O is 62°).
2. Every angle mark on the figure measures what it says, and a given angle's value prints
   inside that angle on the drawing (read off the SVG).
3. The angle the question asks for ("Find ∠BOC"), measured off the figure, is the answer.

A sentence this test does not recognise fails it, so new wording cannot slip past. The
sweeps cover every parameter value the samplers can draw, and seeds through the real
pipeline.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

import pytest
from exam_engine import generate
from exam_engine.diagram import render_svg
from strategies import build_object

TOL = 0.02  # degrees; coordinates are stored to 4 decimal places


def _coords(fig: dict) -> dict[str, tuple[float, float]]:
    return {p["id"]: (p["x"], -p["y"]) for p in fig["points"]}


def _angle(pts: dict, a: str, o: str, b: str) -> float:
    (ax, ay), (ox, oy), (bx, by) = pts[a], pts[o], pts[b]
    u, v = (ax - ox, ay - oy), (bx - ox, by - oy)
    cos = (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def _parallel(pts: dict, a: str, b: str, c: str, d: str) -> bool:
    u = (pts[b][0] - pts[a][0], pts[b][1] - pts[a][1])
    v = (pts[d][0] - pts[c][0], pts[d][1] - pts[c][1])
    return abs(u[0] * v[1] - u[1] * v[0]) / (math.hypot(*u) * math.hypot(*v)) < 1e-4


def _between(pts: dict, a: str, p: str, b: str) -> bool:
    d = math.dist
    return abs(d(pts[a], pts[p]) + d(pts[p], pts[b]) - d(pts[a], pts[b])) < 1e-3


def _right(pts: dict, a: str, o: str, b: str) -> bool:
    return abs(_angle(pts, a, o, b) - 90) < TOL


def _check_facts(text: str, pts: dict) -> str:
    """Assert each stated fact; return what is left (must be the question alone)."""
    rest = text
    for m in re.finditer(r"∠([A-Z])([A-Z])([A-Z]) is a right angle", text):
        assert _right(pts, *m.groups()), m[0]
        rest = rest.replace(m[0], "")
    m = re.search(r"ABCD is a rectangle", text)
    if m:
        for corner in ("DAB", "ABC", "BCD", "CDA"):
            assert _right(pts, *corner), corner
        rest = rest.replace(m[0], "")
    for m in re.finditer(r"([A-Z]) is a point on ([A-Z])([A-Z])", text):
        assert _between(pts, m[2], m[1], m[3]), m[0]
        rest = rest.replace(m[0], "")
    m = re.search(r"ABCD is a (parallelogram|rhombus)", text)
    if m:
        assert _parallel(pts, "A", "B", "D", "C") and _parallel(pts, "A", "D", "B", "C"), m[0]
        if m[1] == "rhombus":
            sides = [math.dist(pts[p], pts[q]) for p, q in ("AB", "BC", "CD", "DA")]
            assert max(sides) - min(sides) < 1e-3, sides
        rest = rest.replace(m[0], "")
    m = re.search(r"ABCD is a trapezium with AB parallel to DC", text)
    if m:
        assert _parallel(pts, "A", "B", "D", "C") and not _parallel(pts, "A", "D", "B", "C")
        rest = rest.replace(m[0], "")
    for m in re.finditer(r"∠([A-Z])([A-Z])([A-Z]) = (\d+)°", text):
        assert abs(_angle(pts, m[1], m[2], m[3]) - int(m[4])) < TOL, m[0]
        rest = rest.replace(m[0], "")
    return rest


_NS = "{http://www.w3.org/2000/svg}"


def _labels_inside(fig: dict) -> None:
    """Each given angle's printed value sits inside its own angle on the drawing: read the
    drawn segments (in the spec's order) for where each point is drawn, and the value's text
    position, and check its direction from the vertex lies between the angle's two arms."""
    root = ET.fromstring(render_svg(fig))
    # the figure's segments (stroke 2), not the equal-side ticks drawn across them
    lines = [e for e in root.iter(f"{_NS}line") if e.get("stroke-width") == "2"]
    drawn: dict[str, tuple[float, float]] = {}
    for seg, e in zip(fig["segments"], lines, strict=False):
        drawn[seg["from"]] = (float(e.get("x1")), float(e.get("y1")))
        drawn[seg["to"]] = (float(e.get("x2")), float(e.get("y2")))
    texts = {(t.text or "").strip(): t for t in root.iter(f"{_NS}text")}
    for mark in fig["angles"]:
        if mark.get("right") or mark.get("unknown"):
            continue
        t = texts[f"{mark['value_deg']}°"]
        lx, ly = float(t.get("x")), float(t.get("y")) - 4  # the text's middle, not its baseline
        (vx, vy), (ax, ay), (bx, by) = (drawn[mark[k]] for k in ("at", "from", "to"))

        def bearing(x: float, y: float, vx: float = vx, vy: float = vy) -> float:
            return math.atan2(vy - y, x - vx)  # y up

        a, b, label = bearing(ax, ay), bearing(bx, by), bearing(lx, ly)
        span = (b - a) % (2 * math.pi)
        if span > math.pi:  # sweep the short way round
            a, span = b, 2 * math.pi - span
        assert 0 < (label - a) % (2 * math.pi) < span, (mark, (lx, ly))


def check(obj: dict) -> None:
    part = obj["question"]["parts"][0]
    text, fig = part["text"], part["diagram"]
    pts = _coords(fig)
    m = re.search(r"Find ∠([A-Z])([A-Z])([A-Z])\.$", text)
    assert m, text
    rest = _check_facts(text[: m.start()], pts)
    assert re.fullmatch(r"(In the figure, )?[\s.,and]*", rest), (text, rest)
    asked = _angle(pts, m[1], m[2], m[3])
    answer = part["answer"]
    assert answer["type"] == "integer" and answer["unit"] == "degrees"
    assert abs(asked - answer["value"]) < TOL, (text, asked)
    _labels_inside(fig)
    for mark in fig["angles"]:  # every mark measures what it says
        measured = _angle(pts, mark["from"], mark["at"], mark["to"])
        if mark.get("right"):
            assert abs(measured - 90) < TOL
        else:
            assert abs(measured - mark["value_deg"]) < TOL, mark


@pytest.mark.parametrize("template", ["right_angle", "rectangle"])
def test_right_every_angle(template):
    lo, hi = (20, 75) if template == "right_angle" else (25, 70)
    for a in range(lo, hi + 1):
        if a == 45:
            continue
        given = "A-O-B" if template == "right_angle" else "A-B-E"
        params = {"template": template, "a": a, "angles": {given: a}}
        check(build_object("geometry_angle_right", params))


@pytest.mark.parametrize(
    ("shape", "ask"),
    [
        ("parallelogram", "adjacent"),
        ("parallelogram", "opposite"),
        ("rhombus", "adjacent"),
        ("rhombus", "opposite"),
        ("trapezium", "adjacent"),
    ],
)
def test_quadrilateral_every_angle(shape, ask):
    for a in range(50, 131):
        if abs(a - 90) < 12 or (ask == "opposite" and a > 90):
            continue
        params = {"shape": shape, "ask": ask, "a": a, "angles": {"B-A-D": a}}
        check(build_object("geometry_angle_quadrilateral", params))


@pytest.mark.parametrize("code", ["geometry_angle_right", "geometry_angle_quadrilateral"])
def test_seed_sweep(code):
    for seed in range(1, 301):
        check(generate(code, seed))
