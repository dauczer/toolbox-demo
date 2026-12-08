"""Outil « Collecte de documents » → /app/collect (écrans internes). Le portail du tiers est dans app/public/."""
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.core import clock, outbox
from app.core.permissions import can, require_tool_role
from app.core.store import store
from app.i18n import get_lang, t
from app.templating import flash, is_htmx, mark_outbox_seen, outbox_seen_id, render, render_email, toast
from app.tools.collect import service

router = APIRouter()
TOOL = "collect"
EVENT_ICONS = {
    "invited": "send",
    "reminder": "bell",
    "expiry": "hourglass",
    "manual": "repeat",
    "submitted": "upload",
    "accepted": "check",
    "rejected": "x",
    "alert": "alert",
}


def _third_party(tp_id: str) -> dict:
    tp = service.get_third_party(store, tp_id)
    if tp is None:
        raise HTTPException(status_code=404)
    return tp


def _roles(user: dict) -> dict:
    return {"is_reviewer": can(user, TOOL, "reviewer"), "is_manager": can(user, TOOL, "manager")}


# --- tableau de bord, fiche, file de validation ------------------------------

@router.get("")
def dashboard(request: Request, user: dict = Depends(require_tool_role(TOOL))):
    unread = outbox.unread_count(store, outbox_seen_id(request))
    return render(request, "collect/dashboard.html", **service.overview(store, clock.today()), **_roles(user), outbox_unread=unread)


@router.get("/third-parties/{tp_id}")
def third_party(request: Request, tp_id: str, user: dict = Depends(require_tool_role(TOOL))):
    tp = _third_party(tp_id)
    today = clock.today()
    docs = service.documents_of(store, tp, today)
    return render(
        request,
        "collect/third_party.html",
        tp=tp,
        docs=docs,
        status=service.third_party_status([d["state"] for d in docs.values()]),
        profile=service.get_profile(store, tp["profile_id"]),
        events=service.events_of(store, tp["id"]),
        portal_url=service.portal_url(tp["id"]),
        store_users={u["id"]: u for u in store.users},
        event_icons=EVENT_ICONS,
        deposits={
            doc_id: sorted(
                (s for s in store.submissions if s["third_party_id"] == tp["id"] and s["document_type_id"] == doc_id),
                key=lambda s: (s["submitted_on"], s["id"]),
                reverse=True,
            )
            for doc_id in docs
        },
        **_roles(user),
    )


@router.post("/third-parties/{tp_id}/remind")
def remind(request: Request, tp_id: str, user: dict = Depends(require_tool_role(TOOL, "reviewer"))):
    tp = _third_party(tp_id)
    email = service.remind_now(store, tp, clock.today(), user)
    if email:
        flash(request, "collect.toast.reminded", name=tp["name"])
    else:
        flash(request, "collect.toast.nothing_to_remind", name=tp["name"])
    return RedirectResponse(f"/app/collect/third-parties/{tp_id}", status_code=303)


@router.get("/review")
def review_queue(request: Request, user: dict = Depends(require_tool_role(TOOL, "reviewer"))):
    return render(
        request,
        "collect/review.html",
        subs=service.pending_submissions(store),
        third_parties={tp["id"]: tp for tp in store.third_parties},
        doc_types={d["id"]: d for d in store.doc_types},
        **_roles(user),
    )


@router.post("/submissions/{sub_id}/review")
def review(
    request: Request,
    sub_id: int,
    decision: str = Form(...),
    reason: str = Form(""),
    back: str = Form(""),
    user: dict = Depends(require_tool_role(TOOL, "reviewer")),
):
    sub = service.get_submission(store, sub_id)
    if sub is None:
        raise HTTPException(status_code=404)
    tp = service.get_third_party(store, sub["third_party_id"])
    doc_type = service.get_doc_type(store, sub["document_type_id"])
    try:
        service.review(store, sub, decision, user, reason, clock.today())
    except service.CollectError as exc:
        if is_htmx(request):
            return Response(status_code=204, headers=toast(t(f"collect.error.{exc.code}", **exc.params)))
        flash(request, f"collect.error.{exc.code}", **exc.params)
        return RedirectResponse(back or f"/app/collect/third-parties/{tp['id']}", status_code=303)

    key = "collect.toast.accepted" if decision == "accepted" else "collect.toast.rejected"
    params = {"doc": doc_type["name"][get_lang()], "name": tp["name"]}
    if is_htmx(request):  # depuis la file « À valider » : la carte disparaît, le compteur suit
        left = len(service.pending_submissions(store))
        return render(request, "collect/_reviewed.html", headers=toast(t(key, **params)), left=left)
    flash(request, key, **params)
    return RedirectResponse(back if back.startswith("/app/collect") else f"/app/collect/third-parties/{tp['id']}", status_code=303)


@router.get("/files/{sub_id}")
def file(sub_id: int, view: str = "", user: dict = Depends(require_tool_role(TOOL))):
    """Le fichier déposé, affiché dans le navigateur. Jeu de démo : un PDF d'exemple généré
    (`view=page` : sa version HTML, pour l'aperçu dans la page)."""
    sub = service.get_submission(store, sub_id)
    if sub is None:
        raise HTTPException(status_code=404)
    if sub["file"]["data"] is None and view == "page":
        return HTMLResponse(service.sample_html(store, sub, get_lang()))
    if sub["file"]["data"] is not None:
        content, media_type = sub["file"]["data"], sub["file"]["content_type"]
    else:
        content, media_type = service.sample_pdf(store, sub, get_lang()), "application/pdf"
    name = sub["file"]["name"].encode("ascii", "ignore").decode() or "document"
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'inline; filename="{name}"'})


