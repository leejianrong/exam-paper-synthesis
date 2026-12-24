"""W1b — documents: tenant-scoped CRUD, true-print preview, and PDF export (ADR-0021/0022).

The engine owns the document model, validation, and rendering (pure); this boundary
authenticates (``current_owner``), stores (``DocumentStore``), and runs the one impure
step, headless Chromium. A foreign document is a 404, never a 403.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

from exam_engine import document as docs
from exam_engine import paper, paper_swap, worksheet
from exam_engine.errors import BankObjectNotFound
from exam_engine.render import render_document_html
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from . import export
from .assets import AssetNotFound, AssetStore, get_asset_store
from .auth import current_owner
from .bankstore import open_owner_bank
from .docstore import (
    DocumentNotFound,
    DocumentStore,
    FolderNotFound,
    VersionConflict,
    get_store,
)
from .docx_export import build_docx
from .models import (
    CreateDocumentRequest,
    GeneratePaperRequest,
    GenerateWorksheetRequest,
    MoveDocumentRequest,
    RegeneratePaperRequest,
    SaveDocumentRequest,
    SwapQuestionRequest,
)
from .ops import strip_document_hints, with_document_hints
from .quota import check_export_quota, export_slot, refund_export
from .routes_bank import bank_item
from .settings import SettingsStore, get_settings_store

router = APIRouter(prefix="/documents")

Owner = Annotated[str, Depends(current_owner)]
Store = Annotated[DocumentStore, Depends(get_store)]
Assets = Annotated[AssetStore, Depends(get_asset_store)]
Settings = Annotated[SettingsStore, Depends(get_settings_store)]
Mode = Literal["student", "key", "full"]
# A little above the engine's content limit, to cover the JSON envelope.
_MAX_BODY_BYTES = docs.MAX_CONTENT_BYTES + 100_000
_SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")
_MODE_SUFFIX = {"student": "student", "key": "answer-key", "full": "full"}


def _slug(title: str) -> str:
    return _SLUG_STRIP_RE.sub("-", title.lower()).strip("-") or "paper"


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="document not found")


def _folder_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="folder not found")


def _store_new(
    store: DocumentStore, owner: str, document: dict, total: int, folder_id: str | None
) -> dict:
    try:
        return store.create(owner, document, total, folder_id)
    except FolderNotFound:
        raise _folder_not_found() from None


def _valid_or_422(document: object) -> dict:
    """The document as stored: valid, and a generated question whose printed content is not the
    engine's marked unverified rather than refused (EXA-157)."""
    errors = docs.validate_document(document)
    if errors:
        raise HTTPException(status_code=422, detail=errors)
    assert isinstance(document, dict)
    return docs.flag_wording(document)


def _owned_assets_or_422(document: dict, owner: str, assets: AssetStore) -> None:
    """Every image must point at an asset the caller owns (a foreign id looks missing)."""
    wanted = docs.referenced_assets(document)
    missing = [a for a in wanted if a not in assets.owned(owner, wanted)]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=[f"content: image asset {a!r} does not exist" for a in missing],
        )


def _resolver(assets: AssetStore, owner: str):
    def resolve(asset_id: str) -> tuple[str, bytes] | None:
        try:
            a = assets.get(owner, asset_id)
        except AssetNotFound:
            return None
        return a["mime"], a["data"]

    return resolve


def _with_defaults(document: dict, prefs: dict) -> dict:
    """A new paper with the account's new-paper defaults (EXA-159, EXA-169): the key style,
    the cover's school name and where marks print. The engine is handed plain values."""
    document = docs.with_key_style(document, str(prefs["answer_key_style"]))
    return paper.with_paper_defaults(
        document, str(prefs["school_name"]), str(prefs["marks_placement"])
    )


@router.post("", status_code=201)
def create_document(
    req: CreateDocumentRequest,
    owner: Owner,
    store: Store,
    settings: Settings,
) -> dict:
    prefs = settings.get(owner)
    if req.template:
        try:
            document = paper.template_document(req.template, prefs["default_level"] or None)
        except paper.UnknownPaperTemplate:
            raise HTTPException(status_code=404, detail="unknown paper template") from None
        if req.title:
            document["title"] = req.title
    else:
        document = docs.empty_document(req.title or "Untitled paper")
    document = _with_defaults(document, prefs)
    return _store_new(store, owner, _valid_or_422(document), 0, req.folder_id)


