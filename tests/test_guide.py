from app.core import permissions
from app.core.store import store
from app.portal import guide


def done(step_id: str) -> bool:
    return next(s for s in guide.guide_steps() if s["id"] == step_id)["done"]


def test_goto_switches_account_and_opens_the_step(login):
    client = login("julie.robert")
    response = client.get("/app/demo/goto/dashboard", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/app/collect"
    assert "Karim Benali" in client.get("/app").text


def test_goto_unknown_step_is_404(client):
    assert client.get("/app/demo/goto/nope").status_code == 404


def test_advance_step_only_by_post(login):
    client = login("karim.benali")
    assert client.get("/app/demo/goto/advance").status_code == 405
    assert not done("advance")
    response = client.post("/app/demo/goto/advance", follow_redirects=False)
    assert response.headers["location"] == "/app/collect/emails" and done("advance")


def test_admin_step_checks_itself(login):
    assert not done("admin")
    store.assignments = [a for a in store.assignments if not (a["subject_id"] == "administratif" and a["tool_id"] == "collect")]
    store.assignments.append({"subject_type": "group", "subject_id": "administratif", "tool_id": "collect", "role": "manager"})
    assert permissions.assigned_role(store.assignments, "group", "administratif", "collect") == "manager"
    assert done("admin")


def test_guide_panel_on_app_and_public_pages(login):
    client = login("julie.robert")
    assert 'class="guide"' in client.get("/app").text
    token = guide.collect.portal_token(guide.SAMPLE_TP)
    assert 'class="guide"' in client.get(f"/p/{token}").text


def test_portal_tile_shows_documents_to_review(login):
    html = login("julie.robert").get("/app").text
    assert "à valider" in html and "Activité récente" not in html
