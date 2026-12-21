"""La page de diagnostic : elle chronomètre le code et la base, sans renvoyer de données."""


def test_le_diagnostic_mesure_le_code_et_la_base(client):
    r = client.get("/api/diagnostic")
    assert r.status_code == 200
    d = r.json()
    assert len(d["aller_retour_base_ms"]) == 5
    assert d["code_seul_ms"] >= 0 and d["base"] == "sqlite"
    assert "ms" in d["verdict"]
