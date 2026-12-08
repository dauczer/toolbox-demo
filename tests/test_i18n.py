from starlette.requests import Request

from app import i18n


def make_request(query: str = "", cookie: str = "", accept: str = "") -> Request:
    headers = []
    if cookie:
        headers.append((b"cookie", f"lang={cookie}".encode()))
    if accept:
        headers.append((b"accept-language", accept.encode()))
    return Request({"type": "http", "query_string": query.encode(), "headers": headers})


def test_same_keys_in_both_languages():
    assert set(i18n.TRANSLATIONS["fr"]) == set(i18n.TRANSLATIONS["en"])


def test_same_placeholders_in_both_languages():
    import re

    for key, fr in i18n.TRANSLATIONS["fr"].items():
        en = i18n.TRANSLATIONS["en"][key]
        assert sorted(re.findall(r"{(\w+)}", fr)) == sorted(re.findall(r"{(\w+)}", en)), key


def test_language_resolution_order():
    assert i18n.resolve_lang(make_request()) == "fr"
    assert i18n.resolve_lang(make_request(accept="en-US,en;q=0.9,fr;q=0.8")) == "en"
    assert i18n.resolve_lang(make_request(accept="de-DE,de;q=0.9")) == "fr"
    assert i18n.resolve_lang(make_request(cookie="fr", accept="en")) == "fr"
    assert i18n.resolve_lang(make_request(query="lang=en", cookie="fr", accept="fr")) == "en"
    assert i18n.resolve_lang(make_request(query="lang=xx", cookie="en")) == "en"


def test_missing_key_shows_key_and_warns(caplog):
    assert i18n.t("does.not.exist") == "does.not.exist"
    assert "does.not.exist" in caplog.text


def test_t_formats_in_current_language():
    i18n.set_lang("en")
    assert i18n.t("portal.welcome", name="Julie") == "Hello Julie"
    i18n.set_lang("fr")
    assert i18n.t("portal.welcome", name="Julie") == "Bonjour Julie"


def test_lang_param_sets_cookie_and_translates(client):
    response = client.get("/?lang=en")
    assert response.cookies.get("lang") == "en"
    assert "Try the demo" in response.text
    assert "Try the demo" in client.get("/").text  # le cookie prend le relais
    assert "Essayer la démo" in client.get("/?lang=fr").text


def test_every_literal_key_used_in_templates_exists():
    """Les clés écrites en dur dans les templates (t('…')) existent dans les dictionnaires."""
    import re

    from app.config import APP_DIR

    pattern = re.compile(r"""\bt\(\s*['"]([\w.\-]+)['"]\s*[,)]""")
    missing = set()
    for path in APP_DIR.rglob("*.html"):
        for key in pattern.findall(path.read_text(encoding="utf-8")):
            if key not in i18n.TRANSLATIONS["fr"]:
                missing.add(f"{path.relative_to(APP_DIR)}: {key}")
    assert not missing, sorted(missing)


def test_singular_form_is_used_for_one():
    from app.i18n import set_lang, t

    set_lang("fr")
    assert t("collect.email.reminder.subject", n=1) == "Rappel : un document à nous transmettre"
    assert t("collect.email.reminder.subject", n=3) == "Rappel : 3 documents à nous transmettre"
    set_lang("en")
    assert t("admin.members", n=0) == "0 members"
    assert t("admin.members", n=1) == "1 member"
