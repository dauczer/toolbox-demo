"""Environnement Jinja partagé (écrans + gabarits PDF) et helper de rendu."""
import json
import re

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PrefixLoader
from markupsafe import Markup, escape

from app import config, i18n
from app.core import clock
from app.core.auth import current_user
from app.core.datasources import SOURCE_SCREENS
from app.core.permissions import user_accesses
from app.core.store import store
from app.tools.registry import ACTIVE_TOOLS, SOON_TOOLS

# Icônes : quelques tracés SVG simples (viewBox 24, trait).
ICONS = {
    "file-text": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2a6.5 6.5 0 0 1 3.5 5.8"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "shield": '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "server": '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
    "database": '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "plug": '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5h.01"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "settings": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "arrow-right": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "arrow-left": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "chevron-left": '<path d="M15 6l-6 6 6 6"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "download": '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
    "bar-chart": '<path d="M4 20h16"/><rect x="6" y="11" width="3" height="6"/><rect x="11" y="6" width="3" height="11"/><rect x="16" y="13" width="3" height="4"/>',
    "award": '<circle cx="12" cy="9" r="5.5"/><path d="M8.5 13.5L7 21l5-2.5 5 2.5-1.5-7.5"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10.5l5-3v9l-5-3z"/>',
    "pen": '<path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="M13 20h7"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.5-4M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.5 4M20 20v-4h-4"/>',
    "logout": '<path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4"/><path d="M15 8l4 4-4 4M19 12H9"/>',
    "eye": '<path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="2.5"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 7l8.5 6 8.5-6"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16"/>',
    "send": '<path d="M21 3L10 14M21 3l-7 18-4-7-7-4z"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "toolbox": '<path d="M8.5 8V6.5A2 2 0 0 1 10.5 4.5h3a2 2 0 0 1 2 2V8"/><rect x="3.5" y="8" width="17" height="11.5" rx="2.5"/><path d="M3.5 13h6.5M14 13h6.5"/><rect x="10" y="11.5" width="4" height="3.2" rx="1"/>',
    "inbox": '<path d="M3 13h5l1.5 3h5l1.5-3h5"/><path d="M5.5 5.5h13L21 13v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>',
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/>',
    "alert": '<path d="M12 4L2.5 20h19z"/><path d="M12 10v4.5M12 17.5h.01"/>',
    "check-circle": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>',
    "x-circle": '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "hourglass": '<path d="M7 3h10M7 21h10"/><path d="M8 3v3.5a4 4 0 0 0 1.5 3.1L12 12l2.5-2.4A4 4 0 0 0 16 6.5V3"/><path d="M8 21v-3.5a4 4 0 0 1 1.5-3.1L12 12l2.5 2.4a4 4 0 0 1 1.5 3.1V21"/>',
    "fast-forward": '<path d="M4 6l8 6-8 6zM12 6l8 6-8 6z"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
    "sparkles": '<path d="M10 3.5l1.6 4.4L16 9.5l-4.4 1.6L10 15.5l-1.6-4.4L4 9.5l4.4-1.6z"/><path d="M18 14l.8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8z"/>',
    "building": '<path d="M4 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16"/><path d="M15 9h3a2 2 0 0 1 2 2v10"/><path d="M8 7h3M8 11h3M8 15h3M2.5 21h19"/>',
    "link": '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1 1"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1-1"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>',
    "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
    "history": '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5"/><path d="M3.5 4v4.5H8M12 7.5V12l3 2"/>',
    "filter": '<path d="M4 5h16l-6 7.5V19l-4 1.5v-8z"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.2 0 1.8-.8 1.8-1.7 0-.5-.2-.9-.5-1.2-.3-.4-.5-.8-.5-1.3 0-1 .8-1.8 1.8-1.8H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3z"/><circle cx="7.5" cy="11" r="1.2"/><circle cx="10.5" cy="7" r="1.2"/><circle cx="15" cy="7.5" r="1.2"/>',
    "type": '<path d="M5 7V5h14v2M12 5v14M9 19h6"/>',
    "layout": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 9v11"/>',
    "arrow-up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "arrow-down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
    "play": '<path d="M7 4.5v15l12-7.5z"/>',
    "zap": '<path d="M13 2.5L4.5 13.5H12l-1 8 8.5-11H12z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
    "phone": '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
    "repeat": '<path d="M17 2.5l3 3-3 3"/><path d="M4 11.5v-1a5 5 0 0 1 5-5h11M7 21.5l-3-3 3-3"/><path d="M20 12.5v1a5 5 0 0 1-5 5H4"/>',
    "list-check": '<path d="M10 6h10M10 12h10M10 18h10"/><path d="M3.5 6l1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5M3.5 18l1.5 1.5 2.5-2.5"/>',
    "user-plus": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M19 8v6M16 11h6"/>',
    "power": '<path d="M12 3v8"/><path d="M6.4 6.6a8 8 0 1 0 11.2 0"/>',
    "message": '<path d="M4 5h16v11H9l-5 4z"/>',
    "map-pin": '<path d="M12 21s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="9" r="2.5"/>',
    "euro": '<path d="M17.5 6.5A7 7 0 1 0 17.5 17.5"/><path d="M4 10.5h9M4 13.5h9"/>',
    "hard-hat": '<path d="M3 17h18v2H3z"/><path d="M5 17v-3a7 7 0 0 1 14 0v3"/><path d="M10 7.5V5h4v2.5"/>',
    "book": '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "grip": '<circle cx="9" cy="6" r="1.2"/><circle cx="15" cy="6" r="1.2"/><circle cx="9" cy="12" r="1.2"/><circle cx="15" cy="12" r="1.2"/><circle cx="9" cy="18" r="1.2"/><circle cx="15" cy="18" r="1.2"/>',
    "minus": '<path d="M5 12h14"/>',
}


