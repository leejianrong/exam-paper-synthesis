"""One frame of the short as a self-contained HTML page, 1080 x 1920 (EXA-209).

The question and its worked solution are the engine's own print documents
(``render_worksheet_html`` and ``render_answer_key_html``), so every number, fraction and figure
is exactly what the PDFs print. This module only wraps them: a brand bar on top, a caption band
at the bottom (the burned-in captions), and a stylesheet that sets the type large for a phone.
Nothing is redrawn. Title and end cards are plain text in the same Inter face.
"""

from __future__ import annotations

import re
from html import escape

from exam_engine.render import font_css, render_answer_key_html, render_worksheet_html
from shorts_plan import HEIGHT, WIDTH, Frame, level_label, solution_items

GREEN = "#0f7a57"
GREEN_SOFT = "#e3f1ea"
RED = "#b53a22"
INK = "#191c21"
INK_SOFT = "#4b535d"

# A hand-drawn style tick, red like a teacher's pen, for the boxed answer.
_TICK_SVG = (
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 32'>"
    "<path d='M3 17 L14 28 L37 4' fill='none' stroke='%23b53a22' stroke-width='6' "
    "stroke-linecap='round' stroke-linejoin='round'/></svg>"
)

# Margins keep text out of the platforms' overlays: the top tabs, the bottom caption and the
# right-hand button column of Shorts, Reels and TikTok.
_CHROME_CSS = f"""
html, body {{ margin: 0; width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden;
  background: #fff; }}
body {{ display: flex; flex-direction: column; font-family: "Inter", system-ui, sans-serif;
  color: {INK}; }}
.brand {{ flex: 0 0 auto; display: flex; align-items: center; justify-content: space-between;
  padding: 140px 150px 28px 72px; border-bottom: 4px solid {INK}; margin: 0 0 0; }}
.brand .name {{ font-size: 46px; font-weight: 700; letter-spacing: -0.5px; }}
.brand .tag {{ font-size: 34px; font-weight: 600; color: {GREEN}; }}
.stage {{ flex: 1 1 auto; position: relative; overflow: hidden; padding: 56px 150px 0 72px; }}
.caption {{ flex: 0 0 auto; display: flex; align-items: center; gap: 32px; min-height: 150px;
  margin: 0 150px 330px 56px; padding: 24px 40px; background: {GREEN_SOFT};
  border-left: 12px solid {GREEN}; border-radius: 10px; font-size: 52px; font-weight: 700;
  line-height: 1.2; }}
.caption .text {{ flex: 1 1 auto; }}
.count {{ flex: 0 0 auto; width: 120px; height: 120px; border-radius: 50%; background: {GREEN};
  color: #fff; display: flex; align-items: center; justify-content: center; font-size: 72px;
  font-weight: 700; }}
"""

# The engine's print sheet, set for a phone: 40 px body type, no header, no working space, no
# question number, no marking scheme. The figures keep their own drawing, only scaled.
_SHEET_CSS = f"""
html {{ font-size: 44px; }}
.sheet {{ line-height: 1.4; }}
.sheet-header, .answer-space, .answer-line, .marking-scheme, .marks {{ display: none !important; }}
.question {{ padding-left: 0; margin: 0; }}
.question::before {{ content: none; }}
.question-stem, .part-text {{ font-size: 1rem; }}
.diagram {{ margin: 0.8rem 0; text-align: center; }}
.diagram svg {{ width: 100%; max-width: 100%; max-height: 620px; height: auto; }}
.content-table {{ font-size: 0.9rem; }}
.solution {{ background: #f6f8fa; border-left: 8px solid {INK}; padding: 0.5rem 0.8rem;
  margin-top: 0.8rem; }}
.solution-steps {{ padding-left: 1.4rem; }}
.step {{ margin: 0.3rem 0; }}
.step.latest {{ color: {GREEN}; font-weight: 600; }}
.final-answer {{ display: inline-flex; align-items: center; gap: 0.5rem; font-size: 1.15rem;
  border: 5px solid {INK}; border-radius: 8px; padding: 0.15rem 0.6rem; margin: 0.4rem 0 0.2rem; }}
.final-answer .katex {{ font-size: 1.35em; }}
.final-answer::after {{ content: ""; width: 1.4rem; height: 1.1rem;
  background: url("{_TICK_SVG}") no-repeat center / contain; }}
.unrevealed {{ visibility: hidden; }}
"""

_CARD_CSS = f"""
html, body {{ margin: 0; width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden;
  background: #fff; }}
body {{ font-family: "Inter", system-ui, sans-serif; color: {INK}; display: flex;
  flex-direction: column; justify-content: center; padding: 0 150px 120px 96px;
  box-sizing: border-box; }}
.kicker {{ font-size: 44px; font-weight: 600; color: {GREEN}; margin: 0 0 28px; }}
h1 {{ font-size: 104px; line-height: 1.05; letter-spacing: -2px; margin: 0 0 64px; }}
.rule {{ width: 160px; height: 12px; background: {GREEN}; margin: 0 0 64px; border-radius: 6px; }}
.meta {{ font-size: 56px; line-height: 1.35; margin: 0 0 8px; }}
.meta b {{ font-weight: 700; }}
.soft {{ color: {INK_SOFT}; }}
.url {{ font-size: 88px; font-weight: 700; color: {GREEN}; margin: 0 0 40px; }}
.mark {{ display: inline-block; width: 72px; height: 58px; margin: 0 0 40px;
  background: url("{_TICK_SVG}") no-repeat center / contain; }}
"""


