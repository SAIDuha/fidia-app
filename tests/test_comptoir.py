"""Le tableau de bord du Comptoir : l'argent ramené, les retours, ce qu'il y a à faire."""
from datetime import timedelta

from app import reponses as moteur_reponses
from app.db import SessionLocal
from app.models import Sms

from test_scenarios import code_de, id_commerce, nouveau_commerce, prestation, reculer, scanner


def relancer(salon, code, prenom, numero, presta):
    tel, _ = scanner(code, prenom=prenom, numero=numero, prestation_id=presta["id"], accord=True)
    reculer(code, "+33" + numero[1:], presta["rythme_jours"])  # la relance est due aujourd'hui
    assert salon.post("/api/sms/tournee").json()["envoyes"] >= 1
    return tel


def test_un_commerce_qui_demarre():
    salon = nouveau_commerce()
    t = salon.get("/api/comptoir").json()
    assert t["gain"] == 0 and t["revenus"] == 0 and t["relances"] == 0 and t["taux"] is None
    assert t["a_traiter"]["total"] == 0 and t["demarrage"]["visites"] is False
    assert len(t["semaine"]) == 7 and t["sms"]["utilises"] == 0 and t["sms"]["quota"] == 300
    assert t["periode"] == "mois" and t["abonnement"] == 49 and t["courbe"]
    assert salon.get("/api/comptoir?periode=nimporte").status_code == 422
    for periode in ("semaine", "annee"):
        assert salon.get(f"/api/comptoir?periode={periode}").json()["periode"] == periode


def test_un_retour_grace_a_fidia_rapporte_le_prix_de_la_prestation():
    salon = nouveau_commerce("Studio Lina")
    code = code_de(salon)
    gel = prestation(salon, "Remplissage gel", 21, prix=4500)
    tel_sarah = relancer(salon, code, "Sarah", "0613570001", gel)
    relancer(salon, code, "Ines", "0613570002", gel)

    # Sarah revient (elle scanne l'affiche) : c'est un retour grâce à Fidia.
    scanner(code, telephone=tel_sarah, prestation_id=gel["id"])
    # Inès répond OUI mais n'est pas encore revenue.
    with SessionLocal() as db:
        moteur_reponses.recevoir(db, "0613570002", "OUI")

    t = salon.get("/api/comptoir").json()
    assert t["gain"] == 45 and t["revenus"] == 1 and t["relances"] == 2 and t["taux"] == 50 and t["oui"] == 1
    assert [r["prenom"] for r in t["retours"]] == ["Sarah"] and t["retours"][0]["euros"] == 45
    assert [x["prenom"] for x in t["revenus_liste"]] == ["Sarah"]
    assert [x["prenom"] for x in t["pas_encore"]] == ["Ines"]
    gel_stats = next(p for p in t["prestations"] if p["nom"] == "Remplissage gel")
    assert gel_stats["retours"] == 1 and gel_stats["euros"] == 45 and gel_stats["relances"] == 2 and gel_stats["taux"] == 50
    assert t["a_traiter"]["total"] == 1 and t["a_traiter"]["liste"][0]["prenom"] == "Ines"
    assert t["a_traiter"]["liste"][0]["sms"].startswith("Studio Lina : Bonjour Ines")
    # Aujourd'hui : le passage de Sarah compte comme retour ; les SMS de la journée sont regroupés.
    assert t["jour"]["passages"] == 1 and t["jour"]["grace_a_fidia"] == 1
    sortes = [e["sorte"] for e in t["jour"]["evenements"]]
    assert "retour" in sortes and "reponse" in sortes and "sms" in sortes
    retour = next(e for e in t["jour"]["evenements"] if e["sorte"] == "retour")
    assert retour["prenom"] == "Sarah" and retour["euros"] == 45
    # La courbe s'arrête aujourd'hui, au bon montant.
    courbe = t["courbe"]
    assert courbe[t["index_aujourdhui"]]["euros"] == 45
    assert all(p["euros"] is None for p in courbe[t["index_aujourdhui"] + 1:])
    assert t["sms"]["relances"] == 2 and t["sms"]["utilises"] == 2

    # Un autre commerce ne voit rien.
    assert nouveau_commerce().get("/api/comptoir").json()["gain"] == 0


def test_trop_tard_ou_sans_sms_ne_compte_pas():
    salon = nouveau_commerce()
    code = code_de(salon)
    pose = prestation(salon, "Pose", 28, prix=6000)
    # Un client qui revient sans avoir reçu de SMS : passage normal, pas un retour grâce à Fidia.
    tel, _ = scanner(code, prenom="Jade", numero="0613570003", prestation_id=pose["id"], accord=True)
    reculer(code, "+33613570003", 3)
    scanner(code, telephone=tel, prestation_id=pose["id"])
    # Un client relancé qui revient 40 jours après le SMS : trop tard pour compter.
    tel_lea = relancer(salon, code, "Lea", "0613570004", pose)
    with SessionLocal() as db:
        for s in db.query(Sms).filter(Sms.commerce_id == id_commerce(code)):
            s.le = s.le - timedelta(days=40)
        db.commit()
    reculer(code, "+33613570004", 40)
    scanner(code, telephone=tel_lea, prestation_id=pose["id"])
    t = salon.get("/api/comptoir").json()
    assert t["gain"] == 0 and t["retours"] == []
    assert t["jour"]["passages"] == 2 and t["jour"]["grace_a_fidia"] == 0


def test_les_7_prochains_jours():
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel", 21)
    scanner(code, prenom="Nour", numero="0613570005", prestation_id=gel["id"], accord=True)
    reculer(code, "+33613570005", 18)  # relance prévue dans 3 jours (ou le lundi si c'est un dimanche)
    t = salon.get("/api/comptoir").json()
    prevus = [p for j in t["semaine"] for p in j["prenoms"]]
    assert prevus == ["Nour"]
    assert all(not j["prenoms"] for j in t["semaine"] if j["ferme"])
