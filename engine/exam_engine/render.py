"""V5 — pure HTML renderers for the printable worksheet + answer key (ADR-0008).

Two pure functions turn a list of canonical question objects (plain ``dict``s)
into complete, self-contained HTML documents:

* :func:`render_worksheet_html` — the student sheet (questions, ``[n]`` marks,
  blank answer spaces, inline bar-model SVGs). No answers.
* :func:`render_answer_key_html` — the same questions plus worked
  ``solution_steps``, the typed final answer, and the M/A/B ``marking_scheme``.

Both share one markup/CSS/KaTeX core, so the on-screen preview and the Chromium
PDF (KAN-147) are produced from the *same* document — "preview matches print" is
structural, not a per-change claim.

Purity (ADR-0016): no clock, no RNG, no network, no per-call disk I/O. The
vendored KaTeX + print CSS/JS are read **once at import** and cached in module
globals; every ``render_*`` call is a deterministic function of ``(title,
questions)`` — same inputs give byte-identical HTML. Diagrams are reused verbatim
from :func:`exam_engine.diagram.render_svg`; nothing is re-rendered here.

Math convention: ``\\(…\\)`` inline, ``\\[…\\]`` display; ``$`` is currency
(never a KaTeX delimiter), so dollar amounts inside math are written ``\\$``.
"""

from __future__ import annotations

import base64
import hashlib
import html
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from . import compound, diagram, expression, tick_table
from .document import (
    GROUP_STEM,
    MARKS_PLACEMENTS,
    QUESTION_TYPES,
    block_marks,
    cover_page,
    has_content,
    in_key,
    is_unfilled_placeholder,
    key_options,
    marks_groups,
    number_from,
    numbered_blocks,
    paper_outline,
    paper_part,
    paper_placement,
    stem_groups,
    stem_sentence,
)
from .palette import ANSWER
from .units import printed_number, printed_unit

# ---------------------------------------------------------------------------
# Vendored assets — read ONCE at import (no per-call I/O; keeps render_* pure).
# ---------------------------------------------------------------------------

_ASSETS = Path(__file__).resolve().parent / "assets"
_KATEX = _ASSETS / "katex"

# The woff/ttf fallbacks reference files we do not vendor (woff2 only); strip
# them so the emitted CSS has no dangling external refs.
_FONT_FALLBACK_RE = re.compile(r',url\(fonts/[^)]+\.(?:woff|ttf)\) format\("[^"]+"\)')
# The woff2 url *with* its format hint: the replacement writes both, so the hint is never
# doubled (`format("woff2") format("woff2")` is invalid CSS: the browser drops the whole
# src and every formula fell back to Times — EXA-130).
_FONT_WOFF2_RE = re.compile(r'url\(fonts/([^)]+\.woff2)\)(?: format\("woff2"\))?')


