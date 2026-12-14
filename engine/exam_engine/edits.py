"""V3 — edit operations: object -> object transforms (ADR-0004/0009).

Every edit is a pure, deterministic, re-validated transform: it deep-copies the
source (never mutates it), produces a NEW canonical object, and re-validates it
through :func:`canonical.load` (the schema gate). Lineage is stamped so the child
records its parent + a bumped version. ``created_at`` stays ``None`` — it is
stamped only at the API boundary (ADR-0016).

Two flavours of transform:
  * resample ops (regenerate / make-harder / make-easier) re-run the pipeline on
    a target blueprint + fresh seed;
  * representation ops (change-to-decimals / toggle-diagram / toggle-bar-view)
    rebuild the object in place from the same integer parameters;
  * form ops (set-cosmetic / set-numbers) re-solve from changed parameters.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping

from . import canonical, cosmetic, numbers
from .blueprints.registry import get_solver, load_blueprint
from .canonical import _fill
from .diagram import WORKED_MODEL_TYPES
from .errors import EditNotApplicable, ParamsInvalid
from .ladder import sibling
from .pipeline import build_from_params, generate

# The known ops (the API rejects anything else with a 404).
KNOWN_OPS = frozenset(
    {
        "regenerate",
        "make-harder",
        "make-easier",
        "change-to-decimals",
        "toggle-diagram",
        "toggle-bar-view",
        cosmetic.OP,  # set-cosmetic (W1a): needs `changes`, so not a button op
        numbers.OP,  # set-numbers (EXA-89): likewise a form, not a button
    }
)

# toggle-diagram only applies to *aid* figures — bar models that scaffold the
# reasoning and can be shown or hidden. Mandatory figures (shaded_fraction and
# future geometry) carry information the question depends on, so they must never
# be toggled off (ADR-0007/0009).
AID_DIAGRAM_TYPES = WORKED_MODEL_TYPES  # one definition: aids are the worked models (EXA-132)


def _part(obj: dict) -> dict:
    return obj["question"]["parts"][0]


def available_ops(obj: dict) -> set[str]:
    """Which edit ops apply to ``obj`` (drives button availability, ADR-0009)."""
    code = obj["blueprint_code"]
    if _part(obj).get("answer", {}).get("type") == "choice":
        # A multiple-choice copy (P8b): re-solving would silently turn it back into a written
        # answer, so no edit applies; the paper's swap actions replace it instead.
        return set()
    ops: set[str] = {"regenerate"}

    if sibling(code, +1):
        ops.add("make-harder")
    if sibling(code, -1):
        ops.add("make-easier")

    # P8c: the representation ops below rebuild a single part in place, so a multi-part
    # question is offered only the resample ops (and set-cosmetic, which re-solves the
    # whole question through the pipeline).
    if load_blueprint(code).is_multipart:
        return ops

    answer = _part(obj).get("answer", {})
    solver = get_solver(code)
    if answer.get("unit") == "$" and getattr(solver, "MONEY_KEYS", None):
        ops.add("change-to-decimals")

    # Offer toggle-diagram only for aid figures — the blueprint's declared
    # diagram family must be an aid type. Keying on the blueprint (not the
    # object's current diagram, which is None while toggled off) keeps the toggle
    # available in both directions.
    if load_blueprint(code).diagram in AID_DIAGRAM_TYPES:
        ops.add("toggle-diagram")

    # Offer toggle-bar-view only when a before-after bar model is currently present
    # (KAN-310): it flips that figure's view_mode (grouped<->sliced). Keyed on the
    # object's live diagram — if the diagram is toggled off there is no view to flip.
    diagram = _part(obj).get("diagram")
    if isinstance(diagram, dict) and diagram.get("type") == "bar_model_before_after":
        ops.add("toggle-bar-view")

    return ops


def applicable(op: str, obj: dict) -> bool:
    """Whether ``op`` can be applied to ``obj``.

    ``set-cosmetic`` and ``set-numbers`` are deliberately *not* in :func:`available_ops` —
    that set drives one-click edit buttons, while these ops need a form of values.
    """
    if op == numbers.OP:
        # Not on a multiple-choice copy (its options would no longer fit the numbers), a
        # multi-part question (none of their blueprints marks free numbers yet), or a
        # decimals view (its $ amounts print as a tenth of the whole-number parameters).
        return (
            obj.get("source_type") == "generated"
            and _part(obj).get("answer", {}).get("type") != "choice"
            and obj["validation"].get("checks", {}).get("representation") != "decimals"
            and len(obj["question"]["parts"]) == 1
            and bool(numbers.number_slots(obj["blueprint_code"]))
        )
    if op == cosmetic.OP:
        if obj.get("source_type") != "generated" or not cosmetic.editable_slots(
            obj["blueprint_code"]
        ):
            return False
        # not on a multiple-choice copy (P8b): rebuilding it would drop the options. A blueprint
        # that asks multiple choice itself (EXA-196: a timetable) re-derives them from its params.
        return _part(obj).get("answer", {}).get("type") != "choice" or load_blueprint(
            obj["blueprint_code"]
        ).answer_types == ("choice",)
    return op in available_ops(obj)


def _stamp_lineage(child: dict, source: dict) -> dict:
    """Record parent + bump version; keep engine authorship, clear the clock."""
    prov = child["provenance"]
    prov["parent_id"] = source["id"]
    prov["version"] = source["provenance"]["version"] + 1
    prov["created_by"] = "engine"
    prov["llm_used"] = False
    prov["created_at"] = None  # stamped only at the API boundary (ADR-0016)
    return child


# --- resample ops -----------------------------------------------------------


def _resample(source: dict, target_code: str, seed: int | None) -> dict:
    source_seed = source.get("seed")
    new_seed = seed if seed is not None else (source_seed or 0) + 1
    child = generate(target_code, new_seed)  # fresh, schema-valid, version 1
    return _stamp_lineage(child, source)


def _regenerate(source: dict, seed: int | None) -> dict:
    return _resample(source, source["blueprint_code"], seed)


def _make_harder(source: dict, seed: int | None) -> dict:
    target = sibling(source["blueprint_code"], +1)
    assert target is not None  # guarded by available_ops (make-harder)
    return _resample(source, target, seed)


def _make_easier(source: dict, seed: int | None) -> dict:
    target = sibling(source["blueprint_code"], -1)
    assert target is not None  # guarded by available_ops (make-easier)
    return _resample(source, target, seed)


# --- representation ops -----------------------------------------------------


def _fmt_money(value: float) -> str:
    """Render a monetary amount at exactly 2 dp (KAN-309).

    Money always shows two decimal places — ``20.4 -> "20.40"``, ``3 -> "3.00"`` —
    so the decimals *view* reads like real currency everywhere it appears (story
    text, worked steps, bar-model labels).
    """
    return f"{value:.2f}"


def _change_to_decimals(source: dict, seed: int | None) -> dict:
    """Money ÷10 -> a 2-dp decimals *view* of the same integer params.

    ``parameters`` stays the original integer sample (the param schema requires
    integers; the decimals form is a derived rendering, plan D2). Only ``$`` values
    scale — ratio terms and unit counts stay integer, so the bars are unchanged.
    Scaled money is formatted to 2 dp (KAN-309) for every text/label surface; the
    typed answer keeps the numeric value and declares ``dp: 2``.
    """
    code = source["blueprint_code"]
    spec = load_blueprint(code)
    solver = get_solver(code)
    money_keys: set[str] = getattr(solver, "MONEY_KEYS", set())  # guarded by available_ops

    params = source["parameters"]
    solution = solver.solve(params)
    inter = solution["intermediates"]

    def scale(key: str, value: object) -> object:
        if key in money_keys:
            assert isinstance(value, int | float)  # money keys hold numbers
            return _fmt_money(value / 10)  # 2-dp string for text/step/diagram labels
        return value

    scaled_params = {k: scale(k, v) for k, v in params.items()}
    scaled_inter = {k: scale(k, v) for k, v in inter.items()}
    scaled_ctx = {**scaled_params, **scaled_inter}

    seed_val = source["seed"]
    template = spec.story_templates[seed_val % len(spec.story_templates)]
    part_text = _fill(template["text"], scaled_ctx)

    steps = []
    for step in spec.solution_template.get("steps", []):
        steps.append(
            {
                "text": _fill(step["text"], scaled_ctx),
                "expr": _fill(step["expr"], scaled_ctx) if step.get("expr") else None,
            }
        )

    orig_value = solution["answer"]["value"]
    answer = {"type": "decimal", "value": orig_value / 10, "dp": 2, "unit": "$"}

    diagram = None
    diagram_fn = getattr(solver, "diagram", None)
    if _part(source).get("diagram") is not None and diagram_fn is not None:
        # Keep the diagram if the source had one; rebuild it with scaled $ labels.
        # Bars come from the integer ratio/unit counts (unchanged); only labels scale.
        scaled_solution = {"answer": answer, "intermediates": scaled_inter}
        diagram = diagram_fn(scaled_params, scaled_solution)

    version = source["provenance"]["version"] + 1
    validation = copy.deepcopy(source["validation"])
    validation.setdefault("checks", {})
    validation["checks"]["representation"] = "decimals"

    part = {
        "label": _part(source)["label"],
        "text": part_text,
        "marks": spec.marks,
        "answer": answer,
        "marking_scheme": copy.deepcopy(spec.marking_scheme),
        "solution_steps": steps,
        "diagram": diagram,
    }

    child = {
        "schema_version": canonical.SCHEMA_VERSION,
        "id": f"{code}:{seed_val}:v{version}",
        "source_type": "generated",
        "blueprint_code": code,
        "seed": seed_val,
        "syllabus": copy.deepcopy(spec.syllabus),
        "cognitive": copy.deepcopy(spec.cognitive),
        "parameters": copy.deepcopy(params),  # original INTEGER sample (plan D2)
        "question": {
            "stem": template.get("stem"),
            "parts": [part],
            "total_marks": spec.marks,
        },
        "validation": validation,
        "provenance": {
            "created_by": "engine",
            "llm_used": False,
            "created_at": None,
            "parent_id": source["id"],
            "version": version,
        },
    }
    return canonical.load(child)


def _toggle_diagram(source: dict, seed: int | None) -> dict:
    """Flip the part's diagram: present -> null, or null -> rebuilt from params."""
    child = copy.deepcopy(source)
    code = source["blueprint_code"]
    part = child["question"]["parts"][0]

    if part["diagram"] is not None:
        part["diagram"] = None
    else:
        solver = get_solver(code)
        params = child["parameters"]
        diagram_fn = getattr(solver, "diagram", None)
        assert diagram_fn is not None  # guarded by available_ops (toggle-diagram)
        part["diagram"] = diagram_fn(params, solver.solve(params))

    version = source["provenance"]["version"] + 1
    child["id"] = f"{code}:{source['seed']}:v{version}"
    _stamp_lineage(child, source)
    return canonical.load(child)


