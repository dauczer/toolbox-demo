"""Pages publiques, sans connexion : le portail de dépôt du tiers (/p/<token>).

L'adresse contient un jeton signé qui identifie le tiers : qui a le lien peut déposer, et seulement
pour ce tiers. Toute la logique métier reste dans app/tools/collect/service.py.
"""
from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse, Response

from app import config
from app.core import clock
from app.core.store import store
from app.i18n import get_lang, t
from app.templating import flash, is_htmx, render
from app.tools.collect import service
from app.tools.collect.service import CollectError

router = APIRouter()

STATE_ORDER = {"missing": 0, "rejected": 1, "expired": 2, "expiring": 3, "pending": 4, "valid": 5}


def _summary(docs: dict) -> dict:
    total = len(docs)
    done = sum(1 for d in docs.values() if d["state"] in ("valid", "expiring", "pending"))
    return {"total": total, "done": done, "todo": total - done,
            "percent": round(done / total * 100) if total else 100}


def _context(tp: dict, token: str) -> dict:
    today = clock.today()
    docs = service.documents_of(store, tp, today)
    # Ce qui demande une action d'abord, puis l'ordre des types de documents.
    ordered = [d for _, d in sorted(enumerate(docs.values()), key=lambda item: (STATE_ORDER[item[1]["state"]], item[0]))]
    for doc in ordered:
        months = doc["type"]["validity_months"]
        if months:
            doc["expiry_max"] = clock.add_months(today, months + 1)  # au-delà : refusé (check_expiry)
            doc["expiry_demo"] = service.sample_expiry(doc["type"], today)  # date du document d'exemple
    return {"tp": tp, "token": token, "docs": ordered, "summary": _summary(docs),
            "max_mb": config.MAX_UPLOAD_BYTES // (1024 * 1024)}


def _invalid(request: Request) -> Response:
    return render(request, "public/invalid.html", status_code=404)


@router.get("/p/{token}")
def portal(request: Request, token: str):
    tp = service.third_party_from_token(store, token)
    if tp is None:
        return _invalid(request)
    return render(request, "public/portal.html", **_context(tp, token))


@router.post("/p/{token}/documents/{doc_id}")
async def upload(request: Request, token: str, doc_id: str, file: UploadFile | None = File(None),
                 expires_on: str = Form("")):
    tp = service.third_party_from_token(store, token)
    if tp is None:
        return _invalid(request)
    doc_type = service.get_doc_type(store, doc_id)
    today = clock.today()
    error = None
    try:
        if doc_type is None:
            raise CollectError("not_requested")
        content = await file.read(config.MAX_UPLOAD_BYTES + 1) if file else b""
        meta = service.check_upload(file.filename if file else "", content, doc_type["formats"])
        expiry = service.check_expiry(doc_type, expires_on.strip(), today)
        service.submit_document(store, tp, doc_id, meta, expiry, today)
    except CollectError as exc:
        error = t(f"collect.error.{exc.code}", **exc.params)

    if not is_htmx(request):  # sans JavaScript : formulaire classique, retour sur la page
        flash(request, "public.sent" if error is None else "public.error_flash", error=error or "")
        return RedirectResponse(f"/p/{token}#doc-{doc_id}", status_code=303)
    context = _context(tp, token)
    doc = next((d for d in context["docs"] if d["type"]["id"] == doc_id), None)
    if doc is None:
        return Response(t("collect.error.not_requested"), status_code=422)
    return render(request, "public/_upload_result.html", status_code=422 if error else 200,
                  doc=doc, error=error, just_sent=error is None, **context)


@router.get("/p/{token}/sample/{doc_id}.pdf")
def sample(token: str, doc_id: str):
    """Démo : un PDF d'exemple au nom du tiers, à déposer pour essayer (pas de vrai document sous la main)."""
    tp = service.third_party_from_token(store, token)
    doc_type = service.get_doc_type(store, doc_id)
    if tp is None or doc_type is None:
        return Response(status_code=404)
    content = service.sample_pdf(store, None, get_lang(), tp=tp, doc_type=doc_type)
    name = f"exemple-{doc_id}.pdf" if get_lang() == "fr" else f"sample-{doc_id}.pdf"
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})
