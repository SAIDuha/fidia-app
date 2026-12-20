"""Fermetures : jours fermés chaque semaine et vacances. Aucun SMS ces jours-là."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app import sms as moteur
from app.models import Commerce, Fermeture

from test_scenarios import nouveau_commerce

PARIS = ZoneInfo("Europe/Paris")


def test_fermetures_du_moteur():
    commerce = Commerce(sms_heure=10, jours_fermes="0")  # fermé le lundi
    commerce.fermetures = [Fermeture(debut=date(2027, 2, 10), fin=date(2027, 2, 20), motif="Vacances")]
    lundi = datetime(2027, 1, 4, 12, tzinfo=PARIS)
    assert not moteur.peut_envoyer(commerce, lundi)
    assert moteur.peut_envoyer(commerce, lundi + timedelta(days=1))
    assert moteur.raison_sans_sms(commerce, date(2027, 2, 15)) == "Fermé"
    # Une relance prévue pendant les vacances part le premier jour ouvert après (le 20 est un samedi fermé,
    # le 21 un dimanche, le 22 un lundi fermé : mardi 23).
    assert moteur.jour_d_envoi(date(2027, 2, 12), commerce, datetime(2027, 2, 1, 9, tzinfo=PARIS)) == date(2027, 2, 23)


def test_api_des_fermetures():
    salon = nouveau_commerce()
    vue = salon.get("/api/fermetures").json()
    assert vue["jours_fermes"] == [] and vue["fermetures"] == []
    assert salon.put("/api/fermetures/semaine", json={"jours": [0, 6]}).json()["jours_fermes"] == [0]
    assert salon.put("/api/fermetures/semaine", json={"jours": [0, 1, 2, 3, 4, 5]}).status_code == 400

    debut = date.today() + timedelta(days=30)
    r = salon.post("/api/fermetures", json={"debut": debut.isoformat(), "fin": (debut + timedelta(days=5)).isoformat(),
                                            "motif": "Vacances"}).json()
    assert len(r["fermetures"]) == 1 and r["fermetures"][0]["motif"] == "Vacances"
    # Une fermeture qui touche la première : fusionnée.
    r = salon.post("/api/fermetures", json={"debut": (debut + timedelta(days=6)).isoformat(),
                                            "fin": (debut + timedelta(days=8)).isoformat()}).json()
    assert len(r["fermetures"]) == 1 and r["fermetures"][0]["fin"] == (debut + timedelta(days=8)).isoformat()
    assert salon.post("/api/fermetures", json={"debut": debut.isoformat(),
                                               "fin": (debut + timedelta(days=200)).isoformat()}).status_code == 400
    assert salon.post("/api/fermetures", json={"debut": "2020-01-01", "fin": "2020-01-05"}).status_code == 400
    ap = salon.get(f"/api/fermetures/apercu?debut={debut.isoformat()}&fin={debut.isoformat()}").json()
    assert ap["sms"] == 0 and ap["reouverture"] > debut.isoformat()
    fid = r["fermetures"][0]["id"]
    assert salon.delete(f"/api/fermetures/{fid}").json()["fermetures"] == []
    assert salon.delete(f"/api/fermetures/{fid}").status_code == 404
