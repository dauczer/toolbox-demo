import re


def test_landing_has_every_section(client):
    html = client.get("/").text
    for anchor in ("top", "collect", "reports", "pricing", "tools", "security", "faq", "contact"):
        assert f'id="{anchor}"' in html, anchor
    assert 'href="/app/login"' in html


def test_landing_texts_are_translated(client):
    for lang in ("fr", "en"):
        html = client.get(f"/?lang={lang}").text
        text = re.sub(r"<[^>]+>", " ", html)
        assert not re.search(r"\blanding\.[a-z_]+\.", text), lang


def test_landing_uses_local_assets_only(client):
    html = client.get("/").text
    assert "googleapis" not in html and "gstatic" not in html and "jsdelivr" not in html
    for path in re.findall(r'(?:href|src)="(/static/[^"]+)"', html):
        assert client.get(path).status_code == 200, path


def test_language_link_has_no_duplicate_in_footer(client):
    html = client.get("/?lang=fr").text
    assert html.count("data-lang-link") == 1