def _toggle_bar_view(source: dict, seed: int | None) -> dict:
    """Flip a before-after bar model's ``view_mode`` (grouped <-> sliced), KAN-310.

    The mode lives on the diagram spec, so the flipped choice carries through the
    live preview *and* the PDF export (both render from the object). Mirrors
    :func:`_toggle_diagram`: deep-copy, mutate, bump version, re-validate.
    """
    child = copy.deepcopy(source)
    code = source["blueprint_code"]
    diagram = child["question"]["parts"][0].get("diagram")
    # Guarded by available_ops: a before-after bar model must be present.
    assert isinstance(diagram, dict) and diagram.get("type") == "bar_model_before_after"
    current = diagram.get("view_mode", "grouped")
    diagram["view_mode"] = "grouped" if current == "sliced" else "sliced"

    version = source["provenance"]["version"] + 1
    child["id"] = f"{code}:{source['seed']}:v{version}"
    _stamp_lineage(child, source)
    return canonical.load(child)


def _rebuild(source: dict, params: dict) -> dict:
    """Re-solve ``source`` from new ``params`` through :func:`build_from_params` (schema ->
    solve -> validate -> diagram -> assemble), the code path a generated question takes, so
    the text, worked steps, answer key and diagram stay provably consistent. The source's
    *view state* (decimals representation, diagram toggled off, bar view_mode) is replayed
    on the rebuilt object, since a rebuild resets it."""
    code = source["blueprint_code"]
    seed_val = source["seed"]
    assert seed_val is not None  # generated objects always carry their seed
    child = build_from_params(load_blueprint(code), get_solver(code), seed_val, params)

    src_part = _part(source)
    if src_part.get("diagram") is None:  # source had the aid diagram toggled off
        _part(child)["diagram"] = None
    if source["validation"].get("checks", {}).get("representation") == "decimals":
        child = _change_to_decimals(child, None)
    child_diagram = _part(child).get("diagram")
    src_diagram = src_part.get("diagram")
    if (
        isinstance(child_diagram, dict)
        and child_diagram.get("type") == "bar_model_before_after"
        and isinstance(src_diagram, dict)
        and "view_mode" in src_diagram
    ):
        child_diagram["view_mode"] = src_diagram["view_mode"]

    version = source["provenance"]["version"] + 1
    child["id"] = f"{code}:{seed_val}:v{version}"
    _stamp_lineage(child, source)
    return canonical.load(child)


