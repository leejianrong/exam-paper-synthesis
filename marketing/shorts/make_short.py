"""Make a "question of the day" short: one engine question as a 9:16 MP4 (EXA-209).

    uv run --package mathgen python marketing/shorts/make_short.py ratio_medium --seed 7 \
        --out marketing/shorts/out/ratio_medium-7.mp4
    uv run --package mathgen python marketing/shorts/make_short.py --batch 7 --seed 2026 \
        --out marketing/shorts/out/week

1080 x 1920, H.264 + AAC, 20–45 s. The same blueprint and seed give the same frames, timings
and sound. See README.md.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from exam_engine.pipeline import generate
from shorts_page import REVEAL_AND_FIT_JS, frame_html
from shorts_plan import (
    FPS,
    HEIGHT,
    WIDTH,
    Frame,
    batch_schedule,
    cues,
    plan_frames,
    total_seconds,
    upload_text,
)

DEFAULT_AUDIO_DIR = Path.home() / ".claude" / "skills" / "video-demo" / "assets"
DEFAULT_MUSIC = "minimal-clean"
MUSIC_GAIN = 0.25  # well under the effects: background only
SFX_GAIN = 0.55


def render_frames(obj: dict, frames: list[Frame], workdir: Path) -> list[Path]:
    """Screenshot each distinct frame (Playwright + Chromium) into ``workdir``."""
    from playwright.sync_api import sync_playwright

    paths: list[Path] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            for i, frame in enumerate(frames):
                page.set_content(frame_html(obj, frame), wait_until="load")
                if frame.kind not in ("title", "end"):
                    page.wait_for_selector("html[data-katex-rendered='true']", state="attached")
                    page.evaluate(REVEAL_AND_FIT_JS, frame.reveal)
                page.evaluate("document.fonts.ready")
                path = workdir / f"frame-{i:02d}.png"
                page.screenshot(path=str(path), full_page=False)
                paths.append(path)
        finally:
            browser.close()
    return paths


def _concat_list(frames: list[Frame], pngs: list[Path]) -> str:
    lines = []
    for frame, png in zip(frames, pngs, strict=True):
        lines += [f"file '{png.as_posix()}'", f"duration {frame.duration:.4f}"]
    lines.append(f"file '{pngs[-1].as_posix()}'")  # the concat demuxer drops the last duration
    return "\n".join(lines) + "\n"


def ffmpeg_args(
    frames: list[Frame], concat_file: Path, out: Path, audio_dir: Path | None, music: str | None
) -> list[str]:
    """The one ffmpeg call: stills -> H.264, music bed + cued effects -> AAC."""
    duration = total_seconds(frames)
    args = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0"]
    args += ["-i", str(concat_file)]
    inputs: list[tuple[str, float | None]] = []  # (label, start) per audio input
    music_file = audio_dir / "music" / f"{music}.mp3" if audio_dir and music else None
    if music_file and music_file.exists():
        args += ["-stream_loop", "-1", "-i", str(music_file)]
        inputs.append(("music", None))
    for name, t in cues(frames):
        sfx = audio_dir / "sfx" / f"{name}.mp3" if audio_dir else None
        if sfx and sfx.exists():
            args += ["-i", str(sfx)]
            inputs.append(("sfx", t))
    # Silence underneath, so there is always an audio stream of the full length.
    args += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]

    chains, labels = [], []
    for i, (kind, start) in enumerate(inputs, start=1):
        if kind == "music":
            fade = max(0.0, duration - 2.0)
            chains.append(
                f"[{i}:a]atrim=0:{duration:.3f},volume={MUSIC_GAIN},"
                f"afade=t=in:d=1,afade=t=out:st={fade:.3f}:d=2[a{i}]"
            )
        else:
            ms = int(round((start or 0.0) * 1000))
            chains.append(f"[{i}:a]volume={SFX_GAIN},adelay={ms}|{ms}[a{i}]")
        labels.append(f"[a{i}]")
    silent = len(inputs) + 1
    labels.append(f"[{silent}:a]")
    chains.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest,"
        f"atrim=0:{duration:.3f},aresample=48000[aout]"
    )
    args += ["-filter_complex", ";".join(chains)]
    args += ["-map", "0:v", "-map", "[aout]"]
    args += [
        "-r", str(FPS), "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
        "-profile:v", "high", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-t", f"{duration:.3f}", "-movflags", "+faststart",
        "-map_metadata", "-1", "-fflags", "+bitexact",
        "-flags:v", "+bitexact", "-flags:a", "+bitexact",
        str(out),
    ]  # fmt: skip
    return args


def make_short(
    code: str,
    seed: int,
    out: Path,
    *,
    audio_dir: Path | None = DEFAULT_AUDIO_DIR,
    music: str | None = DEFAULT_MUSIC,
    keep_frames: Path | None = None,
) -> list[Frame]:
    obj = generate(code, seed)  # pure: no clock, no RNG beyond the seed
    frames = plan_frames(obj)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="short-") as tmp:
        work = Path(tmp)
        pngs = render_frames(obj, frames, work)
        concat = work / "frames.txt"
        concat.write_text(_concat_list(frames, pngs), encoding="utf-8")
        subprocess.run(ffmpeg_args(frames, concat, out, audio_dir, music), check=True)
        if keep_frames:
            keep_frames.mkdir(parents=True, exist_ok=True)
            for png in pngs:
                shutil.copy(png, keep_frames / png.name)
    return frames


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("blueprint", nargs="?", help="blueprint code, e.g. ratio_medium")
    ap.add_argument("--seed", type=int, default=1, help="question seed (batch: schedule seed)")
    ap.add_argument("--out", type=Path, required=True, help="the .mp4 (batch: a directory)")
    ap.add_argument("--batch", type=int, metavar="N", help="N shorts on varied blueprints")
    ap.add_argument("--music", default=DEFAULT_MUSIC, help="music mood, or 'none'")
    ap.add_argument(
        "--audio-dir",
        type=Path,
        default=Path(os.environ.get("SHORTS_AUDIO_DIR", DEFAULT_AUDIO_DIR)),
        help="folder with music/ and sfx/ (default: the video-demo skill's assets)",
    )
    ap.add_argument("--frames", type=Path, help="also keep the frame PNGs here")
    args = ap.parse_args(argv)
    music = None if args.music == "none" else args.music
    audio_dir = args.audio_dir if args.audio_dir.is_dir() else None
    if audio_dir is None:
        print(
            f"note: no audio assets at {args.audio_dir}; the short will be silent", file=sys.stderr
        )

    if args.batch:
        jobs = [
            (code, seed, args.out / f"day-{i:02d}-{code}-{seed}.mp4")
            for i, (code, seed) in enumerate(batch_schedule(args.batch, args.seed), start=1)
        ]
    elif args.blueprint:
        jobs = [(args.blueprint, args.seed, args.out)]
    else:
        ap.error("give a blueprint code or --batch N")
    for code, seed, out in jobs:
        frames_dir = args.frames / out.stem if args.frames and args.batch else args.frames
        frames = make_short(
            code, seed, out, audio_dir=audio_dir, music=music, keep_frames=frames_dir
        )
        # the title and description to paste when uploading, beside the video
        out.with_suffix(".txt").write_text(upload_text(generate(code, seed)), encoding="utf-8")
        print(f"{out}  {code} seed {seed}  {total_seconds(frames):.1f}s  {len(frames)} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
