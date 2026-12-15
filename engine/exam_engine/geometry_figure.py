"""The ``geometry_figure`` diagram (PSLE angle + area/perimeter figures, plan A5).

* :func:`check_geometry_figure_consistency` — every value drawn on the figure equals
  the solver's (lengths, radii, given angles, the unknown angle = the answer).
* :func:`render_geometry_figure_svg` — deterministic spec -> inline ``<svg>``; labels
  placed clear of the strokes by ``label_layout`` (EXA-136).

Moved out of ``diagram`` (EXA-222), which dispatches to this module. No FastAPI/Pydantic
here (ADR-0016) and no import of ``diagram``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from itertools import chain

from . import palette
from .label_layout import (
    Box,
    Layout,
    Point,
    ring,
    seg_box_distance,
    svg_arc_points,
    widest_gap,
)


def _esc(text: object) -> str:
    """Minimal XML text escaping (deterministic, order-fixed)."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# --- geometry_figure (PSLE angle + area/perimeter figures, plan A5) ---------


def _leading_number(text: object) -> float | None:
    """Parse the first signed int/decimal out of a label string (``"8 cm"`` → 8.0)."""
    match = re.search(r"-?\d+(?:\.\d+)?", str(text))
    return float(match.group()) if match else None


def _num_eq(a: object, b: object) -> bool:
    """Exact numeric equality for two values that should both be present."""
    if not isinstance(a, (int, float, str)) or not isinstance(b, (int, float, str)):
        return False
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return False