def _inline_katex_css() -> str:
    """Load ``katex.min.css`` with every WOFF2 font inlined as a ``data:`` URI.

    Makes the document truly host-free: it typesets offline and inside a
    cross-origin iframe with no font requests.
    """
    css = (_KATEX / "katex.min.css").read_text(encoding="utf-8")
    css = _FONT_FALLBACK_RE.sub("", css)

    cache: dict[str, str] = {}

    def _to_data_uri(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in cache:
            raw = (_KATEX / "fonts" / name).read_bytes()
            cache[name] = base64.b64encode(raw).decode("ascii")
        return f'url(data:font/woff2;base64,{cache[name]}) format("woff2")'

    return _FONT_WOFF2_RE.sub(_to_data_uri, css)


def _read_js(name: str) -> str:
    """Read a vendored script, neutralising any ``</script>`` so it can be inlined."""
    text = (_KATEX / name).read_text(encoding="utf-8")
    return text.replace("</script>", "<\\/script>")


_WEIGHTS = ((400, "normal"), (400, "italic"), (600, "normal"), (700, "normal"))

# The one typeface, face by face: (weight, style, file, unicode-range). Each weight/style is
# Inter's latin subset plus one-glyph faces cut from Inter's own other subsets for the symbols
# a paper prints outside latin: the litre sign ℓ (latin-ext) and π (greek). The angle and
# parallel signs ∠ ∥ are in no Inter subset; they are maths symbols, so they come from
# KaTeX_Main (the maths face the project already embeds). All are declared as family "Inter",
# so no glyph ever falls back to a font the host happens to have (EXA-94, EXA-130).
FONT_FACES: tuple[tuple[int, str, str, str], ...] = tuple(
    face
    for weight, style in _WEIGHTS
    for face in (
        (weight, style, f"inter-latin-{weight}-{style}.woff2", ""),
        (weight, style, f"inter-ell-{weight}-{style}.woff2", "U+2113"),
        (weight, style, f"inter-pi-{weight}-{style}.woff2", "U+03C0"),
        (weight, style, "katex-angle.woff2", "U+2220,U+2225"),
    )
)


def _inline_font_css() -> str:
    """The one typeface (Inter, OFL) as ``@font-face`` rules with WOFF2 inlined as data URIs.

    Documents are self-contained, so the PDF and the print preview use exactly the font the
    editor does (EXA-94) with no font request and no dependence on the host's installed fonts.
    """
    faces = []
    for weight, style, file, unicode_range in FONT_FACES:
        raw = (_ASSETS / "fonts" / file).read_bytes()
        faces.append(
            '@font-face{font-family:"Inter";'
            f"font-style:{style};font-weight:{weight};font-display:block;"
            + (f"unicode-range:{unicode_range};" if unicode_range else "")
            + f"src:url(data:font/woff2;base64,{base64.b64encode(raw).decode('ascii')}) "
            'format("woff2")}'
        )
    return "\n".join(faces)


_FONT_CSS = _inline_font_css()
_KATEX_CSS = _inline_katex_css()


def font_css() -> str:
    """``@font-face`` rules for the document typeface (for pages the API assembles itself)."""
    return _FONT_CSS


_PRINT_CSS = (_ASSETS / "print.css").read_text(encoding="utf-8")
_KATEX_JS = _read_js("katex.min.js")
_AUTORENDER_JS = _read_js("auto-render.min.js")
# P6b: gives each printed page its own tally box (a no-op unless <main data-tally>).
_PAGINATE_JS = (
    (_ASSETS / "paginate.js").read_text(encoding="utf-8").replace("</script>", "<\\/script>")
)

# Inline bootstrap: run KaTeX auto-render over the body once the DOM is parsed,
# then flag completion so the PDF step (KAN-147) can wait for typesetting.
_BOOTSTRAP_JS = r"""
(function () {
  function run() {
    renderMathInElement(document.body, {
      delimiters: [
        { left: "\\(", right: "\\)", display: false },
        { left: "\\[", right: "\\]", display: true }
      ],
      throwOnError: false
    });
    document.documentElement.setAttribute("data-katex-rendered", "true");
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", run);
  } else {
    run();
  }
})();
"""


# ---------------------------------------------------------------------------
# Text helpers (pure).
# ---------------------------------------------------------------------------


def _esc(text: object) -> str:
    """Minimal HTML text escaping (order-fixed, deterministic)."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _mathify(text: str) -> str:
    """HTML-escape prose. Authored ``\\(…\\)`` math passes through for KaTeX; ratios and money
    stay plain text so the page keeps one typeface (EXA-94) — only real maths is typeset."""
    return _esc(text)


def _fmt_answer(answer: dict) -> str:
    """Format the typed canonical answer: plain text, except a fraction (KaTeX-delimited)."""
    atype = answer.get("type")
    if atype in ("integer", "decimal", "quantity"):
        unit = answer.get("unit") or ""
        shown = printed_number(answer)  # money and a stated dp at exactly their places
        if unit == "$":
            return f"${shown}"
        if unit == "%":
            return f"{shown}%"
        if unit == "degrees":
            return f"{shown}°"
        return f"{shown} {_esc(printed_unit(unit))}" if unit else shown
    if atype == "fraction":
        body = rf"\frac{{{answer['numerator']}}}{{{answer['denominator']}}}"
        unit = answer.get("unit") or ""
        if unit == "$":
            return rf"\(\${body}\)"
        if unit:
            return rf"\({body}\ {expression.unit_latex(_esc(unit))}\)"
        return rf"\({body}\)"
    if atype == "expression":
        return rf"\({expression.to_latex(answer)}\)"
    if atype == "ratio":
        return " : ".join(str(p) for p in answer.get("parts", []))
    if atype == "set":
        return ", ".join(_esc(v) for v in answer.get("values", []))
    if atype == "text":
        return _esc(answer.get("text", ""))
    if atype == "tick_table":
        return _esc(tick_table.summary(answer))
    if atype == "compound":  # 2 h 35 min (EXA-198)
        return _esc(compound.text(answer))
    if atype == "choice":
        correct = answer.get("correct")
        opt = next((o for o in answer.get("options", []) if o.get("label") == correct), None)
        label = _esc(correct)
        if opt and opt.get("text"):
            return f"({label}) {_mathify(opt['text'])}"
        return f"({label})"
    return _esc(str(answer))


def _render_options(answer: dict, *, reveal_correct: bool) -> list[str]:
    """The ``<ol class="options">`` block for an MCQ ``answer`` (A3).

    Options are question content (the choices themselves) — rendered on both the
    worksheet and the answer key. Only which one is ``correct`` is secret, so
    ``reveal_correct`` (the answer-key branch) is the sole gate on the
    ``option-correct`` class.

    Text options print as one column under the stem, as on every real Booklet A (EXA-141, even
    short numbers); picture options keep a 2 x 2 grid (``options-grid``).
    """
    correct = answer.get("correct")
    opts = answer.get("options", [])
    grid = any(o.get("diagram") for o in opts)
    out: list[str] = ['<ol class="options options-grid">' if grid else '<ol class="options">']
    for opt in opts:
        is_correct = reveal_correct and opt.get("label") == correct
        cls = "option option-correct" if is_correct else "option"
        out.append(f'<li class="{cls}">')
        out.append(f'<span class="option-label">({_esc(opt["label"])})</span>')
        if opt.get("text"):
            out.append(f'<span class="option-text">{_mathify(opt["text"])}</span>')
        if opt.get("diagram"):
            svg = diagram.render_svg(opt["diagram"], option=True)  # small charts (EXA-199)
            out.append(f'<figure class="diagram">{svg}</figure>')
        out.append("</li>")
    out.append("</ol>")
    return out


_TICK = (
    '<svg class="tick" viewBox="0 0 16 16" width="16" height="16" role="img" aria-label="tick">'
    f'<path d="M2.5 8.5l3.5 3.5L13.5 3.5" fill="none" stroke="{ANSWER}" stroke-width="2.2"/></svg>'
)


def _render_tick_table(answer: dict, *, reveal: bool) -> str:
    """A ``tick_table`` answer (EXA-158): the statements with a box per column, empty on the
    student paper and ticked in the key."""
    columns = answer["columns"]
    heads = "".join(f'<th scope="col">{_esc(c)}</th>' for c in columns)
    rows = "".join(
        f'<tr><td class="tick-statement">{_mathify(r["statement"])}</td>'
        + "".join(
            f'<td class="tick-box">{_TICK if reveal and r["tick"] == c else ""}</td>'
            for c in columns
        )
        + "</tr>"
        for r in answer["rows"]
    )
    return (
        '<table class="tick-table"><thead><tr><th scope="col">Statement</th>'
        f"{heads}</tr></thead><tbody>{rows}</tbody></table>"
    )


# Answers the pupil gives on the question itself: no Ans: line and no working space.
_NO_LINE = ("choice", "construction", "tick_table")


# ---------------------------------------------------------------------------
# Paper layout (P2): working space, the Ans: line and where the marks print.
# ---------------------------------------------------------------------------


class Layout:
    """How a question prints on a *paper* (document): marks placement, working space and the
    answer line. ``None`` everywhere else (the classic worksheet keeps its old look)."""

    def __init__(
        self,
        placement: str = "answer",
        space_mm: int | None = None,
        ans_unit: str | None = None,
    ) -> None:
        self.placement = placement if placement in MARKS_PLACEMENTS else "answer"
        self.space_mm = space_mm
        self.ans_unit = ans_unit


def default_space_mm(marks: int | None) -> int:
    """Blank working space for a question worth ``marks``: 20 mm plus 15 mm a mark."""
    return 20 + 15 * max(marks if marks is not None else 2, 1)


_UNIT_SUP = {
    "cm^2": "cm<sup>2</sup>",
    "m^2": "m<sup>2</sup>",
    "cm^3": "cm<sup>3</sup>",
    "m^3": "m<sup>3</sup>",
}


def unit_parts(unit: str | None) -> tuple[str, str]:
    """``(before, after)`` the blank on the Ans: line for ``unit``: ``$`` goes before, a
    degree sign, ``%`` and words go after, area/volume units get a real superscript."""
    if not unit:
        return "", ""
    if unit == "$":
        return "$", ""
    if unit == "degrees":
        return "", "°"
    if unit == "%":
        return "", "%"
    return "", _UNIT_SUP.get(unit, _esc(printed_unit(unit)))


def answer_pair(answer: dict | None) -> tuple[str, str] | None:
    """A ``compound`` answer's two units (EXA-198), which its Ans: line prints after two
    blanks (``Ans: ____ h ____ min``); ``None`` for every other answer."""
    if (answer or {}).get("type") != "compound":
        return None
    return compound.units(answer)  # type: ignore[arg-type]


def _answer_line(
    layout: Layout,
    unit: str | None,
    label: str,
    marks: int | None,
    fallback: str = "",
    pair: tuple[str, str] | None = None,
) -> str:
    """``Ans: (a) $ ______ cm [2]`` — the unit is printed so students need not choose one.
    A two-unit answer (``pair``) gets two shorter blanks, ``____ h ____ min``, unless the block
    sets its own unit."""
    before, after = unit_parts(layout.ans_unit if layout.ans_unit is not None else unit or fallback)
    show_marks = marks is not None and layout.placement in ("answer", "both")
    tag = f"({_esc(label)}) " if label else ""
    if pair is not None and layout.ans_unit is None:
        blanks = "".join(
            '<span class="ans-blank" style="flex-basis:28mm"></span>'
            f'<span class="ans-unit">{unit_parts(u)[1]}</span>'
            for u in pair
        )
    else:
        blanks = (
            (f'<span class="ans-pre">{before}</span>' if before else "")
            + '<span class="ans-blank"></span>'
            + (f'<span class="ans-unit">{after}</span>' if after else "")
        )
    return (
        '<div class="answer-line"><span class="ans-label">Ans:</span>'
        + (f'<span class="ans-part">{tag.strip()}</span>' if tag else "")
        + blanks
        + (f'<span class="marks">[{marks}]</span>' if show_marks else "")
        + "</div>"
    )


def _marks_beside(layout: Layout | None, answer_key: bool, has_line: bool = True) -> bool:
    """Whether [n] prints beside the question text: always in the key and off a paper, else when
    the placement asks for it, or for ``answer`` when the part has no Ans: line to carry it."""
    if layout is None or answer_key:
        return True
    return layout.placement in ("question", "both") or (
        layout.placement == "answer" and not has_line
    )


def _answer_space(layout: Layout | None, marks: int | None) -> str:
    if layout is None:
        return (
            '<div class="answer-space" aria-hidden="true" '
            f'style="--marks:{marks if marks is not None else 1}"></div>'
        )
    mm = layout.space_mm if layout.space_mm is not None else default_space_mm(marks)
    return f'<div class="answer-space" aria-hidden="true" style="height:{mm}mm"></div>'


# ---------------------------------------------------------------------------
# Fragment builders (pure).
# ---------------------------------------------------------------------------


def _render_part_head(
    part: dict,
    *,
    multipart: bool,
    answer_key: bool,
    layout: Layout | None = None,
    hide_worked: bool = False,
) -> list[str]:
    """The ``.part`` block (optional label, text, right-aligned marks) + diagram.

    ``marks`` is optional (A5): the ``[n]`` bracket is emitted only when present,
    never fabricated. ``answer_key`` gates whether an MCQ's ``options`` (A3)
    reveal the ``correct`` one.
    """
    out: list[str] = ['<div class="part">']
    if multipart and part.get("label"):
        out.append(f'<span class="part-label">({_esc(part["label"])})</span>')
    out.append(f'<div class="part-text">{_mathify(part["text"])}</div>')
    marks = part.get("marks")
    # On a paper the [n] sits beside the question and/or the Ans: line (the key always has it).
    # A part with no Ans: line (MCQ, construction) has nowhere else, so it keeps it here.
    has_line = (part.get("answer") or {}).get("type") not in _NO_LINE
    if marks is not None and _marks_beside(layout, answer_key, has_line):
        out.append(f'<span class="marks">[{marks}]</span>')
    out.append("</div>")

    # The figure belongs to the question, so it comes before an MCQ's options (P8b).
    spec = part.get("diagram")
    if spec is not None and (answer_key or not (hide_worked and diagram.is_worked_model(spec))):
        out.append(f'<figure class="diagram">{diagram.render_svg(spec)}</figure>')

    answer = part.get("answer") or {}
    if answer.get("type") == "choice":
        out.extend(_render_options(answer, reveal_correct=answer_key))
    elif answer.get("type") == "tick_table":
        out.append(_render_tick_table(answer, reveal=answer_key))
    return out


class KeyOptions(NamedTuple):
    """How the answer key prints (P5). The defaults are the full, pre-P5 key."""

    show_question: bool = True
    show_scheme: bool = True
    layout: str = "full"
    show_marks: bool = False  # compact only (EXA-159)
    one_mark_working: bool = True  # compact only (EXA-159)


def _key_options(doc: dict) -> KeyOptions:
    return KeyOptions(**key_options(doc))


def _render_solution(
    part: dict, q_diagram: dict | None = None, *, show_scheme: bool = True
) -> list[str]:
    """Answer-key-only: worked steps + final answer + (optionally) the M/A/B marking scheme."""
    out: list[str] = ['<div class="solution">']

    out.append('<ol class="solution-steps">')
    for step in part.get("solution_steps", []):
        out.append(f'<li class="step">{_mathify(step["text"])}</li>')
    out.append("</ol>")

    answer = part["answer"]
    if answer["type"] == "construction":
        # The answer *is* a figure: draw the completed construction.
        # Anything the student had to add is drawn in the answer accent.
        svg = diagram.render_svg(answer["diagram"], given=part.get("diagram") or q_diagram)
        out.append(f'<figure class="diagram answer-diagram">{svg}</figure>')
    elif answer["type"] != "tick_table":  # the ticked table is the answer, printed with the part
        out.append(f'<p class="final-answer">Answer: {_fmt_answer(answer)}</p>')

    if show_scheme:
        out.append('<ul class="marking-scheme">')
        for mark in part.get("marking_scheme", []):
            mtype = mark["type"]
            out.append(
                '<li class="mark">'
                f'<span class="mark-type mark-{mtype}">{mtype}{mark["mark"]}</span>'
                f'<span class="mark-desc">{_esc(mark["description"])}</span>'
                "</li>"
            )
        out.append("</ul>")

    out.append("</div>")
    return out


def _render_table_cell(cell: object, parts: list[dict], *, answer_key: bool) -> str:
    if isinstance(cell, dict):  # {"answer_for": part.label}
        if not answer_key:
            return '<span class="table-blank" aria-hidden="true"></span>'
        part = next((p for p in parts if p["label"] == cell["answer_for"]), None)
        return _fmt_answer(part["answer"]) if part else ""
    if cell is None:
        return ""
    return _mathify(str(cell))


def _render_table(table: dict, parts: list[dict], *, answer_key: bool) -> str:
    """A real ``<table>``; ``answer_for`` cells are blank on the worksheet and
    filled with the bound part's answer in the answer key (A6)."""
    out = ['<table class="content-table">']
    if table.get("caption"):
        out.append(f"<caption>{_mathify(table['caption'])}</caption>")
    headers = table.get("headers")
    if headers:
        cells = "".join(f"<th>{_mathify(str(h)) if h is not None else ''}</th>" for h in headers)
        out.append(f"<thead><tr>{cells}</tr></thead>")
    out.append("<tbody>")
    for row in table["rows"]:
        cells = "".join(
            f"<td>{_render_table_cell(c, parts, answer_key=answer_key)}</td>" for c in row
        )
        out.append(f"<tr>{cells}</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _render_question_item(
    obj: dict,
    *,
    answer_key: bool,
    tag: str = "li",
    layout: Layout | None = None,
    answer_area: bool = True,
    key: KeyOptions | None = None,
) -> list[str]:
    """One question's markup (stem, shared figure/table, parts, answer space or solution).

    ``tag`` is ``li`` inside a flat ``<ol class="questions">`` list, or ``section`` when a
    document interleaves questions with rich text (numbering is a CSS counter either way).
    """
    out: list[str] = []
    parts = obj["question"]["parts"]
    multipart = len(parts) > 1
    if answer_key and key is not None and not key.show_question:
        return _render_key_only_item(obj, tag, key)
    out.append(f'<{tag} class="question">')
    stem = obj["question"].get("stem")
    if stem:
        out.append(f'<p class="question-stem">{_mathify(stem)}</p>')
    q_diagram = obj["question"].get("diagram")
    # A worked model (bar model) shows the solution: the student paper never prints it (EXA-132).
    hide_worked = obj.get("source_type") == "generated"
    if q_diagram is not None and (answer_key or not diagram.hides_worked_model(obj, q_diagram)):
        out.append(f'<figure class="diagram">{diagram.render_svg(q_diagram)}</figure>')
    q_table = obj["question"].get("table")
    if q_table is not None:
        out.append(_render_table(q_table, parts, answer_key=answer_key))
    for part in parts:
        out.extend(
            _render_part_head(
                part,
                multipart=multipart,
                answer_key=answer_key,
                layout=layout,
                hide_worked=hide_worked,
            )
        )
        if answer_key:
            out.extend(
                _render_solution(part, q_diagram, show_scheme=key is None or key.show_scheme)
            )
        elif answer_area and (part.get("answer") or {}).get("type") not in _NO_LINE:
            # MCQ parts have nothing to hand-write beyond circling a letter
            # (the options themselves were already rendered by
            # _render_part_head) — only constructed-response parts get a
            # blank answer-space filler (and, on a paper, the Ans: line).
            out.append(_answer_space(layout, part.get("marks", 1)))
            if layout is not None:
                answer = part.get("answer") or {}
                out.append(
                    _answer_line(
                        layout,
                        answer.get("unit"),
                        part.get("label") if multipart else "",
                        part.get("marks"),
                        pair=answer_pair(answer),
                    )
                )
    out.append(f"</{tag}>")
    return out


def _key_only_head(label: str | None, marks: int | None) -> str:
    """The ``(a) … [2]`` line that stands in for a hidden question part in the key."""
    lab = f'<span class="part-label">({_esc(label)})</span>' if label else ""
    mk = f'<span class="marks">[{marks}]</span>' if marks is not None else ""
    return f'<div class="part key-only-head">{lab}{mk}</div>'


def _render_key_only_item(obj: dict, tag: str, key: KeyOptions) -> list[str]:
    """A templated question in a key that hides the question text: number, steps, answer."""
    parts = obj["question"]["parts"]
    q_diagram = obj["question"].get("diagram")
    out = [f'<{tag} class="question key-only">']
    # The question text is hidden here, but a worked model is part of the solution: keep it.
    for spec in (q_diagram, *(p.get("diagram") for p in parts)):
        if diagram.hides_worked_model(obj, spec):
            out.append(f'<figure class="diagram">{diagram.render_svg(spec)}</figure>')
    for part in parts:
        out.append(_key_only_head(part.get("label") if len(parts) > 1 else None, part.get("marks")))
        if part["answer"]["type"] == "tick_table":
            out.append(_render_tick_table(part["answer"], reveal=True))
        out.extend(_render_solution(part, q_diagram, show_scheme=key.show_scheme))
    out.append(f"</{tag}>")
    return out


def _render_questions(questions: list[dict], *, answer_key: bool) -> str:
    """The ``<ol class="questions">`` body, in the given (tray) order."""
    out: list[str] = ['<ol class="questions">']
    for obj in questions:
        out.extend(_render_question_item(obj, answer_key=answer_key))
    out.append("</ol>")
    return "".join(out)


def _total_marks(questions: list[dict]) -> int:
    """Sheet total = sum of each question's ``total_marks`` (settled default)."""
    return sum(obj["question"]["total_marks"] for obj in questions)


def inline_script_hashes() -> list[str]:
    """CSP ``'sha256-…'`` source expressions for every inline ``<script>`` the print HTML carries.

    The four scripts (KaTeX, auto-render, the bootstrap, the P6b paginator) are static per engine
    release, so a host page that embeds the print document (the editor's preview iframe inherits
    its parent's policy) can allow exactly these by hash instead of ``'unsafe-inline'``.
    """
    return [
        "'sha256-"
        + base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode("ascii")
        + "'"
        for js in (_KATEX_JS, _AUTORENDER_JS, _BOOTSTRAP_JS, _PAGINATE_JS)
    ]


def _document(
    *,
    root_class: str,
    title: str,
    header_html: str,
    body_html: str,
    tally: bool = False,
    foot_tag: str | None = None,
) -> str:
    """Assemble the shared self-contained HTML shell around a rendered body.

    ``foot_tag`` (a paper only; ``""`` for no left-hand tag) hands the paper to the paginator,
    which lays it out page by page with a footer on every question page (EXA-138); ``tally``
    also gives each of those pages its tally box (P6b)."""
    paginate = foot_tag is not None
    attrs = (" data-paginate" if paginate else "") + (" data-tally" if tally else "")
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        f"<style>{_FONT_CSS}</style>\n"
        f"<style>{_KATEX_CSS}</style>\n"
        f"<style>{_PRINT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        f'<main class="{root_class}"{attrs}>\n'
        f"{header_html}\n"
        f"{body_html}\n"
        "</main>\n"
        f"{_TALLY_TEMPLATE if tally else ''}"
        f"{_page_foot_template(foot_tag) if foot_tag is not None else ''}"
        f"<script>{_KATEX_JS}</script>\n"
        f"<script>{_AUTORENDER_JS}</script>\n"
        f"<script>{_BOOTSTRAP_JS}</script>\n"
        f"<script>{_PAGINATE_JS}</script>\n"
        "</body>\n"
        "</html>\n"
    )