# Type d'e-mail de la boîte d'envoi → icône
EMAIL_ICONS = {
    "invitation": "send",
    "reminder": "bell",
    "expiry": "hourglass",
    "alert": "alert",
    "rejection": "x-circle",
    "manual": "repeat",
    "info": "mail",
}


def icon(name: str, size: int = 18) -> Markup:
    return Markup(
        f'<svg class="icon" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{ICONS.get(name, "")}</svg>'
    )


def emph(text: str) -> Markup:
    """Met en valeur les mots entre astérisques d'un texte traduit : « vos *outils* » → <em>outils</em>."""
    return Markup(re.sub(r"\*(.+?)\*", r"<em>\1</em>", str(escape(text))))


def hue(value: str) -> int:
    """Teinte stable pour un identifiant (couleur des avatars)."""
    return sum(ord(c) * (i + 1) for i, c in enumerate(value or "")) % 360


def initials(person: dict) -> str:
    return f"{person.get('first_name', ' ')[0]}{person.get('last_name', ' ')[0]}"


def _tool_dirs() -> dict[str, FileSystemLoader]:
    return {tool.id: FileSystemLoader(config.APP_DIR / "tools" / tool.id / "templates") for tool in ACTIVE_TOOLS}


env = Environment(
    loader=ChoiceLoader(
        [
            FileSystemLoader(config.APP_DIR / "templates"),
            PrefixLoader(
                {
                    "landing": FileSystemLoader(config.APP_DIR / "landing" / "templates"),
                    "portal": FileSystemLoader(config.APP_DIR / "portal" / "templates"),
                    "public": FileSystemLoader(config.APP_DIR / "public" / "templates"),
                    **_tool_dirs(),
                }
            ),
        ]
    ),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
)
env.globals.update(t=i18n.t, config=config, icon=icon, source_screens=SOURCE_SCREENS, email_icons=EMAIL_ICONS)
env.filters.update(
    loc=i18n.localized, fmt_date=i18n.fmt_date, fmt_number=i18n.fmt_number, fmt_money=i18n.fmt_money,
    hue=hue, initials=initials, emph=emph,
)

templates = Jinja2Templates(env=env)


def lang_url(request: Request, lang: str) -> str:
    """URL de la page courante dans une autre langue (chemin et paramètres conservés)."""
    url = request.url.include_query_params(lang=lang)
    return f"{url.path}?{url.query}"


def render(request: Request, name: str, status_code: int = 200, headers: dict | None = None, **context):
    user = current_user(request)
    context = {
        "lang": i18n.get_lang(),
        "lang_urls": {lang: lang_url(request, lang) for lang in config.LANGS},
        "user": user,
        "accesses": user_accesses(user) if user else {},
        "active_tools": ACTIVE_TOOLS,
        "soon_tools": SOON_TOOLS,
        "demo_accounts": store.demo_accounts(),
        "today": clock.today(),
        "identity": store.identity,
        "clock_offset": store.clock_offset,
        "flash": _pop_flash(request),
        "guide_steps": _guide_steps(),
        **context,
    }
    return templates.TemplateResponse(request, name, context, status_code=status_code, headers=headers)


def _guide_steps() -> list[dict]:
    from app.portal.guide import guide_steps  # import tardif : le guide dépend des outils

    return guide_steps()


def outbox_seen_id(request: Request) -> int:
    """Dernier e-mail vu dans la boîte d'envoi (par session, remis à zéro au reset de la démo)."""
    seen = request.session.get("outbox_seen") if "session" in request.scope else None
    if not seen or seen[0] != store.generation:
        return store.outbox_baseline
    return seen[1]


def mark_outbox_seen(request: Request) -> None:
    request.session["outbox_seen"] = [store.generation, store.outbox_seq]


def render_email(email: dict) -> Markup:
    """HTML d'un e-mail de la boîte d'envoi, rendu dans la langue courante."""
    html = env.get_template(email["template"]).render(
        lang=i18n.get_lang(), identity=store.identity, email=email, store=store, **email["context"]
    )
    return Markup(html)


def flash(request: Request, key: str, **params) -> None:
    """Message affiché en toast à la page suivante (clé i18n + paramètres)."""
    request.session["flash"] = [key, params]


def _pop_flash(request: Request) -> str | None:
    if "session" not in request.scope:
        return None
    value = request.session.pop("flash", None)
    if not value:
        return None
    key, params = value if isinstance(value, list) else (value, {})
    return i18n.t(key, **params)


def toast(message: str, **extra_events) -> dict[str, str]:
    """En-tête HX-Trigger qui affiche un toast (et déclenche d'éventuels autres événements)."""
    return {"HX-Trigger": json.dumps({"toast": message, **extra_events})}


def is_htmx(request: Request) -> bool:
    return request.headers.get("hx-request") == "true"
