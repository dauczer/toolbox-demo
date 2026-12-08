import io

import pytest
from openpyxl import Workbook

from app.core.store import store
from app.tools.reports import service

SAMPLES = service.SAMPLES_DIR


def julie():
    return store.user("julie.robert")


def karim():
    return store.user("karim.benali")


def month_param() -> str:
    return service.available_months(store)[0].strftime("%Y-%m")


def build(template_id: str, params: dict, user=None, editor=False, **draft) -> dict:
    return service.build_document(store, template_id, params, user or julie(), editor, **draft)


# --- droits et données ------------------------------------------------------

def test_viewer_only_sees_their_agency():
    assert [a["id"] for a in service.allowed_agencies(store, julie(), is_editor=False)] == ["lyon"]
    assert len(service.allowed_agencies(store, julie(), is_editor=True)) == len(store.agencies) == 3


def test_viewer_cannot_build_report_for_another_agency():
    with pytest.raises(service.ReportError) as error:
        build("monthly_activity", {"agency": "annecy", "month": month_param()})
    assert error.value.code == "forbidden"


def test_viewer_only_gets_their_own_certificate():
    with pytest.raises(service.ReportError) as error:
        build("employment_certificate", {"employee": "karim.benali"})
    assert error.value.code == "forbidden"


def test_activity_figures():
    document = build("monthly_activity", {"agency": "lyon", "month": month_param()})
    assert len(document["history"]) == service.HISTORY_MONTHS
    assert document["history"][-1]["selected"]
    assert set(document["evolution"]) == {"revenue", "active_sites", "hours", "headcount"}
    assert document["evolution"]["revenue"] is not None


# --- PDF ----------------------------------------------------------------------

@pytest.mark.parametrize("lang", ["fr", "en"])
@pytest.mark.parametrize("template_id", ["monthly_activity", "employment_certificate", "site_summary"])
def test_every_template_gives_a_pdf(template_id, lang):
    from app.i18n import set_lang

    set_lang(lang)
    before = store.reports_generated
    document = build(template_id, service.sample_params(store, template_id, julie()))
    pdf = service.render_pdf(store, document)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
    assert store.reports_generated == before + 1


# --- personnalisation ---------------------------------------------------------

class Form(dict):
    """Imite le formulaire reçu : get() et getlist()."""

    def getlist(self, key):
        value = self.get(key, [])
        return value if isinstance(value, list) else [value]


def draft(template_id: str, **fields):
    template = service.get_template(store, template_id)
    current = build(template_id, service.sample_params(store, template_id, karim()), karim(), True)
    settings = store.report_settings[template_id]
    form = Form(
        logo_text="Acme Bâtiment", color="#c2410c", heading_font="grotesk", logo="",
        section_order=[s["id"] for s in settings["sections"]],
        section_visible=[s["id"] for s in settings["sections"] if s["visible"]],
        column_visible=[c["id"] for c in settings["columns"] if c["visible"]],
        **{f"text_{k}": v for k, v in current["texts"].items()},
    )
    form.update(fields)
    return service.settings_from_form(template, form, store.identity, settings, current["text_defaults"])


def render(template_id: str, identity: dict, settings: dict) -> str:
    document = build(template_id, service.sample_params(store, template_id, karim()), karim(), True,
                     identity=identity, settings=settings)
    return service.render_body(document), document


def test_customisation_reaches_the_rendered_document():
    identity, settings, errors = draft(
        "monthly_activity", color="#1d4ed8", text_title="Bilan mensuel de l'agence",
        section_visible=["kpis", "table"], column_visible=["revenue", "hours"],
    )
    assert not errors
    html, document = render("monthly_activity", identity, settings)
    assert "--doc-accent: #1d4ed8" in document["doc_style"]
    assert "Bilan mensuel de l&#39;agence" in html
    assert 'class="chart"' not in html  # graphique masqué
    assert "Chantiers en cours</th>" not in html and "Heures travaillées</th>" in html


def test_section_order_and_untouched_texts_stay_translated():
    identity, settings, _ = draft("monthly_activity", section_order=["table", "kpis", "chart", "comment"])
    assert [s["id"] for s in settings["sections"]][:2] == ["table", "kpis"]
    assert settings["texts"]["title"] is None  # texte proposé gardé → reste traduit
    html, _ = render("monthly_activity", identity, settings)
    assert html.index('class="data"') < html.index('class="kpis"')


def test_invalid_values_are_ignored_and_bad_logo_is_refused():
    identity, _, errors = draft("monthly_activity", color="red; background: url(x)", heading_font="comic",
                                logo="data:image/png;base64,bm90IGFuIGltYWdl")
    assert identity["color"] == store.identity["color"] and identity["heading_font"] == store.identity["heading_font"]
    assert [code for code, _ in errors] == ["logo_format"]


