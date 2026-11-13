"""Réservation de salles : règles métier, sans dépendance à FastAPI."""
import re
import unicodedata
from datetime import date, datetime, time, timedelta

from app.core.store import Store, reference_monday

SLOT_MINUTES = 30
DAY_START = 8  # heures
DAY_END = 19
SLOTS_PER_DAY = (DAY_END - DAY_START) * 60 // SLOT_MINUTES
DURATIONS = tuple(range(30, 241, 30))  # 30 min → 4 h
EQUIPMENT = ("screen", "video", "whiteboard")


class BookingError(Exception):
    """Refus métier ; `code` correspond à une clé i18n rooms.error.<code>."""

    def __init__(self, code: str, **details):
        super().__init__(code)
        self.code = code
        self.details = details


def week_monday(offset: int = 0, today: date | None = None) -> date:
    return reference_monday(today) + timedelta(weeks=offset)


def filter_rooms(rooms: list[dict], min_capacity: int = 0, equipment: str = "") -> list[dict]:
    return [
        room
        for room in rooms
        if room["active"]
        and room["capacity"] >= min_capacity
        and (not equipment or equipment in room["equipment"])
    ]


def find_conflict(bookings: list[dict], room_id: str, start: datetime, end: datetime) -> dict | None:
    for booking in bookings:
        if booking["room_id"] == room_id and booking["start"] < end and start < booking["end"]:
            return booking
    return None


def create_booking(
    store: Store,
    user: dict,
    room_id: str,
    start: datetime,
    duration: int,
    title: str,
    now: datetime | None = None,
) -> dict:
    room = store.room(room_id)
    title = title.strip()
    if room is None or not room["active"]:
        raise BookingError("room_unavailable")
    if not title:
        raise BookingError("title_required")
    if duration not in DURATIONS or start.minute % SLOT_MINUTES or start.second:
        raise BookingError("invalid_slot")
    end = start + timedelta(minutes=duration)
    opening = datetime.combine(start.date(), time(DAY_START))
    closing = datetime.combine(start.date(), time(DAY_END))
    if start.weekday() >= 5 or start < opening or end > closing:
        raise BookingError("out_of_hours")
    if start < (now or datetime.now()):
        raise BookingError("past")
    if conflict := find_conflict(store.bookings, room_id, start, end):
        raise BookingError("conflict", booking=conflict)
    return store.add_booking(room_id, user["id"], title, start, duration)


def can_cancel(booking: dict, user: dict, is_manager: bool) -> bool:
    """On annule ses propres réservations ; un gestionnaire annule tout."""
    return is_manager or booking["user_id"] == user["id"]


def cancel_booking(store: Store, booking_id: int, user: dict, is_manager: bool) -> dict:
    booking = store.booking(booking_id)
    if booking is None:
        raise BookingError("not_found")
    if not can_cancel(booking, user, is_manager):
        raise BookingError("forbidden")
    store.bookings.remove(booking)
    return booking


# --- gestion des salles (gestionnaire) ---------------------------------------

def _slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "room"


def add_room(store: Store, name: str, floor: int, capacity: int, equipment: list[str]) -> dict:
    name = name.strip()
    if not name or capacity < 1:
        raise BookingError("invalid_room")
    room_id, n = _slug(name), 2
    while store.room(room_id):
        room_id, n = f"{_slug(name)}-{n}", n + 1
    room = {
        "id": room_id,
        "name": name,
        "floor": floor,
        "capacity": capacity,
        "equipment": [e for e in EQUIPMENT if e in equipment],
        "active": True,
    }
    store.rooms.append(room)
    return room


def update_room(store: Store, room_id: str, name: str, capacity: int) -> dict:
    room = store.room(room_id)
    if room is None:
        raise BookingError("not_found")
    if not name.strip() or capacity < 1:
        raise BookingError("invalid_room")
    room["name"], room["capacity"] = name.strip(), capacity
    return room


def toggle_room(store: Store, room_id: str) -> dict:
    room = store.room(room_id)
    if room is None:
        raise BookingError("not_found")
    room["active"] = not room["active"]
    return room


# --- vue semaine --------------------------------------------------------------

def build_week(
    store: Store, room: dict, monday: date, user: dict, is_manager: bool, now: datetime | None = None
) -> list[dict]:
    """Les 5 jours de la semaine pour une salle : créneaux et blocs de réservation."""
    now = now or datetime.now()
    days = []
    for offset in range(5):
        day = monday + timedelta(days=offset)
        opening = datetime.combine(day, time(DAY_START))
        slots = []
        for index in range(SLOTS_PER_DAY):
            start = opening + timedelta(minutes=index * SLOT_MINUTES)
            slots.append({"start": start, "past": start < now})
        blocks = []
        for booking in store.bookings:
            if booking["room_id"] != room["id"] or booking["start"].date() != day:
                continue
            owner = store.user(booking["user_id"])
            blocks.append(
                {
                    "booking": booking,
                    "owner": owner,
                    "offset": (booking["start"] - opening).seconds // 60 / SLOT_MINUTES,
                    "span": (booking["end"] - booking["start"]).seconds // 60 / SLOT_MINUTES,
                    "mine": booking["user_id"] == user["id"],
                    "can_cancel": can_cancel(booking, user, is_manager),
                }
            )
        days.append({"date": day, "is_today": day == now.date(), "slots": slots, "blocks": blocks})
    return days
