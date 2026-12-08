# Question of the day shorts

Turns one engine-generated question into a vertical video for YouTube Shorts, Instagram Reels
and TikTok: 1080 x 1920, H.264 + AAC, 20 to 45 seconds. The same blueprint and seed give the
same video, byte for byte.

```bash
# one short
uv run --package mathgen python marketing/shorts/make_short.py ratio_medium --seed 7 \
    --out marketing/shorts/out/ratio_medium-7.mp4

# a week of posts: seven different blueprints, seeds picked from --seed
uv run --package mathgen python marketing/shorts/make_short.py --batch 7 --seed 2026 \
    --out marketing/shorts/out/week
```

`marketing/shorts/out/` is gitignored; never commit the videos. Needs Playwright's Chromium
(`uv run playwright install chromium`) and `ffmpeg` on the PATH.

## What the video shows

| Scene | Hold | Caption |
|-------|------|---------|
| Title card: "PSLE Maths, Question of the day", topic, level, marks | 3 s | |
| The question, with its figure | 3 to 9 s, by length | Read the question |
| Countdown | 5 x 1 s | Pause and try it, 5 … 1 |
| Worked steps, one more each frame, the newest in green | 2.5 to 5 s each | Step 2 of 3 |
| Every step and the boxed answer with a red tick | 3.5 s | Answer: $81 |
| End card | 3 s | More at examsmith.app |

Short questions get longer reading and answer holds to reach 20 s; long ones get shorter step
holds (never under 2 s) to stay under 45 s. Captions are part of each frame, so the video works
muted. Multiple-choice and tick-table questions are refused.

## How it is made

- `shorts_plan.py` (pure): the frame plan, holds, captions, sound cues and batch schedule.
- `shorts_page.py`: each frame as an HTML page. The question and steps are the engine's own
  print documents (`render_worksheet_html` for the question, so a worked bar model stays
  hidden; `render_answer_key_html` for the steps), with KaTeX and the bundled Inter, set at
  44 px and shrunk to fit when a question is long. Nothing is redrawn.
- `make_short.py`: screenshots each frame with Playwright, then one ffmpeg call joins the stills
  and mixes the music bed and sound effects.

Text stays clear of the platforms' overlays: about 140 px at the top, 330 px under the caption
and 150 px on the right are left empty.

## Music and sound effects

They come from the `video-demo` skill's bundled Mixkit library
(`~/.claude/skills/video-demo/assets`, or `--audio-dir` / `SHORTS_AUDIO_DIR`). Mixkit's
licence allows them inside a video but not as standalone files in a public repository, so
they are not copied here. Without them the short has a silent audio track. `--music none`
keeps the effects and drops the music; `--music playful` picks another mood.

## Tests

`tests/test_marketing_shorts.py`: the plan for every batch blueprint at several seeds, the
captions and cues, and one build checked with ffprobe (skipped without Chromium or ffmpeg).