def test_customise_screen_is_editor_only_and_save_applies(login):
    viewer = login("julie.robert")
    assert viewer.get("/app/reports/monthly_activity/customize").status_code == 403
    assert viewer.post("/app/reports/monthly_activity/customize/preview").status_code == 403

    editor = login("karim.benali")
    page = editor.get("/app/reports/monthly_activity/customize")
    assert page.status_code == 200 and "Aperçu en direct" in page.text
    preview = editor.post("/app/reports/monthly_activity/customize/preview",
                          data={"color": "#15803d", "logo_text": "Acme", "section_order": "kpis", "section_visible": "kpis"})
    assert "--doc-accent: #15803d" in preview.text and store.identity["color"] != "#15803d"  # pas enregistré
    editor.post("/app/reports/monthly_activity/customize",
                data={"color": "#15803d", "logo_text": "Acme", "section_visible": ["kpis", "table"],
                      "column_visible": ["revenue"]})
    assert store.identity["color"] == "#15803d"
    assert [s["id"] for s in store.report_settings["monthly_activity"]["sections"] if s["visible"]] == ["kpis", "table"]
    editor.post("/app/reports/monthly_activity/customize/reset")
    assert store.identity["color"] == "#c2410c"


# --- synthèse de chantiers : Excel et CSV -------------------------------------

@pytest.mark.parametrize("ext", ["xlsx", "csv"])
def test_sample_files_feed_the_site_summary(ext):
    sites = service.parse_sites(f"suivi.{ext}", (SAMPLES / f"suivi-chantiers.{ext}").read_bytes())
    assert len(sites) == 12
    late = [s for s in sites if s["status"] == "late"]
    assert len(late) == 2 and all(0 <= s["progress"] <= 100 for s in sites)
    upload_id = service.store_upload(store, f"suivi.{ext}", sites)
    document = build("site_summary", {"upload": upload_id})
    assert document["totals"]["count"] == 12 and document["totals"]["late"] == 2


def test_both_sample_files_give_the_same_figures():
    read = lambda ext: service.parse_sites(f"s.{ext}", (SAMPLES / f"suivi-chantiers.{ext}").read_bytes())  # noqa: E731
    assert read("xlsx") == read("csv")


def test_wrong_columns_give_a_clear_error():
    content = "Nom;Montant\nChantier A;1000\n".encode()
    with pytest.raises(service.ReportError) as error:
        service.parse_sites("mauvais.csv", content)
    assert error.value.code == "missing_columns"
    assert set(error.value.params["columns"]) == {"site", "status", "progress", "budget", "spent"}


def test_unreadable_value_names_the_row_and_column():
    content = "Chantier,Statut,Avancement,Budget,Dépensé\nA,En cours,50,1000,500\nB,En cours,beaucoup,1000,500\n".encode()
    with pytest.raises(service.ReportError) as error:
        service.parse_sites("suivi.csv", content)
    assert error.value.code == "bad_value"
    assert error.value.params["line"] == 3 and error.value.params["column"] == "progress"


def test_excel_percent_cells_and_french_numbers():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Projet", "État", "Avancement", "Budget HT", "Dépenses"])
    sheet.append(["A", "Terminé", 1, "1 200 000,00", 1150000])
    sheet.append(["B", "En retard", 0.4, 800000, "350 000"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    sites = service.parse_sites("export.xlsx", buffer.getvalue())
    assert [(s["status"], s["progress"], s["budget"]) for s in sites] == [("done", 100, 1200000), ("late", 40, 800000)]


def test_upload_route(login):
    client = login("julie.robert")  # lecteur : peut déposer son fichier
    with open(SAMPLES / "suivi-chantiers.xlsx", "rb") as f:
        response = client.post("/app/reports/site_summary/upload",
                               files={"file": ("suivi-chantiers.xlsx", f.read(), "application/octet-stream")})
    assert response.status_code == 200 and "Résidence Les Tilleuls" in response.text
    assert "upload=" in response.text  # le lien du PDF reprend le fichier

    response = client.post("/app/reports/site_summary/upload", files={"file": ("x.csv", b"Nom;Montant\nA;1\n", "text/csv")})
    assert response.status_code == 422 and "Colonnes manquantes" in response.text
    response = client.post("/app/reports/site_summary/upload", files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 422 and "Format non accepté" in response.text
    assert client.get("/app/reports/site_summary/sample.xlsx").status_code == 200
    assert client.get("/app/reports/site_summary/sample.exe").status_code == 404
