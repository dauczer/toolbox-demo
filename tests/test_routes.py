from app.core.store import store
from app.tools.reports import service as reports


def test_anonymous_is_redirected_to_login(client):
    for path in ("/app", "/app/reports", "/app/admin"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/app/login"


def test_login_rejects_other_domains(client):
    response = client.post("/app/login", data={"email": "someone@gmail.com"})
    assert response.status_code == 400
    assert "@acme.example" in response.text


def test_portal_shows_only_accessible_tools(login):
    page = login("julie.robert").get("/app").text
    assert "Bonjour Julie" in page
    assert 'href="/app/reports"' in page and "/app/rooms" not in page
    assert 'href="/app/admin"' not in page
    for soon in ("Suivi des échéances", "Consolidation de fichiers Excel", "Annuaire"):
        assert soon in page  # tuiles « Bientôt » toujours visibles

    store.assignments[:] = [a for a in store.assignments if a["tool_id"] != "reports"]
    assert 'href="/app/reports"' not in login("julie.robert").get("/app").text


def test_viewer_gets_403_on_editor_action(login):
    client = login("julie.robert")
    assert client.get("/app/reports/monthly_activity").status_code == 200
    response = client.get("/app/reports/monthly_activity/customize")
    assert response.status_code == 403
    assert "Contactez votre administrateur" in response.text
    month = reports.available_months(store)[0].strftime("%Y-%m")
    assert client.get(f"/app/reports/monthly_activity/preview?agency=annecy&month={month}").status_code == 403
    assert client.get(f"/app/reports/monthly_activity/preview?agency=lyon&month={month}").status_code == 200


def test_editor_can_open_template_editor_and_download_pdf(login):
    client = login("karim.benali")
    assert client.get("/app/reports/monthly_activity/customize").status_code == 200
    month = reports.available_months(store)[0].strftime("%Y-%m")
    response = client.get(f"/app/reports/monthly_activity/pdf?agency=annecy&month={month}")
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_rooms_tool_is_gone(login):
    assert login("karim.benali").get("/app/rooms").status_code == 404


def test_admin_is_superadmin_only(login):
    assert login("karim.benali").get("/app/admin").status_code == 403
    assert login("claire.martin").get("/app/admin").status_code == 200


def test_demo_scenario_group_grant_changes_julie(login):
    """Scénario §17 : Claire passe le groupe Administratif en gestionnaire de la collecte → Julie a les réglages."""
    assert login("julie.robert").get("/app/collect/settings").status_code == 403
    response = login("claire.martin").post(
        "/app/admin/assignments",
        data={"subject_type": "group", "subject_id": "administratif", "tool_id": "collect", "role": "manager"},
    )
    assert response.status_code == 200 and "HX-Trigger" in response.headers
    assert login("julie.robert").get("/app/collect/settings").status_code == 200


def test_group_grant_makes_julie_report_editor(login):
    assert login("julie.robert").get("/app/reports/monthly_activity/customize").status_code == 403
    login("claire.martin").post(
        "/app/admin/assignments",
        data={"subject_type": "group", "subject_id": "administratif", "tool_id": "reports", "role": "editor"},
    )
    assert login("julie.robert").get("/app/reports/monthly_activity/customize").status_code == 200


def test_superadmin_cannot_demote_themselves(login):
    client = login("claire.martin")
    assert client.post("/app/admin/users/claire.martin/superadmin", data={}).status_code == 400
    assert client.post("/app/admin/users/yanis.moreau/superadmin", data={"value": "1"}).status_code == 200
    assert store.user("yanis.moreau")["is_superadmin"] is True


def test_switch_user_and_reset(login):
    client = login("claire.martin")
    response = client.post("/app/switch-user", data={"user_id": "julie.robert", "next": "/app/admin"}, follow_redirects=False)
    assert response.headers["location"] == "/app"  # Julie n'a pas accès à l'admin
    assert "Bonjour Julie" in client.get("/app").text

    store.assignments.clear()
    client.post("/app/reset")
    assert store.assignments


def test_english_interface(login):
    page = login("julie.robert").get("/app?lang=en").text
    assert "Hello Julie" in page and "PDF reports" in page and "Deadline tracking" in page
