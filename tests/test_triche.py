"""Anti-triche de la page client : horaires d'ouverture, délai entre deux tampons, tampons louches signalés."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import config, triche
from app.db import SessionLocal
from app.main import app
from app.models import Client, Commerce, Visite, maintenant

PARIS = ZoneInfo("Europe/Paris")


def a(h, m):
    """Aujourd'hui (vraie date), à l'heure donnée, heure de Paris."""
    return datetime.now(PARIS).replace(hour=h, minute=m, second=0, microsecond=0)


@pytest.fixture
def controle(monkeypatch):
    """Active l'anti-triche et fixe l'heure : aujourd'hui à 14 h (le commerce est ouvert de 9 h à 19 h)."""
    monkeypatch.setattr(config, "CONTROLE_TAMPONS", True)
    heure = {"t": a(14, 0)}
    monkeypatch.setattr(triche, "maintenant_paris", lambda: heure["t"])
    return heure


def code_de(commerce):
    return commerce.get("/api/affiche").json()["code"]


def scanner(code, telephone="0611112222", prenom="Sarah"):
    return TestClient(app).post(f"/api/c/{code}/visite", json={"prenom": prenom, "telephone": telephone})


def reculer_visites(code: str, telephone_international: str, jours: int) -> None:
    """Fait comme si les visites de ce client (dans CE commerce) avaient eu lieu « jours » plus tôt."""
    with SessionLocal() as db:
        commerce = db.query(Commerce).filter(Commerce.code_public == code).one()
        client = db.query(Client).filter(Client.commerce_id == commerce.id,
                                         Client.telephone == telephone_international).one()
        for v in db.query(Visite).filter(Visite.client_id == client.id):
            v.le = v.le - timedelta(days=jours)
        db.commit()


def test_pas_de_tampon_quand_le_commerce_est_ferme(connecte, controle):
    code = code_de(connecte)
    controle["t"] = a(22, 30)
    r = scanner(code, "0611110001")
    assert r.status_code == 409
    assert "quand le commerce est ouvert" in r.json()["detail"]
    # Une heure de marge : 19 h 40, c'est encore bon.
    controle["t"] = a(19, 40)
    assert scanner(code, "0611110001").status_code == 200


def test_pas_de_tampon_un_jour_de_fermeture(connecte, controle):
    code = code_de(connecte)
    with SessionLocal() as db:
        commerce = db.query(Commerce).filter(Commerce.code_public == code).one()
        commerce.jours_fermes = str(controle["t"].weekday())  # fermé ce jour de la semaine
        db.commit()
    assert scanner(code, "0611110002").status_code == 409


def test_delai_entre_deux_tampons(connecte, controle):
    code = code_de(connecte)
    assert scanner(code, "0611110003").status_code == 200
    # Le même jour : pas d'erreur, mais pas de deuxième tampon.
    r = scanner(code, "0611110003")
    assert r.status_code == 200 and r.json()["nouvelle_visite"] is False
    # Le lendemain : trop tôt (3 jours par défaut).
    reculer_visites(code, "+33611110003", 1)
    r = scanner(code, "0611110003")
    assert r.status_code == 409
    assert "à partir du" in r.json()["detail"]
    # 3 jours après : c'est bon.
    reculer_visites(code, "+33611110003", 2)
    r = scanner(code, "0611110003")
    assert r.status_code == 200 and r.json()["nouvelle_visite"] is True


def test_le_commercant_regle_le_delai(connecte, controle):
    moi = connecte.get("/api/moi").json()
    assert moi["delai_tampons_jours"] == 3
    r = connecte.put("/api/moi", json={"nom": moi["nom"], "ville": moi["ville"], "lien_avis_google": "",
                                        "delai_tampons_jours": 0})
    assert r.status_code == 200 and r.json()["delai_tampons_jours"] == 0
    code = code_de(connecte)
    assert scanner(code, "0611110004").status_code == 200
    reculer_visites(code, "+33611110004", 1)
    assert scanner(code, "0611110004").json()["nouvelle_visite"] is True


def test_le_code_montre_les_tampons_louches(connecte):
    code = code_de(connecte)
    reglages = connecte.get("/api/affiche").json()
    corps = {k: reglages[k] for k in ("couleur", "phrase", "phrase_perso", "recompense_perso")}
    corps.update({"recompense": "dixieme", "tampons": 5, "page_prestations": None})
    connecte.put("/api/affiche", json=corps)
    tel = TestClient(app)
    tel.post(f"/api/c/{code}/visite", json={"prenom": "Nina", "telephone": "0611110005"})
    with SessionLocal() as db:
        commerce = db.query(Commerce).filter(Commerce.code_public == code).one()
        client = db.query(Client).filter(Client.commerce_id == commerce.id, Client.telephone == "+33611110005").one()
        premiere = db.query(Visite).filter(Visite.client_id == client.id).one()
        premiere.le = maintenant() - timedelta(days=30)
        for jours in (20, 10, 9):  # 10 puis 9 jours avant : deux tampons à 1 jour d'écart
            db.add(Visite(client_id=client.id, commerce_id=client.commerce_id, prestation_nom="Autre",
                          le=maintenant() - timedelta(days=jours)))
        db.commit()
    gagne = tel.post(f"/api/c/{code}/visite", json={"prestation_id": None}).json()["code_recompense"]
    v = connecte.get(f"/api/codes/{gagne}").json()
    assert len(v["tampons"]) == 5
    assert [t["rapproche"] for t in v["tampons"]] == [False, False, False, True, False]
    assert all(set(t) == {"le", "heure", "rapproche", "hors_horaires"} for t in v["tampons"])


def test_date_fr():
    assert triche.date_fr(date(2026, 12, 19)) == "19 déc."
