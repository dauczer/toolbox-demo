import pytest
from fastapi.testclient import TestClient

from app.core.store import store
from app.i18n import set_lang
from app.main import app


@pytest.fixture(autouse=True)
def fresh_state():
    """Chaque test repart des données de démo, en français."""
    set_lang("fr")
    store.reset()
    yield
    store.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def login(client):
    def _login(user_id: str) -> TestClient:
        response = client.post("/app/login", data={"email": f"{user_id}@acme.example"}, follow_redirects=False)
        assert response.status_code == 303
        return client

    return _login
