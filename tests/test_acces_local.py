"""L'API locale refuse les autres sites web et les autres noms d'hôte (pas de POST déclenché par une page web)."""
from fastapi.testclient import TestClient


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("MA3IA_CONFIG_DIR", str(tmp_path / "cfg"))
    import app
    return TestClient(app.app)


def test_acces_local_accepte(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    assert c.get("/api/history").status_code == 200
    assert c.get("/api/history", headers={"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000"}).status_code == 200
    assert c.get("/api/history", headers={"host": "localhost:51234"}).status_code == 200


def test_autre_site_ou_autre_hote_refuse(tmp_path, monkeypatch):
    c = _client(tmp_path, monkeypatch)
    assert c.post("/api/sync", headers={"origin": "http://evil.example"}).status_code == 403
    assert c.get("/api/history", headers={"host": "evil.example:8000"}).status_code == 403
    assert c.get("/api/history", headers={"host": "127.0.0.1.evil.example"}).status_code == 403
