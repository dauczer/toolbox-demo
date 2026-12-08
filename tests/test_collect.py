from datetime import date, timedelta

import pytest

from app.core import clock
from app.core.store import store
from app.tools.collect import service as collect
from app.tools.registry import run_daily_jobs

TODAY = date(2026, 6, 15)
RULES = {"invitation": True, "missing_after_days": [7, 14], "expiry_before_days": [30, 7], "alert_on_expiry": True}


def sub(status="accepted", submitted=60, expires=200, reviewed=55, sid=1):
    return {
        "id": sid,
        "submitted_on": TODAY - timedelta(days=submitted),
        "expires_on": TODAY + timedelta(days=expires) if expires is not None else None,
        "status": status,
        "reviewed_on": TODAY - timedelta(days=reviewed) if status != "pending" else None,
    }


# --- états et statuts -------------------------------------------------------

@pytest.mark.parametrize(
    "subs, state",
    [
        ([], "missing"),
        ([sub("pending", reviewed=None)], "pending"),
        ([sub(expires=200)], "valid"),
        ([sub(expires=None)], "valid"),
        ([sub(expires=29)], "expiring"),
        ([sub(expires=0)], "expiring"),  # valable jusqu'à sa date d'expiration incluse
        ([sub(expires=-1)], "expired"),
        ([sub("rejected")], "rejected"),
        ([sub(expires=-1, sid=1), sub("rejected", submitted=10, reviewed=5, sid=2)], "rejected"),
        ([sub(expires=10, sid=1), sub("pending", submitted=2, reviewed=None, sid=2)], "pending"),
    ],
)
def test_document_state(subs, state):
    assert collect.document_state(subs, TODAY)["state"] == state


def test_as_of_hides_future_review_and_future_deposit():
    s = sub(submitted=10, reviewed=3)
    assert collect.as_of(s, TODAY - timedelta(days=11)) is None
    assert collect.as_of(s, TODAY - timedelta(days=5))["status"] == "pending"
    assert collect.as_of(s, TODAY)["status"] == "accepted"


@pytest.mark.parametrize(
    "states, status",
    [
        (["valid", "valid"], "green"),
        (["valid", "expiring"], "orange"),
        (["pending", "valid"], "orange"),
        (["valid", "missing"], "red"),
        (["expiring", "expired"], "red"),
        (["rejected", "pending"], "red"),
    ],
)
def test_third_party_status(states, status):
    assert collect.third_party_status(states) == status


def test_demo_data_tells_the_story():
    rows = {row["tp"]["id"]: row["status"] for row in collect.overview(store, clock.today())["rows"]}
    assert rows["bati-sud"] == rows["tp-savoie"] == "red"
    assert rows["elec-alpes"] == rows["charpentes-vercors"] == rows["carrelages-martin"] == "orange"
    assert list(rows.values()).count("green") == 7


# --- relances ---------------------------------------------------------------

def test_missing_reminders_follow_the_rules_and_never_repeat():
    tp = {"id": "t", "invited_on": TODAY}
    docs = {"kbis": collect.document_state([], TODAY)}
    sent: set = set()
    days_with_reminder = []
    for n in range(0, 30):
        day = TODAY + timedelta(days=n)
        due = collect.reminders_due(tp, docs, RULES, day, sent)
        for _, _, keys in due["missing"]:
            days_with_reminder.append(n)
            sent.update(keys)
    assert days_with_reminder == [7, 14]


def test_expiry_reminders_and_catch_up_sends_only_the_latest_threshold():
    tp = {"id": "t", "invited_on": TODAY - timedelta(days=400)}
    docs = {"urssaf": collect.document_state([sub(expires=5)], TODAY)}  # 30 et 7 jours déjà passés
    due = collect.reminders_due(tp, docs, RULES, TODAY, set())
    assert [(doc, threshold) for doc, threshold, _ in due["expiry"]] == [("urssaf", 7)]
    sent = set(due["expiry"][0][2])
    assert collect.reminders_due(tp, docs, RULES, TODAY + timedelta(days=1), sent)["expiry"] == []


def test_expired_document_triggers_an_internal_alert_once():
    tp = {"id": "t", "invited_on": TODAY - timedelta(days=400)}
    docs = {"urssaf": collect.document_state([sub(expires=-1)], TODAY)}
    due = collect.reminders_due(tp, docs, RULES, TODAY, set())
    assert len(due["alert"]) == 1
    assert collect.reminders_due(tp, docs, RULES, TODAY, set(due["alert"][0][2]))["alert"] == []


def test_advancing_the_clock_sends_reminders_on_the_right_days_without_duplicates():
    before = len(store.outbox)
    run_daily_jobs(store, clock.advance(30))
    new = store.outbox[before:]
    assert new, "des relances doivent partir en 30 jours"
    assert all(clock.base_today() < e["sent_on"] <= clock.today() for e in new)
    managers = {"karim.benali@acme.example", "antoine.mercier@acme.example"}
    alerts = [e for e in new if e["kind"] == "alert"]
    assert alerts and all({r["email"] for r in e["to"]} == managers for e in alerts)

    # Rejouer les mêmes jours n'envoie rien de plus.
    count = len(store.outbox)
    for n in range(30, 0, -1):
        collect.run_reminders(store, clock.today() - timedelta(days=n - 1))
    assert len(store.outbox) == count


