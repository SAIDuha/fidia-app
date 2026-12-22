"""Le commerçant supprime un client : tout part, sauf le compte des SMS et le souvenir d'un STOP."""
from sqlalchemy import select

from app import reponses as moteur
from app.db import SessionLocal
from app.models import Client, Reponse, Sms, Visite

from test_scenarios import code_de, nouveau_commerce, prestation, reculer, scanner, trouver


def salon_avec(prenom, numero, accord=True):
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel", 21)
    scanner(code, prenom=prenom, numero=numero, prestation_id=gel["id"], accord=accord)
    return salon, code, trouver(salon, prenom.lower())["id"]


def ajouter(salon, prenom, numero):
    r = salon.post("/api/import/ajouter", json={"origine": "main", "certifie": True,
                                                "clientes": [{"prenom": prenom, "telephone": numero}]})
    assert r.status_code == 200, r.text
    return r.json()


def test_supprimer_efface_tout_mais_garde_le_compte_des_sms():
    salon, code, cid = salon_avec("Sarah", "0622220001")
    reculer(code, "+33622220001", 21)
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    with SessionLocal() as db:
        moteur.recevoir(db, "0622220001", "OUI")
    avant = salon.get("/api/sms").json()["utilises"]

    assert salon.delete(f"/api/clients/{cid}").json() == {"supprime": True}
    assert salon.get(f"/api/clients/{cid}").status_code == 404
    assert salon.get("/api/reponses").json()["comptes"]["traiter"] == 0
    assert salon.get("/api/sms").json()["utilises"] == avant == 1
    with SessionLocal() as db:
        assert not db.scalars(select(Visite).where(Visite.client_id == cid)).all()
        assert not db.scalars(select(Reponse).where(Reponse.telephone == "+33622220001")).all()
        assert not db.scalars(select(Sms).where(Sms.telephone == "+33622220001")).all()
    for page in ("/api/comptoir", "/api/sms/semaine", "/api/clients/vue", "/api/import/ajouts"):
        assert salon.get(page).status_code == 200, page


def test_on_peut_le_rajouter_et_il_recoit_un_nouvel_accueil():
    salon = nouveau_commerce()
    lot = ajouter(salon, "Said", "0622220002")
    salon.post(f"/api/import/{lot['id']}/accueil")
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    salon.delete(f"/api/clients/{trouver(salon, 'said')['id']}")
    lot = ajouter(salon, "Said", "0622220002")
    salon.post(f"/api/import/{lot['id']}/accueil")
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1


def test_un_stop_survit_a_la_suppression():
    salon, code, cid = salon_avec("Manon", "0622220003")
    salon.put(f"/api/clients/{cid}", json={"prenom": "Manon", "couper_sms": True})
    salon.delete(f"/api/clients/{cid}")
    lot = ajouter(salon, "Manon", "0622220003")
    salon.post(f"/api/import/{lot['id']}/accueil")
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 0, "elle avait dit STOP"
    # Elle revient et coche elle-même la case : son accord compte de nouveau.
    salon.delete(f"/api/clients/{trouver(salon, 'manon')['id']}")
    scanner(code, prenom="Manon", numero="0622220003", accord=True)
    with SessionLocal() as db:
        assert db.get(Client, trouver(salon, "manon")["id"]).stop is False


def test_on_ne_supprime_pas_le_client_d_un_autre():
    salon, _, cid = salon_avec("Lea", "0622220004")
    assert nouveau_commerce().delete(f"/api/clients/{cid}").status_code == 404
    assert salon.get(f"/api/clients/{cid}").status_code == 200
