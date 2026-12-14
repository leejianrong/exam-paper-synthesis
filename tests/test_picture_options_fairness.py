"""The answer to a picture-option MCQ cannot be guessed from the options (EXA-199).

For ``chart_match_bar``, ``chart_match_pie`` and ``cubes_top_view``, over many seeds, each
option is read back from its drawn SVG (bar heights, sector shares, squares) and a set of
test-wise guesses is scored, a tie split evenly and no pick counted as a blind guess (1/4):

* the answer's place: each of (1)–(4) between 15% and 35% of the time;
* the odd one out: the one option with a feature none of the others share (its total, its
  tallest bar or biggest sector, its number of squares, its size, an edge cue below);
* the option most like the other three, or least like them (bar by bar, sector by sector or
  square by square);
* the option most other options agree with, bar by bar or sector by sector;
* the biggest or smallest total, the most or fewest squares;
* for the top view, a picture with (or without) a full top or bottom row, or squares that hang
  from the top edge or stand on the bottom: a front or side view always stands on a full
  bottom row, so the top view beside one does too.

Each guess must stay near chance (25%), at most 32%.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

import pytest
from exam_engine import generate
from exam_engine.diagram import render_svg
from test_invariants_chart_match import read_bars, read_pie
from test_invariants_solids import _drawn_squares

SEEDS = range(1, 401)
CODES = ("chart_match_bar", "chart_match_pie", "cubes_top_view")


def _read(code: str, option: dict) -> tuple:
    svg = render_svg(option["diagram"], option=True)
    if code == "chart_match_bar":
        return tuple(round(v) for _, v in sorted(read_bars(svg).items()))
    if code == "chart_match_pie":
        return tuple(round(v * 360) for _, v in sorted(read_pie(svg).items()))
    return tuple(sorted(_drawn_squares(svg)))


def _apart(code: str, a: tuple, b: tuple) -> int:
    if code == "cubes_top_view":
        return len(set(a) ^ set(b))
    return sum(abs(x - y) for x, y in zip(a, b, strict=True))


def _edges(sq: tuple) -> dict[str, bool]:
    """Shape cues a test-wise pupil might use on a picture of squares."""
    top, right = max(y for _, y in sq), max(x for x, _ in sq)
    return {
        "full top row": all((x, top) in sq for x in range(right + 1)),
        "full bottom row": all((x, 0) in sq for x in range(right + 1)),
        "hangs from the top": all((x, y) in sq for x, y0 in sq for y in range(y0, top + 1)),
        "stands on the bottom": all((x, y) in sq for x, y0 in sq for y in range(y0 + 1)),
    }


def _features(code: str, opts: dict[str, tuple]) -> dict[str, dict[str, object]]:
    if code == "cubes_top_view":
        out: dict[str, dict[str, object]] = {
            "squares": {k: len(v) for k, v in opts.items()},
            "size": {k: (max(x for x, _ in v), max(y for _, y in v)) for k, v in opts.items()},
        }
        for cue in _edges(next(iter(opts.values()))):
            out[cue] = {k: _edges(v)[cue] for k, v in opts.items()}
        return out
    return {
        "total": {k: sum(v) for k, v in opts.items()},
        "biggest": {k: max(v) for k, v in opts.items()},
    }


def _odd_one_out(feature: dict[str, object]) -> list[str]:
    counts = Counter(feature.values())
    single = [k for k, v in feature.items() if counts[v] == 1]
    return single if len(single) == 1 else []


def _best(score: dict[str, float], pick: Callable = min) -> list[str]:
    best = pick(score.values())
    return [k for k, v in score.items() if v == best]


def _credit(picks: list[str], correct: str) -> float:
    return 0.25 if not picks else (correct in picks) / len(picks)


@pytest.fixture(scope="module")
def rates() -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for code in CODES:
        score: Counter = Counter()
        for seed in SEEDS:
            answer = generate(code, seed)["question"]["parts"][0]["answer"]
            right = answer["correct"]
            opts = {o["label"]: _read(code, o) for o in answer["options"]}
            score[f"place {right}"] += 1
            for name, feature in _features(code, opts).items():
                score[f"odd {name}"] += _credit(_odd_one_out(feature), right)
            apart = {k: sum(_apart(code, v, w) for w in opts.values()) for k, v in opts.items()}
            score["most like the rest"] += _credit(_best(apart, min), right)
            score["least like the rest"] += _credit(_best(apart, max), right)
            if code == "cubes_top_view":
                f = _features(code, opts)
                score["most squares"] += _credit(_best(f["squares"], max), right)
                score["fewest squares"] += _credit(_best(f["squares"], min), right)
                for cue in _edges(next(iter(opts.values()))):
                    have = [k for k, v in f[cue].items() if v]
                    score[f"pick {cue}"] += _credit(have, right)
                    score[f"pick no {cue}"] += _credit([k for k in opts if k not in have], right)
            else:
                total = {k: sum(v) for k, v in opts.items()}
                score["biggest total"] += _credit(_best(total, max), right)
                score["smallest total"] += _credit(_best(total, min), right)
                agree = {
                    k: sum(sum(w[i] == v[i] for w in opts.values()) for i in range(len(v)))
                    for k, v in opts.items()
                }
                score["most agreed with"] += _credit(_best(agree, max), right)
        out[code] = {k: v / len(SEEDS) for k, v in score.items()}
    return out


@pytest.mark.parametrize("code", CODES)
def test_the_answer_is_in_every_place(code, rates):
    places = {p: rates[code].get(f"place {p}", 0) for p in "1234"}
    assert all(0.15 <= share <= 0.35 for share in places.values()), places


@pytest.mark.parametrize("code", CODES)
def test_no_test_wise_guess_beats_chance(code, rates):
    guesses = {k: v for k, v in rates[code].items() if not k.startswith("place")}
    assert len(guesses) >= 6
    over = {k: v for k, v in guesses.items() if v > 0.32}
    assert not over, over