def check_geometry_figure_consistency(
    spec: dict,
    params: dict,
    solution: dict,
    *,
    part_solutions: dict[str, dict] | None = None,
) -> dict[str, bool]:
    """Assert a ``geometry_figure`` spec matches its solver's numbers exactly.

    The figure is a **mandatory** geometry aid: every value drawn on it must be
    provably the solver's value, so a corrupted spec flips a check to ``False``
    (raised loudly as ``DiagramInconsistent`` by the pipeline, ADR-0014).

    **Param / solution key contract** (what KAN-229/230 solvers must produce so
    this check can cross-verify — all keys optional; a missing group is skipped):

    - ``params["lengths"]``: ``{ "<from>-<to>": <exact length> }`` — one entry per
      **labelled** segment. The key names the segment's endpoints (either
      direction matches); the value is the true length. The check requires a
      segment with that endpoint pair to exist, to carry a ``label``, and for the
      leading number parsed out of that label to equal the value. (Catches a
      dropped or mistyped length label.)
    - ``params["radii"]``: ``{ "<center id>": <exact radius> }`` — one entry per
      arc whose radius is a given/derived length. The check requires an arc
      centred on that point whose ``radius`` field equals the value; if that arc
      also carries a ``label``, the label's leading number must match too.
    - ``params["angles"]``: ``{ "<from>-<at>-<to>": <given value in degrees> }``
      — one entry per **given** (``unknown: false``) angle mark. Rays may be
      listed in either order. The check requires a non-unknown angle at that
      vertex whose ``value_deg`` equals the value.
    - ``solution["answer"]``: the solved answer object. For an **angle** figure
      its ``value`` (integer degrees) must equal the ``value_deg`` of every angle
      flagged ``unknown: true`` (there is normally exactly one). Area/perimeter
      figures carry no unknown angle, so this check is vacuously true for them —
      their answer (area/length) is verified by the solver, not drawn on the
      figure.

    ``part_solutions`` (optional, added schema 1.5.0 / KAN-663 E2): a stem-level
    figure can serve more than one part, each unknown angle bound to the part
    that asks for it via ``angles[].part_label``. When given, it is a
    ``{part_label: {"answer": {...}}}`` map; each unknown angle's ``value_deg``
    is checked against ``part_solutions[angle["part_label"]]["answer"]["value"]``
    instead of the single shared ``solution["answer"]``. Defaults to ``None``,
    which keeps today's single-unknown/single-``solution["answer"]`` behaviour
    unchanged — no existing call site needs updating (there is no live blueprint
    that emits a multi-part, shared-stem-diagram question yet; this extension is
    proven by a direct unit test, not new pipeline wiring).

    Degeneracy guards (independent of params): point ids are non-null and
    distinct, every arc radius is > 0, every numeric ``value_deg`` lies in
    ``(0, 360)`` (over 180 is a reflex angle, drawn the long way round, EXA-150), and
    every ``shaded[].boundary`` id exists in ``points``.
    """
    points = spec.get("points") or []
    ids = [p.get("id") for p in points]
    idset = {i for i in ids}
    segments = spec.get("segments") or []
    arcs = spec.get("arcs") or []
    angles = spec.get("angles") or []
    shaded = spec.get("shaded") or []

    lengths = (params or {}).get("lengths", {}) or {}
    radii = (params or {}).get("radii", {}) or {}
    given_angles = (params or {}).get("angles", {}) or {}
    answer = (solution or {}).get("answer", {}) or {}

    checks: dict[str, bool] = {}

    # --- degeneracy guards --------------------------------------------------
    checks["points_distinct"] = len(ids) == len(idset) and all(i is not None for i in ids)
    checks["radii_positive"] = all(float(arc.get("radius", 0)) > 0 for arc in arcs)
    numeric_angle_vals: list[float] = []
    for ang in angles:
        v = ang.get("value_deg")
        if isinstance(v, (int, float)):
            numeric_angle_vals.append(float(v))
    checks["angle_values_in_range"] = all(0 < v < 360 for v in numeric_angle_vals)

    def _region_ids_valid(region: dict) -> bool:
        if not all(pid in idset for pid in (region.get("boundary") or [])):
            return False
        # Arc-closed edges may reference from/to/center points; they must exist.
        for arc in region.get("arcs") or []:
            for ref in (arc.get("from"), arc.get("to"), arc.get("center")):
                if ref is not None and ref not in idset:
                    return False
        return True

    checks["shaded_boundary_valid"] = all(_region_ids_valid(region) for region in shaded)

    # --- labelled value ↔ param cross-checks --------------------------------
    def _segment_for(key: str) -> dict | None:
        for seg in segments:
            fr, to = seg.get("from"), seg.get("to")
            if f"{fr}-{to}" == key or f"{to}-{fr}" == key:
                return seg
        return None

    def _length_ok(key: str, value: object) -> bool:
        seg = _segment_for(key)
        if seg is None:
            return False
        return _num_eq(_leading_number(seg.get("label")), value)

    checks["segment_labels_match"] = all(_length_ok(k, v) for k, v in lengths.items())

    def _radius_ok(center: str, value: object) -> bool:
        matches = [a for a in arcs if a.get("center") == center]
        if not matches:
            return False
        ok = any(_num_eq(a.get("radius"), value) for a in matches)
        # If a matching arc carries a label, it must also state the radius.
        for a in matches:
            if a.get("label") is not None and not _num_eq(_leading_number(a.get("label")), value):
                return False
        return ok

    checks["arc_radii_match"] = all(_radius_ok(c, v) for c, v in radii.items())

    def _angle_for(key: str) -> dict | None:
        for ang in angles:
            at, fr, to = ang.get("at"), ang.get("from"), ang.get("to")
            if ang.get("unknown"):
                continue
            if f"{fr}-{at}-{to}" == key or f"{to}-{at}-{fr}" == key:
                return ang
        return None

    def _given_ok(key: str, value: object) -> bool:
        ang = _angle_for(key)
        return ang is not None and _num_eq(ang.get("value_deg"), value)

    checks["given_angles_match"] = all(_given_ok(k, v) for k, v in given_angles.items())

    unknowns = [a for a in angles if a.get("unknown")]
    if part_solutions is not None:

        def _bound_ok(ang: dict) -> bool:
            label = ang.get("part_label")
            part_sol = part_solutions.get(label) if isinstance(label, str) else None
            part_ans = (part_sol or {}).get("answer", {})
            return _num_eq(ang.get("value_deg"), part_ans.get("value"))

        checks["unknown_angle_matches_answer"] = (
            all(_bound_ok(a) for a in unknowns) if unknowns else True
        )
    elif unknowns:
        ans_val = answer.get("value")
        checks["unknown_angle_matches_answer"] = ans_val is not None and all(
            _num_eq(a.get("value_deg"), ans_val) for a in unknowns
        )
    else:
        checks["unknown_angle_matches_answer"] = True

    return checks


# --- geometry_figure (PSLE angle + area/perimeter figures, plan A5) ----------
# A general 2D figure: named points (figure coords) + segments (with tick marks
# and length labels) + arcs + angle marks (right-angle square when marked) +
# shaded regions + free labels. Figure coordinates are floats scaled uniformly
# into a fixed canvas; all output coordinates are rounded via ``_r`` (floor(v+.5)).
# The web shows this same drawing via POST /render/diagram (EXA-151).
# Labelled *values* stay exact (they come from the label strings / params, not
# from measuring the drawing). Convention: figure coordinates are screen-like
# (x right, y DOWN); arc/angle degrees are measured with the same y-down frame,
# so positive degrees advance clockwise on screen.

_GF_SIZE = 240  # target max drawing dimension (px, before padding)
_GF_PAD = 28  # padding around the figure (room for labels)
_GF_ANGLE_R = 18  # angle-mark arc radius (canvas px)
_GF_REFLEX_R = 30  # reflex angle-mark arc radius (EXA-150)
_GF_RIGHT = 14  # right-angle square side (canvas px)
_GF_TICK = 6  # equal-length tick half-length (canvas px)
_GF_TICK_SP = 4  # spacing between adjacent tick marks
_GF_FONT = 13  # label font size (the <svg> default)
_GF_STROKE = palette.INK  # figure edges / arcs
_GF_FILL = palette.SHADE  # shaded region fill
_GF_ANSWER = palette.ANSWER  # what the student must add (answer-key completed figures)
_GF_TEXT = palette.INK  # text labels
_GF_DASH = "4 3"  # stroke-dasharray for dashed dimension lines (KAN-314)
_GF_DIM_CAP = 5  # dimension-line end-cap half-length (canvas px, KAN-314)