def _page_foot_template(tag: str) -> str:
    """The footer the paginator puts on every question page (EXA-138): an optional tag on the
    left, the page number in the centre, "(Go on to the next page)" and the tally box on the
    right. The paginator fills in the number and leaves "Go on" off the last page."""
    return (
        '<template id="page-foot-template"><footer class="page-foot">'
        f'<span class="foot-tag">{_esc(tag)}</span>'
        '<span class="foot-num"></span>'
        '<span class="foot-end"><span class="foot-go">(Go on to the next page)</span></span>'
        "</footer></template>\n"
    )


# ---------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------


def render_worksheet_html(title: str, questions: list[dict]) -> str:
    """Render the printable student worksheet as a self-contained HTML document."""
    header = (
        '<header class="sheet-header">'
        f'<h1 class="sheet-title">{_esc(title)}</h1>'
        '<p class="sheet-meta">'
        '<span class="field-name">Name: ______________</span>'
        f'<span class="field-marks">Total: {_total_marks(questions)} marks</span>'
        "</p>"
        "</header>"
    )
    body = _render_questions(questions, answer_key=False)
    return _document(root_class="sheet worksheet", title=title, header_html=header, body_html=body)


def render_answer_key_html(title: str, questions: list[dict]) -> str:
    """Render the answer key (questions + worked solutions) as self-contained HTML."""
    key_title = f"{title} — Answer Key"
    header = (
        '<header class="sheet-header">'
        f'<h1 class="sheet-title">{_esc(key_title)}</h1>'
        '<p class="sheet-meta">'
        f'<span class="field-marks">Total: {_total_marks(questions)} marks</span>'
        "</p>"
        "</header>"
    )
    body = _render_questions(questions, answer_key=True)
    return _document(
        root_class="sheet answer-key", title=key_title, header_html=header, body_html=body
    )


