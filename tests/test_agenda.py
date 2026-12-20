"""L'agenda : pas de doublon, « Venu » ajoute la visite, pas de relance avant un rendez-vous."""
from datetime import date, timedelta

from app.db import SessionLocal
from app.models import RendezVous

from test_scenarios import code_de, nouveau_commerce, prestation, reculer, scanner


def prochain_jour_ouvert(salon) -> date:
    j = date.today() + timedelta(days=1)
    vue = salon.get(f"/api/agenda?debut={j.isoformat()}").json()
    for k in range(14):
        jour = j + timedelta(days=k)
        if jour.weekday() == 6:
            continue
        lundi = jour - timedelta(days=jour.weekday())
        vue = salon.get(f"/api/agenda?debut={lundi.isoformat()}").json()
        if not vue["jours"][jour.weekday()]["ferme"]:
            return jour
    raise AssertionError("pas de jour ouvert")


def test_pas_deux_clients_a_la_meme_heure():
    salon = nouveau_commerce()
    gel = prestation(salon, "Gel agenda", 21)
    jour = prochain_jour_ouvert(salon).isoformat()
    a = salon.post("/api/agenda", json={"nouveau": {"prenom": "sarah", "telephone": "0699550001"},
                                        "prestation_id": gel["id"], "jour": jour, "heure": "09:00", "duree": 60})
    assert a.status_code == 201, a.text
    assert a.json()["client"]["prenom"] == "Sarah" and a.json()["etat"] == "a_venir"
    b = salon.post("/api/agenda", json={"nouveau": {"prenom": "Ines", "telephone": "0699550002"},
                                        "jour": jour, "heure": "09:30", "duree": 30})
    assert b.status_code == 409 and "Sarah" in b.json()["detail"]
    assert salon.post("/api/agenda", json={"nouveau": {"prenom": "Ines", "telephone": "0699550002"},
                                           "jour": jour, "heure": "10:00"}).status_code == 201
    assert salon.post("/api/agenda", json={"nouveau": {"prenom": "Zoe", "telephone": "0699550003"},
                                           "jour": jour, "heure": "07:00"}).status_code == 409  # avant l'ouverture
    dimanche = date.today() + timedelta(days=6 - date.today().weekday() or 7)
    ferme = salon.post("/api/agenda", json={"nouveau": {"prenom": "Zoe", "telephone": "0699550003"},
                                            "jour": dimanche.isoformat(), "heure": "10:00"})
    assert ferme.status_code == 409 and "fermé" in ferme.json()["detail"]
    # Deux places : deux clients à 9 h, pas trois.
    moi = salon.get("/api/moi").json()
    salon.put("/api/moi", json={"nom": moi["nom"], "metier": moi["metier"], "ville": moi["ville"],
                                "lien_avis_google": "", "agenda_actif": True, "places": 2})
    assert salon.post("/api/agenda", json={"nouveau": {"prenom": "Zoe", "telephone": "0699550003"},
                                           "jour": jour, "heure": "09:00"}).status_code == 201
    assert salon.post("/api/agenda", json={"nouveau": {"prenom": "Lou", "telephone": "0699550004"},
                                           "jour": jour, "heure": "09:15", "duree": 15}).status_code == 409
    semaine = salon.get(f"/api/agenda?debut={jour}").json()
    assert len(semaine["rendez_vous"]) == 3
    # Déplacer puis annuler.
    rid = a.json()["id"]
    assert salon.put(f"/api/agenda/{rid}", json={"jour": jour, "heure": "14:00", "duree": 60}).json()["heure"] == "14:00"
    assert salon.delete(f"/api/agenda/{rid}").status_code == 204
    assert salon.post(f"/api/agenda/{rid}/venu").status_code == 404


def test_rendez_vous_coupe_la_relance_et_venu_tamponne():
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel agenda 2", 21)
    tel, _ = scanner(code, prenom="Nora", numero="0699550010", prestation_id=gel["id"], accord=True)
    reculer(code, "+33699550010", 25)
    nora = salon.get("/api/clients/recherche?q=Nora").json()["clients"][0]
    assert salon.get(f"/api/clients/{nora['id']}").json()["prochain_sms"] is not None
    jour = prochain_jour_ouvert(salon).isoformat()
    r = salon.post("/api/agenda", json={"client_id": nora["id"], "prestation_id": gel["id"], "jour": jour,
                                        "heure": "11:00"}).json()
    fiche = salon.get(f"/api/clients/{nora['id']}").json()
    assert fiche["prochain_sms"] is None and fiche["sans_sms"].startswith("Rendez-vous le")
    assert salon.post(f"/api/agenda/{r['id']}/venu").status_code == 409, "pas encore eu lieu"
    # Le rendez-vous a eu lieu hier : « Venu » ajoute la visite et le tampon.
    with SessionLocal() as db:
        rv = db.get(RendezVous, r["id"])
        rv.debut = rv.debut - timedelta(days=(date.fromisoformat(jour) - date.today()).days + 1)
        db.commit()
    avant = salon.get(f"/api/clients/{nora['id']}").json()["visites"]
    assert salon.post(f"/api/agenda/{r['id']}/venu").json()["etat"] == "venu"
    apres = salon.get(f"/api/clients/{nora['id']}").json()
    assert apres["visites"] == avant + 1 and apres["prochain_sms"] is not None
    assert salon.post(f"/api/agenda/{r['id']}/venu").json()["etat"] == "venu"  # deux clics : un seul tampon
    assert salon.get(f"/api/clients/{nora['id']}").json()["visites"] == avant + 1
