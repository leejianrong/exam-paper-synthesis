"""EXA-194 — the ``pattern`` diagram (schema 1.18.0): the first figures of a growing pattern.

Real P5/P6 papers draw Figures 1 to 3 (or 4) of a pattern side by side, each labelled below,
and ask about Figure 50 or which figure uses 151 sticks. The spec lists what each figure is
made of, in lattice units, so the picture and the question's numbers come from one place.

* ``lattice: "square"``   — point ``(x, y)`` is ``x`` units right and ``y`` units down. A
  tile ``(col, row)`` is the unit square whose top-left corner is ``(col, row)``.
* ``lattice: "triangle"`` — for equilateral triangles: ``x`` counts half sides and ``y`` rows of
  triangle height, so a rod joins ``(x, y)`` to ``(x ± 2, y)`` or ``(x ± 1, y ± 1)``.

Each figure has ``rods`` (``[x1, y1, x2, y2]``, one unit long: sticks, or lines between dots),
``dots`` (``[x, y]``) and ``tiles`` (square lattice only, grey when ``shaded``). ``rod_style``
draws rods as ``stick`` (thick matchsticks with a gap at each end, so each one can be counted)
or ``line`` (thin lines joining dots).

* :func:`check_pattern_consistency` — spec-only invariants (run by the load gate).
* :func:`render_pattern_svg` — deterministic, Inter only, the print palette; figures sit on
  one base line with their labels placed below by :mod:`label_layout`. Each figure is a
  ``<g data-figure="k">`` so a test can count what one figure is drawn with.

No FastAPI/Pydantic (ADR-0016) and no import of ``diagram``.
"""

from __future__ import annotations

import math

from exam_engine import palette

from .label_layout import Layout

_INK = palette.INK
MAX_COORD = 24  # lattice units, either axis
_FONT = 13
_PAD = 10.0
_GAP = 34.0  # px between two figures' columns
_MAX_W = 600.0  # px: the strip fits a printed column
_UNIT_MAX = {"square": 24.0, "triangle": 30.0}  # px per unit side, before shrinking to fit
_TILE_MAX = 18.0
_UNIT_MIN = 12.0
_ROOT3_2 = math.sqrt(3) / 2


def _n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _esc(text: object) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


# ---------------------------------------------------------------------------
# Consistency
# ---------------------------------------------------------------------------


def _unit_step(lattice: str, dx: int, dy: int) -> bool:
    if lattice == "triangle":
        return (abs(dx) == 2 and dy == 0) or (abs(dx) == 1 and abs(dy) == 1)
    return abs(dx) + abs(dy) == 1


def rod_key(rod: list[int]) -> tuple[tuple[int, int], tuple[int, int]]:
    """A rod as its two ends in order, so the same rod drawn either way is one rod."""
    a, b = (rod[0], rod[1]), (rod[2], rod[3])
    return (a, b) if a <= b else (b, a)


def check_pattern_consistency(spec: dict) -> dict[str, bool]:
    """Spec-only invariants; every value is a ``bool`` (``True`` = holds)."""
    lattice = spec.get("lattice", "square")
    raw = spec.get("figures")
    raw = raw if isinstance(raw, list) else []
    figures = [f for f in raw if isinstance(f, dict)]
    labels = [f.get("label") for f in figures]

    def coords_ok(vs: list) -> bool:
        return all(_is_int(v) and 0 <= v <= MAX_COORD for v in vs)

    rods_ok = dots_ok = tiles_ok = True
    unit = distinct_rods = distinct_dots = distinct_tiles = True
    for f in figures:
        rods = f.get("rods") or []
        dots = f.get("dots") or []
        tiles = f.get("tiles") or []
        rods_ok &= all(isinstance(r, list) and len(r) == 4 and coords_ok(r) for r in rods)
        dots_ok &= all(isinstance(d, list) and len(d) == 2 and coords_ok(d) for d in dots)
        tiles_ok &= all(
            isinstance(t, dict) and coords_ok([t.get("col"), t.get("row")]) for t in tiles
        )
        if rods_ok:
            unit &= all(_unit_step(lattice, r[2] - r[0], r[3] - r[1]) for r in rods)
            distinct_rods &= len({rod_key(r) for r in rods}) == len(rods)
        if dots_ok:
            distinct_dots &= len({tuple(d) for d in dots}) == len(dots)
        if tiles_ok:
            distinct_tiles &= len({(t["col"], t["row"]) for t in tiles}) == len(tiles)
    return {
        "figure_count_2_to_4": 2 <= len(figures) <= 4 and len(figures) == len(raw),
        "labels_unique": all(isinstance(t, str) and t.strip() for t in labels)
        and len(set(labels)) == len(labels),
        "figures_not_empty": all(f.get("rods") or f.get("dots") or f.get("tiles") for f in figures),
        "coords_in_range": rods_ok and dots_ok and tiles_ok,
        "rods_one_unit_long": rods_ok and unit,
        "rods_distinct": rods_ok and distinct_rods,
        "dots_distinct": dots_ok and distinct_dots,
        "tiles_distinct": tiles_ok and distinct_tiles,
        "tiles_on_square_lattice": lattice == "square" or not any(f.get("tiles") for f in figures),
    }


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _points(f: dict) -> list[tuple[int, int]]:
    pts = [(r[0], r[1]) for r in f.get("rods") or []]
    pts += [(r[2], r[3]) for r in f.get("rods") or []]
    pts += [(d[0], d[1]) for d in f.get("dots") or []]
    for t in f.get("tiles") or []:
        pts += [(t["col"], t["row"]), (t["col"] + 1, t["row"] + 1)]
    return pts


