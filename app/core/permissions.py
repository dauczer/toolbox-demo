"""Calcul des droits. Toute la logique d'accès de l'application est ici.

Le haut du fichier est fait de fonctions pures (testées) ; le bas branche ces
fonctions sur l'état courant et FastAPI.
"""
from dataclasses import dataclass

from fastapi import Depends, HTTPException

from app import config
from app.core.auth import require_user
from app.core.store import store
from app.tools.registry import ACTIVE_TOOLS, Tool, get_tool


@dataclass(frozen=True)
class Access:
    role: str
    via: str  # "superadmin" | "direct" | "group"
    group_name: str | None = None


# --- fonctions pures -------------------------------------------------------

def rank(roles: tuple[str, ...], role: str) -> int:
    return roles.index(role)


def effective_access(
    user: dict,
    tool_id: str,
    roles: tuple[str, ...],
    groups: list[dict],
    assignments: list[dict],
    mode: str = "both",
) -> Access | None:
    """Rôle le plus fort parmi les attributions directes et celles des groupes."""
    if not roles:
        return None
    if user.get("is_superadmin"):
        return Access(roles[-1], "superadmin")

    my_groups = {g["id"]: g["name"] for g in groups if user["id"] in g["member_ids"]}
    best: Access | None = None
    for a in assignments:
        if a["tool_id"] != tool_id or a["role"] not in roles:
            continue
        if a["subject_type"] == "user" and a["subject_id"] == user["id"] and mode != "groups":
            candidate = Access(a["role"], "direct")
        elif a["subject_type"] == "group" and a["subject_id"] in my_groups and mode != "individual":
            candidate = Access(a["role"], "group", my_groups[a["subject_id"]])
        else:
            continue
        # à rôle égal, l'attribution directe est affichée en priorité
        if (
            best is None
            or rank(roles, candidate.role) > rank(roles, best.role)
            or (candidate.role == best.role and candidate.via == "direct")
        ):
            best = candidate
    return best


def has_role(access: Access | None, roles: tuple[str, ...], min_role: str | None = None) -> bool:
    if access is None:
        return False
    return min_role is None or rank(roles, access.role) >= rank(roles, min_role)


def set_assignment(
    assignments: list[dict], subject_type: str, subject_id: str, tool_id: str, role: str | None
) -> None:
    """Pose, remplace ou retire (role=None) l'attribution d'un sujet sur un outil."""
    assignments[:] = [
        a
        for a in assignments
        if not (a["subject_type"] == subject_type and a["subject_id"] == subject_id and a["tool_id"] == tool_id)
    ]
    if role:
        assignments.append(
            {"subject_type": subject_type, "subject_id": subject_id, "tool_id": tool_id, "role": role}
        )


def assigned_role(assignments: list[dict], subject_type: str, subject_id: str, tool_id: str) -> str | None:
    for a in assignments:
        if (a["subject_type"], a["subject_id"], a["tool_id"]) == (subject_type, subject_id, tool_id):
            return a["role"]
    return None


def users_with_role(state, tool_id: str, min_role: str, include_superadmins: bool = False) -> list[dict]:
    """Personnes qui ont au moins `min_role` sur l'outil, hors superadmins (sauf demande).
    `state` : l'état en mémoire (passé explicitement, car appelé pendant son chargement)."""
    tool = get_tool(tool_id)
    people = []
    for user in state.users:
        if user.get("is_superadmin") and not include_superadmins:
            continue
        access = effective_access(user, tool_id, tool.roles, state.groups, state.assignments, config.ASSIGNMENT_MODE)
        if has_role(access, tool.roles, min_role):
            people.append(user)
    return people


# --- branchement sur l'état courant ----------------------------------------

def access_for(user: dict, tool: Tool) -> Access | None:
    return effective_access(
        user, tool.id, tool.roles, store.groups, store.assignments, config.ASSIGNMENT_MODE
    )


def user_accesses(user: dict) -> dict[str, Access]:
    """Outils accessibles à l'utilisateur : {tool_id: Access}."""
    return {tool.id: access for tool in ACTIVE_TOOLS if (access := access_for(user, tool))}


def can(user: dict, tool_id: str, min_role: str | None = None) -> bool:
    tool = get_tool(tool_id)
    return has_role(access_for(user, tool), tool.roles, min_role)


def require_tool_role(tool_id: str, min_role: str | None = None):
    """Dépendance FastAPI : 403 si l'utilisateur n'a pas (au moins) ce rôle sur l'outil."""

    def dependency(user: dict = Depends(require_user)) -> dict:
        if not can(user, tool_id, min_role):
            raise HTTPException(status_code=403)
        return user

    return dependency


def require_superadmin(user: dict = Depends(require_user)) -> dict:
    if not user.get("is_superadmin"):
        raise HTTPException(status_code=403)
    return user
