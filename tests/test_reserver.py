"""La page du lien reçu par SMS : choisir une heure, changer de prestation, déplacer, annuler."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import config, creneaux, ovh, sms as moteur
from app.db import SessionLocal
from app.main import app
from app.models import Commerce, Proposition, RendezVous, Sms

from test_agenda_plus import regler
from test_creneaux import offres, rdvs, relancer, repondre
from test_ovh import FauxOvh
from test_scenarios import code_de, id_commerce, nouveau_commerce, prestation, trouver


@pytest.fixture
def visiteur():
    return TestClient(app)  # le client n'a pas de compte


def lien(code, dernier=-1):
    with SessionLocal() as db:
        return db.query(Proposition).filter(Proposition.commerce_id == id_commerce(code)).order_by(Proposition.id).all()[dernier].code


def test_il_ouvre_et_reserve(visiteur):
    salon, code, _ = relancer(numero="06980000{:02d}")
    c = lien(code)
    assert visiteur.get(f"/r/{c}").status_code == 200 and "noindex" in visiteur.get(f"/r/{c}").text
    vue = visiteur.get(f"/api/r/{c.lower()}").json()
    assert vue["prenom"] == "Clia" and vue["commerce"]["nom"] == "Salon Lina" and vue["prestation"]["nom"] == "Coupe secrete"
    assert "telephone" not in str(vue) and "069800" not in str(vue)
    assert [datetime.fromisoformat(h) for h in vue["heures"]] == offres(code)[0]
    visiteur.get(f"/api/r/{c}/heures")
    assert rdvs(code) == [], "ouvrir la page ne réserve rien"

    r = visiteur.post(f"/api/r/{c}/reserver", json={"quand": vue["heures"][1]})
    assert r.status_code == 200 and r.json()["modifiable"] is True
    assert rdvs(code) == [(offres(code)[0][1], 60, True)]
    # Double clic : toujours un seul rendez-vous, et une seule nouvelle pour le commerçant.
    visiteur.post(f"/api/r/{c}/reserver", json={"quand": vue["heures"][1]})
    assert len(rdvs(code)) == 1
    rep = salon.get("/api/reponses").json()
    assert rep["comptes"]["traites"] == 1 and rep["traites"][0]["issue"].startswith("Rendez-vous noté")
    assert visiteur.get(f"/api/r/{c}").json()["rdv"]["quand"] == vue["heures"][1]
    ics = visiteur.get(f"/r/{c}/rendez-vous.ics")
    assert ics.status_code == 200 and "BEGIN:VEVENT" in ics.text and "Salon Lina" in ics.text and "secrete" not in ics.text


def test_une_autre_prestation_change_les_heures(visiteur):
    salon, code, _ = relancer(numero="06980001{:02d}")
    longue = prestation(salon, "Couleur", 40)
    assert longue["duree"] == 120
    c = lien(code)
    courtes = visiteur.get(f"/api/r/{c}/heures").json()["jours"]
    longues = visiteur.get(f"/api/r/{c}/heures?prestation_id={longue['id']}").json()["jours"]
    a, b = next((x["heures"], y["heures"]) for x, y in zip(courtes[1:], longues[1:]) if x["heures"])
    assert a[-1] == "18:00" and b[-1] == "17:00" and "12:30" in a and "12:30" in b
    jour = next(j for j in longues[1:] if j["heures"])
    r = visiteur.post(f"/api/r/{c}/reserver", json={"prestation_id": longue["id"], "quand": f"{jour['date']}T17:00"})
    assert r.json()["duree"] == 120 and r.json()["prestation"] == "Couleur"
    assert visiteur.post(f"/api/r/{c}/reserver", json={"prestation_id": 999999, "quand": f"{jour['date']}T10:00"}).status_code == 422


def test_on_ne_prend_que_des_heures_libres(visiteur):
    salon, code, _ = relancer(2, numero="06980002{:02d}")
    c1, c2 = lien(code, 0), lien(code, 1)
    h = visiteur.get(f"/api/r/{c1}").json()["heures"][0]
    assert visiteur.post(f"/api/r/{c1}/reserver", json={"quand": h}).status_code == 200
    r = visiteur.post(f"/api/r/{c2}/reserver", json={"quand": h})
    assert r.status_code == 409 and "vient d'être prise" in r.json()["detail"]
    jour = h[:10]
    for faux in (f"{jour}T03:00", f"{jour}T10:07", "2020-01-06T10:00", "2099-01-05T10:00"):
        assert visiteur.post(f"/api/r/{c2}/reserver", json={"quand": faux}).status_code == 409, faux
    assert len(rdvs(code)) == 1


def test_changer_puis_annuler(visiteur):
    salon, code, _ = relancer(numero="06980003{:02d}")
    c = lien(code)
    heures = visiteur.get(f"/api/r/{c}").json()["heures"]
    visiteur.post(f"/api/r/{c}/reserver", json={"quand": heures[0]})
    assert visiteur.post(f"/api/r/{c}/reserver", json={"quand": heures[2]}).status_code == 200
    assert [x[0].isoformat(timespec="minutes") for x in rdvs(code)] == [heures[2]], "déplacé, pas doublé"
    assert visiteur.post(f"/api/r/{c}/annuler").json() == {"annule": True}
    assert rdvs(code) == []
    traiter = salon.get("/api/reponses").json()["traiter"]
    assert traiter[0]["issue"].startswith("Rendez-vous annulé"), "le commerçant est prévenu"
    # Il change d'avis : la page propose de nouveau des heures.
    assert len(visiteur.get(f"/api/r/{c}").json()["heures"]) == 3


def test_au_dernier_moment_ou_note_par_le_commercant(visiteur):
    salon, code, _ = relancer(2, numero="06980004{:02d}")
    c1, c2 = lien(code, 0), lien(code, 1)
    visiteur.post(f"/api/r/{c1}/reserver", json={"quand": visiteur.get(f"/api/r/{c1}").json()["heures"][0]})
    with SessionLocal() as db:
        db.query(RendezVous).filter(RendezVous.commerce_id == id_commerce(code)).one().debut = datetime.now(timezone.utc) + timedelta(hours=1)
        db.commit()
    assert visiteur.get(f"/api/r/{c1}").json()["rdv"]["modifiable"] is False
    assert visiteur.post(f"/api/r/{c1}/annuler").status_code == 409
    # Noté par le commerçant : il le voit, sans pouvoir y toucher.
    h = datetime.fromisoformat(visiteur.get(f"/api/r/{c2}").json()["heures"][2])
    assert salon.post("/api/agenda", json={"client_id": trouver(salon, "clib")["id"], "jour": h.date().isoformat(),
                                           "heure": h.strftime("%H:%M")}).status_code == 201
    assert visiteur.get(f"/api/r/{c2}").json()["rdv"]["modifiable"] is False
    assert visiteur.post(f"/api/r/{c2}/annuler").status_code == 409 and len(rdvs(code)) == 2


def test_liens_morts(visiteur):
    assert visiteur.get("/api/r/NIMPORTE").status_code == 404
    salon, code, _ = relancer(numero="06980005{:02d}")
    c = lien(code)
    h = visiteur.get(f"/api/r/{c}").json()["heures"][0]
    regler(salon, agenda_actif=False)
    assert visiteur.get(f"/api/r/{c}").json()["ouvert"] is False
    assert visiteur.post(f"/api/r/{c}/reserver", json={"quand": h}).status_code == 409
    regler(salon, agenda_actif=True)
    with SessionLocal() as db:
        db.query(Proposition).filter(Proposition.code == c).one().cree_le = datetime.now(timezone.utc) - timedelta(days=61)
        db.commit()
    assert visiteur.get(f"/api/r/{c}").json()["ouvert"] is False
    salon.delete(f"/api/clients/{trouver(salon, 'clia')['id']}")
    assert visiteur.get(f"/api/r/{c}").status_code == 404


def test_avec_un_nom_d_expediteur_le_sms_contient_le_lien(visiteur, monkeypatch):
    monkeypatch.setattr(config, "OVH_EXPEDITEUR", "FIDIA")
    salon, code, [tel] = relancer(numero="06980006{:02d}")
    c = lien(code)
    with SessionLocal() as db:
        s = db.query(Sms).filter(Sms.commerce_id == id_commerce(code)).one()
        assert s.expediteur == "nom" and f"/r/{c}" in s.texte and "secrete" not in s.texte.lower() and s.morceaux == 1
        assert "A = " not in s.texte
    assert salon.get("/api/moi").json()["relance_lien"] is True
    page = [x["page"] for j in salon.get("/api/sms/semaine").json()["jours"] for x in j["sms"]]
    assert page == [f"/r/{c}"]
    # Par OVH : envoyé au nom FIDIA, jamais du numéro court (interdit avec un lien).
    faux = FauxOvh()
    ovh.EnvoyeurOvh(faux).envoyer("+33612345678", "x", "nom", "Salon Lina")
    assert "senderForResponse" not in str(faux.envois[0]) and "FIDIA" in str(faux.envois[0])


def test_le_lien_tient_dans_un_sms(monkeypatch):
    monkeypatch.setattr(moteur, "URL_PUBLIQUE", "https://fidiapro.fr")
    for nom in ("Lina", "Institut Belle Peau et Beauté de Strasbourg", "X" * 120):
        t = creneaux.texte_lien(nom, "Marie-Christine", "K7P2XMQA")
        assert moteur.morceaux(moteur.avec_place_stop(t)) == 1 and "https://fidiapro.fr/r/K7P2XMQA" in t


def test_les_lettres_et_la_page_ensemble(visiteur):
    """Il répond B par SMS : la page montre son rendez-vous."""
    _, code, [tel] = relancer(numero="06980007{:02d}")
    c = lien(code)
    repondre(tel, "B")
    assert visiteur.get(f"/api/r/{c}").json()["rdv"]["quand"] == offres(code)[0][1].isoformat(timespec="minutes")


def test_la_pause_choisie_par_le_commercant(visiteur):
    salon, code, [tel] = relancer(numero="06980008{:02d}")
    c = lien(code)

    def heures():
        return {h for j in visiteur.get(f"/api/r/{c}/heures").json()["jours"][1:] for h in j["heures"]}

    assert {"12:00", "12:30", "13:00", "13:30"} <= heures(), "sans réglage, midi est libre"
    r = regler(salon, pause_debut=750, pause_fin=810)  # 12 h 30 - 13 h 30
    assert r.status_code == 200 and (r.json()["pause_debut"], r.json()["pause_fin"]) == (750, 810)
    h = heures()
    assert "11:30" in h and "13:30" in h and not {"12:00", "12:30", "13:00"} & h
    # Un écran qui n'envoie pas la pause ne l'efface pas.
    regler(salon, places=2)
    assert salon.get("/api/agenda").json()["pause"] == [750, 810]
    # Une heure de pause ne se réserve pas, même en trichant ; le commerçant, lui, peut y noter quelqu'un.
    jour = next(j["date"] for j in visiteur.get(f"/api/r/{c}/heures").json()["jours"][1:] if j["heures"])
    assert visiteur.post(f"/api/r/{c}/reserver", json={"quand": f"{jour}T12:30"}).status_code == 409
    assert salon.post("/api/agenda", json={"nouveau": {"prenom": "Ami", "telephone": "0698000899"}, "jour": jour,
                                           "heure": "12:30"}).status_code == 201
    assert regler(salon, pause_debut=800, pause_fin=700).status_code == 422
    assert regler(salon, pause_debut=0, pause_fin=0).status_code == 200
    assert salon.get("/api/agenda").json()["pause"] is None and "12:30" in heures()


def test_pause_reglee_apres_l_envoi_du_sms():
    """Il répond A, mais entre-temps cette heure est devenue une pause : on lui en propose d'autres."""
    salon, code, [tel] = relancer(numero="06980009{:02d}")
    h = offres(code)[0][0]
    regler(salon, pause_debut=h.hour * 60 + h.minute, pause_fin=h.hour * 60 + h.minute + 60)
    assert "plus libre" in repondre(tel, "A")[2] and rdvs(code) == []
