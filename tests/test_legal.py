"""Les pages légales s'affichent, avec les liens entre elles."""
from fastapi.testclient import TestClient

from app.main import app


def test_les_trois_pages():
    client = TestClient(app)
    for chemin, mot in (("/mentions-legales", "Render"), ("/cgu", "STOP"), ("/confidentialite", "réclamation")):
        r = client.get(chemin)
        assert r.status_code == 200 and mot in r.text
        assert 'href="/cgu"' in r.text and 'href="/confidentialite"' in r.text
    for chemin in ("/mentions-legales", "/confidentialite"):
        assert "Supabase" in client.get(chemin).text
    assert "contact@fidiapro.fr" in client.get("/mentions-legales").text