# A vertex key is *positional* (top/bottom/middle × left/right/centre/middle,
# e.g. TL/TR/BR/BL, and the family an L-shape/trapezium would use) rather than a
# meaningful letter a question might name (A, B, O, P, T, …). KAN-313 relabels
# only these to display letters, so vertices the wording references stay put.
_GF_POSITIONAL_KEY = re.compile(r"^[TBM][LRCM]$")


def _gf_vertex_display(labels: list[dict]) -> dict[str, str]:
    """Map positionally-keyed boundary vertices to display letters (KAN-313).

    Product feedback: corners labelled by position (TL/BL/TR/BR) read as unclear
    to students; show lettered vertices (A, B, C, …) per PSLE convention. This is
    a **display-only** concern — the structural point keys in the spec/solvers/
    goldens are unchanged; only the drawn text is remapped.

    Positional keys are assigned ``A, B, C, …`` in the order the figure lists them
    (the solver authors ``labels`` in boundary order). Meaningfully-named vertices
    (already letters, possibly named by the question text) are left untouched, and
    arc centres are never labelled so never receive a letter. Deterministic.
    """
    mapping: dict[str, str] = {}
    for lab in labels:
        pid = lab.get("at")
        if isinstance(pid, str) and _GF_POSITIONAL_KEY.match(pid):
            mapping[pid] = chr(ord("A") + len(mapping))
    return mapping


def _r(v: float) -> int:
    """Round half-up to an int — identical in Python and JS (``Math.floor(v+0.5)``)."""
    return math.floor(v + 0.5)


def _gf_arc_extent(cx: float, cy: float, r: float, start: float, end: float) -> list[tuple]:
    """Points bounding an arc: its two endpoints + any cardinal (0/90/180/270/360)
    that the sweep passes through. Assumes ``start <= end``."""
    lo, hi = (start, end) if start <= end else (end, start)
    pts: list[tuple] = []
    for deg in (start, end, 0, 90, 180, 270, 360):
        if lo <= deg <= hi or deg in (start, end):
            rad = math.radians(deg)
            pts.append((cx + r * math.cos(rad), cy + r * math.sin(rad)))
    return pts


def _gf_header(width: int, height: int, x0: int = 0, y0: int = 0) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0} {y0} {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'font-family="Inter, system-ui, sans-serif" font-size="13">'
    )


def _gf_unit(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy)
    if length == 0:
        return (0.0, 0.0)
    return (dx / length, dy / length)


def _gf_shaded_edge(arc: dict | None, pt: tuple[int, int], scale: float) -> str:
    """One boundary edge of a shaded region → an SVG path command.

    A straight ``L`` by default; an ``A`` (arc) command when the region names this
    edge (by its ``from``/``to`` endpoints) in its ``arcs`` list — so a region
    bounded by straight segments *and* a circular arc (e.g. a square with a
    quarter circle removed) fills as a single traced ``<path>``. ``radius`` is a
    figure length scaled to canvas px (``rr``); ``large``/``sweep`` are the SVG
    arc flags (default 0)."""
    if arc is None:
        return f"L {pt[0]} {pt[1]}"
    rr = _r(float(arc["radius"]) * scale)
    large = int(arc.get("large", 0))
    sweep = int(arc.get("sweep", 0))
    return f"A {rr} {rr} 0 {large} {sweep} {pt[0]} {pt[1]}"


def _gf_edge_points(
    arc: dict | None, a: tuple[int, int], b: tuple[int, int], scale: float
) -> list[tuple[float, float]]:
    """The points after ``a`` along one shaded-region edge (see ``_gf_shaded_edge``)."""
    if arc is None:
        return [b]
    rr = _r(float(arc["radius"]) * scale)
    return svg_arc_points(a, rr, int(arc.get("large", 0)), int(arc.get("sweep", 0)), b)[1:]


def _gf_inside(pt: tuple[float, float], polys: list[list[tuple[float, float]]]) -> bool:
    """Is ``pt`` inside any of the outlines (even-odd ray cast)?"""
    for poly in polys:
        inside = False
        for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1], strict=True):
            crosses = (ay > pt[1]) != (by > pt[1])
            if crosses and pt[0] < ax + (pt[1] - ay) * (bx - ax) / (by - ay):
                inside = not inside
        if inside:
            return True
    return False


def _gf_grid_extent(grid: dict) -> tuple[float, float, float, float]:
    """``(x0, y0, x1, y1)`` of a grid in figure space (origin = top-left corner)."""
    origin = grid.get("origin") or {}
    ox, oy = float(origin.get("x", 0)), float(origin.get("y", 0))
    size = float(grid["cell_size"])
    return ox, oy, ox + grid["cols"] * size, oy + grid["rows"] * size