_SEED_CEIL = 2**31


@router.post("/generate", status_code=201)
def generate_paper(
    req: GeneratePaperRequest, owner: Owner, store: Store, settings: Settings
) -> dict:
    """P8a: one click, one paper. Fills the template's slots from the blueprints (the engine
    is pure; the seed — the only entropy — is chosen here, as for POST /generate) and stores
    it as a new document. The response is the document record plus the fill ``report``."""
    seed = req.seed if req.seed is not None else random.randrange(1, _SEED_CEIL)
    prefs = settings.get(owner)
    # the level asked for, else the account's default (EXA-169), else P6 as before
    level = req.level or str(prefs["default_level"]) or "P6"
    try:
        document, report = paper.generate_paper(
            req.template, level, seed, req.set_topics, req.set_blueprints or ()
        )
    except paper.UnknownPaperTemplate:
        raise HTTPException(status_code=404, detail="unknown paper template") from None
    document = _with_defaults(document, prefs)
    return _store_generated(store, owner, document, report, req.folder_id)


def _store_generated(
    store: DocumentStore, owner: str, document: dict, report: dict, folder_id: str | None
) -> dict:
    stamp = datetime.now(UTC).isoformat()
    for node in document["content"]["content"]:
        if node["type"] == "templatedQuestion":
            node["attrs"]["question"]["provenance"]["created_at"] = stamp
    document = _valid_or_422(document)
    record = _store_new(store, owner, document, docs.total_marks(document), folder_id)
    return {**with_document_hints(record), "report": report}


@router.post("/worksheet", status_code=201)
def generate_worksheet(
    req: GenerateWorksheetRequest, owner: Owner, store: Store, settings: Settings
) -> dict:
    """EXA-226: a topic worksheet, generated and stored like POST /documents/generate. Its key
    stays worked solutions (the account's key style is for papers); where marks print follows
    the account's setting."""
    seed = req.seed if req.seed is not None else random.randrange(1, _SEED_CEIL)
    prefs = settings.get(owner)
    level = req.level or str(prefs["default_level"]) or "P6"  # as for POST /documents/generate
    try:
        document, report = worksheet.generate_worksheet(level, req.topic, req.length, seed)
    except worksheet.UnknownTopic:
        raise HTTPException(status_code=404, detail="unknown worksheet topic") from None
    except worksheet.NoNewQuestion:
        raise HTTPException(
            status_code=409,
            detail="This topic has too few different questions for a sheet that long. "
            "Try a shorter sheet.",
        ) from None
    if req.title:
        document["title"] = req.title
    document = paper.with_paper_defaults(document, marks_placement=str(prefs["marks_placement"]))
    return _store_generated(store, owner, document, report, req.folder_id)


def _conflict(current: int) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={"message": "document changed elsewhere", "current_version": current},
    )


def _rework(
    owner: str,
    doc_id: str,
    store: DocumentStore,
    base_version: int,
    change: Callable[[dict], tuple[dict, dict]],
) -> dict:
    """P8d: apply a pure engine change to the stored paper and save it, with the same
    optimistic concurrency as PUT (the change is computed on ``base_version`` only). New
    snapshots get ``created_at`` here; the result is re-validated before it is stored."""
    try:
        rec = store.get(owner, doc_id)
    except DocumentNotFound:
        raise _not_found() from None
    if rec["version"] != base_version:
        raise _conflict(rec["version"])
    document, report = change(rec["document"])
    stamp = datetime.now(UTC).isoformat()
    for node in document["content"]["content"]:
        if node["type"] == "templatedQuestion":
            prov = node["attrs"]["question"]["provenance"]
            if not prov.get("created_at"):
                prov["created_at"] = stamp
    document = _valid_or_422(document)
    try:
        saved = store.save(owner, doc_id, document, docs.total_marks(document), base_version)
    except DocumentNotFound:
        raise _not_found() from None
    except VersionConflict as e:
        raise _conflict(e.current) from None
    return {**with_document_hints(saved), "report": report}