# ---------------------------------------------------------------------------
# Documents (W1b): rich text + templated questions, one continuous numbering.
# ---------------------------------------------------------------------------

_MARK_TAGS = {"bold": "strong", "italic": "em", "underline": "u"}
# Document heading levels 1-3 sit under the sheet title (h1): render as h2-h4.
_HEADING_TAGS = {1: "h2", 2: "h3", 3: "h4"}


# Resolves an asset id to ``(mime, bytes)``, or ``None`` when it is missing. Supplied by the
# API (the engine is storage-agnostic); images are inlined as ``data:`` URIs because headless
# Chromium renders the page from ``set_content`` with no origin to fetch from.
AssetResolver = Callable[[str], "tuple[str, bytes] | None"]


def _render_image(node: dict, assets: AssetResolver | None) -> str:
    attrs = node["attrs"]
    found = assets(attrs["asset_id"]) if assets else None
    if found is None:
        # Visible in every mode: a missing figure must never silently print as nothing.
        return '<p class="missing-image">[image unavailable]</p>'
    mime, data = found
    src = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    width = int(attrs.get("width_pct") or 100)
    alt = html.escape(attrs.get("alt") or "", quote=True)  # attribute context: quotes too
    return (
        f'<figure class="doc-image"><img src="{src}" alt="{alt}" style="width:{width}%"></figure>'
    )


def _render_inline(nodes: list[dict]) -> str:
    out: list[str] = []
    for node in nodes:
        if node["type"] == "hardBreak":
            out.append("<br>")
            continue
        if node["type"] == "math":
            # Escaped, then typeset by the KaTeX bootstrap (trust off: \href etc. are inert).
            out.append(f'<span class="doc-math">\\({_esc(node["attrs"]["latex"])}\\)</span>')
            continue
        html = _mathify(node["text"])
        for mark in node.get("marks", []):
            tag = _MARK_TAGS[mark["type"]]
            html = f"<{tag}>{html}</{tag}>"
        out.append(html)
    return "".join(out)


def _render_rich_block(node: dict, assets: AssetResolver | None = None) -> str:
    """Serialise one whitelisted (schema-validated) rich-text node to escaped HTML."""
    kind = node["type"]
    if kind == "heading":
        tag = _HEADING_TAGS[node["attrs"]["level"]]
        return f'<{tag} class="doc-heading">{_render_inline(node.get("content", []))}</{tag}>'
    if kind == "paragraph":
        return f"<p>{_render_inline(node.get('content', []))}</p>"
    if kind in ("bulletList", "orderedList"):
        tag = "ul" if kind == "bulletList" else "ol"
        start = (node.get("attrs") or {}).get("start")
        attr = f' start="{int(start)}"' if tag == "ol" and start not in (None, 1) else ""
        items = "".join(
            "<li>" + "".join(_render_rich_block(c, assets) for c in li["content"]) + "</li>"
            for li in node["content"]
        )
        return f"<{tag}{attr}>{items}</{tag}>"
    if kind == "image":
        return _render_image(node, assets)
    if kind == "pageBreak":
        return '<div class="page-break"></div>'
    raise ValueError(f"not a rich-text node: {kind!r}")  # pragma: no cover - schema-gated


def _render_group_stem(
    node: dict, numbers: list[int], assets: AssetResolver | None, tag: str = "div"
) -> str:
    """A shared stem (EXA-90): the lead line derived from its questions' numbers, then the
    authored text and figures. It is not numbered and keeps with the question after it."""
    lead = stem_sentence(numbers)
    head = f'<p class="group-lead">{lead}</p>' if lead else ""
    body = "".join(_render_rich_block(c, assets) for c in node["content"])
    return f'<{tag} class="group-stem">{head}<div class="group-body">{body}</div></{tag}>'


def _render_freeform_item(
    node: dict,
    *,
    answer_key: bool,
    tag: str = "section",
    assets: AssetResolver | None = None,
    layout: Layout | None = None,
    key: KeyOptions | None = None,
    mcq: bool = False,
) -> list[str]:
    """A teacher-written question (W2a): body + ``[marks]``, then answer space or key answer.

    Free-form blocks carry no verification, so nothing here claims any. In the key an empty
    answer prints a quiet placeholder, so a blank is never mistaken for a written answer.

    An unwritten generator placeholder in a multiple-choice section (``mcq``, printed only
    when the teacher chose to print anyway, EXA-137) keeps its number and marks over a blank
    gap the teacher can write into, with no Ans: line: an MCQ never has one.
    """
    attrs = node["attrs"]
    if mcq and not answer_key and is_unfilled_placeholder(node):
        marks = attrs.get("marks")
        return [
            f'<{tag} class="question freeform unwritten">',
            '<div class="part"><div class="part-text"></div>',
            f'<span class="marks">[{marks}]</span>'
            if marks is not None and (layout is None or layout.placement != "none")
            else "",
            "</div>",
            _answer_space(layout, marks),
            f"</{tag}>",
        ]
    parts = [c for c in node["content"] if c.get("type") == "freeformPart"]
    body = "".join(
        _render_rich_block(b, assets) for b in node["content"] if b.get("type") != "freeformPart"
    )
    hide = answer_key and key is not None and not key.show_question
    if parts:
        return _render_freeform_parts(node, parts, body, answer_key, tag, assets, layout, hide)
    marks = attrs.get("marks")
    if hide:
        out = [f'<{tag} class="question freeform key-only">', _key_only_head(None, marks)]
        out.extend(_freeform_answer(attrs, marks, answer_key, assets, layout, ""))
        out.append(f"</{tag}>")
        return out
    out = [f'<{tag} class="question freeform">', '<div class="part">']
    out.append(f'<div class="part-text">{body}</div>')
    if marks is not None and _marks_beside(layout, answer_key):
        out.append(f'<span class="marks">[{marks}]</span>')
    out.append("</div>")
    out.extend(_freeform_answer(attrs, marks, answer_key, assets, layout, ""))
    out.append(f"</{tag}>")
    return out


def _freeform_answer(
    attrs: dict,
    marks: int | None,
    answer_key: bool,
    assets: AssetResolver | None,
    layout: Layout | None,
    label: str,
) -> list[str]:
    """The key's written answer (or a placeholder), or the student's space + Ans: line."""
    if answer_key:
        answer = (attrs.get("answer") or {}).get("content", [])
        if answer:
            inner = "".join(_render_rich_block(b, assets) for b in answer)
            return [f'<div class="solution teacher-answer">{inner}</div>']
        return ['<p class="no-answer">No answer written yet</p>']
    out = [_answer_space(layout, marks if marks is not None else 2)]
    if layout is not None:
        out.append(_answer_line(layout, None, label, marks))
    return out


def _render_freeform_parts(
    node: dict,
    parts: list[dict],
    body: str,
    answer_key: bool,
    tag: str,
    assets: AssetResolver | None,
    layout: Layout | None,
    hide_question: bool = False,
) -> list[str]:
    """A multi-part free-form question (P3): the stem, then (a), (b)… each with its own
    working space, Ans: line and marks. The label is the part's position."""
    out = [f'<{tag} class="question freeform multipart{" key-only" if hide_question else ""}">']
    # Each part is a unit the paginator may break between (P6c): the stem travels with part (a).
    out.append(f'<div class="part-unit" data-pm="{_part_marks(parts[0])}">' if parts else "")
    if not hide_question:
        out.append(f'<div class="part"><div class="part-text">{body}</div></div>')
    placement = layout.placement if layout else "question"
    head_layout = Layout(placement)
    for i, part in enumerate(parts):
        letter = chr(ord("a") + i)
        pattrs = part["attrs"]
        marks = pattrs.get("marks")
        if i:
            out.append(f'<div class="part-unit" data-pm="{_part_marks(part)}">')
        if hide_question:
            out.append(_key_only_head(letter, marks))
        else:
            text = "".join(_render_rich_block(b, assets) for b in part["content"])
            out.append('<div class="part">')
            out.append(f'<span class="part-label">({letter})</span>')
            out.append(f'<div class="part-text">{text}</div>')
            if marks is not None and _marks_beside(head_layout, answer_key):
                out.append(f'<span class="marks">[{marks}]</span>')
            out.append("</div>")
        part_layout = Layout(placement, pattrs.get("space_mm"), pattrs.get("ans_unit"))
        out.extend(_freeform_answer(pattrs, marks, answer_key, assets, part_layout, letter))
        out.append("</div>")
    out.append(f"</{tag}>")
    return out


def _part_marks(part: dict) -> int:
    return int(part["attrs"].get("marks") or 0)


def _block_layout(node: dict, placement: str) -> Layout:
    attrs = node["attrs"]
    return Layout(placement, attrs.get("space_mm"), attrs.get("ans_unit"))