# --- réglages (manager) ------------------------------------------------------

SETTINGS_TABS = ("third-parties", "types", "profiles", "rules")


def _settings(request: Request, tab: str, status_code: int = 200, **extra):
    if tab not in SETTINGS_TABS:
        raise HTTPException(status_code=404)
    return render(
        request,
        "collect/settings.html",
        status_code=status_code,
        tab=tab,
        tabs=SETTINGS_TABS,
        third_parties=sorted(store.third_parties, key=lambda tp: (not tp["active"], service.slugify(tp["name"]))),
        doc_types=store.doc_types,
        profiles=store.profiles,
        rules=store.reminder_rules,
        **{"form_error": None, "form": {}, "open_modal": None, **extra},
    )


@router.get("/settings")
def settings(request: Request, tab: str = "third-parties", _=Depends(require_tool_role(TOOL, "manager"))):
    return _settings(request, tab)


@router.post("/settings/third-parties")
async def add_third_party(request: Request, _=Depends(require_tool_role(TOOL, "manager"))):
    return await _save_third_party(request, None)


@router.post("/settings/third-parties/{tp_id}")
async def edit_third_party(request: Request, tp_id: str, _=Depends(require_tool_role(TOOL, "manager"))):
    return await _save_third_party(request, _third_party(tp_id))


async def _save_third_party(request: Request, tp: dict | None):
    data = dict(await request.form())
    try:
        saved = service.save_third_party(store, data, clock.today(), tp)
    except service.CollectError as exc:
        modal = f"tp-{tp['id']}" if tp else "tp-new"
        return _settings(request, "third-parties", status_code=422, form_error=t(f"collect.error.{exc.code}"), form=data,
                         open_modal=modal)
    if tp:
        flash(request, "collect.toast.tp_saved", name=saved["name"])
    elif store.reminder_rules.get("invitation"):
        flash(request, "collect.toast.tp_invited", name=saved["name"])
    else:
        flash(request, "collect.toast.tp_added", name=saved["name"])
    return RedirectResponse("/app/collect/settings?tab=third-parties", status_code=303)


@router.post("/settings/third-parties/{tp_id}/toggle")
def toggle_third_party(request: Request, tp_id: str, _=Depends(require_tool_role(TOOL, "manager"))):
    tp = _third_party(tp_id)
    tp["active"] = not tp["active"]
    flash(request, "collect.toast.tp_enabled" if tp["active"] else "collect.toast.tp_disabled", name=tp["name"])
    return RedirectResponse("/app/collect/settings?tab=third-parties", status_code=303)


@router.post("/settings/types")
async def add_doc_type(request: Request, _=Depends(require_tool_role(TOOL, "manager"))):
    return await _save_doc_type(request, None)


@router.post("/settings/types/{doc_id}")
async def edit_doc_type(request: Request, doc_id: str, _=Depends(require_tool_role(TOOL, "manager"))):
    doc_type = service.get_doc_type(store, doc_id)
    if doc_type is None:
        raise HTTPException(status_code=404)
    return await _save_doc_type(request, doc_type)


async def _save_doc_type(request: Request, doc_type: dict | None):
    data = dict(await request.form())
    try:
        saved = service.save_doc_type(store, data, doc_type)
    except service.CollectError as exc:
        modal = f"type-{doc_type['id']}" if doc_type else "type-new"
        return _settings(request, "types", status_code=422, form_error=t(f"collect.error.{exc.code}"), form=data, open_modal=modal)
    flash(request, "collect.toast.type_saved", name=saved["name"][get_lang()])
    return RedirectResponse("/app/collect/settings?tab=types", status_code=303)


@router.post("/settings/profiles/{profile_id}/{doc_id}")
def toggle_requirement(
    request: Request, profile_id: str, doc_id: str, required: str = Form(""), _=Depends(require_tool_role(TOOL, "manager"))
):
    profile = service.get_profile(store, profile_id)
    doc_type = service.get_doc_type(store, doc_id)
    if profile is None or doc_type is None:
        raise HTTPException(status_code=404)
    service.toggle_requirement(store, profile, doc_id, bool(required))
    key = "collect.toast.required_on" if required else "collect.toast.required_off"
    return Response(status_code=204, headers=toast(t(key, doc=doc_type["name"][get_lang()], profile=profile["name"][get_lang()])))


@router.post("/settings/rules")
async def save_rules(request: Request, _=Depends(require_tool_role(TOOL, "manager"))):
    data = dict(await request.form())
    try:
        service.save_rules(store, data)
    except service.CollectError as exc:
        return _settings(request, "rules", status_code=422, form_error=t(f"collect.error.{exc.code}"), form=data)
    flash(request, "collect.toast.rules_saved")
    return RedirectResponse("/app/collect/settings?tab=rules", status_code=303)


# --- e-mails envoyés (boîte d'envoi simulée) -------------------------------------

@router.get("/emails")
def emails_page(request: Request, email: int | None = None, _=Depends(require_tool_role(TOOL))):
    emails = outbox.emails(store)
    selected = outbox.get(store, email) if email else (emails[0] if emails else None)
    response = render(
        request,
        "collect/outbox.html",
        emails=emails,
        selected=selected,
        selected_html=render_email(selected) if selected else None,
        unread_from=outbox_seen_id(request),
    )
    mark_outbox_seen(request)
    return response


@router.get("/emails/{email_id}")
def email_view(request: Request, email_id: int, _=Depends(require_tool_role(TOOL))):
    email = outbox.get(store, email_id)
    if email is None:
        raise HTTPException(status_code=404)
    return render(request, "collect/_outbox_email.html", selected=email, selected_html=render_email(email))