_GF_GRID = palette.GRID  # grid backdrop lines


def _gf_draw_grid(lines: list[str], grid: dict, tx: Callable, ty: Callable, lay: Layout) -> None:
    x0, y0, x1, y1 = _gf_grid_extent(grid)
    size = float(grid["cell_size"])
    for c in range(grid["cols"] + 1):
        x = tx(x0 + c * size)
        lines.append(
            f'<line x1="{x}" y1="{ty(y0)}" x2="{x}" y2="{ty(y1)}" '
            f'stroke="{_GF_GRID}" stroke-width="1"/>'
        )
        lay.stroke([(x, ty(y0)), (x, ty(y1))], 1)
    for r in range(grid["rows"] + 1):
        y = ty(y0 + r * size)
        lines.append(
            f'<line x1="{tx(x0)}" y1="{y}" x2="{tx(x1)}" y2="{y}" '
            f'stroke="{_GF_GRID}" stroke-width="1"/>'
        )
        lay.stroke([(tx(x0), y), (tx(x1), y)], 1)
    if grid.get("show_axes"):
        for c in range(grid["cols"] + 1):
            lines.append(
                f'<text x="{tx(x0 + c * size)}" y="{ty(y1) + 14}" text-anchor="middle" '
                f'fill="{_GF_TEXT}" font-size="10">{c}</text>'
            )
            lay.reserve(tx(x0 + c * size), ty(y1) + 14, str(c), "middle", 10)
        for r in range(grid["rows"] + 1):
            # y axis counts upward from the bottom edge, as on a graph.
            lines.append(
                f'<text x="{tx(x0) - 6}" y="{ty(y0 + r * size) + 3}" text-anchor="end" '
                f'fill="{_GF_TEXT}" font-size="10">{grid["rows"] - r}</text>'
            )
            lay.reserve(tx(x0) - 6, ty(y0 + r * size) + 3, str(grid["rows"] - r), "end", 10)


def _gf_draw_polygons(
    lines: list[str],
    polygons: list[dict],
    grid: dict,
    tx: Callable,
    ty: Callable,
    lay: Layout,
    given_cells: set[tuple[int, int]] | None = None,
) -> None:
    """One bordered unit square per cell (not a traced outline): the lines
    between adjacent cells are content (net folds, countable rod squares)."""
    x0, y0, _, _ = _gf_grid_extent(grid)
    size = float(grid["cell_size"])
    for poly in polygons:
        fill = _GF_FILL if poly.get("fill") else "none"
        for col, row in poly["cells"]:
            ax, ay = tx(x0 + col * size), ty(y0 + row * size)
            bx, by = tx(x0 + (col + 1) * size), ty(y0 + (row + 1) * size)
            added = given_cells is not None and (col, row) not in given_cells
            stroke, sw = (_GF_ANSWER, 2.5) if added else (_GF_STROKE, 1.5)
            lines.append(
                f'<rect x="{ax}" y="{ay}" width="{bx - ax}" height="{by - ay}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
            )
            lay.stroke([(ax, ay), (bx, ay), (bx, by), (ax, by), (ax, ay)], sw)


def _gf_q(pt: tuple[float, float]) -> tuple[float, float]:
    return (round(pt[0], 6), round(pt[1], 6))


def _gf_edge_key(spec: dict, seg: dict) -> frozenset:
    pm = {p["id"]: (float(p["x"]), float(p["y"])) for p in spec.get("points") or []}
    return frozenset((_gf_q(pm[seg["from"]]), _gf_q(pm[seg["to"]])))


