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

from . import palette
from .chart import check_chart_consistency, render_chart_svg
from .cube_stack import check_cube_stack_consistency, render_cube_stack_svg
from .geometry_figure import check_geometry_figure_consistency, render_geometry_figure_svg
from .grid import check_grid_consistency, render_grid_svg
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
        return render_geometry_figure_svg(spec, given)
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
