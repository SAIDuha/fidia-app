"""Les réponses des clients : OUI, STOP ou autre chose, rangées pour le commerçant."""
from app import reponses as moteur
from app.db import SessionLocal
from app.models import Client

from test_scenarios import code_de, nouveau_commerce, prestation, reculer, scanner, trouver


def relance_partie(salon, code, prenom, numero, nom_prestation="Remplissage"):
    trois = prestation(salon, nom_prestation, 21)
    scanner(code, prenom=prenom, numero=numero, prestation_id=trois["id"], accord=True)
    reculer(code, "+33" + numero[1:], 21)
    assert salon.post("/api/sms/tournee").json()["envoyes"] >= 1


def test_lire_les_reponses():
    for texte in ("OUI", "oui", "Oui !!", "ouii", "ok oui", "Oui mais pas avant lundi", "d'accord", "Ouais"):
        assert moteur.sorte_de(texte) == "oui", texte
    for texte in ("STOP", "stop", "Stop.", "STOP SMS", "arrêt", "merci stop"):
        assert moteur.sorte_de(texte) == "stop", texte
    for texte in ("Je peux samedi ?", "merci", "non", "pas oui", "", "Bonjour, vous êtes ouverts dimanche ?"):
        assert moteur.sorte_de(texte) == "autre", texte


def test_un_oui_va_dans_a_traiter_puis_c_est_fait():
    salon = nouveau_commerce("Onglerie Rania")
    code = code_de(salon)
    relance_partie(salon, code, "Sarah", "0612340001")

    with SessionLocal() as db:
        r = moteur.recevoir(db, "0033612340001", "Oui !!")  # OVH donne le numéro sous la forme 0033…
        assert r.sorte == "oui"
    vue = salon.get("/api/reponses").json()
    assert vue["a_traiter"] == 1 and vue["comptes"] == {"traiter": 1, "traites": 0, "stop": 0}
    sarah = vue["traiter"][0]
    assert sarah["prenom"] == "Sarah" and sarah["texte"] == "Oui !!" and sarah["telephone"] == "06 12 34 00 01"
    assert sarah["sms"]["texte"].startswith("Onglerie Rania : Bonjour Sarah")
    assert salon.get("/api/reponses/compte").json()["a_traiter"] == 1

    assert salon.post(f"/api/reponses/{sarah['id']}/traitee", json={"traitee": True}).json()["a_traiter"] == 0
    vue = salon.get("/api/reponses").json()
    assert vue["comptes"] == {"traiter": 0, "traites": 1, "stop": 0}
    # Remise à traiter.
    salon.post(f"/api/reponses/{sarah['id']}/traitee", json={"traitee": False})
    assert salon.get("/api/reponses/compte").json()["a_traiter"] == 1

    # La fiche du client le montre.
    fiche = salon.get(f"/api/clients/{trouver(salon, 'sarah')['id']}").json()
    assert fiche["reponse"]["texte"] == "Oui !!" and fiche["reponse"]["sorte"] == "oui"

    # Un autre commerce ne voit rien et ne peut rien toucher.
    autre = nouveau_commerce()
    assert autre.get("/api/reponses").json()["comptes"]["traiter"] == 0
    assert autre.post(f"/api/reponses/{sarah['id']}/traitee", json={"traitee": True}).status_code == 404


def test_un_stop_coupe_les_sms_tout_seul():
    salon = nouveau_commerce()
    code = code_de(salon)
    relance_partie(salon, code, "Manon", "0612340002")
    with SessionLocal() as db:
        moteur.recevoir(db, "+33612340002", "STOP")
    vue = salon.get("/api/reponses").json()
    assert vue["comptes"] == {"traiter": 0, "traites": 0, "stop": 1} and vue["a_traiter"] == 0
    manon = trouver(salon, "manon")
    assert salon.get(f"/api/clients/{manon['id']}").json()["accord_sms"] is False
    with SessionLocal() as db:
        assert db.get(Client, manon["id"]).stop is True
    stop_id = vue["stop"][0]["id"]
    assert salon.post(f"/api/reponses/{stop_id}/traitee", json={"traitee": True}).status_code == 409

    # Plus aucune relance, même au prochain passage.
    scanner(code, telephone=None, prenom="Manon", numero="0612340002", prestation_id=None)
    reculer(code, "+33612340002", 40)
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 0


def test_les_autres_messages_et_l_ordre():
    salon = nouveau_commerce()
    code = code_de(salon)
    relance_partie(salon, code, "Chloe", "0612340003")
    relance_partie(salon, code, "Ines", "0612340004", "Pose")
    with SessionLocal() as db:
        moteur.recevoir(db, "0612340003", "Je peux samedi matin ?")
        moteur.recevoir(db, "0612340004", "OUI")
    traiter = salon.get("/api/reponses").json()["traiter"]
    assert [(r["prenom"], r["sorte"]) for r in traiter] == [("Ines", "oui"), ("Chloe", "autre")], "les OUI d'abord"


def test_reponse_d_un_inconnu_ou_vide():
    with SessionLocal() as db:
        assert moteur.recevoir(db, "0699999999", "OUI") is None, "aucun SMS envoyé à ce numéro"
        assert moteur.recevoir(db, "0123456789", "OUI") is None, "pas un portable"
        assert moteur.recevoir(db, "0612340001", "   ") is None


def test_la_reponse_va_au_dernier_commerce_qui_a_ecrit():
    a = nouveau_commerce("Salon A")
    b = nouveau_commerce("Salon B")
    relance_partie(a, code_de(a), "Lea", "0612340005")
    relance_partie(b, code_de(b), "Lea", "0612340005")  # même cliente, deux commerces ; B a écrit en dernier
    with SessionLocal() as db:
        moteur.recevoir(db, "0612340005", "OUI")
    assert b.get("/api/reponses").json()["comptes"]["traiter"] == 1
    assert a.get("/api/reponses").json()["comptes"]["traiter"] == 0


def test_simuler_et_chercher():
    salon = nouveau_commerce()
    code = code_de(salon)
    assert salon.post("/api/reponses/simuler", json={"texte": "OUI"}).status_code == 409, "aucun SMS parti"
    relance_partie(salon, code, "Inès", "0612340006")
    rep = salon.post("/api/reponses/simuler", json={"texte": "OUI"}).json()
    assert rep["sorte"] == "oui" and rep["a_traiter"] == 1
    ines = trouver(salon, "ines")
    assert salon.post("/api/reponses/simuler", json={"texte": "Je peux jeudi ?", "client_id": ines["id"]}).json()["sorte"] == "autre"

    assert salon.get("/api/reponses?q=ines").json()["comptes"]["traiter"] == 2, "sans accent"
    assert salon.get("/api/reponses?q=06 12 34 00 06").json()["comptes"]["traiter"] == 2, "par numéro"
    assert salon.get("/api/reponses?q=zorro").json()["comptes"]["traiter"] == 0


def test_l_adresse_du_fournisseur_est_fermee_sans_cle(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.routers import reponses as routeur
    client = TestClient(app)
    assert client.post("/api/sms/entrant", json={"senderid": "+33612340001", "message": "OUI"}).status_code == 404
    monkeypatch.setattr(routeur, "SMS_CLE_ENTRANT", "secret")
    assert client.post("/api/sms/entrant?cle=faux", json={"senderid": "+33612340001", "message": "OUI"}).status_code == 404
    assert client.post("/api/sms/entrant?cle=secret", json={"senderid": "+33600000000", "message": "OUI"}).json() == {"ok": False}