def _render_numbered_blocks(
    blocks: list[dict],
    *,
    answer_key: bool,
    assets: AssetResolver | None = None,
    placement: str = "answer",
    key: KeyOptions | None = None,
    numbers: list[int] | None = None,
    stems: dict[int, str] | None = None,
) -> str:
    """The ``<ol class="questions">`` body for document question blocks (both kinds).

    ``numbers`` gives each block's number on the paper; the answer key passes it so a question
    left out of the key does not renumber the ones after it. ``stems`` maps a block's index to
    the shared stem printed before it (EXA-90).
    """
    out: list[str] = ['<ol class="questions">']
    for i, node in enumerate(blocks):
        if stems and i in stems:
            out.append(stems[i])
        if node["type"] == "freeformQuestion":
            item = _render_freeform_item(
                node,
                answer_key=answer_key,
                tag="li",
                assets=assets,
                layout=_block_layout(node, placement),
                key=key,
            )
        else:
            item = _render_question_item(
                node["attrs"]["question"],
                answer_key=answer_key,
                layout=_block_layout(node, placement),
                key=key,
            )
        if numbers is not None:
            item[0] = item[0].replace("<li ", f'<li style="counter-reset: q {numbers[i] - 1}" ', 1)
        out.extend(item)
    out.append("</ol>")
    return "".join(out)


def _doc_total_marks(blocks: list[dict]) -> int:
    return sum(
        _freeform_marks(n)
        if n["type"] == "freeformQuestion"
        else n["attrs"]["question"]["question"]["total_marks"]
        for n in blocks
    )


def _freeform_marks(node: dict) -> int:
    parts = [c for c in node["content"] if c.get("type") == "freeformPart"]
    if parts:
        return sum(p["attrs"].get("marks") or 0 for p in parts)
    return node["attrs"].get("marks") or 0


# A teacher's own section title prints; the generic labels the templates use ("Section A",
# "Booklet B") do not, as real papers print no such label above the header (EXA-139).
_GENERIC_TITLE = re.compile(r"^\s*(section|booklet|part)\s+([a-z]|\d{1,2})\s*$", re.IGNORECASE)


def _marks_word(n: int) -> str:
    return f"{n} mark" if n == 1 else f"{n} marks"


def _range_sentence(first: int, last: int, marks: int) -> str:
    """ "Questions <b>1</b> to <b>10</b> carry 1 mark each." (one question: "carries")."""
    if first == last:
        return f"Question <b>{first}</b> carries {_marks_word(marks)}."
    joiner = "and" if last == first + 1 else "to"
    return f"Questions <b>{first}</b> {joiner} <b>{last}</b> carry {_marks_word(marks)} each."


_BRACKETS_SENTENCE = (
    "The number of marks available is shown in brackets [ ] at the end of each question or "
    "part question."
)


def section_sentence(info: dict) -> str:
    """The marks sentence of a section header (EXA-139), from the derived range and marks.

    A section whose questions print their own [n] and differ in marks (or a structured one)
    says so, as real Paper 2 does; any other states each run of equal marks."""
    marks = info["question_marks"]
    if not marks:
        return ""
    shows_own = info["marks_placement"] != "none"
    if shows_own and (info["mode"] == "structured" or len(set(marks)) > 1):
        return _BRACKETS_SENTENCE
    return " ".join(_range_sentence(*g) for g in marks_groups(marks, info["first"]))


def _render_section(info: dict) -> str:
    """A paper section header as real papers print it (EXA-139): the marks sentence and the
    authored instructions in one paragraph, "(20 marks)" at the right of its last line, then
    a rule. A teacher's own title prints above it; the generic "Section A" labels do not."""
    title = info["title"].strip()
    head = (
        f'<h2 class="section-title">{_esc(title)}</h2>'
        if title and not _GENERIC_TITLE.match(title)
        else ""
    )
    text = " ".join(
        t for t in (section_sentence(info), _esc(info["instructions"] or "").strip()) if t
    )
    total = (
        f'<span class="section-total">({_marks_word(info["marks"])})</span>'
        if info["count"]
        else ""
    )
    body = f'<p class="section-intro">{text}{total}</p>' if text or total else ""
    return f'<div class="paper-section">{head}{body}</div>'


def _mark_unit(item: list[str], marks: int, marked: bool) -> list[str]:
    """Inside a marking section, tag a rendered question with the ``marked`` class (draws the
    margin, "Do not write in this space") and its marks (the paginator's input, P6b). Questions
    elsewhere are left exactly as they were."""
    # a multi-part question is counted part by part (it may split between parts), the rest as one
    multipart = 'class="question freeform multipart' in item[0]
    item[:] = [
        re.sub(r' data-pm="(\d+)"', r' data-marks="\1"' if marked else "", x)
        if "data-pm" in x
        else x
        for x in item
    ]
    if marked:
        tag = "" if multipart else f' data-marks="{marks}"'
        item[0] = re.sub(
            r'^<(\w+) class="question',
            rf'<\1{tag} class="question marked',
            item[0],
            count=1,
        )
    return item


def render_tally_box(total: int) -> str:
    """The page tally box (P6): a square cut by a bottom-left to top-right diagonal; the
    upper-left triangle stays blank for the marks awarded, the lower-right holds the page's
    total available marks. The paginator (P6b) places one per page."""
    return (
        '<div class="tally" role="img" aria-label="Marks awarded out of '
        f'{int(total)}"><span class="tally-total">{int(total)}</span></div>'
    )


_TALLY_TEMPLATE = f'<template id="tally-template">{render_tally_box(0)}</template>\n'


def _render_document_body(
    doc: dict,
    *,
    answer_key: bool,
    assets: AssetResolver | None = None,
    title: str = "",
    marks: int = 0,
) -> str:
    """Document blocks in order; questions and rich text share one numbering counter."""
    placement = paper_placement(doc)
    start = number_from(doc)
    reset = f' style="counter-reset: q {start - 1}"' if start != 1 else ""
    out: list[str] = [f'<div class="doc-body questions"{reset}>']
    outline = iter(paper_outline(doc))
    marking = False  # inside a section that prints the marking margin
    mcq = False  # inside a multiple-choice section
    own_page = False  # inside a structured section: each question starts a page (EXA-138)
    content = doc["content"]["content"]
    kinds = ("freeformQuestion", "templatedQuestion")
    last_q = max((i for i, n in enumerate(content) if n["type"] in kinds), default=-1)
    groups = stem_groups(doc)
    first_in_section = True
    for i, node in enumerate(content):
        if node["type"] == GROUP_STEM:
            stem = _render_group_stem(node, groups[i], assets)
            if own_page and not first_in_section:
                # a structured question starts a page: its stem goes to the top of that page
                stem = stem.replace('class="group-stem"', 'class="group-stem own-page"', 1)
                first_in_section = True  # so the question after the stem does not break again
            out.append(_in_margin(stem, marking))
        elif node["type"] == "coverPage":
            out.append(_render_cover(node["attrs"], doc, title=title, marks=marks))
        elif node["type"] == "blankPage":
            out.append(_render_blank_page(node["attrs"]))
        elif node["type"] == "section":
            info = next(outline)
            marking = info["marking"] and not answer_key
            mcq = info["mode"] == "mcq"
            own_page = info["mode"] == "structured" and not answer_key
            placement = info["marks_placement"]
            first_in_section = True
            section = _render_section(info)
            if own_page:
                section = section.replace('class="paper-section"', 'class="paper-section own-page"')
            out.append(_in_margin(section, marking))
        elif node["type"] in kinds:
            if node["type"] == "freeformQuestion":
                item = _render_freeform_item(
                    node,
                    answer_key=answer_key,
                    assets=assets,
                    layout=_block_layout(node, placement),
                    mcq=mcq,
                )
            else:
                item = _render_question_item(
                    node["attrs"]["question"],
                    answer_key=answer_key,
                    tag="section",
                    layout=_block_layout(node, placement),
                )
            item = _mark_unit(item, block_marks(node), marking)
            # the section header already starts the page of the section's first question
            if own_page and not first_in_section:
                item[0] = item[0].replace(' class="question', ' class="question own-page', 1)
            first_in_section = False
            out.extend(item)
            if i == last_q and not answer_key:
                out.append(_in_margin(f'<p class="end-marker">{_end_text(doc)}</p>', marking))
        else:
            out.append(_in_margin(_render_rich_block(node, assets), marking))
    out.append("</div>")
    return "".join(out)


def _in_margin(html_block: str, marking: bool) -> str:
    """Inside a marking section every block keeps clear of the page's marking strip (EXA-138)."""
    return re.sub(r"^<(\w+)", r"<\1 data-margin", html_block, count=1) if marking else html_block


_END_TEXT = {"booklet_a": "End of Booklet A", "booklet_b": "End of Booklet B"}


def _end_text(doc: dict) -> str:
    """What prints after the last question (EXA-138): the booklet the cover names, else the
    paper. A paper without a cover is just a paper."""
    part = paper_part(doc) if cover_page(doc) else None
    return _END_TEXT.get(part or "", "End of Paper")


def _foot_tag(doc: dict) -> str:
    """The small left-hand footer tag, e.g. "Example Primary · 2025 Preliminary Examination ·
    Paper 2" — only when the cover names the school or the exam (EXA-138)."""
    cover = cover_page(doc)
    attrs = (cover or {}).get("attrs") or {}
    school, exam, paper = (str(attrs.get(k) or "").strip() for k in ("school", "exam", "paper"))
    return " · ".join(x for x in (school, exam, paper) if x) if school or exam else ""


def _time_label(doc: dict) -> str:
    """The paper time as "1 h 15 min", or "" when unset."""
    minutes = (doc.get("settings") or {}).get("time_min")
    if not minutes:
        return ""
    h, m = divmod(int(minutes), 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x)


def _time_field(doc: dict) -> str:
    label = _time_label(doc)
    return f'<span class="field-time">Time: {label}</span>' if label else ""


