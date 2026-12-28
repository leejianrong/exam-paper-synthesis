"""Every worked step a solver writes reaches the printed answer key (EXA-228).

A blueprint's YAML ``solution_template`` names the steps it prints (``{step1}``, ``{expr1}``,
...). A solver that returns a ``step3`` the template never names has that step dropped
silently, and the key stops short of the answer. This sweeps every blueprint: over a range of
seeds, the ``stepN`` / ``exprN`` keys a solver returns are exactly the ones its template uses
(a multi-part blueprint: the union of its parts' templates).
"""

from __future__ import annotations

import re
import string

import pytest
from exam_engine import generate
from exam_engine.blueprints.registry import content_dir, get_solver, load_blueprint

CODES = sorted(p.stem for p in (content_dir() / "blueprints").glob("*.yaml"))
SEEDS = range(1, 41)
STEP = re.compile(r"(?:step|expr)\d+")


def _template_keys(spec) -> set[str]:
    templates = [p.get("solution_template") or {} for p in spec.parts] or [spec.solution_template]
    keys = set()
    for t in templates:
        for step in t.get("steps", []):
            for text in (step.get("text") or "", step.get("expr") or ""):
                for _, name, _, _ in string.Formatter().parse(text):
                    if name and STEP.fullmatch(name.split("[")[0]):
                        keys.add(name.split("[")[0])
    return keys


@pytest.mark.parametrize("code", CODES)
def test_every_step_the_solver_writes_is_printed(code):
    spec, solver = load_blueprint(code), get_solver(code)
    named = _template_keys(spec)
    for seed in SEEDS:
        params = generate(code, seed)["parameters"]
        got = {k for k in solver.solve(params).get("intermediates", {}) if STEP.fullmatch(k)}
        assert got <= named, (code, seed, sorted(got - named))  # a step the key would drop
        assert named <= got, (code, seed, sorted(named - got))  # a step the key cannot fill