@router.post("/{doc_id}/swap")
def swap_question(doc_id: str, req: SwapQuestionRequest, owner: Owner, store: Store) -> dict:
    """P8d: another question like this one, one from another topic, or a placeholder to
    write, keeping the slot's marks and the paper's rules (engine ``paper_swap``)."""
    seed = req.seed if req.seed is not None else random.randrange(1, _SEED_CEIL)
    if req.mode == "bank":
        if not req.bank_id:
            raise HTTPException(status_code=422, detail="bank_id is needed to swap from the bank")
        with closing(open_owner_bank(owner)) as bank:
            try:
                chosen = bank.get(req.bank_id)
            except BankObjectNotFound:
                raise HTTPException(
                    status_code=404, detail="no such question in your bank"
                ) from None

    def change(document: dict) -> tuple[dict, dict]:
        with _swap_errors():
            if req.mode == "bank":
                return paper_swap.swap_from_bank(document, req.block_id, chosen, req.level)
            return paper_swap.swap_question(document, req.block_id, req.mode, seed, req.level)

    return _rework(owner, doc_id, store, req.base_version, change)


@contextmanager
def _swap_errors() -> Iterator[None]:
    try:
        yield
    except paper_swap.BlockNotFound:
        raise HTTPException(status_code=404, detail="question not found") from None
    except paper_swap.SwapNotPossible as e:
        raise HTTPException(status_code=422, detail=str(e)) from None


@router.get("/{doc_id}/swap/bank")
def bank_swap_options(
    doc_id: str,
    block_id: str,
    owner: Owner,
    store: Store,
    level: Literal["P5", "P6"] | None = None,
) -> dict:
    """EXA-33: the owner's bank questions that could take this question's place (same marks
    and kind, not already in the paper), the question's topic first."""
    try:
        rec = store.get(owner, doc_id)
    except DocumentNotFound:
        raise _not_found() from None
    with closing(open_owner_bank(owner)) as bank:
        objects = bank.search()
    with _swap_errors():
        fit = paper_swap.bank_options(rec["document"], block_id, objects, level)
    return {"items": [bank_item(o) for o in fit]}


@router.post("/{doc_id}/regenerate")
def regenerate_paper(doc_id: str, req: RegeneratePaperRequest, owner: Owner, store: Store) -> dict:
    """P8d: refill every unlocked generated question and empty placeholder; locked
    questions and the teacher's own work stay exactly as they are."""
    seed = req.seed if req.seed is not None else random.randrange(1, _SEED_CEIL)
    return _rework(
        owner,
        doc_id,
        store,
        req.base_version,
        lambda document: paper_swap.regenerate_unlocked(document, req.level, seed),
    )


@router.get("")
def list_documents(owner: Owner, store: Store) -> dict:
    return {"documents": store.list(owner)}


@router.get("/{doc_id}")
def get_document(doc_id: str, owner: Owner, store: Store) -> dict:
    try:
        rec = store.get(owner, doc_id)
    except DocumentNotFound:
        raise _not_found() from None
    # a paper saved before a blueprint's wording changed opens with that question unverified
    return with_document_hints({**rec, "document": docs.flag_wording(rec["document"])})


@router.put("/{doc_id}")
def save_document(
    doc_id: str,
    req: SaveDocumentRequest,
    request: Request,
    owner: Owner,
    store: Store,
    assets: Assets,
) -> dict:
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="document is too large")
    document = _valid_or_422(strip_document_hints(req.document))
    _owned_assets_or_422(document, owner, assets)
    try:
        saved = store.save(owner, doc_id, document, docs.total_marks(document), req.base_version)
        return with_document_hints(saved)
    except DocumentNotFound:
        raise _not_found() from None
    except VersionConflict as e:
        raise HTTPException(
            status_code=409,
            detail={"message": "document changed elsewhere", "current_version": e.current},
        ) from None


@router.patch("/{doc_id}")
def move_document(doc_id: str, req: MoveDocumentRequest, owner: Owner, store: Store) -> dict:
    """O2: file the paper in a folder (``null`` = unfiled). Not an edit: the content and
    version are unchanged, so an open editor's next save does not conflict."""
    try:
        return store.move(owner, doc_id, req.folder_id)
    except DocumentNotFound:
        raise _not_found() from None
    except FolderNotFound:
        raise _folder_not_found() from None


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: str, owner: Owner, store: Store) -> Response:
    try:
        store.delete(owner, doc_id)
    except DocumentNotFound:
        raise _not_found() from None
    return Response(status_code=204)


