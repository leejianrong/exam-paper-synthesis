"""EXA-209: the question-of-the-day short (``marketing/shorts/``).

The plan (frames, timings, captions, cues, batch) is pure and swept here; one slower test
builds a real video and checks it with ffprobe (skipped without Chromium or ffmpeg).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from exam_engine.pipeline import generate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "marketing" / "shorts"))

import shorts_page  # noqa: E402
from shorts_plan import (  # noqa: E402
    BATCH_POOL,
    FPS,
    MAX_SECONDS,
    MIN_SECONDS,
    NotShortable,
    batch_schedule,
    cues,
    plan_frames,
    solution_items,
    total_seconds,
)

SAMPLES = [(code, seed) for code in BATCH_POOL for seed in (1, 7, 42)] + [
    ("speed_structured", 2),
    ("tariff_gst", 3),
    ("fractions_easy", 4),
]


@pytest.mark.parametrize(("code", "seed"), SAMPLES)
def test_plan_shape_and_timing(code: str, seed: int) -> None:
    obj = generate(code, seed)
    frames = plan_frames(obj)
    kinds = [f.kind for f in frames]
    assert kinds[:2] == ["title", "question"] and kinds[-2:] == ["answer", "end"]
    assert [f.count for f in frames if f.kind == "countdown"] == [5, 4, 3, 2, 1]
    assert MIN_SECONDS - 1e-6 <= total_seconds(frames) <= MAX_SECONDS + 1e-6
    for f in frames:  # every hold is a whole number of video frames
        assert abs(f.duration * FPS - round(f.duration * FPS)) < 1e-6
    # The reveal grows one item at a time and ends with every step and the answer shown.
    reveals = [f.reveal for f in frames if f.kind in ("step", "answer")]
    assert reveals == list(range(1, len(solution_items(obj)) + 1))


def test_captions_follow_the_solution() -> None:
    obj = generate("ratio_medium", 7)
    frames = plan_frames(obj)
    steps = [f.caption for f in frames if f.kind == "step"]
    assert steps == ["Step 1 of 3", "Step 2 of 3", "Step 3 of 3"]
    assert frames[-2].caption == "Answer: $81"
    assert frames[-1].caption == "More at examsmith.app"
    assert all(f.caption.startswith("Pause and try it") for f in frames if f.kind == "countdown")


def test_fraction_answer_caption_is_plain_text() -> None:
    frames = plan_frames(generate("fractions_easy", 4))
    assert frames[-2].caption == "Answer: 1/6"


def test_cues_line_up_with_frames() -> None:
    frames = plan_frames(generate("ratio_medium", 7))
    sheet = cues(frames)
    assert sheet[0] == ("whoosh", 0.0)
    assert ("success-chime", round(sum(f.duration for f in frames[:-2]), 3)) in sheet
    assert all(0 <= t < total_seconds(frames) for _, t in sheet)


def test_plan_is_deterministic() -> None:
    assert plan_frames(generate("speed_medium", 9)) == plan_frames(generate("speed_medium", 9))


def test_multiple_choice_is_refused() -> None:
    with pytest.raises(NotShortable):
        plan_frames(generate("cubes_view", 1))


def test_batch_is_varied_and_repeatable() -> None:
    week = batch_schedule(7, 2026)
    assert week == batch_schedule(7, 2026)
    assert len({code for code, _ in week}) == 7
    assert week != batch_schedule(7, 2027)
    with pytest.raises(ValueError):
        batch_schedule(len(BATCH_POOL) + 1, 1)


def test_frames_use_the_engine_print_markup() -> None:
    obj = generate("ratio_medium", 7)
    frames = plan_frames(obj)
    title = shorts_page.frame_html(obj, frames[0])
    assert "Question<br>of the day" in title and "Ratio" in title and "Primary 5 (P5)" in title
    question = shorts_page.frame_html(obj, frames[1])
    assert 'class="question-stem"' in question or 'class="part-text"' in question
    assert 'class="solution-steps"' not in question  # no spoilers before the countdown
    assert "Read the question" in question
    step = shorts_page.frame_html(obj, frames[7])
    assert 'class="solution-steps"' in step and "<svg" in step  # the key's worked bar model
    # ...hidden until every step is shown: it labels "1 unit = $9" before step 2 says so
    assert '<figure class="diagram unrevealed">' in step
    answer = next(f for f in frames if f.kind == "answer")
    assert "diagram unrevealed" not in shorts_page.frame_html(obj, answer)
    assert "examsmith.app" in shorts_page.frame_html(obj, frames[-1])


def test_a_figure_the_question_prints_is_never_hidden() -> None:
    sheet = '<figure class="diagram"><svg>q</svg></figure>'
    key = sheet + '<figure class="diagram"><svg>model</svg></figure>'
    out = shorts_page.hide_worked_figures(key, sheet)
    assert out.count("unrevealed") == 1 and '<figure class="diagram"><svg>q</svg>' in out


def test_answer_captions_always_have_a_colon() -> None:
    from shorts_plan import answer_caption

    assert answer_caption("(a) $99.00") == "Answer (a): $99.00"
    assert answer_caption("$81") == "Answer: $81"
    assert answer_caption("") == "Answer"
    assert answer_caption("(a) ") == "Answer (a)"  # an expression part: the box holds the maths


def _chromium_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:
        return False


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None or not _chromium_available(),
    reason="needs ffmpeg, ffprobe and Playwright's Chromium",
)
def test_builds_a_vertical_video(tmp_path: Path) -> None:
    import make_short

    out = tmp_path / "short.mp4"
    frames = make_short.make_short("fractions_easy", 4, out, audio_dir=None, music=None)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,"
         "width,height", "-of", "json", str(out)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    info = json.loads(probe.stdout)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert (video["codec_name"], video["width"], video["height"]) == ("h264", 1080, 1920)
    assert audio and audio[0]["codec_name"] == "aac"
    assert abs(float(info["format"]["duration"]) - total_seconds(frames)) < 0.2


def test_upload_text_never_gives_the_answer_away_and_fits_youtube() -> None:
    from shorts_plan import upload_text

    obj = generate("ratio_medium", 7)  # answer $81
    text = upload_text(obj)
    title = text.split("\n")[1]
    assert len(title) <= 100 and "#Shorts" in title and "P5" in title and "Ratio" in title
    assert "81" not in title
    assert obj["question"]["parts"][0]["text"][:40] in text
    assert "https://examsmith.app" in text and "#P5Maths" in text and "#Ratio" in text
    assert len(text.split("DESCRIPTION\n", 1)[1]) <= 5000


def test_upload_text_has_no_latex() -> None:
    from shorts_plan import plain_maths, upload_text

    assert plain_maths(r"Find \(\frac{k}{2} + 9\) when \(k = 18\).") == "Find k/2 + 9 when k = 18."
    assert "\\" not in upload_text(generate("algebra_easy", 0))
