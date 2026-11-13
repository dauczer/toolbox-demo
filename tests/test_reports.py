import pytest

from app.core.store import store
from app.tools.reports import service


def julie():
    return store.user("julie.robert")


def month_param() -> str:
    return service.available_months(store)[0].strftime("%Y-%m")


def test_viewer_only_sees_sites_of_their_department():
    viewer_sites = {s["id"] for s in service.allowed_sites(store, julie(), is_editor=False)}
    assert viewer_sites == {"lyon", "nantes", "bordeaux"}
    assert len(service.allowed_sites(store, julie(), is_editor=True)) == len(store.sites)


def test_viewer_cannot_build_report_for_another_department():
    with pytest.raises(service.ReportError) as error:
        service.build_document(store, "monthly_activity", {"site": "paris", "month": month_param()}, julie(), False)
    assert error.value.code == "forbidden"


def test_activity_figures():
    document = service.build_document(
        store, "monthly_activity", {"site": "lyon", "month": month_param()}, julie(), False
    )
    assert len(document["history"]) == service.HISTORY_MONTHS
    assert document["history"][-1]["selected"]
    assert document["current"]["basket"] == pytest.approx(document["current"]["revenue"] / document["current"]["orders"])
    assert document["evolution"]["revenue"] is not None


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_activity_pdf_is_generated(lang):
    from app.i18n import set_lang

    set_lang(lang)
    document = service.build_document(
        store, "monthly_activity", {"site": "lyon", "month": month_param()}, julie(), False
    )
    pdf = service.render_pdf(document)
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000


def test_certificate_pdf_is_generated():
    document = service.build_document(store, "employment_certificate", {"employee": "julie.robert"}, julie(), False)
    assert service.render_pdf(document).startswith(b"%PDF")


def test_viewer_only_gets_their_own_certificate():
    with pytest.raises(service.ReportError) as error:
        service.build_document(store, "employment_certificate", {"employee": "karim.benali"}, julie(), False)
    assert error.value.code == "forbidden"
