"""Outil « Réservation de salles » → /app/rooms."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request

from app.core.permissions import can, require_tool_role
from app.core.store import store
from app.i18n import fmt_date, localized, t
from app.templating import render, toast
from app.tools.rooms import service

router = APIRouter()
TOOL = "rooms"


def _planning_context(user: dict, room_id: str, week: int, min_capacity: int, equipment: str) -> dict:
    is_manager = can(user, TOOL, "manager")
    rooms = service.filter_rooms(store.rooms, min_capacity, equipment)
    room = next((r for r in rooms if r["id"] == room_id), rooms[0] if rooms else None)
    monday = service.week_monday(week)
    return {
        "rooms": rooms,
        "room": room,
        "week": week,
        "monday": monday,
        "friday": monday + timedelta(days=4),
        "min_capacity": min_capacity,
        "equipment": equipment,
        "equipment_options": service.EQUIPMENT,
        "days": service.build_week(store, room, monday, user, is_manager) if room else [],
        "hours": range(service.DAY_START, service.DAY_END),
        "is_manager": is_manager,
    }


def _duration_label(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if not hours:
        return t("rooms.duration.min", m=rest)
    return t("rooms.duration.hm", h=hours, m=rest) if rest else t("rooms.duration.h", h=hours)


@router.get("")
def planning(
    request: Request,
    room: str = "",
    week: int = 0,
    min_capacity: int = 0,
    equipment: str = "",
    user: dict = Depends(require_tool_role(TOOL)),
):
    context = _planning_context(user, room, week, min_capacity, equipment)
    if request.headers.get("hx-target") == "planning":
        return render(request, "rooms/_planning.html", **context)
    return render(
        request,
        "rooms/index.html",
        all_rooms=service.filter_rooms(store.rooms),
        durations=[(m, _duration_label(m)) for m in service.DURATIONS],
        **context,
    )


@router.post("/bookings")
def create_booking(
    request: Request,
    room_id: str = Form(...),
    start: str = Form(...),
    duration: int = Form(...),
    title: str = Form(""),
    week: int = Form(0),
    min_capacity: int = Form(0),
    equipment: str = Form(""),
    user: dict = Depends(require_tool_role(TOOL)),
):
    try:
        booking = service.create_booking(store, user, room_id, datetime.fromisoformat(start), duration, title)
    except (service.BookingError, ValueError) as exc:
        code = exc.code if isinstance(exc, service.BookingError) else "invalid_slot"
        details = {}
        if code == "conflict":
            other = exc.details["booking"]
            details = {
                "title": localized(other["title"]),
                "start": other["start"].strftime("%H:%M"),
                "end": other["end"].strftime("%H:%M"),
            }
        return render(
            request,
            "rooms/_booking_error.html",
            status_code=409 if code == "conflict" else 422,
            headers={"HX-Retarget": "#booking-error", "HX-Reswap": "innerHTML"},
            message=t(f"rooms.error.{code}", **details),
        )
    message = t(
        "rooms.toast.booked",
        room=store.room(room_id)["name"],
        day=fmt_date(booking["start"], "EEEE d MMMM"),
        time=booking["start"].strftime("%H:%M"),
    )
    context = _planning_context(user, room_id, week, min_capacity, equipment)
    return render(request, "rooms/_planning.html", headers=toast(message, **{"close-modal": "booking"}), **context)


@router.delete("/bookings/{booking_id}")
def cancel_booking(
    request: Request,
    booking_id: int,
    room: str = "",
    week: int = 0,
    min_capacity: int = 0,
    equipment: str = "",
    user: dict = Depends(require_tool_role(TOOL)),
):
    try:
        service.cancel_booking(store, booking_id, user, can(user, TOOL, "manager"))
    except service.BookingError as exc:
        raise HTTPException(status_code=403 if exc.code == "forbidden" else 404)
    context = _planning_context(user, room, week, min_capacity, equipment)
    headers = toast(t("rooms.toast.cancelled"), **{"close-modal": "booking-detail"})
    return render(request, "rooms/_planning.html", headers=headers, **context)


# --- gestion des salles (manager) ---------------------------------------------

def _manage(request: Request, message: str | None = None, error: str | None = None, partial: bool = True):
    template = "rooms/_manage_list.html" if partial else "rooms/manage.html"
    headers = toast(message) if message else None
    return render(
        request, template, headers=headers, rooms=store.rooms, equipment_options=service.EQUIPMENT, error=error
    )


@router.get("/manage")
def manage(request: Request, _=Depends(require_tool_role(TOOL, "manager"))):
    return _manage(request, partial=False)


@router.post("/manage/rooms")
def add_room(
    request: Request,
    name: str = Form(""),
    floor: int = Form(0),
    capacity: int = Form(0),
    equipment: list[str] = Form([]),
    _=Depends(require_tool_role(TOOL, "manager")),
):
    try:
        room = service.add_room(store, name, floor, capacity, equipment)
    except service.BookingError as exc:
        return _manage(request, error=t(f"rooms.error.{exc.code}"))
    return _manage(request, message=t("rooms.toast.room_added", name=room["name"]))


@router.post("/manage/rooms/{room_id}")
def update_room(
    request: Request,
    room_id: str,
    name: str = Form(""),
    capacity: int = Form(0),
    _=Depends(require_tool_role(TOOL, "manager")),
):
    try:
        room = service.update_room(store, room_id, name, capacity)
    except service.BookingError as exc:
        return _manage(request, error=t(f"rooms.error.{exc.code}"))
    return _manage(request, message=t("rooms.toast.room_updated", name=room["name"]))


@router.post("/manage/rooms/{room_id}/toggle")
def toggle_room(request: Request, room_id: str, _=Depends(require_tool_role(TOOL, "manager"))):
    try:
        room = service.toggle_room(store, room_id)
    except service.BookingError:
        raise HTTPException(status_code=404)
    key = "rooms.toast.room_enabled" if room["active"] else "rooms.toast.room_disabled"
    return _manage(request, message=t(key, name=room["name"]))
