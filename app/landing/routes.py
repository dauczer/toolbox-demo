"""Site de présentation. Isolé du produit pour pouvoir le sortir plus tard."""
from fastapi import APIRouter, Request

from app.templating import render

router = APIRouter()


@router.get("/")
def landing(request: Request):
    return render(request, "landing/index.html")