def render_pattern_svg(spec: dict) -> str:
    lattice = spec.get("lattice", "square")
    stick = spec.get("rod_style", "stick") == "stick"
    figures = spec["figures"]
    title = spec.get("title")
    tiles = any(f.get("tiles") for f in figures)
    # x per lattice unit and y per lattice unit, as fractions of the side length
    fx, fy = (0.5, _ROOT3_2) if lattice == "triangle" else (1.0, 1.0)

    boxes = []
    for f in figures:
        pts = _points(f)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    widths = [(b[2] - b[0]) * fx for b in boxes]
    heights = [(b[3] - b[1]) * fy for b in boxes]
    lay = Layout(_FONT)
    label_w = [lay.box_at(0, 0, f["label"])[2] * 2 + 8 for f in figures]

    # the side length: as large as the style allows, shrunk until the strip fits
    side = _TILE_MAX if tiles else _UNIT_MAX[lattice]
    while side > _UNIT_MIN:
        cols = [max(w * side, lw) for w, lw in zip(widths, label_w, strict=True)]
        if 2 * _PAD + sum(cols) + _GAP * (len(cols) - 1) <= _MAX_W:
            break
        side -= 1
    cols = [max(w * side, lw) for w, lw in zip(widths, label_w, strict=True)]
    top = _PAD + (24 if title else 0)
    base = top + max(heights) * side  # every figure stands on this line
    w = 2 * _PAD + sum(cols) + _GAP * (len(cols) - 1)
    h = base + 28 + _PAD

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(w)} {_n(h)}" '
        f'width="{_n(w)}" height="{_n(h)}" role="img" '
        f'aria-label="{_esc(title or "The first figures of a pattern")}" '
        f'font-family="Inter, system-ui, sans-serif" font-size="{_FONT}">'
    ]
    if title:
        out.append(
            f'<text x="{_n(w / 2)}" y="18" text-anchor="middle" font-size="13" '
            f'font-weight="600" fill="{_INK}">{_esc(title)}</text>'
        )
        lay.reserve(w / 2, 18, title, "middle")

    left = _PAD
    centres = []
    for k, (f, b, col, fw, fh) in enumerate(
        zip(figures, boxes, cols, widths, heights, strict=True), 1
    ):
        x0 = left + (col - fw * side) / 2
        y0 = base - fh * side

        def X(x: float, b: tuple = b, x0: float = x0) -> float:
            return x0 + (x - b[0]) * fx * side

        def Y(y: float, b: tuple = b, y0: float = y0) -> float:
            return y0 + (y - b[1]) * fy * side

        out.append(f'<g data-figure="{k}">')
        for t in f.get("tiles") or []:
            fill = palette.SHADE if t.get("shaded") else palette.PAPER
            x, y = X(t["col"]), Y(t["row"])
            out.append(
                f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(side)}" height="{_n(side)}" '
                f'fill="{fill}" stroke="{_INK}" stroke-width="1.2"/>'
            )
            lay.stroke([(x, y), (x + side, y), (x + side, y + side), (x, y + side), (x, y)], 1.2)
        for r in f.get("rods") or []:
            ax, ay, bx, by = X(r[0]), Y(r[1]), X(r[2]), Y(r[3])
            if stick:  # a gap at each end: the sticks are seen, and counted, one by one
                gap = min(3.5, side / 8) / side
                ax, ay, bx, by = (
                    ax + (bx - ax) * gap,
                    ay + (by - ay) * gap,
                    bx - (bx - ax) * gap,
                    by - (by - ay) * gap,
                )
            width = 3.2 if stick else 1.4
            cap = ' stroke-linecap="round"' if stick else ""
            out.append(
                f'<line x1="{_n(ax)}" y1="{_n(ay)}" x2="{_n(bx)}" y2="{_n(by)}" '
                f'stroke="{_INK}" stroke-width="{width}"{cap}/>'
            )
            lay.stroke([(ax, ay), (bx, by)], width)
        for d in f.get("dots") or []:
            cx, cy = X(d[0]), Y(d[1])
            out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="3.4" fill="{_INK}"/>')
            lay.stroke([(cx - 3.4, cy), (cx + 3.4, cy)], 6.8)
        out.append("</g>")
        centres.append(left + col / 2)
        left += col + _GAP

    for f, cx in zip(figures, centres, strict=True):
        x, y = lay.place(f["label"], [(cx, base + 16 + k) for k in (0, 3, 6, 9)])
        out.append(
            f'<text x="{x}" y="{y}" text-anchor="middle" font-weight="600" '
            f'fill="{_INK}">{_esc(f["label"])}</text>'
        )
    out.append("</svg>")
    return "".join(out)
