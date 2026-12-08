from datetime import timedelta

from app.core import clock, outbox
from app.core.store import store


def send_test_email(**extra):
    return outbox.send(
        store,
        to=[{"name": "Marc Delorme", "email": "marc@bati-sud.example"}],
        subject="outbox.kind.info",
        template="emails/notice.html",
        context={"heading": "outbox.kind.info", "lines": [["email.footer", {"company": "Acme"}]]},
        **extra,
    )


def test_sent_email_appears_and_reset_empties_the_outbox(login):
    before = len(store.outbox)
    email = send_test_email()
    assert len(store.outbox) == before + 1 and outbox.get(store, email["id"]) is email
    assert email["sent_on"] == clock.today()

    client = login("julie.robert")
    page = client.get("/app/collect/emails").text
    assert "Marc Delorme" in page and "réellement envoyé" in page
    assert "marc@bati-sud.example" in client.get(f"/app/collect/emails/{email['id']}").text

    store.reset()
    assert email not in store.outbox and clock.today() == clock.base_today()


def test_unread_counter_on_collect_dashboard(login):
    client = login("julie.robert")
    client.get("/app/collect/emails")
    assert 'class="badge">1<' not in client.get("/app/collect").text
    send_test_email()
    assert 'class="badge">1<' in client.get("/app/collect").text
    client.get("/app/collect/emails")  # la visite marque les e-mails comme vus
    assert 'class="badge">1<' not in client.get("/app/collect").text


def test_clock_advance_and_reset(login):
    start = clock.today()
    days = clock.advance(30)
    assert days[0] == start + timedelta(days=1) and days[-1] == start + timedelta(days=30) == clock.today()
    store.reset()
    assert clock.today() == start


def test_advance_route_moves_the_clock_and_comes_back(login):
    client = login("karim.benali")
    start = clock.today()
    response = client.post("/app/demo/advance", data={"next": "/app/collect/emails"}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/app/collect/emails"
    assert clock.today() == start + timedelta(days=30)
    assert "+30 j" in client.get("/app").text
    # Une redirection vers l'extérieur est refusée
    response = client.post("/app/demo/advance", data={"next": "https://example.com"}, follow_redirects=False)
    assert response.headers["location"] == "/app"
    client.post("/app/reset")
    assert clock.today() == start