def render_geometry_figure_svg(spec: dict, given: dict | None = None) -> str:
    """Render a ``geometry_figure`` spec to a self-contained inline ``<svg>``."""
    given_edges = given_cells = given_points = None
    if given is not None and given.get("type") == "geometry_figure":
        given_edges = {_gf_edge_key(given, g) for g in given.get("segments") or []}
        given_points = {_gf_q((float(p["x"]), float(p["y"]))) for p in given.get("points") or []}
        given_cells = {(c[0], c[1]) for poly in given.get("polygons") or [] for c in poly["cells"]}
    points = spec.get("points") or []
    pmap: dict = {p["id"]: (float(p["x"]), float(p["y"])) for p in points}
    segments = spec.get("segments") or []
    arcs = spec.get("arcs") or []
    angles = spec.get("angles") or []
    shaded = spec.get("shaded") or []
    labels = spec.get("labels") or []
    grid = spec.get("grid")
    polygons = spec.get("polygons") or []

    # Bounding box over points + arc extents (+ the grid's extent, so a
    # grid-only figure with no points still sizes correctly).
    xs = [p[0] for p in pmap.values()]
    ys = [p[1] for p in pmap.values()]
    if grid:
        gx0, gy0, gx1, gy1 = _gf_grid_extent(grid)
        xs += [gx0, gx1]
        ys += [gy0, gy1]
    for arc in arcs:
        cx, cy = pmap[arc["center"]]
        r = float(arc["radius"])
        xs.append(cx)
        ys.append(cy)
        for ax, ay in _gf_arc_extent(cx, cy, r, arc["start_deg"], arc["end_deg"]):
            xs.append(ax)
            ys.append(ay)

    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    w = maxx - minx
    h = maxy - miny
    denom = max(w, h)
    if denom <= 0:
        denom = 1.0
    scale = _GF_SIZE / denom

    def tx(x: float) -> int:
        return _r(_GF_PAD + (x - minx) * scale)

    def ty(y: float) -> int:
        return _r(_GF_PAD + (y - miny) * scale)

    width = _r(w * scale) + 2 * _GF_PAD
    height = _r(h * scale) + 2 * _GF_PAD

    lines: list[str] = [_gf_header(width, height)]
    lay = Layout(_GF_FONT)

    # --- grid backdrop + polygon cells (drawn first, behind everything) -----
    if grid:
        _gf_draw_grid(lines, grid, tx, ty, lay)
        _gf_draw_polygons(lines, polygons, grid, tx, ty, lay, given_cells)

    # --- shaded regions (drawn first, behind the strokes) -------------------
    # Trace each region's boundary as a single closed <path>. Edges are straight
    # by default; an entry in the region's ``arcs`` (keyed by its from→to point
    # pair) turns that edge into a circular arc, so a polygon-minus-circle region
    # (square minus quarter circle, crescent, annulus) is visually filled.
    regions: list[list[tuple[float, float]]] = []  # shaded outlines, for label sides
    for region in shaded:
        boundary = region.get("boundary") or []
        pts = [(tx(pmap[pid][0]), ty(pmap[pid][1])) for pid in boundary]
        if len(pts) < 2:
            continue
        arc_edges = {(a["from"], a["to"]): a for a in (region.get("arcs") or [])}
        parts = [f"M {pts[0][0]} {pts[0][1]}"]
        outline: list[tuple[float, float]] = [pts[0]]
        for i in range(1, len(pts) + 1):
            edge = arc_edges.get((boundary[i - 1], boundary[i % len(pts)]))
            if i < len(pts) or edge is not None:
                parts.append(_gf_shaded_edge(edge, pts[i % len(pts)], scale))
            outline += _gf_edge_points(edge, pts[i - 1], pts[i % len(pts)], scale)
        regions.append(outline)
        d = " ".join(parts) + " Z"
        lines.append(f'<path d="{d}" fill="{_GF_FILL}" stroke="none"/>')

    # --- strokes first, text last (EXA-136) ---------------------------------
    # Every stroke is recorded in ``lay`` as it is drawn; the text labels are then
    # placed clear of all of them (and of each other): side lengths outside the
    # edge, angle values inside the angle beyond its arc, vertex letters outside
    # the corner. The viewBox grows to keep every label on the canvas.
    pts_c = [(tx(x), ty(y)) for x, y in pmap.values()]
    centroid = (
        (sum(p[0] for p in pts_c) / len(pts_c), sum(p[1] for p in pts_c) / len(pts_c))
        if pts_c
        else (0.0, 0.0)
    )
    seg_labels: list[tuple[str, tuple[int, int, int, int]]] = []
    arc_labels: list[tuple[str, tuple[float, float, float, float, float]]] = []
    angle_values: list[tuple[str, int, int, tuple[float, float], int]] = []
    drawn_segs: list[tuple[int, int, int, int]] = []
    drawn_arcs: list[tuple[float, float, float, float, float]] = []
    arc_polys: list[list[tuple[float, float]]] = []

    # --- segments (edges + tick marks) --------------------------------------
    for seg in segments:
        ax, ay = pmap[seg["from"]]
        bx, by = pmap[seg["to"]]
        x1, y1, x2, y2 = tx(ax), ty(ay), tx(bx), ty(by)
        drawn_segs.append((x1, y1, x2, y2))
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        ux, uy = _gf_unit(x2 - x1, y2 - y1)
        nx, ny = -uy, ux  # perpendicular
        # A ``dashed`` segment is a dimension line, not a figure edge (KAN-314):
        # the radius of the running-track semicircle is drawn dotted and clearly
        # demarcated — a dashed main line plus a short perpendicular end cap at
        # each endpoint (three dashed segments) — so it reads as a measurement,
        # visually distinct from the solid track outline.
        if seg.get("dashed"):
            for ex, ey in ((x1, y1), (x2, y2)):
                c1 = (_r(ex - nx * _GF_DIM_CAP), _r(ey - ny * _GF_DIM_CAP))
                c2 = (_r(ex + nx * _GF_DIM_CAP), _r(ey + ny * _GF_DIM_CAP))
                lines.append(
                    f'<line x1="{c1[0]}" y1="{c1[1]}" '
                    f'x2="{c2[0]}" y2="{c2[1]}" '
                    f'stroke="{_GF_STROKE}" stroke-width="1.5" stroke-dasharray="{_GF_DASH}"/>'
                )
                lay.stroke([c1, c2], 1.5)
            lines.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                f'stroke="{_GF_STROKE}" stroke-width="1.5" stroke-dasharray="{_GF_DASH}"/>'
            )
            lay.stroke([(x1, y1), (x2, y2)], 1.5)
        else:
            added = given_edges is not None and _gf_edge_key(spec, seg) not in given_edges
            stroke, sw = (_GF_ANSWER, 3) if added else (_GF_STROKE, 2)
            lines.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                f'stroke="{stroke}" stroke-width="{sw}"/>'
            )
            lay.stroke([(x1, y1), (x2, y2)], sw)
        ticks = seg.get("ticks") or 0
        for i in range(ticks):
            off = (i - (ticks - 1) / 2) * _GF_TICK_SP
            cxp, cyp = mx + ux * off, my + uy * off
            t1 = (_r(cxp - nx * _GF_TICK), _r(cyp - ny * _GF_TICK))
            t2 = (_r(cxp + nx * _GF_TICK), _r(cyp + ny * _GF_TICK))
            lines.append(
                f'<line x1="{t1[0]}" y1="{t1[1]}" '
                f'x2="{t2[0]}" y2="{t2[1]}" '
                f'stroke="{_GF_STROKE}" stroke-width="1.5"/>'
            )
            lay.stroke([t1, t2], 1.5)
        label = seg.get("label")
        if label is not None:
            seg_labels.append((str(label), (x1, y1, x2, y2)))

    # --- arcs (whole/semi/quarter circles) ----------------------------------
    for arc in arcs:
        cx, cy = pmap[arc["center"]]
        r = float(arc["radius"])
        start, end = float(arc["start_deg"]), float(arc["end_deg"])
        p1x = tx(cx + r * math.cos(math.radians(start)))
        p1y = ty(cy + r * math.sin(math.radians(start)))
        p2x = tx(cx + r * math.cos(math.radians(end)))
        p2y = ty(cy + r * math.sin(math.radians(end)))
        rr = _r(r * scale)
        large = 1 if abs(end - start) > 180 else 0
        sweep = 1 if end >= start else 0
        lines.append(
            f'<path d="M {p1x} {p1y} A {rr} {rr} 0 {large} {sweep} {p2x} {p2y}" '
            f'fill="none" stroke="{_GF_STROKE}" stroke-width="2"/>'
        )
        arc_c = (tx(cx), ty(cy), rr, start, end)
        drawn_arcs.append(arc_c)
        arc_polys.append(svg_arc_points((p1x, p1y), rr, large, sweep, (p2x, p2y)))
        lay.stroke(arc_polys[-1], 2)
        label = arc.get("label")
        if label is not None:
            arc_labels.append((str(label), arc_c))

    # --- angle marks (small arc, or a square for right angles) --------------
    overhang: list[tuple[float, float]] = []  # stroke points that may leave the canvas
    for ang in angles:
        vx, vy = pmap[ang["at"]]
        ax, ay = pmap[ang["from"]]
        bx, by = pmap[ang["to"]]
        vX, vY = tx(vx), ty(vy)
        dax, day = _gf_unit(tx(ax) - vX, ty(ay) - vY)
        dbx, dby = _gf_unit(tx(bx) - vX, ty(by) - vY)
        if ang.get("right"):
            s = _GF_RIGHT
            p1 = (_r(vX + dax * s), _r(vY + day * s))
            p2 = (_r(vX + (dax + dbx) * s), _r(vY + (day + dby) * s))
            p3 = (_r(vX + dbx * s), _r(vY + dby * s))
            lines.append(
                f'<polyline points="{p1[0]},{p1[1]} {p2[0]},{p2[1]} {p3[0]},{p3[1]}" '
                f'fill="none" stroke="{_GF_STROKE}" stroke-width="1.5"/>'
            )
            lay.stroke([p1, p2, p3], 1.5)
        else:
            value = ang.get("value_deg")
            # A reflex angle (over 180°, EXA-150) goes the long way round its vertex, on a
            # wider arc so it clears the smaller angle marks it passes.
            reflex = isinstance(value, (int, float)) and value > 180
            rr = _GF_REFLEX_R if reflex else _GF_ANGLE_R
            p1x, p1y = _r(vX + dax * rr), _r(vY + day * rr)
            p2x, p2y = _r(vX + dbx * rr), _r(vY + dby * rr)
            a1 = math.degrees(math.atan2(day, dax))
            a2 = math.degrees(math.atan2(dby, dbx))
            diff = (a2 - a1 + 180) % 360 - 180
            sweep = 1 if diff > 0 else 0
            large = 1 if reflex else 0
            if reflex:
                sweep = 1 - sweep
            lines.append(
                f'<path d="M {p1x} {p1y} A {rr} {rr} 0 {large} {sweep} {p2x} {p2y}" '
                f'fill="none" stroke="{_GF_STROKE}" stroke-width="1.5"/>'
            )
            mark_pts = svg_arc_points((p1x, p1y), rr, large, sweep, (p2x, p2y))
            lay.stroke(mark_pts, 1.5)
            if reflex:  # it reaches well past its vertex: the canvas must hold it
                overhang += mark_pts
            if value is not None and not ang.get("unknown"):
                bisx, bisy = _gf_unit(dax + dbx, day + dby)
                if bisx == 0 and bisy == 0:
                    bisx, bisy = -day, dax  # straight angle: fall back to perpendicular
                elif reflex:
                    bisx, bisy = -bisx, -bisy
                angle_values.append((f"{value}°", vX, vY, (bisx, bisy), rr))

    # --- text: angle values, side lengths, arc labels, then vertex letters ---
    texts: list[tuple[int, int, str, str, bool]] = []
    for text, vX, vY, bis, rr in angle_values:
        # Inside the angle just beyond its arc; further out along the bisector
        # while the box would still touch an arm (a small angle); else outside.
        out = (-bis[0], -bis[1])
        inside = lay.away(vX, vY, [bis], text, rr + 2, steps=range(0, 46, 3))
        outside = lay.away(vX, vY, ring(out, 30), text, 4, steps=(0, 3, 6))
        x, y = lay.place(text, chain(inside, outside))
        texts.append((x, y, text, _GF_TEXT, False))

    for text, seg_c in seg_labels:
        x, y, vertical = _gf_side_label(lay, text, seg_c, centroid, regions, drawn_segs, arc_polys)
        texts.append((x, y, text, _GF_TEXT, vertical))

    for text, (cx_, cy_, rr_, start, end) in arc_labels:
        cands = []
        for k in (0, 1, -1, 2, -2):
            mid = math.radians((start + end) / 2 + k * (end - start) / 8)
            u = (math.cos(mid), math.sin(mid))
            px_, py_ = cx_ + rr_ * u[0], cy_ + rr_ * u[1]
            cands.append(lay.away(px_, py_, [u, (-u[0], -u[1])], text, 3))
        x, y = lay.place(text, chain.from_iterable(cands))
        texts.append((x, y, text, _GF_TEXT, False))

    # Positional vertex keys (TL/TR/…) are shown as display letters (KAN-313);
    # meaningfully-named vertices keep their text. A letter goes in the widest
    # empty sector round its point (outside the corner, along the external
    # bisector of a polygon vertex).
    vmap = _gf_vertex_display(labels)
    for lab in labels:
        px, py = pmap[lab["at"]]
        text = str(vmap.get(lab["at"], lab["text"]))
        fill = (
            _GF_ANSWER
            if given_points is not None and _gf_q((px, py)) not in given_points
            else _GF_TEXT
        )
        pX, pY = tx(px), ty(py)
        outward = _gf_unit(pX - centroid[0], pY - centroid[1])
        incident = _gf_incident_dirs(pX, pY, drawn_segs, drawn_arcs)
        prefer = widest_gap(incident, outward) or (1, -1)
        dirs = ring(prefer)
        near = lay.away(pX, pY, dirs, text, 3, steps=(0, 3, 6))
        far = lay.away(pX, pY, dirs, text, 3, steps=(10, 15, 20, 26))  # past angle marks
        x, y = lay.place(text, chain(near, far))
        texts.append((x, y, text, fill, False))

    for x, y, text, fill, vertical in texts:
        turn = f' transform="rotate(-90 {x} {y})"' if vertical else ""
        lines.append(
            f'<text x="{x}" y="{y}" text-anchor="middle"{turn} fill="{fill}">{_esc(text)}</text>'
        )

    # Grow the canvas where a label or a reflex arc would otherwise be clipped.
    ext = lay.extent()
    if overhang:
        xs_o, ys_o = [x for x, _ in overhang], [y for _, y in overhang]
        box = (min(xs_o) - 1, min(ys_o) - 1, max(xs_o) + 1, max(ys_o) + 1)  # half the stroke
        ext = (
            box
            if ext is None
            else (
                min(ext[0], box[0]),
                min(ext[1], box[1]),
                max(ext[2], box[2]),
                max(ext[3], box[3]),
            )
        )
    if ext is not None:
        vx0 = min(0, math.floor(ext[0]) - 2)
        vy0 = min(0, math.floor(ext[1]) - 2)
        vx1 = max(width, math.ceil(ext[2]) + 2)
        vy1 = max(height, math.ceil(ext[3]) + 2)
        lines[0] = _gf_header(vx1 - vx0, vy1 - vy0, vx0, vy0)

    lines.append("</svg>")
    return "".join(lines)


