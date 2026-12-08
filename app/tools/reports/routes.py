"""Outil « Rapports PDF » → /app/reports."""
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from markupsafe import Markup

from app import config
from app.core.permissions import can, require_tool_role
from app.core.store import store
from app.i18n import t
from app.templating import flash, is_htmx, render, toast
from app.tools.reports import service

router = APIRouter()
TOOL = "reports"
STATUS = {"not_found": 404, "forbidden": 403, "invalid": 400}


def _template(template_id: str) -> dict:
    try:
        return service.get_template(store, template_id)
    except service.ReportError:
        raise HTTPException(status_code=404)


def _document(template_id: str, params: dict, user: dict, **draft) -> dict:
    try:
        return service.build_document(store, template_id, params, user, can(user, TOOL, "editor"), **draft)
    except service.ReportError as exc:
        raise HTTPException(status_code=STATUS.get(exc.code, 400))


def _file_error(exc: service.ReportError) -> str:
    params = dict(exc.params)
    if exc.code == "missing_columns":
        params["columns"] = ", ".join(t(f"reports.column.{c}") for c in params["columns"])
        params["found"] = ", ".join(params["found"]) or "—"
    if exc.code == "bad_value":
        params["column"] = t(f"reports.column.{params['column']}")
    return t(f"reports.error.{exc.code}", **params)


@router.get("")
def index(request: Request, user: dict = Depends(require_tool_role(TOOL))):
    """Les gabarits en cartes, avec une miniature du document (données d'exemple)."""
    thumbnails = {}
    for template in store.report_templates:
        try:
            params = service.sample_params(store, template["id"], user)
            document = service.build_document(store, template["id"], params, user, True)
            thumbnails[template["id"]] = {"style": document["doc_style"], "html": Markup(service.render_body(document))}
        except service.ReportError:
            pass
    return render(request, "reports/index.html", report_templates=store.report_templates, thumbnails=thumbnails,
                  is_editor=can(user, TOOL, "editor"))


@router.get("/{template_id}/sample.{ext}")
def sample_file(template_id: str, ext: str, _=Depends(require_tool_role(TOOL))):
    """Fichier d'exemple à télécharger, puis à déposer dans la synthèse de chantiers."""
    if template_id != "site_summary" or ext not in ("xlsx", "csv"):
        raise HTTPException(status_code=404)
    return FileResponse(service.SAMPLES_DIR / f"{service.SAMPLE_FILE}.{ext}", filename=f"{service.SAMPLE_FILE}.{ext}")


@router.get("/{template_id}")
def configure(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL))):
    template = _template(template_id)
    is_editor = can(user, TOOL, "editor")
    return render(
        request,
        "reports/configure.html",
        template=template,
        is_editor=is_editor,
        agencies=service.allowed_agencies(store, user, is_editor),
        months=service.available_months(store),
        employees=service.allowed_employees(store, user, is_editor),
        columns=service.expected_columns(),
        max_mb=config.MAX_UPLOAD_BYTES // (1024 * 1024),
    )


@router.get("/{template_id}/preview")
def preview(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL))):
    document = _document(template_id, dict(request.query_params), user)
    return render(request, "reports/_preview.html", query=request.url.query, **document)


@router.post("/{template_id}/upload")
async def upload(request: Request, template_id: str, file: UploadFile | None = File(None),
                 user: dict = Depends(require_tool_role(TOOL))):
    """Synthèse de chantiers : lit le fichier déposé et renvoie l'aperçu (ou une erreur claire)."""
    if template_id != "site_summary":
        raise HTTPException(status_code=404)
    content = await file.read(config.MAX_UPLOAD_BYTES + 1) if file else b""
    try:
        if not content:
            raise service.ReportError("file_empty")
        if len(content) > config.MAX_UPLOAD_BYTES:
            raise service.ReportError("file_too_big", max=config.MAX_UPLOAD_BYTES // (1024 * 1024))
        name = (file.filename or "").rsplit("/", 1)[-1][:80]
        upload_id = service.store_upload(store, name, service.parse_sites(name, content))
    except service.ReportError as exc:
        return render(request, "reports/_upload_error.html", status_code=422, error=_file_error(exc),
                      columns=service.expected_columns())
    query = f"upload={upload_id}"
    document = _document(template_id, {"upload": upload_id}, user)
    return render(request, "reports/_preview.html", query=query,
                  headers=toast(t("reports.file_read", n=len(document["sites"]))), **document)


@router.get("/{template_id}/pdf")
def pdf(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL))):
    document = _document(template_id, dict(request.query_params), user)
    return Response(
        service.render_pdf(store, document),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{document["filename"]}"'},
    )


# --- personnalisation (éditeur) ------------------------------------------------

def _customize_draft(request_form, template: dict, user: dict) -> tuple[dict, dict, list, dict]:
    params = service.sample_params(store, template["id"], user)
    current = _document(template["id"], params, user)
    identity, settings, errors = service.settings_from_form(
        template, request_form, store.identity, store.report_settings[template["id"]], current["text_defaults"]
    )
    return identity, settings, errors, params


@router.get("/{template_id}/customize")
def customize(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL, "editor"))):
    template = _template(template_id)
    document = _document(template_id, service.sample_params(store, template_id, user), user)
    return render(request, "reports/customize.html", swatches=service.SWATCHES, fonts=service.HEADING_FONTS,
                  logo_max_kb=service.LOGO_MAX_BYTES // 1024, errors=[], **document)


@router.post("/{template_id}/customize/preview")
async def customize_preview(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL, "editor"))):
    """Aperçu en direct avec les réglages du formulaire, sans les enregistrer."""
    template = _template(template_id)
    identity, settings, errors, params = _customize_draft(await request.form(), template, user)
    document = _document(template_id, params, user, identity=identity, settings=settings)
    return render(request, "reports/_customize_preview.html",
                  errors=[t(f"reports.error.{code}", **p) for code, p in errors], **document)


@router.post("/{template_id}/customize")
async def customize_save(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL, "editor"))):
    template = _template(template_id)
    identity, settings, errors, _ = _customize_draft(await request.form(), template, user)
    store.identity.update(identity)  # l'identité est commune : documents, e-mails, page de dépôt
    store.report_settings[template_id] = settings
    key = "reports.customize.saved_with_errors" if errors else "reports.customize.saved"
    if is_htmx(request):
        return Response(status_code=204, headers=toast(t(key)))
    flash(request, key)
    return RedirectResponse(f"/app/reports/{template_id}/customize", status_code=303)


@router.post("/{template_id}/customize/reset")
def customize_reset(request: Request, template_id: str, _=Depends(require_tool_role(TOOL, "editor"))):
    template = _template(template_id)
    store.report_settings[template_id] = service.default_settings(template)
    store.identity.clear()
    store.identity.update(store.load("company")["identity"])
    flash(request, "reports.customize.reset_done")
    return RedirectResponse(f"/app/reports/{template_id}/customize", status_code=303)
