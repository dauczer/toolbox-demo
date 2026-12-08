from app.core import clock
from app.core.store import store
from app.tools.collect import service as collect

PDF = b"%PDF-1.7\n% exemple\n"
HX = {"HX-Request": "true"}


def url(tp_id: str = "bati-sud") -> str:
    return f"/p/{collect.portal_token(tp_id)}"


def expiry(months: int = 6) -> str:
    return clock.add_months(clock.today(), months).isoformat()


def status(tp_id: str) -> str:
    tp = collect.get_third_party(store, tp_id)
    return collect.third_party_status([d["state"] for d in collect.documents_of(store, tp, clock.today()).values()])


def test_portal_opens_without_login_in_company_colours(client):
    page = client.get(url())
    assert page.status_code == 200
    assert "Bonjour Marc" in page.text
    assert "Acme Bâtiment" in page.text and store.identity["color"] in page.text
    assert "Propulsé par" in page.text
    assert "Attestation de vigilance URSSAF" in page.text and "À fournir" in page.text


def test_tampered_or_unknown_token_is_refused(client):
    token = collect.portal_token("bati-sud")
    for bad in (token[:-3] + "abc", "nimporte-quoi", collect.portal_token("inconnu")):
        response = client.get(f"/p/{bad}")
        assert response.status_code == 404
        assert "pas valable" in response.text
    response = client.post(f"/p/{token[:-3]}abc/documents/urssaf", files={"file": ("a.pdf", PDF, "application/pdf")})
    assert response.status_code == 404
    assert len(store.submissions) == 51


def test_deactivated_third_party_link_stops_working(client):
    collect.get_third_party(store, "bati-sud")["active"] = False
    assert client.get(url()).status_code == 404


def test_valid_upload_then_review_turns_the_company_green(client, login):
    response = client.post(f"{url()}/documents/urssaf", headers=HX,
                           files={"file": ("attestation.pdf", PDF, "application/pdf")}, data={"expires_on": expiry()})
    assert response.status_code == 200
    assert "est reçu !" in response.text and 'hx-swap-oob="true"' in response.text
    sub = store.submissions[-1]
    assert (sub["third_party_id"], sub["document_type_id"], sub["status"]) == ("bati-sud", "urssaf", "pending")
    assert sub["file"]["data"] == PDF
    assert status("bati-sud") == "orange"  # reçu, à valider

    reviewer = login("julie.robert")
    assert reviewer.get(f"/app/collect/files/{sub['id']}").content == PDF
    reviewer.post(f"/app/collect/submissions/{sub['id']}/review", data={"decision": "accepted"})
    assert status("bati-sud") == "green"


def test_upload_without_javascript_redirects_back(client):
    response = client.post(f"{url()}/documents/urssaf", files={"file": ("a.pdf", PDF, "application/pdf")},
                           data={"expires_on": expiry()}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"].startswith(url())


def test_too_big_or_wrong_format_is_refused(client):
    before = len(store.submissions)
    cases = [
        (("gros.pdf", PDF + b"0" * (5 * 1024 * 1024), "application/pdf"), "trop lourd"),
        (("virus.exe", b"MZ\x90\x00", "application/octet-stream"), "Format non accepté"),
        (("faux.pdf", b"GIF89a", "application/pdf"), "ne correspond pas"),
    ]
    for file, message in cases:
        response = client.post(f"{url()}/documents/urssaf", headers=HX, files={"file": file}, data={"expires_on": expiry()})
        assert response.status_code == 422
        assert message in response.text
    assert len(store.submissions) == before


def test_expiry_date_is_checked(client):
    for value, message in (("", "Indiquez la date"), ("2020-01-01", "déjà expiré"), (expiry(24), "trop lointaine")):
        response = client.post(f"{url()}/documents/urssaf", headers=HX,
                               files={"file": ("a.pdf", PDF, "application/pdf")}, data={"expires_on": value})
        assert response.status_code == 422 and message in response.text
    # Le RIB n'a pas de date d'expiration.
    response = client.post(f"{url()}/documents/rib", headers=HX, files={"file": ("rib.pdf", PDF, "application/pdf")})
    assert response.status_code == 200


def test_cannot_upload_a_document_that_is_not_requested(client):
    response = client.post(f"{url('beton-express')}/documents/decennale", headers=HX,
                           files={"file": ("a.pdf", PDF, "application/pdf")}, data={"expires_on": expiry(12)})
    assert response.status_code == 422


def test_sample_pdf_is_downloadable(client):
    response = client.get(f"{url()}/sample/urssaf.pdf")
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert client.get(f"/p/abc/sample/urssaf.pdf").status_code == 404


def test_portal_is_available_in_english(client):
    page = client.get(f"{url()}?lang=en").text
    assert "Hello Marc" in page and "Powered by" in page
