"""A5 — diagram consistency check + deterministic spec → inline SVG renderer.

The ``diagram`` field of a canonical object is a discriminated union keyed by
``type`` (ADR-0012). V2 implements the ``bar_model`` variant (the ratio aid family,
ADR-0007). Both functions here are **pure** and **deterministic** — no timestamps,
no RNG, no hash-ordered iteration — so ``generate(blueprint_code, seed)`` stays
reproducible and the rendered SVG is stable byte-for-byte.

Nothing here imports FastAPI/Pydantic: the engine stays UI/HTTP-agnostic (ADR-0016).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from itertools import chain

from . import palette
from .chart import check_chart_consistency, render_chart_svg
from .cube_stack import check_cube_stack_consistency, render_cube_stack_svg
from .grid import check_grid_consistency, render_grid_svg
from .label_layout import (
    Box,
    Layout,
    Point,
    ring,
    seg_box_distance,
    svg_arc_points,
    widest_gap,
)
from .net import check_net_consistency, render_net_svg
from .number_line import check_number_line_consistency, render_number_line_svg
from .pattern import check_pattern_consistency, render_pattern_svg
from .solid import check_solid_consistency, render_solid_svg

# ---------------------------------------------------------------------------
# Consistency check (R3.3): every label/dimension in the diagram must equal the
# corresponding parameter or solved value. A deliberately corrupted spec fails.
# ---------------------------------------------------------------------------


def check_consistency(spec: dict, params: dict, solution: dict) -> dict[str, bool]:
    """Dispatch on ``spec['type']``; return a per-check ``{name: bool}`` map."""
    dtype = spec.get("type")
    if dtype == "bar_model":
        return check_bar_model_consistency(spec, params, solution)
    if dtype == "bar_model_before_after":
        return check_bar_model_before_after_consistency(spec, params, solution)
    if dtype == "shaded_fraction":
        return check_shaded_fraction_consistency(spec, params, solution)
    if dtype == "geometry_figure":
        # A multi-part question's figure (P8c) carries one unknown per part, bound by its
        # ``part_label``; ``answers`` are in part order (a, b, ...).
        answers = (solution or {}).get("answers")
        part_solutions = (
            {chr(ord("a") + i): {"answer": a} for i, a in enumerate(answers)} if answers else None
        )
        return check_geometry_figure_consistency(
            spec, params, solution, part_solutions=part_solutions
        )
    if dtype == "chart":
        return check_chart_consistency(spec)
    if dtype == "solid":
        return check_solid_consistency(spec)
    if dtype == "number_line":
        return check_number_line_consistency(spec)
    if dtype == "panels":
        return check_panels_consistency(spec)
    if dtype == "cube_stack":
        return check_cube_stack_consistency(spec)
    if dtype == "net":
        return check_net_consistency(spec)
    if dtype == "grid":
        return check_grid_consistency(spec)
    if dtype == "pattern":
        return check_pattern_consistency(spec)
    raise ValueError(f"no consistency check for diagram type {dtype!r}")


def check_bar_model_consistency(spec: dict, params: dict, solution: dict) -> dict[str, bool]:
    """Assert a ``bar_model`` spec matches the ratio question's numbers exactly.

    One bar per ratio term (``units`` = the term, ``label`` = the sharer's name),
    plus annotations naming the value of one unit and the total.
    """
    names = params["names"]
    ratio = params["ratio"]
    total = params["total"]
    unit_value = solution["intermediates"]["unit_value"]

    bars = spec.get("bars", [])
    ann_labels = [a.get("label") for a in spec.get("annotations", [])]

    checks: dict[str, bool] = {}
    checks["bar_count"] = len(bars) == len(ratio)
    checks["bar_units"] = len(bars) == len(ratio) and all(
        bars[i].get("units") == ratio[i] for i in range(len(ratio))
    )
    checks["bar_labels"] = len(bars) == len(names) and all(
        bars[i].get("label") == names[i] for i in range(len(names))
    )
    checks["unit_annotation"] = f"1 unit = ${unit_value}" in ann_labels
    total_bracket = spec.get("total_bracket") or {}
    checks["total_bracket"] = total_bracket.get("label") == f"Total = ${total}"
    return checks


def check_bar_model_before_after_consistency(
    spec: dict, params: dict, solution: dict
) -> dict[str, bool]:
    """Assert a ``bar_model_before_after`` spec matches the numbers exactly.

    Two stages ("Before"/"After"), each with A's bar and B's bar in *equalised*
    units. B is the invariant quantity: it must span ``L`` units in both stages.
    Annotations name the unit value and the amount A spent; the total bracket
    labels B's (unchanged) amount.
    """
    a_name, b_name = params["names"]
    a, b = params["ratio_before"]
    c, d = params["ratio_after"]
    spent = params["spent"]
    inter = solution["intermediates"]
    L = inter["L"]
    a_before_units = inter["a_before_units"]
    a_after_units = inter["a_after_units"]
    unit_value = inter["unit_value"]
    b_amount = inter["b_amount"]

    stages = spec.get("stages", [])
    ann_labels = [a_.get("label") for a_ in spec.get("annotations", [])]

    checks: dict[str, bool] = {}
    checks["stage_count"] = len(stages) == 2
    checks["stage_names"] = len(stages) == 2 and [s.get("name") for s in stages] == [
        "Before",
        "After",
    ]

    before_bars = stages[0].get("bars", []) if len(stages) > 0 else []
    after_bars = stages[1].get("bars", []) if len(stages) > 1 else []
    # ``parts`` (original ratio terms) must match the ratio; the numbers are what
    # the consistency check guards — the pixel view_mode never affects them (KAN-310).
    checks["before_bars"] = before_bars == [
        {"label": a_name, "units": a_before_units, "parts": a},
        {"label": b_name, "units": L, "parts": b},
    ]
    checks["after_bars"] = after_bars == [
        {"label": a_name, "units": a_after_units, "parts": c},
        {"label": b_name, "units": L, "parts": d},
    ]
    # Invariant: B's bar is identical (== L) across both stages.
    before_b = before_bars[1].get("units") if len(before_bars) > 1 else None
    after_b = after_bars[1].get("units") if len(after_bars) > 1 else None
    checks["invariant"] = before_b == L and after_b == L and before_b == after_b

    checks["unit_annotation"] = f"1 unit = ${unit_value}" in ann_labels
    checks["spent_annotation"] = f"{a_name} spent = ${spent}" in ann_labels
    total_bracket = spec.get("total_bracket") or {}
    checks["total_bracket"] = total_bracket.get("label") == f"{b_name} = ${b_amount}"
    return checks


_SHADED_FRACTION_SHAPES = frozenset({"rectangle", "circle", "bar"})


def check_shaded_fraction_consistency(spec: dict, params: dict, solution: dict) -> dict[str, bool]:
    """Assert a ``shaded_fraction`` figure matches the answer fraction exactly.

    The figure partitions a shape into ``total_parts`` equal cells with
    ``shaded_parts`` filled — these must equal the answer's denominator and
    numerator respectively (the printed figure is *provably* the printed
    answer). ``shape`` must be a known shape and the shaded count must lie in
    ``[0, total_parts]``.
    """
    answer = solution.get("answer", {})
    numerator = answer.get("numerator")
    denominator = answer.get("denominator")

    total_parts = spec.get("total_parts")
    shaded_parts = spec.get("shaded_parts")
    shape = spec.get("shape")

    checks: dict[str, bool] = {}
    checks["shape_valid"] = shape in _SHADED_FRACTION_SHAPES
    checks["total_matches_denominator"] = total_parts == denominator
    checks["shaded_matches_numerator"] = shaded_parts == numerator
    checks["shaded_in_range"] = (
        isinstance(total_parts, int)
        and isinstance(shaded_parts, int)
        and 0 <= shaded_parts <= total_parts
    )
    return checks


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


# ---------------------------------------------------------------------------
# Spec → inline SVG (R3.4): crisp, inspectable, no external libs.
# ---------------------------------------------------------------------------

# Layout constants (integers → deterministic, no float formatting drift).
_LABEL_W = 96  # left gutter for the bar label (name)
_UNIT_W = 34  # width of one ratio unit
_BAR_H = 30  # height of a bar row
_ROW_GAP = 12  # vertical gap between bar rows
_PAD_TOP = 16
_PAD_RIGHT = 24
_ANN_ROW_H = 26  # height per annotation row (drawn under the bars)
_ANN_GAP = 14  # gap between the bars block and the annotations block
_BRACE_GAP = 12  # gap from the longest bar to the total brace spine
_BRACE_W = 9  # how far the brace cusp pokes right
_BRACE_LABEL_GAP = 8  # gap from the brace cusp to its label
_CHAR_W = 7  # ~px per character at font-size 13 (label-width estimate)
_STAGE_HEAD_H = 22  # height of a stage-name heading row (before/after variant)
_STAGE_GAP = 18  # vertical gap between the two stage groups
_DIV_LIGHT = "0.75"  # sub-unit divider stroke width (fine common-unit grid)
_DIV_HEAVY = "2"  # original-ratio boundary divider stroke width (KAN-310)
_WORTH_GAP = 8  # gap from a grouped bar's right edge to its unit-worth label


_PANEL_STANDALONE = {
    "chart": check_chart_consistency,
    "solid": check_solid_consistency,
    "number_line": check_number_line_consistency,
    "cube_stack": check_cube_stack_consistency,
    "net": check_net_consistency,
    "grid": check_grid_consistency,
    "pattern": check_pattern_consistency,
}


def check_panels_consistency(spec: dict) -> dict[str, bool]:
    """Panel count/titles, no nesting, vector-only, plus each panel's own checks
    (prefixed ``panelN_``) for the figure types that can be checked from the spec alone."""
    panels = spec.get("panels") or []
    figures = [p.get("figure") or {} for p in panels]
    titles = [p.get("title") for p in panels if p.get("title")]
    checks = {
        "panel_count_2_to_4": 2 <= len(panels) <= 4,
        "panel_titles_unique": len(set(titles)) == len(titles),
        "no_nested_panels": all(f.get("type") != "panels" for f in figures),
        "panels_are_vector": all(f.get("type") not in ("raster", None) for f in figures),
    }
    for i, fig in enumerate(figures, 1):
        check = _PANEL_STANDALONE.get(str(fig.get("type")))
        if check:
            checks.update({f"panel{i}_{k}": v for k, v in check(fig).items()})
    return checks


def _panel_size(svg: str) -> tuple[float, float]:
    m = re.search(r'<svg[^>]*\swidth="([\d.]+)"[^>]*\sheight="([\d.]+)"', svg)
    return (float(m.group(1)), float(m.group(2))) if m else (300.0, 200.0)


def _render_panels(spec: dict) -> str:
    """Panels side by side (children keep their own scale), title above each, an arrow
    in each gap. Each child is embedded as a nested ``<svg>`` positioned by x/y."""
    gap, pad, head = 44, 12, 34 if any(p.get("title") for p in spec["panels"]) else 14
    if spec.get("title"):
        head += 22
    rendered = [render_svg(p["figure"]) for p in spec["panels"]]
    sizes = [_panel_size(svg) for svg in rendered]
    # A column is as wide as its figure or its title (~8 px/char), whichever is larger.
    cols = [
        max(w, 8 * len(p.get("title") or "") + 8)
        for p, (w, _) in zip(spec["panels"], sizes, strict=True)
    ]
    title_w = 8 * len(spec.get("title") or "") + 8
    width = round(max(pad * 2 + sum(cols) + gap * (len(cols) - 1), title_w))
    height = round(head + max(h for _, h in sizes) + pad)
    label = _esc(spec.get("title") or "panels")
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{label}" '
        f'font-family="Inter, system-ui, sans-serif" font-size="13">'
    ]
    if spec.get("title"):
        out.append(
            f'<text x="{width / 2:g}" y="18" text-anchor="middle" font-weight="600" '
            f'fill="{palette.INK}">{_esc(spec["title"])}</text>'
        )
    x = float(pad + (width - (pad * 2 + sum(cols) + gap * (len(cols) - 1))) / 2)
    tallest = max(h for _, h in sizes)
    for i, (panel, svg, (w, h), col) in enumerate(
        zip(spec["panels"], rendered, sizes, cols, strict=True)
    ):
        if panel.get("title"):
            out.append(
                f'<text x="{x + col / 2:g}" y="{head - 8}" text-anchor="middle" '
                f'font-weight="600" fill="{palette.INK}">{_esc(panel["title"])}</text>'
            )
        cy = head + (tallest - h) / 2  # centre shorter figures against the tallest
        out.append(svg.replace("<svg ", f'<svg x="{x + (col - w) / 2:g}" y="{cy:g}" ', 1))
        x += col
        if i < len(rendered) - 1:
            if spec.get("arrows", True):
                ay = head + tallest / 2
                out.append(
                    f'<path d="M {x + 8:g} {ay:g} L {x + gap - 12:g} {ay:g} M {x + gap - 20:g} '
                    f'{ay - 6:g} L {x + gap - 12:g} {ay:g} L {x + gap - 20:g} {ay + 6:g}" '
                    f'fill="none" stroke="{palette.INK}" stroke-width="1.8"/>'
                )
            x += gap
    out.append("</svg>")
    return "".join(out)


# A worked model is part of the solution, not the question: a bar model carries the units and
# values a pupil is meant to find ("1 unit = $36", the answer itself). It prints only in the
# answer key; every other figure (geometry, charts, solids, shaded fractions) is question data.
WORKED_MODEL_TYPES = frozenset({"bar_model", "bar_model_before_after"})


def is_worked_model(spec: dict | None) -> bool:
    """True for a figure that shows the solution (EXA-132): key only, never the student paper.
    A ``panels`` figure counts when any of its panels does."""
    if spec is None:
        return False
    if spec.get("type") == "panels":
        return any(is_worked_model(p.get("figure")) for p in spec.get("panels", []))
    return spec.get("type") in WORKED_MODEL_TYPES


def hides_worked_model(obj: dict, spec: dict | None) -> bool:
    """A *generated* question's worked model stays off the student paper. A sourced (bank)
    question prints its figures as the real paper did: there a model may be the question
    itself ("The model shows…"), so it is never hidden."""
    return obj.get("source_type") == "generated" and is_worked_model(spec)


def render_svg(spec: dict, given: dict | None = None, *, option: bool = False) -> str:
    """Render a diagram spec to a self-contained inline ``<svg>`` string.

    ``given`` (answer-key figures only): the figure the student was handed. In a
    completed ``geometry_figure`` everything *not* already in ``given`` is drawn in
    the answer ink with a heavier stroke, so the key shows what the student had to add.

    ``option``: the figure is one of an MCQ's picture options (EXA-199), so a chart may be drawn
    small to fit the 2 x 2 option grid (:func:`exam_engine.chart.render_chart_svg`).
    """
    dtype = spec.get("type")
    if dtype == "bar_model":
        return _render_bar_model(spec)
    if dtype == "bar_model_before_after":
        return _render_bar_model_before_after(spec)
    if dtype == "shaded_fraction":
        return _render_shaded_fraction(spec)
    if dtype == "geometry_figure":
        return _render_geometry_figure(spec, given)
    if dtype == "raster":
        return _render_raster(spec)
    if dtype == "chart":
        return render_chart_svg(spec, small=option)
    if dtype == "solid":
        return render_solid_svg(spec)
    if dtype == "number_line":
        return render_number_line_svg(spec)
    if dtype == "panels":
        return _render_panels(spec)
    if dtype == "cube_stack":
        return render_cube_stack_svg(spec)
    if dtype == "net":
        return render_net_svg(spec)
    if dtype == "grid":
        return render_grid_svg(spec)
    if dtype == "pattern":
        return render_pattern_svg(spec)
    raise ValueError(f"no SVG renderer for diagram type {dtype!r}")


def _esc(text: object) -> str:
    """Minimal XML text escaping (deterministic, order-fixed)."""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_raster(spec: dict) -> str:
    """Render a ``raster`` diagram (a sourced/ingested image) as an ``<img>``.

    Unlike the generated diagram families this is not an ``<svg>``: a sourced
    question carries its figure verbatim as an image reference (``asset_ref``,
    typically a self-contained ``data:`` URI so the PDF stays host-free, mirroring
    the V5 vendored-KaTeX precedent). The caller wraps the returned markup in
    ``<figure class="diagram">``, so we emit only the ``<img>`` element.
    """
    src = _esc(spec["asset_ref"])
    alt = _esc(spec.get("alt_text", ""))
    return f'<img src="{src}" alt="{alt}"/>'


def _render_bar_model(spec: dict) -> str:
    bars = spec["bars"]
    annotations = spec.get("annotations", [])

    total_bracket = spec.get("total_bracket")

    # Canvas spans the widest thing drawn: the longest bar / annotation, plus the
    # right-hand total brace and its label when present.
    max_bar_units = max((b["units"] for b in bars), default=1)
    max_ann_units = max((a.get("to_unit", a.get("from_unit", 0)) for a in annotations), default=0)
    span_units = max(max_bar_units, max_ann_units, 1)
    right = _LABEL_W + span_units * _UNIT_W
    if total_bracket:
        brace_x = _LABEL_W + max_bar_units * _UNIT_W + _BRACE_GAP
        label_x = brace_x + _BRACE_W + _BRACE_LABEL_GAP
        right = max(right, label_x + len(total_bracket["label"]) * _CHAR_W + 4)
    width = right + _PAD_RIGHT

    bars_block_h = len(bars) * _BAR_H + (len(bars) - 1) * _ROW_GAP if bars else 0
    ann_block_h = len(annotations) * _ANN_ROW_H
    height = _PAD_TOP + bars_block_h + (_ANN_GAP + ann_block_h if annotations else 0) + _PAD_TOP

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'font-family="Inter, system-ui, sans-serif" font-size="13">'
    ]

    # --- bars ---
    y = _PAD_TOP
    for bar in bars:
        units = bar["units"]
        label = bar["label"]
        bar_w = units * _UNIT_W
        text_y = y + _BAR_H // 2 + 4

        # Name label in the left gutter (right-aligned to the bar start).
        lines.append(
            f'<text x="{_LABEL_W - 8}" y="{text_y}" text-anchor="end">{_esc(label)}</text>'
        )
        # Outer bar rectangle.
        lines.append(
            f'<rect x="{_LABEL_W}" y="{y}" width="{bar_w}" height="{_BAR_H}" '
            f'fill="{palette.PAPER}" stroke="{palette.INK}" stroke-width="1.5"/>'
        )
        # Per-unit divider lines so units are countable.
        for u in range(1, units):
            x = _LABEL_W + u * _UNIT_W
            lines.append(
                f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + _BAR_H}" '
                f'stroke="{palette.INK}" stroke-width="0.75"/>'
            )
        y += _BAR_H + _ROW_GAP

    # --- total brace: a vertical curly brace across all bars → the total ---
    if total_bracket:
        y_top = _PAD_TOP
        y_bot = _PAD_TOP + bars_block_h
        y_mid = (y_top + y_bot) // 2
        bx = _LABEL_W + max_bar_units * _UNIT_W + _BRACE_GAP  # spine, near the bars
        cx = bx + _BRACE_W  # cusp, pointing right toward the label
        # Two cubic Béziers meeting at the cusp form a `}` (prongs left, cusp right).
        d = (
            f"M {bx} {y_top} C {cx} {y_top}, {bx} {y_mid}, {cx} {y_mid} "
            f"C {bx} {y_mid}, {cx} {y_bot}, {bx} {y_bot}"
        )
        lines.append(f'<path d="{d}" fill="none" stroke="{palette.INK}" stroke-width="1.25"/>')
        lines.append(
            f'<text x="{cx + _BRACE_LABEL_GAP}" y="{y_mid + 4}" text-anchor="start" '
            f'fill="{palette.INK}">{_esc(total_bracket["label"])}</text>'
        )

    # --- annotations (spanning braces + label under the bars) ---
    if annotations:
        y = _PAD_TOP + bars_block_h + _ANN_GAP
        for ann in annotations:
            from_u = ann.get("from_unit", 0)
            to_u = ann.get("to_unit", from_u)
            x1 = _LABEL_W + from_u * _UNIT_W
            x2 = _LABEL_W + to_u * _UNIT_W
            mid = (x1 + x2) // 2
            tick_y = y + 8
            # Span line with end ticks.
            lines.append(
                f'<line x1="{x1}" y1="{tick_y}" x2="{x2}" y2="{tick_y}" '
                f'stroke="{palette.INK}" stroke-width="1"/>'
            )
            lines.append(
                f'<line x1="{x1}" y1="{tick_y - 4}" x2="{x1}" y2="{tick_y + 4}" '
                f'stroke="{palette.INK}" stroke-width="1"/>'
            )
            lines.append(
                f'<line x1="{x2}" y1="{tick_y - 4}" x2="{x2}" y2="{tick_y + 4}" '
                f'stroke="{palette.INK}" stroke-width="1"/>'
            )
            lines.append(
                f'<text x="{mid}" y="{y + _ANN_ROW_H - 2}" text-anchor="middle" '
                f'fill="{palette.INK}">{_esc(ann["label"])}</text>'
            )
            y += _ANN_ROW_H

    lines.append("</svg>")
    return "".join(lines)


def _bafa_parts(bar: dict) -> int:
    """Original ratio-term count a before-after bar draws as (KAN-310).

    Falls back to ``units`` (one segment per common unit) when ``parts`` is absent
    or invalid, so a spec authored before the field still renders coherently.
    """
    p = bar.get("parts")
    return p if isinstance(p, int) and p >= 1 else int(bar["units"])


def _render_bar_model_before_after(spec: dict) -> str:
    """Render the before-after aid: two stacked stage groups (each a heading + its
    bars), the annotations below, and a vertical brace on the invariant person's bar.

    Two view modes (KAN-310), selected by ``spec["view_mode"]`` (default "grouped"):

    * **grouped** — draw each bar at ORIGINAL ratio granularity (``parts`` segments,
      one ``_UNIT_W`` wide each) with the A-bar carrying a "= Nu" label giving a
      segment's worth in common units. Bounded by the ratio terms, so coprime-ish
      ratios (before 7:1 → after 8:9, LCM 63) never explode into tiny cells.
    * **sliced** — the full common-unit grid (``units`` cells wide) with a HEAVY
      divider on the original-ratio boundaries and a LIGHT divider on the sub-units,
      so the original ratio stays visible over the fine grid.

    Pure + deterministic — integer coordinates only, reuses the ``bar_model``
    drawing style (rect + dividers + left-gutter label).
    """
    stages = spec["stages"]
    annotations = spec.get("annotations", [])
    total_bracket = spec.get("total_bracket")
    grouped = spec.get("view_mode", "grouped") != "sliced"

    def drawn_units(bar: dict) -> int:
        # Bar width in _UNIT_W multiples: original parts (grouped) vs common units.
        return _bafa_parts(bar) if grouped else int(bar["units"])

    def worth(bar: dict) -> int:
        # Common-unit worth of one drawn segment (exact by construction).
        return int(bar["units"]) // _bafa_parts(bar)

    all_bars = [bar for stage in stages for bar in stage["bars"]]
    span_units = max((drawn_units(b) for b in all_bars), default=1)
    right = _LABEL_W + span_units * _UNIT_W

    # In grouped mode the A bar (row 0) of each stage carries a unit-worth label to
    # its right; account for it in the canvas width.
    if grouped:
        for stage in stages:
            bars = stage["bars"]
            if bars:
                a_bar = bars[0]
                a_right = _LABEL_W + drawn_units(a_bar) * _UNIT_W
                worth_px = len(f"= {worth(a_bar)}u") * _CHAR_W
                right = max(right, a_right + _WORTH_GAP + worth_px)

    # B (invariant) sits at the second row of each stage; the last one anchors the
    # total brace. Its drawn width depends on the mode.
    b_after = stages[1]["bars"][1] if len(stages) > 1 and len(stages[1]["bars"]) > 1 else None
    brace_x = None
    if total_bracket and b_after is not None:
        b_after_right = _LABEL_W + drawn_units(b_after) * _UNIT_W
        brace_x = b_after_right + _BRACE_GAP
        label_x = brace_x + _BRACE_W + _BRACE_LABEL_GAP
        right = max(right, label_x + len(total_bracket["label"]) * _CHAR_W + 4)

    for ann in annotations:
        right = max(right, _LABEL_W + len(ann["label"]) * _CHAR_W + 4)

    stage_bars_h = 2 * _BAR_H + _ROW_GAP  # each stage has exactly two bars
    stage_group_h = _STAGE_HEAD_H + stage_bars_h
    ann_block_h = len(annotations) * _ANN_ROW_H
    height = (
        _PAD_TOP
        + stage_group_h
        + _STAGE_GAP
        + stage_group_h
        + (_ANN_GAP + ann_block_h if annotations else 0)
        + _PAD_TOP
    )
    width = right + _PAD_RIGHT

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'font-family="Inter, system-ui, sans-serif" font-size="13">'
    ]

    # Track the vertical extent of B bars so the brace can span the last one.
    last_b_top = last_b_bot = _PAD_TOP

    y = _PAD_TOP
    for stage in stages:
        # Stage heading.
        lines.append(
            f'<text x="{_LABEL_W - 8}" y="{y + _STAGE_HEAD_H - 6}" text-anchor="end" '
            f'font-weight="bold">{_esc(stage["name"])}</text>'
        )
        y += _STAGE_HEAD_H
        for row, bar in enumerate(stage["bars"]):
            units = int(bar["units"])
            label = bar["label"]
            bar_w = drawn_units(bar) * _UNIT_W
            text_y = y + _BAR_H // 2 + 4
            lines.append(
                f'<text x="{_LABEL_W - 8}" y="{text_y}" text-anchor="end">{_esc(label)}</text>'
            )
            lines.append(
                f'<rect x="{_LABEL_W}" y="{y}" width="{bar_w}" height="{_BAR_H}" '
                f'fill="{palette.PAPER}" stroke="{palette.INK}" stroke-width="1.5"/>'
            )
            if grouped:
                # One divider per original-ratio boundary — a small, bounded count.
                for u in range(1, _bafa_parts(bar)):
                    x = _LABEL_W + u * _UNIT_W
                    lines.append(
                        f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + _BAR_H}" '
                        f'stroke="{palette.INK}" stroke-width="{_DIV_HEAVY}"/>'
                    )
                if row == 0:  # A bar → label a segment's unit-worth (per-stage)
                    wx = _LABEL_W + bar_w + _WORTH_GAP
                    lines.append(
                        f'<text x="{wx}" y="{text_y}" text-anchor="start" '
                        f'fill="{palette.INK}">= {worth(bar)}u</text>'
                    )
            else:
                # Full common-unit grid: heavy on original-ratio boundaries, light
                # on the sub-units, so the ratio stays visible over the fine grid.
                group = units // _bafa_parts(bar)
                for u in range(1, units):
                    x = _LABEL_W + u * _UNIT_W
                    heavy = group > 0 and u % group == 0
                    sw = _DIV_HEAVY if heavy else _DIV_LIGHT
                    lines.append(
                        f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + _BAR_H}" '
                        f'stroke="{palette.INK}" stroke-width="{sw}"/>'
                    )
            if row == 1:  # B (the invariant person) — remember its extent
                last_b_top = y
                last_b_bot = y + _BAR_H
            y += _BAR_H + _ROW_GAP
        y += _STAGE_GAP - _ROW_GAP  # the trailing _ROW_GAP already added above

    # --- total brace on the invariant person's (B's) last bar → its amount ---
    if total_bracket and brace_x is not None:
        y_top = last_b_top
        y_bot = last_b_bot
        y_mid = (y_top + y_bot) // 2
        bx = brace_x
        cx = bx + _BRACE_W
        d = (
            f"M {bx} {y_top} C {cx} {y_top}, {bx} {y_mid}, {cx} {y_mid} "
            f"C {bx} {y_mid}, {cx} {y_bot}, {bx} {y_bot}"
        )
        lines.append(f'<path d="{d}" fill="none" stroke="{palette.INK}" stroke-width="1.25"/>')
        lines.append(
            f'<text x="{cx + _BRACE_LABEL_GAP}" y="{y_mid + 4}" text-anchor="start" '
            f'fill="{palette.INK}">{_esc(total_bracket["label"])}</text>'
        )

    # --- annotations (plain labelled lines under the stages) ---
    if annotations:
        y = _PAD_TOP + stage_group_h + _STAGE_GAP + stage_group_h + _ANN_GAP
        for ann in annotations:
            lines.append(
                f'<text x="{_LABEL_W}" y="{y + _ANN_ROW_H - 8}" text-anchor="start" '
                f'fill="{palette.INK}">{_esc(ann["label"])}</text>'
            )
            y += _ANN_ROW_H

    lines.append("</svg>")
    return "".join(lines)


# --- shaded_fraction (Fractions mandatory figure, plan D1) ------------------
# A shape partitioned into ``total_parts`` equal cells with ``shaded_parts``
# filled. rectangle → vertical strips; bar → horizontal strips; circle → equal
# pie sectors. Integer coordinates (circle sectors round trig to ints) → pure +
# deterministic. Palette matches the bar-model aid.

_SF_CELL = 40  # px per cell (rectangle strip width / bar row height)
_SF_RECT_H = 80  # rectangle total height
_SF_BAR_W = 72  # bar total width
_SF_CIRCLE_R = 60  # circle radius
_SF_PAD = 8  # padding around the figure
# Distinct fill vs stroke so every segment border stays visible (KAN-311):
# a grey shaded fill under a black outline; the white empty fill carries the
# same outline. All three differ, so shaded and unshaded segment borders are
# countable on screen and in a photocopy (EXA-135).
_SF_SHADE = palette.SHADE  # filled cell (grey fill)
_SF_EMPTY = palette.PAPER  # empty cell (white)
_SF_STROKE = palette.INK  # cell border (black outline)


def _render_shaded_fraction(spec: dict) -> str:
    """Render a ``shaded_fraction`` figure to a self-contained inline ``<svg>``."""
    shape = spec["shape"]
    total_parts = spec["total_parts"]
    shaded_parts = spec["shaded_parts"]
    if shape == "rectangle":
        return _render_sf_strips(total_parts, shaded_parts, horizontal=False)
    if shape == "bar":
        return _render_sf_strips(total_parts, shaded_parts, horizontal=True)
    if shape == "circle":
        return _render_sf_circle(total_parts, shaded_parts)
    raise ValueError(f"unknown shaded_fraction shape {shape!r}")


def _sf_header(width: int, height: int) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        f'font-family="Inter, system-ui, sans-serif" font-size="13">'
    )


def _render_sf_strips(total_parts: int, shaded_parts: int, *, horizontal: bool) -> str:
    """Rectangle (vertical strips) / bar (horizontal strips): equal cells, first
    ``shaded_parts`` filled."""
    cell = _SF_CELL
    if horizontal:
        fig_w, fig_h = _SF_BAR_W, cell * total_parts
    else:
        fig_w, fig_h = cell * total_parts, _SF_RECT_H
    width = fig_w + 2 * _SF_PAD
    height = fig_h + 2 * _SF_PAD

    lines: list[str] = [_sf_header(width, height)]
    for i in range(total_parts):
        fill = _SF_SHADE if i < shaded_parts else _SF_EMPTY
        if horizontal:
            x, y, cw, ch = _SF_PAD, _SF_PAD + i * cell, fig_w, cell
        else:
            x, y, cw, ch = _SF_PAD + i * cell, _SF_PAD, cell, fig_h
        lines.append(
            f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" '
            f'fill="{fill}" stroke="{_SF_STROKE}" stroke-width="1.5"/>'
        )
    lines.append("</svg>")
    return "".join(lines)


def _render_sf_circle(total_parts: int, shaded_parts: int) -> str:
    """Circle partitioned into ``total_parts`` equal pie sectors, first
    ``shaded_parts`` filled. Sector vertices round trig to integers so the SVG is
    byte-stable for a given spec."""
    r = _SF_CIRCLE_R
    cx = cy = _SF_PAD + r
    size = 2 * r + 2 * _SF_PAD

    lines: list[str] = [_sf_header(size, size)]

    if total_parts == 1:
        # A single "sector" is the whole circle — no partition lines to draw.
        fill = _SF_SHADE if shaded_parts >= 1 else _SF_EMPTY
        lines.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" '
            f'fill="{fill}" stroke="{_SF_STROKE}" stroke-width="1.5"/>'
        )
    else:

        def point(k: int) -> tuple[int, int]:
            # Start at the top (12 o'clock), sweep clockwise.
            angle = 2 * math.pi * k / total_parts - math.pi / 2
            return round(cx + r * math.cos(angle)), round(cy + r * math.sin(angle))

        for i in range(total_parts):
            x1, y1 = point(i)
            x2, y2 = point(i + 1)
            fill = _SF_SHADE if i < shaded_parts else _SF_EMPTY
            # Sector angle is 360/total_parts <= 180 for total_parts >= 2, so the
            # large-arc flag is always 0; sweep flag 1 draws the arc clockwise.
            d = f"M {cx} {cy} L {x1} {y1} A {r} {r} 0 0 1 {x2} {y2} Z"
            lines.append(f'<path d="{d}" fill="{fill}" stroke="{_SF_STROKE}" stroke-width="1.5"/>')

    lines.append("</svg>")
    return "".join(lines)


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


def _render_geometry_figure(spec: dict, given: dict | None = None) -> str:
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