def _set_cosmetic(source: dict, seed: int | None, changes: Mapping[str, object]) -> dict:
    """Change person names / item nouns, then re-solve (W1a). Nothing is string-substituted."""
    params = cosmetic.merge_changes(source["blueprint_code"], source["parameters"], changes)
    hook = getattr(get_solver(source["blueprint_code"]), "cosmetic_problem", None)
    problem = hook(params) if hook else None
    if problem:  # an item that doesn't suit the question's numbers (EXA-218)
        raise EditNotApplicable(cosmetic.OP, problem)
    return _rebuild(source, params)


def _set_numbers(source: dict, seed: int | None, changes: Mapping[str, object]) -> dict:
    """Change the free numbers, then re-solve (EXA-89): names and items are kept, and every
    number worked out from the free ones comes from the solver. The solver's ``validate``
    stays the final gate; ``number_problem`` should already have said why it would fail."""
    params = numbers.merge_numbers(source["blueprint_code"], source["parameters"], changes)
    try:
        return _rebuild(source, params)
    except (ParamsInvalid, ArithmeticError) as e:
        raise EditNotApplicable(
            numbers.OP, "These numbers don't make a question the engine can check."
        ) from e


_DISPATCH = {
    "regenerate": _regenerate,
    "make-harder": _make_harder,
    "make-easier": _make_easier,
    "change-to-decimals": _change_to_decimals,
    "toggle-diagram": _toggle_diagram,
    "toggle-bar-view": _toggle_bar_view,
}


def apply(
    op: str,
    obj: dict,
    *,
    seed: int | None = None,
    changes: Mapping[str, object] | None = None,
) -> dict:
    """Apply edit ``op`` to ``obj``, returning a new lineage-stamped child.

    ``changes`` is only used by ``set-cosmetic`` and ``set-numbers`` (``{param: value(s)}``).
    Raises :class:`EditNotApplicable` if ``op`` is unavailable for this object.
    The source object is never mutated.
    """
    if op == numbers.OP and not applicable(op, obj):
        raise EditNotApplicable(op, numbers.NOT_OFFERED)
    if not applicable(op, obj):
        raise EditNotApplicable(op, f"not available for blueprint {obj.get('blueprint_code')!r}")
    if op == cosmetic.OP:
        return _set_cosmetic(obj, seed, changes or {})
    if op == numbers.OP:
        return _set_numbers(obj, seed, changes or {})
    return _DISPATCH[op](obj, seed)