def _worksheet_fields(doc: dict) -> str:
    """A worksheet's Class and Date fields beside Name (EXA-226); a paper has none."""
    if not (doc.get("settings") or {}).get("worksheet"):
        return ""
    return (
        '<span class="field-class">Class: ________</span>'
        '<span class="field-date">Date: ____________</span>'
    )


def _marks_field(doc: dict, marks: int) -> str:
    """The header's marks: a worksheet's score box (EXA-226), else the paper's total."""
    if (doc.get("settings") or {}).get("worksheet"):
        return f'<span class="field-marks field-score">Score: ______ / {marks}</span>'
    return f'<span class="field-marks">Total: {marks} marks</span>'


_BLANK_TEXT = {
    "blank": "This page is intentionally left blank.",
    "rough": "Rough work",
}


def _render_blank_page(attrs: dict) -> str:
    """A page of its own (P7): a centred "left blank" line, or a "Rough work" heading."""
    kind = attrs.get("kind") or "blank"
    text = (attrs.get("text") or "").strip() or _BLANK_TEXT[kind]
    return f'<div class="blank-page {kind}"><p class="blank-text">{_esc(text)}</p></div>'


def _score_cell(maximum: int) -> str:
    """A score cell split by a diagonal: the mark is written above it, the maximum prints in the
    lower right (EXA-140), as on real covers."""
    return (
        '<td class="score"><svg class="score-diag" viewBox="0 0 10 10" preserveAspectRatio="none"'
        ' aria-hidden="true"><line x1="0" y1="10" x2="10" y2="0"/></svg>'
        f'<span class="score-max">{maximum}</span></td>'
    )


def _examiner_rows(doc: dict, marks: int) -> list[tuple[str, int, bool]]:
    """The examiner's table as ``(label, maximum, is_total)`` rows (EXA-140). An exam-set paper
    gets the set's rows, as real covers print them: Booklet A alone; Booklet A, Booklet B and
    the Paper 1 total; Paper 1, Paper 2 and the total out of 100. This paper's maximum is its own
    (derived) total; the other papers' are the standard ones from the paper templates. Any other
    paper gets a row per section that holds questions, then its total; questions before the
    first section get an "Other questions" row, so the rows always add up."""
    from .paper import standard_paper_marks  # paper imports the pipeline; keep render light

    std = standard_paper_marks()
    part = paper_part(doc)
    if part == "booklet_a":
        return [("Paper 1 (Booklet A)", marks, False)]
    if part == "booklet_b":
        a = std["booklet_a"]
        return [
            ("Booklet A", a, False),
            ("Booklet B", marks, False),
            ("Total (Paper 1)", a + marks, True),
        ]
    if part == "paper_2":
        p1 = std["booklet_a"] + std["booklet_b"]
        return [("Paper 1", p1, False), ("Paper 2", marks, False), ("Total", p1 + marks, True)]
    sections = [s for s in paper_outline(doc) if s["count"]]
    rows = [(s["title"] or "Section", s["marks"], False) for s in sections]
    loose = marks - sum(s["marks"] for s in sections)
    if sections and loose > 0:
        rows.insert(0, ("Other questions", loose, False))
    return [*rows, ("Total", marks, True)]


def _examiner_table(doc: dict, marks: int) -> str:
    """ "For examiner's use": a part name and a diagonal-split score cell per row (EXA-140)."""
    rows = "".join(
        f'<tr{' class="total"' if total else ""}><th scope="row">{_esc(label)}</th>'
        f"{_score_cell(maximum)}</tr>"
        for label, maximum, total in _examiner_rows(doc, marks)
    )
    return (
        '<table class="examiner-table"><caption>For examiner\'s use</caption>'
        f"<tbody>{rows}</tbody></table>"
    )


def _cover_time(doc: dict) -> str:
    """Paper 1's time is shared by its two booklets, and real covers say so (EXA-140)."""
    label = _time_label(doc)
    if not label:
        return ""
    if paper_part(doc) in ("booklet_a", "booklet_b"):
        return f"Total time for Booklets A and B: {label}"
    return f"Time: {label}"


_BOOKLET_LINE = re.compile(r"^(.*?)\s*(\([^()]*\))$")


def _emphasise(text: str) -> str:
    """Escape one instruction line; a word written NOT in capitals prints bold and underlined,
    as real covers print "The use of calculators is NOT allowed." (EXA-140)."""
    return re.sub(r"\bNOT\b", '<strong class="cover-not">NOT</strong>', _esc(text))


def _field(label: str, inner: str) -> str:
    return f'<p class="cover-field"><span class="cover-label">{label}</span>{inner}</p>'


def _render_cover(attrs: dict, doc: dict, *, title: str, marks: int) -> str:
    """The paper's cover page (P7), laid out like a real P6 cover (EXA-140): a centred title block,
    the candidate's fields, the time and the question count, the examiner's table, the
    instructions, and a page-count line the paginator fills in. Time, counts and the table
    come from the paper."""

    def text(key: str) -> str:
        return str(attrs.get(key) or "").strip()

    paper, booklet = text("paper"), ""
    if m := _BOOKLET_LINE.match(paper):
        paper, booklet = m.group(1), m.group(2)
    lines = [
        (cls, value)
        for cls, value in (
            ("cover-school", text("school")),
            ("cover-exam", text("exam")),
            ("cover-level", text("level")),
            ("cover-subject", text("subject")),
            ("cover-paper", paper),
            ("cover-booklet", booklet),
        )
        if value
    ] or [("cover-paper", title)]  # an empty cover still says which paper it is
    head = "".join(f'<p class="{c}">{_esc(v)}</p>' for c, v in lines)

    line = '<span class="cover-line"></span>'
    date = f'<span class="cover-value">{_esc(text("date"))}</span>' if text("date") else line
    level = f'<span class="cover-value">{_esc(text("level"))}</span>' if text("level") else ""
    count = sum(1 for n in doc["content"]["content"] if n["type"] in _QUESTION_KINDS)
    fields = [
        _field("Name:", f'{line}<span class="cover-reg">(<span></span>)</span>'),
        _field("Class:", f'{level}<span class="cover-line short"></span>'),
        _field("Date:", date),
    ]
    if _cover_time(doc):
        fields.append(f'<p class="cover-time">{_cover_time(doc)}</p>')
    fields.append(
        f'<p class="cover-count"><span>{count} question{"" if count == 1 else "s"}</span>'
        f"<span>{marks} mark{'' if marks == 1 else 's'}</span></p>"
    )
    if attrs.get("parent_signature"):
        fields.append(_field("Parent's signature:", line))

    table = _examiner_table(doc, marks) if attrs.get("examiner_table") is not False else ""
    instr_lines = [x.strip() for x in text("instructions").splitlines() if x.strip()]
    instructions = (
        '<div class="cover-instructions"><h2>Instructions to candidates</h2><ol>'
        + "".join(f"<li>{_emphasise(x)}</li>" for x in instr_lines)
        + "</ol></div>"
        if instr_lines
        else ""
    )
    even = " data-even-pages" if attrs.get("even_pages") else ""
    return (
        f'<div class="cover-page"{even}><div class="cover-head">{head}</div>'
        f'<div class="cover-main"><div class="cover-fields">{"".join(fields)}</div>{table}</div>'
        f"{instructions}"
        # the paginator knows the page count: it fills this line in (EXA-140)
        '<p class="cover-pages" hidden></p></div>'
    )


_QUESTION_KINDS = ("freeformQuestion", "templatedQuestion")


# ---------------------------------------------------------------------------
# The school key (EXA-142, made the default in EXA-159): how real school keys look. A header
# block from the cover, an answer grid for each multiple-choice section, and ruled tables for
# the rest: 1-mark questions two to a row with the answer alone, the others one to a row with
# the solver's short working and a right-aligned "Ans:", a structured question's parts on their
# own lines. Never the question text, the marks (unless asked) or M1/A1 lines (unless asked),
# never an MCQ's distractor reasons. The key flows on from page to page; a row never splits.
# ---------------------------------------------------------------------------

_KEY_META = (("School", "school"), ("Level", "level"), ("Subject", "subject"), ("Exam", "exam"))
_GRID_COLUMNS = 10


def _key_meta(*docs: dict) -> str:
    """ "School : … / Level : … / Subject : … / Exam : …" from the cover, as real keys head
    their first page. A line whose cover field is empty is left out. Given an exam set's
    papers (EXA-168), each line takes the first cover that fills it."""
    covers = [(cover_page(d) or {}).get("attrs") or {} for d in docs]
    values = {
        key: next((v for a in covers if (v := str(a.get(key) or "").strip())), "")
        for _, key in _KEY_META
    }
    rows = [
        f"<div><dt>{name}</dt><dd>{_esc(values[key])}</dd></div>"
        for name, key in _KEY_META
        if values[key]
    ]
    return f'<dl class="key-meta">{"".join(rows)}</dl>' if rows else ""


def _key_paper_name(doc: dict, title: str) -> str:
    """The paper the key answers: the cover's paper line ("Paper 1 (Booklet B)"), else the title."""
    attrs = (cover_page(doc) or {}).get("attrs") or {}
    return (attrs.get("paper") or "").strip() or title


def _key_groups(doc: dict) -> list[tuple[dict | None, list[tuple[int, dict]]]]:
    """The key's questions by section, each with its paper number (Booklet B: 16 onwards).
    Questions left out of the key are skipped; numbers never shift."""
    outline = iter(paper_outline(doc))
    groups: list[tuple[dict | None, list[tuple[int, dict]]]] = [(None, [])]
    number = number_from(doc) - 1
    for node in doc["content"]["content"]:
        if node["type"] == "section":
            groups.append((next(outline), []))
        elif node["type"] in QUESTION_TYPES:
            number += 1
            if in_key(node):
                groups[-1][1].append((number, node))
    return [g for g in groups if g[1]]