def _unfilled_conflict(numbers: list[int], lone_stems: int = 0) -> HTTPException:
    many = len(numbers) > 1
    listed = ", ".join(map(str, numbers))
    said = []
    if numbers:
        said.append(
            f"Question{'s' if many else ''} {listed} {'are' if many else 'is'} still empty. "
            f"Write or fill {'them' if many else 'it'} first, or print anyway."
        )
    if lone_stems:  # EXA-90: a shared stem with no question after it
        said.append(
            f"{lone_stems} shared stem{'s have' if lone_stems > 1 else ' has'} no questions "
            "after it. Add them, or print anyway."
        )
    return HTTPException(
        status_code=409,
        detail={
            "code": "unfilled_placeholders",
            "message": " ".join(said),
            "questions": numbers,
            "lone_stems": lone_stems,
        },
    )


def _printable(
    store: DocumentStore, owner: str, doc_id: str, mode: Mode, allow_placeholders: bool
) -> tuple[str, dict]:
    """The title and document to print, after the checks every preview and export shares."""
    try:
        rec = store.get(owner, doc_id)
    except DocumentNotFound:
        raise _not_found() from None
    document = rec["document"]
    unfilled = docs.unfilled_placeholder_numbers(document)
    lone = docs.lone_stems(document)
    if (unfilled or lone) and not allow_placeholders:
        raise _unfilled_conflict(unfilled, lone)
    if mode == "key" and not docs.numbered_blocks(document):
        raise HTTPException(status_code=422, detail="no questions to put in an answer key")
    return rec["title"], document


def _html_for(
    store: DocumentStore,
    assets: AssetStore,
    owner: str,
    doc_id: str,
    mode: Mode,
    allow_placeholders: bool = True,
) -> tuple[str, str]:
    title, document = _printable(store, owner, doc_id, mode, allow_placeholders)
    return title, render_document_html(title, document, mode=mode, assets=_resolver(assets, owner))


@router.get("/{doc_id}/preview/{mode}")
def preview_document(
    doc_id: str,
    mode: Mode,
    owner: Owner,
    store: Store,
    assets: Assets,
) -> HTMLResponse:
    _, html = _html_for(store, assets, owner, doc_id, mode)
    return HTMLResponse(content=html)


_DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


# Declared before /export/{mode}, which would otherwise take "docx" for a mode.
@router.post("/{doc_id}/export/docx")
def export_docx(
    doc_id: str,
    owner: Owner,
    store: Store,
    assets: Assets,
    mode: Literal["student", "key"] = "student",
    allow_placeholders: bool = False,
) -> Response:
    """The paper or its key as an editable Word document (EXA-90). Same checks and the same
    export allowance as a PDF; the figures are rasterised by the same headless Chromium."""
    title, document = _printable(store, owner, doc_id, mode, allow_placeholders)
    ticket = check_export_quota(owner)
    try:
        with export_slot():
            data = build_docx(
                title,
                document,
                mode=mode,
                rasterise=lambda svgs: export.html_to_png_many(svgs),
                assets=_resolver(assets, owner),
            )
    except BaseException:
        refund_export(ticket)
        raise
    filename = f"{_slug(title)}-{_MODE_SUFFIX[mode]}.docx"
    return Response(
        content=data,
        media_type=_DOCX_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{doc_id}/export/{mode}")
def export_document(
    doc_id: str,
    mode: Mode,
    owner: Owner,
    store: Store,
    assets: Assets,
    allow_placeholders: bool = False,
) -> Response:
    """The paper as a PDF. A paper with generator placeholders the teacher hasn't written is
    refused with 409 before any export allowance is spent, unless ``allow_placeholders``
    says to print it anyway (EXA-137): an empty question never prints by accident."""
    title, html = _html_for(store, assets, owner, doc_id, mode, allow_placeholders)
    ticket = check_export_quota(owner)
    try:
        with export_slot():
            pdf = export.html_to_pdf(html)
    except BaseException:
        refund_export(ticket)  # a failed render must not cost the teacher an export
        raise
    filename = f"{_slug(title)}-{_MODE_SUFFIX[mode]}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