def _gf_side_label(
    lay: Layout,
    text: str,
    seg: tuple[int, int, int, int],
    centroid: tuple[float, float],
    regions: list[list[tuple[float, float]]],
    segs: list[tuple[int, int, int, int]],
    arc_polys: list[list[tuple[float, float]]],
) -> tuple[int, int, bool]:
    """Place a segment's length label: beside the middle of the segment on the side
    away from the figure's interior, sliding along it, then on the inner side (an
    inner segment such as a height has no outside). The label must sit nearer this
    segment than any other line, so it cannot be read as another side's length.
    A vertical segment with no room for level text (the height of a narrow
    triangle) gets the text turned to run up beside it. Returns ``(x, y, turned)``."""
    x1, y1, x2, y2 = seg
    ux, uy = _gf_unit(x2 - x1, y2 - y1)
    n = (-uy, ux)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    # Outward = the side not covered by a shaded outline; with no shading (or
    # shading on both sides, an inner segment), the side away from the centroid.
    side_in = [_gf_inside((mx + s * n[0] * 6, my + s * n[1] * 6), regions) for s in (1, -1)]
    if side_in[0] != side_in[1]:
        if side_in[0]:
            n = (-n[0], -n[1])
    elif n[0] * (mx - centroid[0]) + n[1] * (my - centroid[1]) < 0:
        n = (-n[0], -n[1])
    own = ((x1, y1), (x2, y2))
    others: list[tuple[Point, Point]] = [
        ((a, b), (c, d)) for a, b, c, d in segs if (a, b, c, d) != seg
    ]
    others += [(p, q) for poly in arc_polys for p, q in zip(poly, poly[1:], strict=False)]

    def nearest_is_own(box: Box, margin: float = 2.0) -> bool:
        d = seg_box_distance(*own, box)
        for p, q in others:
            od = seg_box_distance(p, q, box)
            if d + margin < od:  # clearly nearer its own line
                continue
            # A tie with a line that only reaches the label at the corner it shares
            # with this one (the label sits past that line's end) is no ambiguity.
            corner = next((c for c in (p, q) if c in own), None)
            if corner is None or d > od or abs(seg_box_distance(corner, corner, box) - od) > 1e-6:
                return False
        return True

    def centres(vertical: bool) -> chain:
        gap = 4 if vertical else 5  # turned text hugs its line more closely
        return chain.from_iterable(
            lay.away(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, [side], text, gap, vertical=vertical)
            for ts in ((0.5, 0.4, 0.6), (0.3, 0.7, 0.25, 0.75, 0.2, 0.8, 0.15, 0.85, 0.1, 0.9))
            for side in (n, (-n[0], -n[1]))
            for t in ts
        )

    x, y, hits = lay.best(text, centres(False), nearest_is_own)
    vertical = False
    if hits and abs(ux) < 0.05:
        # Turned text runs along its own line, which already says whose length it is.
        own_turned = lambda box: nearest_is_own(box, 0.0)  # noqa: E731
        vx, vy, vhits = lay.best(text, centres(True), own_turned, vertical=True)
        if vhits < hits:
            x, y, vertical = vx, vy, True
    lay.reserve(x, y, text, "middle", vertical=vertical)
    return x, y, vertical


