"""Outil « Générateur de rapports PDF » → /app/reports."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from app.core.permissions import can, require_tool_role
from app.core.store import store
from app.templating import render
from app.tools.reports import service

router = APIRouter()
TOOL = "reports"
STATUS = {"not_found": 404, "forbidden": 403, "invalid": 400}


def _document(request: Request, template_id: str, user: dict) -> dict:
    try:
        return service.build_document(
            store, template_id, dict(request.query_params), user, can(user, TOOL, "editor")
        )
    except service.ReportError as exc:
        raise HTTPException(status_code=STATUS[exc.code])


@router.get("")
def index(request: Request, user: dict = Depends(require_tool_role(TOOL))):
    return render(request, "reports/index.html", report_templates=store.report_templates,
                  is_editor=can(user, TOOL, "editor"))


@router.get("/{template_id}")
def configure(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL))):
    try:
        template = service.get_template(store, template_id)
    except service.ReportError:
        raise HTTPException(status_code=404)
    is_editor = can(user, TOOL, "editor")
    return render(
        request,
        "reports/configure.html",
        template=template,
        is_editor=is_editor,
        agencies=service.allowed_agencies(store, user, is_editor),
        months=service.available_months(store),
        employees=service.allowed_employees(store, user, is_editor),
    )


@router.get("/{template_id}/preview")
def preview(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL))):
    document = _document(request, template_id, user)
    return render(request, "reports/_preview.html", query=request.url.query, **document)


@router.get("/{template_id}/pdf")
def pdf(request: Request, template_id: str, user: dict = Depends(require_tool_role(TOOL))):
    document = _document(request, template_id, user)
    return Response(
        service.render_pdf(document),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{document["filename"]}"'},
    )


@router.get("/{template_id}/edit")
def edit(request: Request, template_id: str, _=Depends(require_tool_role(TOOL, "editor"))):
    """Éditeur de gabarits : on montre la vision (modale « Bientôt ») sans la coder."""
    try:
        template = service.get_template(store, template_id)
    except service.ReportError:
        raise HTTPException(status_code=404)
    return render(request, "reports/_edit_modal.html", template=template)