def _card(body: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<style>{font_css()}</style><style>{_CARD_CSS}</style></head>"
        f'<body data-short-ready="true">{body}</body></html>'
    )


def title_card(obj: dict) -> str:
    s = obj["syllabus"]
    marks = obj["question"]["total_marks"]
    return _card(
        '<p class="kicker">PSLE Maths</p>'
        "<h1>Question<br>of the day</h1>"
        '<div class="rule"></div>'
        f'<p class="meta"><b>{escape(s["topic"])}</b></p>'
        f'<p class="meta soft">{escape(level_label(s["level"]))} · '
        f"{marks} mark{'s' if marks != 1 else ''}</p>"
    )


def end_card() -> str:
    return _card(
        '<span class="mark"></span>'
        '<p class="meta soft">More at</p>'
        '<p class="url">examsmith.app</p>'
        '<p class="meta">PSLE Maths exam papers with worked answer keys, for P5 and P6.</p>'
    )


def _wrap(engine_html: str, frame: Frame) -> str:
    """Put the engine's print document between the brand bar and the caption band."""
    count = f'<span class="count">{frame.count}</span>' if frame.count else ""
    text = frame.caption.split(" · ")[0] if frame.count else frame.caption
    head = (
        '<header class="brand"><span class="name">Examsmith</span>'
        '<span class="tag">PSLE Maths · Question of the day</span></header>'
        '<div class="stage">'
    )
    foot = f'</div><div class="caption"><span class="text">{escape(text)}</span>{count}</div>'
    for marker in ("</head>", "\n<main ", "</main>\n"):
        if engine_html.count(marker) != 1:
            raise RuntimeError(f"engine print document changed shape: {marker!r}")
    return (
        engine_html.replace("</head>", f"<style>{_CHROME_CSS}{_SHEET_CSS}</style></head>")
        .replace("\n<main ", f"\n{head}<main ", 1)
        .replace("</main>\n", f"</main>\n{foot}", 1)
    )


def frame_html(obj: dict, frame: Frame) -> str:
    """The page for one frame. Question frames use the student sheet (a worked bar model stays
    hidden there, EXA-132); step and answer frames use the answer key."""
    if frame.kind == "title":
        return title_card(obj)
    if frame.kind == "end":
        return end_card()
    sheet = render_worksheet_html("Question of the day", [obj])
    if frame.kind in ("question", "countdown"):
        return _wrap(sheet, frame)
    key = render_answer_key_html("Question of the day", [obj])
    items = solution_items(obj)
    steps_shown = sum(kind == "step" for kind, _ in items[: frame.reveal])
    if steps_shown < sum(kind == "step" for kind, _ in items):
        key = hide_worked_figures(key, sheet)
    return _wrap(key, frame)


_FIGURE = re.compile(r'<figure class="diagram">(.*?)</figure>', re.S)


def hide_worked_figures(key: str, sheet: str) -> str:
    """Hide (keeping their space) the key's figures the student sheet does not print: a worked
    bar model labels results such as "1 unit = $9" that the steps have not reached yet."""

    def hide(m: re.Match[str]) -> str:
        if m.group(1) in sheet:
            return m.group(0)
        return f'<figure class="diagram unrevealed">{m.group(1)}</figure>'

    return _FIGURE.sub(hide, key)


# Run in the page once KaTeX is done: hide the solution items not yet revealed (their space
# is kept, so the layout never jumps), mark the newest step, then shrink the sheet to fit.
REVEAL_AND_FIT_JS = """
(reveal) => {
  const items = [...document.querySelectorAll('.solution .step, .solution .final-answer')];
  items.forEach((el, i) => {
    if (i >= reveal) el.classList.add('unrevealed');
    if (i === reveal - 1 && el.classList.contains('step')) el.classList.add('latest');
  });
  const stage = document.querySelector('.stage');
  const sheet = document.querySelector('main');
  if (stage && sheet) {
    const room = stage.clientHeight - 56 - 48;  // top padding, a gap above the caption
    // Zoom rewraps the lines, so search for the largest zoom that fits rather than divide.
    const fits = (z) => {
      sheet.style.zoom = String(z);
      return sheet.getBoundingClientRect().height <= room;
    };
    if (!fits(1)) {
      let lo = 0.3, hi = 1;
      for (let i = 0; i < 10; i++) {
        const mid = (lo + hi) / 2;
        if (fits(mid)) lo = mid; else hi = mid;
      }
      fits(Math.floor(lo * 100) / 100);
    }
  }
  document.body.setAttribute('data-short-ready', 'true');
}
"""
