"""Connexion simulée, tableau de bord et administration des accès."""
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import config
from app.core import auth, clock, outbox, permissions
from app.core.store import store
from app.i18n import t
from app.templating import flash, mark_outbox_seen, outbox_seen_id, render, render_email, toast
from app.tools.registry import ACTIVE_TOOLS, get_tool, portal_activity, run_daily_jobs

router = APIRouter()


# --- connexion ---------------------------------------------------------------

@router.get("/login")
def login_page(request: Request):
    if auth.current_user(request):
        return RedirectResponse("/app", status_code=303)
    return render(request, "portal/login.html", error=None, email="")


@router.post("/login")
def login(request: Request, email: str = Form("")):
    error = None
    if not auth.is_allowed_email(email):
        error = t("login.error.domain", domain=config.ALLOWED_DOMAIN)
    elif (user := store.user_by_email(email)) is None:
        error = t("login.error.unknown")
    if error:
        return render(request, "portal/login.html", status_code=400, error=error, email=email)
    auth.login(request, user)
    return RedirectResponse("/app", status_code=303)


@router.post("/logout")
def logout(request: Request):
    auth.logout(request)
    return RedirectResponse("/", status_code=303)


@router.post("/switch-user")
def switch_user(request: Request, user_id: str = Form(...), next: str = Form("/app"), _=Depends(auth.require_user)):
    """« Voir en tant que » : change de compte sans repasser par le login."""
    user = store.user(user_id)
    if user is None:
        raise HTTPException(status_code=404)
    auth.login(request, user)
    return RedirectResponse(_safe_next(next, user), status_code=303)


def _safe_next(next_url: str, user: dict) -> str:
    """Reste sur la page courante si le nouveau compte y a accès, sinon retour au portail."""
    path = urlparse(next_url).path
    if not next_url.startswith("/app") or next_url.startswith("//"):
        return "/app"
    if path.startswith("/app/admin") and not user.get("is_superadmin"):
        return "/app"
    for tool in ACTIVE_TOOLS:
        if path.startswith(tool.url) and not permissions.can(user, tool.id):
            return "/app"
    return next_url


@router.post("/reset")
def reset_demo(request: Request, _=Depends(auth.require_user)):
    store.reset()
    flash(request, "demo.reset_done")
    return RedirectResponse("/app", status_code=303)


# --- horloge de démo ---------------------------------------------------------

ADVANCE_DAYS = 30


def _demo_next(next_url: str) -> str:
    """Retour après une action de démo : seulement vers une page de l'application."""
    if next_url.startswith("//") or not next_url.startswith(("/app", "/p/")):
        return "/app"
    return next_url


@router.post("/demo/advance")
def advance_clock(request: Request, next: str = Form("/app")):
    """« Avancer de 30 jours » : fait passer le temps et joue les tâches quotidiennes (relances…)."""
    done = run_daily_jobs(store, clock.advance(ADVANCE_DAYS))
    sent = sum(1 for item in done if item.get("audience") == "third_party")
    if sent:
        flash(request, "demo.advanced", days=ADVANCE_DAYS, n=sent)
    else:
        flash(request, "demo.advanced_none", days=ADVANCE_DAYS)
    return RedirectResponse(_demo_next(next), status_code=303)


# --- boîte d'envoi simulée ---------------------------------------------------

@router.get("/outbox")
def outbox_page(request: Request, email: int | None = None, _=Depends(auth.require_user)):
    emails = outbox.emails(store)
    selected = outbox.get(store, email) if email else (emails[0] if emails else None)
    response = render(
        request,
        "portal/outbox.html",
        emails=emails,
        selected=selected,
        selected_html=render_email(selected) if selected else None,
        unread_from=outbox_seen_id(request),
    )
    mark_outbox_seen(request)
    return response


@router.get("/outbox/{email_id}")
def outbox_email(request: Request, email_id: int, _=Depends(auth.require_user)):
    email = outbox.get(store, email_id)
    if email is None:
        raise HTTPException(status_code=404)
    return render(request, "portal/_email.html", selected=email, selected_html=render_email(email))


# --- portail -----------------------------------------------------------------

@router.get("")
def home(request: Request, user: dict = Depends(auth.require_user)):
    activity = portal_activity(store, user, permissions.user_accesses(user), clock.today())
    return render(request, "portal/home.html", activity=activity)


# --- administration ----------------------------------------------------------

def _admin_context() -> dict:
    mode = config.ASSIGNMENT_MODE
    group_rows = [
        {
            "group": group,
            "roles": {
                tool.id: permissions.assigned_role(store.assignments, "group", group["id"], tool.id)
                for tool in ACTIVE_TOOLS
            },
        }
        for group in store.groups
    ]
    people = []
    for person in sorted(store.users, key=lambda u: (u["last_name"], u["first_name"])):
        people.append(
            {
                "user": person,
                "groups": [g for g in store.groups if person["id"] in g["member_ids"]],
                "direct": {
                    tool.id: permissions.assigned_role(store.assignments, "user", person["id"], tool.id)
                    for tool in ACTIVE_TOOLS
                },
                "effective": {tool.id: permissions.access_for(person, tool) for tool in ACTIVE_TOOLS},
            }
        )
    return {
        "group_rows": group_rows,
        "people": people,
        "show_groups_tab": mode != "individual",
        "direct_editable": mode != "groups",
    }


@router.get("/admin")
def admin(request: Request, _=Depends(permissions.require_superadmin)):
    return render(request, "portal/admin.html", **_admin_context())


@router.post("/admin/assignments")
def set_assignment(
    request: Request,
    subject_type: str = Form(...),
    subject_id: str = Form(...),
    tool_id: str = Form(...),
    role: str = Form(""),
    _=Depends(permissions.require_superadmin),
):
    tool = get_tool(tool_id)
    subject = store.group(subject_id) if subject_type == "group" else store.user(subject_id)
    if subject is None or (role and role not in tool.roles):
        raise HTTPException(status_code=400)
    permissions.set_assignment(store.assignments, subject_type, subject_id, tool_id, role or None)

    name = subject["name"] if subject_type == "group" else f"{subject['first_name']} {subject['last_name']}"
    role_label = t(f"roles.{tool_id}.{role}") if role else t("admin.no_access")
    message = t("admin.toast.updated", subject=name, tool=t(f"tools.{tool_id}.name"), role=role_label)
    return render(request, "portal/_people_table.html", headers=toast(message), oob=True, **_admin_context())


@router.post("/admin/users/{user_id}/superadmin")
def set_superadmin(
    request: Request,
    user_id: str,
    value: str = Form(""),
    admin_user: dict = Depends(permissions.require_superadmin),
):
    person = store.user(user_id)
    if person is None:
        raise HTTPException(status_code=404)
    if person["id"] == admin_user["id"]:
        raise HTTPException(status_code=400)  # on ne se retire pas son propre statut
    person["is_superadmin"] = bool(value)
    key = "admin.toast.superadmin_on" if person["is_superadmin"] else "admin.toast.superadmin_off"
    message = t(key, name=f"{person['first_name']} {person['last_name']}")
    return render(request, "portal/_people_table.html", headers=toast(message), oob=True, **_admin_context())
