from datetime import datetime, time, timedelta

import pytest

from app.core.store import reference_monday, store
from app.tools.rooms import service

JULIE = {"id": "julie.robert"}
KARIM = {"id": "karim.benali"}


def next_week(day: int, hour: int, minute: int = 0) -> datetime:
    monday = reference_monday() + timedelta(weeks=1)
    return datetime.combine(monday + timedelta(days=day), time(hour, minute))


def test_booking_is_created():
    booking = service.create_booking(store, JULIE, "atlas", next_week(0, 10), 60, "Point d'équipe")
    assert booking in store.bookings
    assert booking["end"] == next_week(0, 11)


def test_conflicting_booking_is_refused():
    service.create_booking(store, JULIE, "atlas", next_week(0, 10), 60, "Premier")
    for start, duration in ((next_week(0, 10), 30), (next_week(0, 9, 30), 60), (next_week(0, 10, 30), 120)):
        with pytest.raises(service.BookingError) as error:
            service.create_booking(store, KARIM, "atlas", start, duration, "Second")
        assert error.value.code == "conflict"


def test_adjacent_or_other_room_is_allowed():
    service.create_booking(store, JULIE, "atlas", next_week(0, 10), 60, "Premier")
    service.create_booking(store, KARIM, "atlas", next_week(0, 11), 60, "Juste après")
    service.create_booking(store, KARIM, "dune", next_week(0, 10), 60, "Autre salle")


def test_out_of_hours_past_and_inactive_room_are_refused():
    cases = [
        (next_week(0, 18, 30), 60, "out_of_hours"),
        (next_week(5, 10), 60, "out_of_hours"),  # samedi
        (next_week(0, 10) - timedelta(weeks=3), 60, "past"),
        (next_week(0, 10), 45, "invalid_slot"),
    ]
    for start, duration, code in cases:
        with pytest.raises(service.BookingError) as error:
            service.create_booking(store, JULIE, "atlas", start, duration, "Test")
        assert error.value.code == code
    service.toggle_room(store, "atlas")
    with pytest.raises(service.BookingError) as error:
        service.create_booking(store, JULIE, "atlas", next_week(0, 10), 60, "Test")
    assert error.value.code == "room_unavailable"


def test_cancellation_depends_on_role():
    booking = service.create_booking(store, JULIE, "atlas", next_week(1, 10), 60, "Réunion de Julie")
    with pytest.raises(service.BookingError) as error:  # un autre simple utilisateur
        service.cancel_booking(store, booking["id"], {"id": "sofia.lopes"}, is_manager=False)
    assert error.value.code == "forbidden"
    service.cancel_booking(store, booking["id"], KARIM, is_manager=True)  # un gestionnaire
    assert booking not in store.bookings

    mine = service.create_booking(store, JULIE, "atlas", next_week(1, 10), 60, "Encore")
    service.cancel_booking(store, mine["id"], JULIE, is_manager=False)  # la sienne
    assert mine not in store.bookings


def test_filters():
    assert [r["id"] for r in service.filter_rooms(store.rooms, min_capacity=12)] == ["atlas", "ecume"]
    assert "dune" not in [r["id"] for r in service.filter_rooms(store.rooms, equipment="video")]


def test_demo_bookings_are_in_the_current_week():
    monday = reference_monday()
    assert len(store.bookings) >= 20
    assert all(monday <= b["start"].date() <= monday + timedelta(days=4) for b in store.bookings)


def test_conflict_over_http(login):
    client = login("julie.robert")
    data = {"room_id": "atlas", "start": next_week(2, 14).isoformat(), "duration": 60, "title": "Démo", "week": 1}
    assert client.post("/app/rooms/bookings", data=data).status_code == 200
    response = client.post("/app/rooms/bookings", data=data)
    assert response.status_code == 409
    assert "Démo" in response.text
