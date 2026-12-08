"""Crée l'application : middlewares, routers, pages d'erreur."""
from importlib import import_module

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app import config, i18n
from app.core.auth import LoginRequired
from app.core.store import store
from app.landing.routes import router as landing_router
from app.portal.routes import router as portal_router
from app.public.routes import router as public_router
from app.templating import is_htmx, render
from app.tools.registry import ACTIVE_TOOLS

store.reset()  # charge les données de démo en mémoire
app = FastAPI(title=config.PRODUCT_NAME, docs_url=None, redoc_url=None)


@app.middleware("http")
async def language_middleware(request: Request, call_next):
    lang = i18n.resolve_lang(request)
    i18n.set_lang(lang)
    response = await call_next(request)
    if request.query_params.get("lang") in config.LANGS:
        response.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365, samesite="lax")
    return response


# Ajouté après : SessionMiddleware enveloppe le middleware de langue.
app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY, same_site="lax")

app.mount("/static", StaticFiles(directory=config.APP_DIR / "static"), name="static")

app.include_router(landing_router)
app.include_router(portal_router, prefix="/app")
app.include_router(public_router)  # sans connexion : portail de dépôt du tiers
for tool in ACTIVE_TOOLS:  # un outil = un dossier + une entrée dans le registre
    app.include_router(import_module(f"app.tools.{tool.id}.routes").router, prefix=tool.url)


@app.exception_handler(LoginRequired)
async def login_required_handler(request: Request, exc: LoginRequired):
    if is_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": "/app/login"})
    return RedirectResponse("/app/login", status_code=303)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code in (403, 404):
        return render(request, "error.html", status_code=exc.status_code, code=exc.status_code)
    return Response(status_code=exc.status_code, headers=exc.headers)