def test_seed_history_has_no_burst_on_the_first_replayed_day():
    first_day = clock.base_today() - timedelta(days=collect.SEED_LOOKBACK_DAYS - 1)
    assert sum(1 for e in store.outbox if e["sent_on"] == first_day) <= 1


# --- contrôles --------------------------------------------------------------

def test_check_upload():
    assert collect.check_upload("kbis.pdf", b"%PDF-1.7 ...", ["pdf"])["content_type"] == "application/pdf"
    with pytest.raises(collect.CollectError) as err:
        collect.check_upload("kbis.pdf", b"%PDF" + b"0" * (6 * 1024 * 1024), ["pdf"])
    assert err.value.code == "too_big"
    with pytest.raises(collect.CollectError) as err:
        collect.check_upload("kbis.exe", b"MZ...", ["pdf", "jpg"])
    assert err.value.code == "bad_format"
    with pytest.raises(collect.CollectError) as err:
        collect.check_upload("kbis.pdf", b"not a pdf", ["pdf"])  # extension trompeuse
    assert err.value.code == "bad_content"


def test_check_expiry():
    urssaf = collect.get_doc_type(store, "urssaf")
    assert collect.check_expiry(collect.get_doc_type(store, "rib"), "", TODAY) is None
    assert collect.check_expiry(urssaf, "2026-09-01", TODAY) == date(2026, 9, 1)
    for raw, code in (("", "expiry_required"), ("hier", "expiry_invalid"), ("2026-06-01", "expiry_past"),
                      ("2028-01-01", "expiry_too_far")):
        with pytest.raises(collect.CollectError) as err:
            collect.check_expiry(urssaf, raw, TODAY)
        assert err.value.code == code


def test_siret_and_token():
    assert all(collect.is_valid_siret(tp["siret"]) for tp in store.third_parties)
    assert not collect.is_valid_siret("12345678901234")
    token = collect.portal_token("bati-sud")
    assert collect.third_party_from_token(store, token)["id"] == "bati-sud"
    assert collect.third_party_from_token(store, token[:-2] + "xx") is None


# --- écrans et droits -------------------------------------------------------

def pending_id() -> int:
    return collect.pending_submissions(store)[0]["id"]


def test_anonymous_is_redirected(client):
    for path in ("/app/collect", "/app/collect/review", "/app/collect/settings"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303 and response.headers["location"] == "/app/login"


def test_viewer_sees_the_dashboard_but_cannot_review(login):
    client = login("camille.leroy")  # groupe Travaux : lecteur
    page = client.get("/app/collect").text
    assert "Bati-Sud" in page and "/app/collect/review" not in page
    assert client.get("/app/collect/review").status_code == 403
    sid = pending_id()
    response = client.post(f"/app/collect/submissions/{sid}/review", data={"decision": "accepted"})
    assert response.status_code == 403
    assert collect.get_submission(store, sid)["status"] == "pending"
    assert client.get("/app/collect/settings").status_code == 403


def test_reviewer_validates_and_rejects(login):
    client = login("julie.robert")  # Administratif : valideuse
    assert client.get("/app/collect/review").status_code == 200
    assert client.get("/app/collect/settings").status_code == 403
    first, second = (s["id"] for s in collect.pending_submissions(store)[:2])

    response = client.post(f"/app/collect/submissions/{first}/review", data={"decision": "accepted"},
                           headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert collect.get_submission(store, first)["status"] == "accepted"

    sent = len(store.outbox)
    response = client.post(f"/app/collect/submissions/{second}/review", data={"decision": "rejected", "reason": ""})
    assert collect.get_submission(store, second)["status"] == "pending"  # motif obligatoire
    client.post(f"/app/collect/submissions/{second}/review", data={"decision": "rejected", "reason": "Illisible"})
    assert collect.get_submission(store, second)["status"] == "rejected"
    assert len(store.outbox) == sent + 1 and store.outbox[-1]["kind"] == "rejection"


def test_manager_adds_a_third_party_who_gets_invited(login):
    client = login("karim.benali")
    response = client.post("/app/collect/settings/third-parties", data={
        "name": "Toitures du Lac", "siret": "73282932000074", "profile_id": "finishing",
        "contact_name": "Paul Girod", "contact_email": "paul@toitures-du-lac.example", "city": "Annecy",
    }, follow_redirects=False)
    assert response.status_code == 303
    tp = collect.get_third_party(store, "toitures-du-lac")
    assert tp and collect.third_party_status(
        [d["state"] for d in collect.documents_of(store, tp, clock.today()).values()]) == "red"
    assert store.outbox[-1]["kind"] == "invitation" and store.outbox[-1]["third_party_id"] == tp["id"]

    response = client.post("/app/collect/settings/third-parties", data={
        "name": "Mauvais SIRET", "siret": "12345678901234", "profile_id": "finishing",
        "contact_name": "X", "contact_email": "x@example.com",
    })
    assert response.status_code == 422


def test_portal_shows_collect_activity(login):
    page = login("karim.benali").get("/app").text
    assert 'href="/app/collect"' in page