def _inline_answer(blocks: list[dict], assets: AssetResolver | None) -> str:
    """A teacher's written answer: one paragraph prints inline (after "Ans:"), more as blocks."""
    if len(blocks) == 1 and blocks[0]["type"] == "paragraph":
        return _render_inline(blocks[0].get("content", []))
    return "".join(_render_rich_block(b, assets) for b in blocks)


def _grid_answer(node: dict, assets: AssetResolver | None) -> str:
    """What sits under a question number in the answer grid: the correct option's number."""
    if node["type"] == "templatedQuestion":
        answers = [p["answer"] for p in node["attrs"]["question"]["question"]["parts"]]
        return ", ".join(
            _esc(a.get("correct")) if a.get("type") == "choice" else _fmt_answer(a) for a in answers
        )
    written = (node["attrs"].get("answer") or {}).get("content", [])
    return _inline_answer(written, assets) if has_content(written) else "–"


def _render_key_grid(numbered: list[tuple[int, dict]], assets: AssetResolver | None) -> str:
    """Question numbers in a row, the option number under each, ten to a row; the last row is
    completed with empty cells, as school keys print it."""
    out = []
    for i in range(0, len(numbered), _GRID_COLUMNS):
        row = numbered[i : i + _GRID_COLUMNS]
        pad = _GRID_COLUMNS - len(row)
        heads = "".join(f'<th scope="col">Q{n}</th>' for n, _ in row) + "<th></th>" * pad
        cells = "".join(f"<td>{_grid_answer(node, assets)}</td>" for _, node in row)
        cells += "<td></td>" * pad
        out.append(f'<table class="key-grid"><tr>{heads}</tr><tr>{cells}</tr></table>')
    return "".join(out)


def _key_marks(marks: int | None, key: KeyOptions) -> str:
    return f' <span class="key-marks">[{marks}]</span>' if key.show_marks and marks else ""


def _key_ans(answer_html: str, label: str = "", marks: str = "") -> str:
    lab = f'<span class="ans-part">({_esc(label)})</span> ' if label else ""
    return f'<p class="key-ans"><span class="ans-label">Ans:</span> {lab}{answer_html}{marks}</p>'


def _scheme_text(part: dict, mark: dict) -> str:
    """One M/A/B line; an MCQ's distractor reasons are for the teacher, never the school key."""
    text = mark["description"]
    if (part.get("answer") or {}).get("type") == "choice":
        text = text.split(" Wrong options:")[0]
    return _esc(text)


def _key_scheme(part: dict) -> str:
    rows = "".join(
        f'<li><span class="key-mark">{m["type"]}{m["mark"]}</span> {_scheme_text(part, m)}</li>'
        for m in part.get("marking_scheme", [])
    )
    return f'<ul class="key-scheme">{rows}</ul>' if rows else ""


def _key_row(label: str, work: str) -> str:
    return f'<tr><th scope="row">{_esc(label)}</th><td class="key-work">{work}</td></tr>'


def _templated_key_work(obj: dict, key: KeyOptions) -> str:
    """A generated question's working: per part the solver's steps (at most four lines), then
    "Ans:"; a structured question's parts each start a line with their label."""
    parts = obj["question"]["parts"]
    q_diagram = obj["question"].get("diagram")
    multipart = len(parts) > 1
    work = []
    for spec in (q_diagram, *(p.get("diagram") for p in parts)):
        if diagram.hides_worked_model(obj, spec):  # a worked model (bar model) is working
            work.append(f'<figure class="diagram">{diagram.render_svg(spec)}</figure>')
    for part in parts:
        label = part["label"] if multipart else ""
        piece = []
        for i, step in enumerate(part.get("solution_steps", [])):
            lead = f'<span class="ans-part">({_esc(label)})</span> ' if label and i == 0 else ""
            piece.append(f'<p class="key-step">{lead}{_mathify(step["text"])}</p>')
        answer = part["answer"]
        if answer["type"] == "tick_table":
            # the ticked table is the answer: no "Ans:" line, the marks right under it
            piece.append(_render_tick_table(answer, reveal=True))
            if marks := _key_marks(part.get("marks"), key):
                piece.append(f'<p class="key-ans">{marks}</p>')
        elif answer["type"] == "construction":
            marks = _key_marks(part.get("marks"), key)
            if (label and not part.get("solution_steps")) or marks:
                # no step carried the part label: the "Ans:" line names the part (and its marks)
                piece.append(_key_ans("", label if not part.get("solution_steps") else "", marks))
            svg = diagram.render_svg(answer["diagram"], given=part.get("diagram") or q_diagram)
            piece.append(f'<figure class="diagram answer-diagram">{svg}</figure>')
        else:
            piece.append(_key_ans(_fmt_answer(answer), label, _key_marks(part.get("marks"), key)))
        if key.show_scheme:
            piece.append(_key_scheme(part))
        work.append(f'<div class="key-piece">{"".join(piece)}</div>')
    return "".join(work)


def _freeform_key_work(node: dict, key: KeyOptions, assets: AssetResolver | None) -> str:
    """A teacher's written answer(s): one paragraph goes after "Ans:", more print as written."""
    parts = [c for c in node["content"] if c.get("type") == "freeformPart"]
    pieces = [(chr(ord("a") + i), p["attrs"]) for i, p in enumerate(parts)]
    work = []
    for label, attrs in pieces or [("", node["attrs"])]:
        written = (attrs.get("answer") or {}).get("content", [])
        marks = _key_marks(attrs.get("marks"), key)
        if not has_content(written):
            lab = f"({label}) " if label else ""
            work.append(f'<p class="no-answer">{lab}No answer written yet</p>')
        elif len(written) == 1 and written[0]["type"] == "paragraph":
            work.append(_key_ans(_inline_answer(written, assets), label, marks))
        else:
            lead = (
                f'<p class="key-step"><span class="ans-part">({label})</span></p>' if label else ""
            )
            work.append(f"{lead}{_inline_answer(written, assets)}{marks}")
    return "".join(f'<div class="key-piece">{w}</div>' for w in work)


def _answer_only(node: dict, key: KeyOptions) -> str | None:
    """A 1-mark question's answer alone, for the two-to-a-row table; None when it needs a row
    of its own (working asked for, parts, a drawn answer, a written answer longer than a line)."""
    if key.one_mark_working or block_marks(node) != 1:
        return None
    if node["type"] == "templatedQuestion":
        obj = node["attrs"]["question"]
        parts = obj["question"]["parts"]
        if len(parts) > 1 or parts[0]["answer"]["type"] in ("construction", "tick_table"):
            return None
        if any(
            diagram.hides_worked_model(obj, spec)
            for spec in (obj["question"].get("diagram"), parts[0].get("diagram"))
        ):
            return None
        scheme = _key_scheme(parts[0]) if key.show_scheme else ""
        return _fmt_answer(parts[0]["answer"]) + _key_marks(1, key) + scheme
    if any(c.get("type") == "freeformPart" for c in node.get("content", [])):
        return None
    written = (node["attrs"].get("answer") or {}).get("content", [])
    if not has_content(written):
        return '<span class="no-answer">No answer written yet</span>' + _key_marks(1, key)
    if len(written) != 1 or written[0]["type"] != "paragraph":
        return None
    return _render_inline(written[0].get("content", [])) + _key_marks(1, key)


def _key_tables(
    numbered: list[tuple[int, dict]], key: KeyOptions, assets: AssetResolver | None
) -> str:
    """A section's ruled tables, in question order: runs of 1-mark answers two to a row, the
    other questions one to a row."""
    out: list[str] = []
    pairs: list[tuple[str, str]] = []
    rows: list[str] = []

    def flush() -> None:
        if pairs:
            body = "".join(
                "<tr>"
                + "".join(
                    f'<th scope="row">{_esc(lab)}</th><td class="key-short">{ans}</td>'
                    for lab, ans in pairs[i : i + 2]
                )
                + ("<th></th><td></td>" if len(pairs[i : i + 2]) == 1 else "")
                + "</tr>"
                for i in range(0, len(pairs), 2)
            )
            out.append(f'<table class="key-table key-pairs"><tbody>{body}</tbody></table>')
            pairs.clear()
        if rows:
            out.append(f'<table class="key-table"><tbody>{"".join(rows)}</tbody></table>')
            rows.clear()

    for number, node in numbered:
        short = _answer_only(node, key)
        if short is not None:
            if rows:
                flush()
            pairs.append((f"Q{number}", short))
            continue
        if pairs:
            flush()
        work = (
            _freeform_key_work(node, key, assets)
            if node["type"] == "freeformQuestion"
            else _templated_key_work(node["attrs"]["question"], key)
        )
        rows.append(_key_row(f"Q{number}", work))
    flush()
    return "".join(out)


