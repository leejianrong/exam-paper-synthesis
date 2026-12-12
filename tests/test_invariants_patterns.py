"""Independent correctness authority for the growing-pattern blueprints (EXA-194).

Each check counts what the *drawn SVG* shows (the sticks or lines, dots, grey and white tiles in
each ``<g data-figure>``), never the solver's rule, and re-derives every answer two other ways:

* by building the figures here, with this file's own constructions (a zigzag of points for the
  triangles, the cells on a rectangle's rim for a tile border), and counting them; the built
  Figures 1 to 3 (or 4) must match the drawing, then Figure ``k`` is built and counted;
* by reading the pattern off the drawing: the drawn figures must grow by the same number each
  time, and Figure ``k`` is the first drawn count plus ``k − 1`` of those steps.

"Which figure has N" is found by building Figure 1, 2, 3, ... until one has exactly ``N``. The
numbers asked about are read from the printed question text. Seeds run the real pipeline;
Hypothesis draws params over every family and figure in range via :func:`strategies.build_object`.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable

import pytest
from exam_engine import canonical, generate
from exam_engine.diagram import render_svg
from hypothesis import given
from hypothesis import strategies as st
from strategies import build_object

SWEEP = range(1, 201)
_NS = "{http://www.w3.org/2000/svg}"
Seg = frozenset  # an undirected segment: the set of its two end points


# --------------------------------------------------------------------------- reading the SVG


def read_figures(svg: str) -> list[dict]:
    """Per drawn figure, in order: its label and how many lines, dots, grey and white tiles."""
    root = ET.fromstring(svg)
    labels = [t.text for t in root.iter(f"{_NS}text") if (t.text or "").startswith("Figure")]
    out = []
    for g in root.iter(f"{_NS}g"):
        lines = [
            tuple(float(e.get(k)) for k in ("x1", "y1", "x2", "y2")) for e in g.iter(f"{_NS}line")
        ]
        ends = {
            Seg({(round(a, 1), round(b, 1)), (round(c, 1), round(d, 1))}) for a, b, c, d in lines
        }
        assert len(ends) == len(lines), "two sticks drawn on top of each other"
        lengths = [math.hypot(c - a, d - b) for a, b, c, d in lines]
        assert not lengths or max(lengths) - min(lengths) < 0.05, "sticks of different lengths"
        rects = [
            (float(e.get("x")), float(e.get("y")), e.get("fill")) for e in g.iter(f"{_NS}rect")
        ]
        assert len({r[:2] for r in rects}) == len(rects), "two tiles drawn on top of each other"
        dots = {(c.get("cx"), c.get("cy")) for c in g.iter(f"{_NS}circle")}
        out.append(
            {
                "lines": len(lines),
                "dots": len(dots),
                "grey": sum(f != "#ffffff" for *_, f in rects),
                "white": sum(f == "#ffffff" for *_, f in rects),
            }
        )
    assert labels == [f"Figure {k}" for k in range(1, len(out) + 1)]
    return out


# --------------------------------------------------------------------------- building here


def _square_row_segments(cells: list[tuple[int, int]]) -> set:
    segs = set()
    for c, r in cells:
        corners = [(c, r), (c + 1, r), (c + 1, r + 1), (c, r + 1)]
        segs |= {Seg({corners[i], corners[(i + 1) % 4]}) for i in range(4)}
    return segs


def _zigzag(k: int) -> set:
    """``k`` triangles: consecutive triples of a zigzag of points, all three sides each."""
    pts = [(j, 0 if j % 2 else 1) for j in range(k + 2)]
    return {Seg({p, q}) for i in range(k) for p in pts[i : i + 3] for q in pts[i : i + 3] if p != q}


def _rim(w: int, h: int) -> tuple[set, set]:
    """(cells on the rim, cells inside) of a ``w`` by ``h`` rectangle of tiles."""
    cells = {(c, r) for c in range(w) for r in range(h)}
    inside = {(c, r) for c, r in cells if 0 < c < w - 1 and 0 < r < h - 1}
    return cells - inside, inside


def _sticks(segs: set) -> dict:
    return {"lines": len(segs), "dots": 0, "grey": 0, "white": 0}


def _dotted(segs: set) -> dict:
    return {"lines": len(segs), "dots": len(set().union(*segs)), "grey": 0, "white": 0}


def _tiles(grey: set, white: set | None = None) -> dict:
    return {"lines": 0, "dots": 0, "grey": len(grey), "white": len(white or ())}


BUILD: dict[str, Callable[[int], dict]] = {
    "squares": lambda k: _sticks(_square_row_segments([(c, 0) for c in range(k)])),
    "triangles": lambda k: _sticks(_zigzag(k)),
    "double_squares": lambda k: _sticks(
        _square_row_segments([(c, r) for c in range(k) for r in (0, 1)])
    ),
    "square_dots": lambda k: _dotted(_square_row_segments([(c, 0) for c in range(k)])),
    "double_square_dots": lambda k: _dotted(
        _square_row_segments([(c, r) for c in range(k) for r in (0, 1)])
    ),
    "l_tiles": lambda k: _tiles({(0, r) for r in range(k + 1)} | {(c, k) for c in range(k + 1)}),
    "cross_tiles": lambda k: _tiles(
        {(d, 0) for d in range(-k, k + 1)} | {(0, d) for d in range(-k, k + 1)}
    ),
    "border_row": lambda k: _tiles(*_rim(k + 2, 3)),
    "border_square": lambda k: _tiles(*_rim(k + 2, k + 2)),
}


def _measure(text: str) -> str:
    """Which count a question asks for, from its wording."""
    if "grey tiles" in text:
        return "grey"
    if "white tiles" in text:
        return "white"
    if "tiles" in text:
        return "tiles"
    if "dots" in text:
        return "dots"
    assert "sticks" in text, text
    return "lines"


def _count(fig: dict, what: str) -> int:
    return fig["grey"] + fig["white"] if what == "tiles" else fig[what]


def _first_with(build: Callable[[int], dict], what: str, total: int) -> int:
    """Build Figure 1, 2, 3, ... until one has exactly ``total``; return its number."""
    k = 1
    while _count(build(k), what) < total:
        k += 1
    assert _count(build(k), what) == total, f"no figure has exactly {total}"
    return k


def _check_drawing(obj: dict, what: str) -> tuple[Callable[[int], dict], list[int]]:
    """The drawn figures are this file's Figures 1..s, and grow by the same number each time.
    Returns the builder and the drawn counts."""
    canonical.load(obj)
    q = obj["question"]
    spec = q.get("diagram") or q["parts"][0]["diagram"]
    drawn = read_figures(render_svg(spec))
    assert 3 <= len(drawn) <= 4
    build = BUILD[obj["parameters"]["family"]]
    for k, fig in enumerate(drawn, 1):
        assert fig == build(k), (k, fig, build(k))
    counts = [_count(f, what) for f in drawn]
    steps = {b - a for a, b in zip(counts, counts[1:], strict=False)}
    assert len(steps) == 1 and min(steps) > 0, counts
    return build, counts


def _extrapolate(counts: list[int], k: int) -> int:
    return counts[0] + (k - 1) * (counts[1] - counts[0])


def _figure_asked(text: str) -> int:
    return int(re.search(r"Figure (\d+)\?", text).group(1))


# --------------------------------------------------------------------------- single part


def check_count(obj: dict) -> None:
    (part,) = obj["question"]["parts"]
    what = _measure(part["text"])
    build, counts = _check_drawing(obj, what)
    k = _figure_asked(part["text"])
    assert k > len(counts), "the figure asked about is not one of those drawn"
    want = _count(build(k), what)
    assert part["answer"] == {"type": "integer", "value": want}
    assert want == _extrapolate(counts, k)


def check_reverse(obj: dict) -> None:
    (part,) = obj["question"]["parts"]
    what = _measure(part["text"])
    build, counts = _check_drawing(obj, what)
    total = int(re.search(r"(\d+) (?:grey tiles|tiles|sticks|dots)\.", part["text"]).group(1))
    k = _first_with(build, what, total)
    assert part["answer"] == {"type": "integer", "value": k}
    assert _extrapolate(counts, k) == total
    assert k > len(counts)


@pytest.mark.parametrize("seed", SWEEP)
def test_pattern_figure(seed):
    obj = generate("pattern_figure", seed)
    assert obj["question"]["total_marks"] == 1
    check_count(obj)
    assert _figure_asked(obj["question"]["parts"][0]["text"]) <= 7


@pytest.mark.parametrize("seed", SWEEP)
def test_pattern_general(seed):
    obj = generate("pattern_general", seed)
    assert obj["question"]["total_marks"] == 2
    check_count(obj)
    assert _figure_asked(obj["question"]["parts"][0]["text"]) >= 15


@pytest.mark.parametrize("seed", SWEEP)
def test_pattern_reverse(seed):
    obj = generate("pattern_reverse", seed)
    assert obj["question"]["total_marks"] == 2
    check_reverse(obj)


_FAMILY = st.sampled_from(sorted(BUILD))
_NAME = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=1, max_size=6)


@st.composite
def single_params(draw, lo: int, hi: int) -> dict:
    family = draw(_FAMILY)
    big = family in ("cross_tiles", "border_square")
    shown = 3 if big else draw(st.sampled_from([3, 4]))
    return {
        "name": draw(_NAME),
        "family": family,
        "shown": shown,
        "n": draw(st.integers(max(lo, shown + 1), min(hi, 40) if big else hi)),
    }


@given(params=single_params(4, 7))
def test_pattern_figure_over_the_parameter_space(params):
    check_count(build_object("pattern_figure", params))


@given(params=single_params(15, 60))
def test_pattern_general_over_the_parameter_space(params):
    check_count(build_object("pattern_general", params))


@given(params=single_params(12, 60))
def test_pattern_reverse_over_the_parameter_space(params):
    check_reverse(build_object("pattern_reverse", params))


# --------------------------------------------------------------------------- structured


def check_structured(obj: dict) -> None:
    a, b, c = obj["question"]["parts"]
    assert [p["marks"] for p in (a, b, c)] == [1, 1, 2]
    what = _measure(b["text"])
    build, counts = _check_drawing(obj, what)
    assert len(counts) == 3
    table = obj["question"]["table"]
    assert table["headers"] == ["Figure number", 1, 2, 3, 4]
    (row,) = table["rows"]
    assert row[1:4] == counts, "the table disagrees with the drawing"
    assert row[4] == {"answer_for": "a"}
    # (a) the next figure, (b) a far one, (c) which figure has the printed number
    assert a["answer"]["value"] == _count(build(4), what) == _extrapolate(counts, 4)
    k = _figure_asked(b["text"])
    assert b["answer"]["value"] == _count(build(k), what) == _extrapolate(counts, k)
    total = int(re.search(r"(\d+) (?:sticks|dots)\.", c["text"]).group(1))
    assert c["answer"]["value"] == _first_with(build, what, total)
    assert c["answer"]["value"] != k  # (c) is not answered by (b)


def check_tiles_structured(obj: dict) -> None:
    a, b = obj["question"]["parts"]
    assert [p["marks"] for p in (a, b)] == [2, 2]
    build, counts = _check_drawing(obj, "grey")
    k = _figure_asked(a["text"])
    assert a["answer"]["value"] == _count(build(k), "grey") == _extrapolate(counts, k)
    grey = int(re.search(r"has (\d+) grey tiles", b["text"]).group(1))
    figure = _first_with(build, "grey", grey)
    assert b["answer"]["value"] == build(figure)["white"]


@pytest.mark.parametrize("seed", SWEEP)
def test_pattern_structured(seed):
    check_structured(generate("pattern_structured", seed))


@pytest.mark.parametrize("seed", SWEEP)
def test_pattern_tiles_structured(seed):
    check_tiles_structured(generate("pattern_tiles_structured", seed))


@st.composite
def structured_params(draw) -> dict:
    n = draw(st.integers(20, 100))
    m = draw(st.integers(15, 80).filter(lambda v: v != n))
    family = draw(
        st.sampled_from(
            ["squares", "triangles", "double_squares", "square_dots", "double_square_dots"]
        )
    )
    return {"name": draw(_NAME), "family": family, "n": n, "m": m}


@given(params=structured_params())
def test_pattern_structured_over_the_parameter_space(params):
    check_structured(build_object("pattern_structured", params))


@st.composite
def tiles_params(draw) -> dict:
    family = draw(st.sampled_from(["border_row", "border_square"]))
    big = family == "border_square"
    n = draw(st.integers(10, 40 if big else 100))
    m = draw(st.integers(8, 30).filter(lambda v: v != n))
    shown = 3 if big else draw(st.sampled_from([3, 4]))
    return {"name": draw(_NAME), "family": family, "shown": shown, "n": n, "m": m}


@given(params=tiles_params())
def test_pattern_tiles_structured_over_the_parameter_space(params):
    check_tiles_structured(build_object("pattern_tiles_structured", params))


def test_every_family_is_drawn_and_checked():
    seen = {generate(c, s)["parameters"]["family"] for c in ("pattern_figure",) for s in SWEEP}
    assert seen == set(BUILD)