def _gf_incident_dirs(
    px: float,
    py: float,
    segs: list[tuple[int, int, int, int]],
    arcs: list[tuple[float, float, float, float, float]],
) -> list[tuple[float, float]]:
    """Unit directions of the strokes leaving canvas point ``(px, py)``: segments
    that end at it or pass through it, and the tangents of arcs through it."""
    dirs: list[tuple[float, float]] = []
    for x1, y1, x2, y2 in segs:
        for (ex, ey), (ox, oy) in (((x1, y1), (x2, y2)), ((x2, y2), (x1, y1))):
            if math.hypot(ex - px, ey - py) < 1.5:
                dirs.append(_gf_unit(ox - ex, oy - ey))
        length = math.hypot(x2 - x1, y2 - y1)
        if length:
            t = ((px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)) / (length * length)
            off = abs((px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)) / length
            if off < 1.5 and t * length - 1.5 > 0 and t * length + 1.5 < length:
                dirs += [_gf_unit(x2 - x1, y2 - y1), _gf_unit(x1 - x2, y1 - y2)]
    for cx, cy, rr, start, end in arcs:
        if rr <= 0 or abs(math.hypot(px - cx, py - cy) - rr) > 1.5:
            continue
        theta = math.degrees(math.atan2(py - cy, px - cx))
        lo, hi = min(start, end), max(start, end)
        for wrap in (-360, 0, 360):
            th = theta + wrap
            if lo - 1 <= th <= hi + 1:
                tan = (-math.sin(math.radians(th)), math.cos(math.radians(th)))
                if th > lo + 1:
                    dirs.append((-tan[0], -tan[1]))  # the arc runs back toward lo
                if th < hi - 1:
                    dirs.append(tan)
                break
    return dirs