def _render_compact_key(
    doc: dict,
    assets: AssetResolver | None,
    key: KeyOptions,
    *,
    title: str,
    marks: int,
    heading: str | None = None,
) -> str:
    """The school key. ``heading`` (an exam set's booklet heading, EXA-168) replaces the
    paper's own name, and the set prints the cover lines once at its top instead."""
    total = f'<p class="key-total">Total: {marks} marks</p>' if key.show_marks else ""
    name = heading or _key_paper_name(doc, title)
    meta = "" if heading else _key_meta(doc)
    out = [meta, f'<h2 class="key-paper">{_esc(name)}</h2>', total]
    for info, numbered in _key_groups(doc):
        name = (info or {}).get("title", "").strip()
        if name and not _GENERIC_TITLE.match(name):  # "Section A" does not print (EXA-139)
            out.append(f'<h3 class="key-part">{_esc(name)}</h3>')
        if info is not None and info["mode"] == "mcq":
            out.append(_render_key_grid(numbered, assets))
        else:
            out.append(_key_tables(numbered, key, assets))
    return f'<div class="compact-key">{"".join(out)}</div>'


def _paper_key_body(
    doc: dict,
    assets: AssetResolver | None,
    key: KeyOptions,
    *,
    title: str,
    marks: int,
    heading: str | None = None,
) -> str:
    """A paper's key in its own style: the school key, or its worked solutions. Shared by the
    paper's key (and the key section of ``full``) and the exam-set key (EXA-168), whose
    ``heading`` replaces the school key's cover lines and paper name."""
    if key.layout == "compact":
        return _render_compact_key(doc, assets, key, title=title, marks=marks, heading=heading)
    numbered = [(n, b) for n, b in enumerate(numbered_blocks(doc), number_from(doc)) if in_key(b)]
    # A shared stem prints in the worked key above the first of its questions there (EXA-90),
    # when the key repeats the question text.
    stems: dict[int, str] = {}
    if key.show_question:
        content = doc["content"]["content"]
        for at, group in stem_groups(doc).items():
            first = next((k for k, (n, _) in enumerate(numbered) if n in group), None)
            if first is not None:
                stems[first] = _render_group_stem(content[at], group, assets, tag="li")
    # The key counts up by itself unless a question was left out: then it keeps the paper's numbers.
    numbers = [n for n, _ in numbered]
    return _render_numbered_blocks(
        [b for _, b in numbered],
        answer_key=True,
        assets=assets,
        placement=paper_placement(doc),
        key=key,
        numbers=None if numbers == list(range(1, len(numbers) + 1)) else numbers,
        stems=stems,
    )


def render_document_html(
    title: str, doc: dict, *, mode: str, assets: AssetResolver | None = None
) -> str:
    """Render a document (see :mod:`exam_engine.document`) as self-contained HTML.

    ``mode``: ``student`` — the paper only, no solutions anywhere; ``key`` — the answer
    key only (each question with its worked solution and marking scheme, same numbering);
    ``full`` — the student paper, a page break, then the Answer Key section.
    ``assets`` resolves an image's ``asset_id`` to ``(mime, bytes)`` so figures are inlined as
    ``data:`` URIs; an id it cannot resolve prints a visible "[image unavailable]" line.
    """
    if mode not in ("student", "key", "full"):
        raise ValueError(f"unknown document render mode {mode!r}")

    blocks = [
        n
        for n in doc["content"]["content"]
        if n["type"] in ("templatedQuestion", "freeformQuestion")
    ]
    marks = _doc_total_marks(blocks)
    key_opts = _key_options(doc)
    key_body = (
        ""
        if mode == "student"
        else _paper_key_body(doc, assets, key_opts, title=title, marks=marks)
    )

    if mode == "key" and key_opts.layout == "compact":
        # the school key heads itself (cover lines, then the paper's name): no title bar
        return _document(
            root_class="sheet answer-key", title=title, header_html="", body_html=key_body
        )
    if mode == "key":
        header = (
            '<header class="sheet-header">'
            f'<h1 class="sheet-title">{_esc(title)} — Answer Key</h1>'
            f'<p class="sheet-meta"><span class="field-marks">Total: {marks} marks</span></p>'
            "</header>"
        )
        return _document(
            root_class="sheet answer-key", title=title, header_html=header, body_html=key_body
        )

    # A cover page (P7) carries the title, name, time and total, so it replaces the header.
    header = (
        ""
        if cover_page(doc)
        else (
            '<header class="sheet-header">'
            f'<h1 class="sheet-title">{_esc(title)}</h1>'
            '<p class="sheet-meta">'
            '<span class="field-name">Name: ______________</span>'
            f"{_worksheet_fields(doc)}"
            f"{_time_field(doc)}"
            f"{_marks_field(doc, marks)}"
            "</p>"
            "</header>"
        )
    )
    body = _render_document_body(doc, answer_key=False, assets=assets, title=title, marks=marks)
    if mode == "full":
        body += (
            '<section class="key-section"><h2 class="key-heading">Answer Key</h2>'
            f"{key_body}</section>"
        )

    return _document(
        root_class="sheet worksheet" + (" with-key" if mode == "full" else ""),
        title=title,
        header_html=header,
        body_html=body,
        # a paper with a marking section prints a tally box on every page it fills with those
        tally=any(s["marking"] for s in paper_outline(doc)),
        foot_tag=_foot_tag(doc),  # every paper is paginated, for its footers (EXA-138)
    )


# ---------------------------------------------------------------------------
# Exam-set key (EXA-168): one answer key for Booklet A, Booklet B and Paper 2.
# ---------------------------------------------------------------------------

SET_HEADINGS = {
    "booklet_a": "Paper 1 Booklet A",
    "booklet_b": "Paper 1 Booklet B",
    "paper_2": "Paper 2",
}


def _set_paper_key(title: str, doc: dict, assets: AssetResolver | None) -> str:
    """One paper's part of a set key: its booklet heading, then its key in its own style and
    options, numbered as the paper numbers it (Booklet B from 16)."""
    part = paper_part(doc)
    heading = SET_HEADINGS.get(part or "") or _key_paper_name(doc, title)
    marks = _doc_total_marks(numbered_blocks(doc))
    key = _key_options(doc)
    body = _paper_key_body(doc, assets, key, title=title, marks=marks, heading=heading)
    if key.layout != "compact":  # worked solutions: the heading and total the key's title bar has
        body = (
            f'<h2 class="key-paper">{_esc(heading)}</h2>'
            f'<p class="key-total">Total: {marks} marks</p>{body}'
        )
    return f'<section class="set-paper" data-part="{_esc(part or "")}">{body}</section>'


def render_set_key_html(
    title: str, papers: list[tuple[str, dict]], *, assets: AssetResolver | None = None
) -> str:
    """One answer key for an exam set (EXA-168): ``papers`` is ``(title, document)`` in the
    order to print (Booklet A, Booklet B, Paper 2). The set's cover lines (school, level,
    subject, exam) head the first page once; each paper follows under its booklet heading in
    its own key style. Paper 1's two booklets flow on; Paper 2 starts a new page. The pages
    are numbered through the whole set (the key's ``@page`` counter)."""
    if not papers:
        raise ValueError("an exam-set key needs at least one paper")
    meta = _key_meta(*(doc for _, doc in papers))
    head = meta or f'<h1 class="sheet-title">{_esc(title)}</h1>'
    body = "".join(_set_paper_key(t, doc, assets) for t, doc in papers)
    return _document(
        root_class="sheet answer-key set-key",
        title=f"{title} — Answer Key",
        header_html="",
        body_html=f'<div class="set-head">{head}</div>{body}',
    )


# ---------------------------------------------------------------------------
# Question fragments (W1d): one question as embeddable HTML + shared assets.
# ---------------------------------------------------------------------------


def render_question_fragment(
    obj: dict,
    *,
    mode: str = "student",
    number: int | None = None,
    placement: str | None = None,
    answer_area: bool = True,
) -> str:
    """One question as an HTML *fragment* (no ``<html>``), for embedding in the editor.

    The same markup the printed sheets use, so any question the schema can hold — MCQ
    options, tables, grids, constructions, stem figures — draws correctly without a
    TypeScript mirror. ``mode`` is ``student`` (answer space) or ``key`` (worked solution,
    marking scheme, correct option). ``number`` sets the question number shown; omitted,
    the number is hidden (the editor draws its own). ``placement`` (none / question / answer / both)
    prints the question the way a paper does (marks per the setting); ``answer_area=False``
    leaves out the working space and Ans: line for a caller that draws its own, editable one.
    """
    if mode not in ("student", "key"):
        raise ValueError(f"unknown fragment mode {mode!r}")
    items = _render_question_item(
        obj,
        answer_key=mode == "key",
        tag="section",
        layout=Layout(placement) if placement else None,
        answer_area=answer_area,
    )
    if number is None:
        return '<div class="frag unnumbered">' + "".join(items) + "</div>"
    return f'<div class="frag" style="counter-reset: q {number - 1}">' + "".join(items) + "</div>"


def fragment_css() -> str:
    """KaTeX + print stylesheet for fragments rendered inside a shadow root.

    ``:root`` becomes ``:host`` (the print palette must apply to the shadow host), and the
    host gets the base text settings ``html``/``body`` give a full document.
    """
    base = (
        "\n:host { display: block; font-size: 11pt; color: var(--ink); "
        "font-family: var(--sans); line-height: 1.45; }"
        "\n.frag.unnumbered .question { padding-left: 0; counter-increment: none; }"
        "\n.frag.unnumbered .question::before { content: none; }\n"
    )
    return _KATEX_CSS + "\n" + _PRINT_CSS.replace(":root {", ":host {", 1) + base


def fragment_js() -> str:
    """KaTeX + auto-render, to typeset ``\\(…\\)`` math inside embedded fragments."""
    return _KATEX_JS + "\n" + _AUTORENDER_JS
