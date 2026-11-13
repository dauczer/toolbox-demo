"""Connexion simulée : l'id utilisateur vit dans un cookie de session signé."""
from fastapi import Depends, Request

from app import config
from app.core.store import store


class LoginRequired(Exception):
    """Levée quand une page demande un utilisateur connecté (→ redirection login)."""


def current_user(request: Request) -> dict | None:
    return store.user(request.session.get("user_id"))


def require_user(user: dict | None = Depends(current_user)) -> dict:
    if user is None:
        raise LoginRequired()
    return user


def is_allowed_email(email: str) -> bool:
    return email.strip().lower().endswith("@" + config.ALLOWED_DOMAIN)


def login(request: Request, user: dict) -> None:
    request.session["user_id"] = user["id"]


def logout(request: Request) -> None:
    request.session.clear()
