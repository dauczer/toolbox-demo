"""État en mémoire, chargé depuis data/. On n'écrit jamais dans les JSON."""
import copy
from datetime import date, datetime, time, timedelta

from app import config
from app.core.datasources import DataSource, JsonSource


def reference_monday(today: date | None = None) -> date:
    """Lundi de la semaine « courante » de la démo (le week-end : semaine suivante)."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    return monday + timedelta(days=7) if today.weekday() >= 5 else monday


def shift_month(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


class Store:
    def __init__(self, source: DataSource):
        self.source = source
        self.reset()

    def reset(self, today: date | None = None) -> None:
        load = lambda name: copy.deepcopy(self.source.load(name))  # noqa: E731
        self.users: list[dict] = load("users")
        self.groups: list[dict] = load("groups")
        self.assignments: list[dict] = load("assignments")
        self.report_templates: list[dict] = load("reports/templates")
        self.rooms: list[dict] = load("rooms/rooms")

        # Dates relatives → dates réelles, pour que la démo ait toujours l'air vivante.
        monday = reference_monday(today)
        self.bookings: list[dict] = []
        self._next_booking_id = 1
        for raw in load("rooms/bookings"):
            hour, minute = map(int, raw["start"].split(":"))
            start = datetime.combine(monday + timedelta(days=raw["day"]), time(hour, minute))
            self.add_booking(raw["room_id"], raw["user_id"], raw["title"], start, raw["duration"])

        this_month = (today or date.today()).replace(day=1)
        activity = load("reports/activity")[0]
        self.sites: list[dict] = activity["sites"]
        self.activity: list[dict] = [
            {**row, "month": shift_month(this_month, -row["months_ago"])} for row in activity["rows"]
        ]

    # --- petits accès ---
    def user(self, user_id: str | None) -> dict | None:
        return next((u for u in self.users if u["id"] == user_id), None)

    def user_by_email(self, email: str) -> dict | None:
        return next((u for u in self.users if u["email"] == email.strip().lower()), None)

    def group(self, group_id: str) -> dict | None:
        return next((g for g in self.groups if g["id"] == group_id), None)

    def room(self, room_id: str) -> dict | None:
        return next((r for r in self.rooms if r["id"] == room_id), None)

    def booking(self, booking_id: int) -> dict | None:
        return next((b for b in self.bookings if b["id"] == booking_id), None)

    def add_booking(self, room_id, user_id, title, start: datetime, duration: int) -> dict:
        booking = {
            "id": self._next_booking_id,
            "room_id": room_id,
            "user_id": user_id,
            "title": title,
            "start": start,
            "end": start + timedelta(minutes=duration),
        }
        self._next_booking_id += 1
        self.bookings.append(booking)
        return booking

    def demo_accounts(self) -> list[dict]:
        return [u for uid in config.DEMO_ACCOUNT_IDS if (u := self.user(uid))]


store = Store(JsonSource(config.DATA_DIR))
