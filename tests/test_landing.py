import re


def test_landing_has_every_section(client):
    html = client.get("/").text
    for anchor in ("top", "problem", "tools", "automate", "offer", "how", "security", "faq", "contact"):
        assert f'id="{anchor}"' in html, anchor
    assert 'href="/app/login"' in html


def test_landing_texts_are_translated(client):
    for lang in ("fr", "en"):
        html = client.get(f"/?lang={lang}").text
        text = re.sub(r"<[^>]+>", " ", html)
        assert not re.search(r"\blanding\.[a-z_]+\.", text), lang
