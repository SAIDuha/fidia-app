"""La tournée des SMS, en mode simulation : rien ne part, tout est noté dans le journal."""
from datetime import datetime
from zoneinfo import ZoneInfo

from app import sms as moteur
from app.db import SessionLocal
from app.models import Client, Commerce, Sms

from test_scenarios import (code_de, creer_en_masse, id_commerce, importer, nouveau_commerce,
                            prestation, reculer, scanner, trouver)

PARIS = ZoneInfo("Europe/Paris")


def tournee(code: str, **options) -> dict:
    with SessionLocal() as db:
        commerce = db.get(Commerce, id_commerce(code))
        return moteur.tournee_commerce(commerce, db, forcer=True, **options)


def journal(code: str) -> list[Sms]:
    with SessionLocal() as db:
        return db.query(Sms).filter(Sms.commerce_id == id_commerce(code)).order_by(Sms.id).all()


def test_une_relance_le_bon_jour_et_une_seule_fois():
    salon = nouveau_commerce("Lina Ongles")
    code = code_de(salon)
    dix = prestation(salon, "Remplissage gel", 10)
    tel, _ = scanner(code, prenom="Sarah", numero="0611220001", prestation_id=dix["id"], accord=True)

    assert tournee(code)["envoyes"] == 0, "pas encore le moment"
    reculer(code, "+33611220001", 10)
    assert tournee(code)["envoyes"] == 1
    sms = journal(code)
    assert len(sms) == 1 and sms[0].statut == "simule" and sms[0].expediteur == "court"
    assert sms[0].texte.startswith("Lina Ongles : Bonjour Sarah, cela fait 10 jours depuis votre remplissage gel.")
    assert "Répondez OUI" in sms[0].texte and "STOP" in sms[0].texte
    assert sms[0].morceaux == 1

    # Pas de deuxième relance pour la même visite, même si on relance la tournée.
    assert tournee(code)["envoyes"] == 0

    # Elle revient, puis 10 jours passent : une nouvelle relance.
    scanner(code, telephone=tel, prestation_id=dix["id"])
    reculer(code, "+33611220001", 11)
    assert tournee(code)["envoyes"] == 1
    assert len(journal(code)) == 2


def test_jamais_sans_accord_ni_apres_stop():
    salon = nouveau_commerce()
    code = code_de(salon)
    dix = prestation(salon, "Coupe", 10)
    scanner(code, prenom="Muette", numero="0611220002", prestation_id=dix["id"], accord=False)
    scanner(code, prenom="Stop", numero="0611220003", prestation_id=dix["id"], accord=True)
    reculer(code, "+33611220002", 15)
    reculer(code, "+33611220003", 15)
    stop = trouver(salon, "stop")
    salon.put(f"/api/clients/{stop['id']}", json={"prenom": "Stop", "couper_sms": True})
    assert tournee(code)["envoyes"] == 0 and journal(code) == []


def test_le_message_d_accueil_part_une_fois_au_nom_du_commerce():
    salon = nouveau_commerce("Onglerie Sana")
    code = code_de(salon)
    lot = importer(salon, "Prénom;Portable\nSarah;0611220004\nInès;0711220005\n".encode())
    assert tournee(code)["envoyes"] == 0, "pas demandé : rien ne part"

    salon.post(f"/api/import/{lot['id']}/accueil")
    assert tournee(code)["envoyes"] == 2
    sms = journal(code)
    assert {s.sorte for s in sms} == {"accueil"} and {s.expediteur for s in sms} == {"nom"}
    assert "c'était un plaisir de vous accueillir chez Onglerie Sana" in sms[0].texte
    assert f"/c/{code}?j=" in sms[0].texte
    with SessionLocal() as db:
        assert all(c.accueil_envoye_le is not None
                   for c in db.query(Client).filter(Client.commerce_id == id_commerce(code)))
    assert tournee(code)["envoyes"] == 0, "jamais deux fois"

    # La fiche le dit maintenant : envoyé.
    sarah = trouver(salon, "sarah")
    assert salon.get(f"/api/clients/{sarah['id']}").json()["arrivee"]["accueil_envoye"] is True


def test_le_quota_du_mois(monkeypatch):
    monkeypatch.setattr(moteur, "SMS_QUOTA_MOIS", 2)
    salon = nouveau_commerce()
    code = code_de(salon)
    remplissage = prestation(salon, "Remplissage quota", 21)
    creer_en_masse(code, 4, remplissage["id"], il_y_a_jours=30)

    bilan = tournee(code)
    assert (bilan["envoyes"], bilan["quota"]) == (2, 2)
    bilan = tournee(code)
    assert (bilan["envoyes"], bilan["quota"]) == (0, 2)
    statuts = [s.statut for s in journal(code)]
    assert statuts.count("simule") == 2 and statuts.count("quota") == 2, "le blocage n'est noté qu'une fois"

    # Plus de SMS disponibles (achat d'un pack) : ceux bloqués repartent.
    monkeypatch.setattr(moteur, "SMS_QUOTA_MOIS", 10)
    assert tournee(code)["envoyes"] == 2


def test_les_heures_d_envoi():
    commerce = Commerce(sms_heure=10)
    lundi = lambda h, m=0: datetime(2026, 12, 14, h, m, tzinfo=PARIS)
    assert not moteur.peut_envoyer(commerce, lundi(9, 59))
    assert moteur.peut_envoyer(commerce, lundi(10))
    assert moteur.peut_envoyer(commerce, lundi(19, 59))
    assert not moteur.peut_envoyer(commerce, lundi(20))
    assert moteur.peut_envoyer(commerce, datetime(2026, 12, 19, 12, tzinfo=PARIS)), "samedi"
    assert not moteur.peut_envoyer(commerce, datetime(2026, 12, 20, 12, tzinfo=PARIS)), "dimanche"
    assert moteur.peut_envoyer(Commerce(sms_heure=8), lundi(8, 30))
    # Le dimanche, la prochaine tournée est lundi à l'heure choisie.
    prochaine = moteur.prochaine_tournee(commerce, datetime(2026, 12, 20, 12, tzinfo=PARIS))
    assert (prochaine.weekday(), prochaine.hour) == (0, 10)
    # Le lundi à 21 h : mardi 10 h.
    prochaine = moteur.prochaine_tournee(commerce, lundi(21))
    assert (prochaine.weekday(), prochaine.hour) == (1, 10)


def test_hors_horaires_rien_ne_part():
    salon = nouveau_commerce()
    code = code_de(salon)
    dix = prestation(salon, "Soin", 10)
    scanner(code, prenom="Lea", numero="0611220006", prestation_id=dix["id"], accord=True)
    reculer(code, "+33611220006", 12)
    with SessionLocal() as db:
        commerce = db.get(Commerce, id_commerce(code))
        dimanche = datetime(2026, 12, 20, 12, tzinfo=PARIS)
        assert moteur.tournee_commerce(commerce, db, dimanche)["hors_horaires"] is True
    assert journal(code) == []


def test_compter_les_sms():
    assert moteur.morceaux("a" * 160) == 1
    assert moteur.morceaux("a" * 161) == 2
    assert moteur.morceaux("é" * 160) == 1, "é tient dans un SMS simple"
    assert moteur.morceaux("€" * 80) == 1 and moteur.morceaux("€" * 81) == 2, "€ compte double"
    assert moteur.morceaux("ok \U0001F600") == 1 and moteur.morceaux("a" * 71 + "\U0001F600") == 2
    assert moteur.sans_accents_rares("Ça fête") == "Ça fete"
    assert moteur.texte_duree(21) == "3 semaines" and moteur.texte_duree(30) == "1 mois" and moteur.texte_duree(1) == "1 jour"


def test_l_ecran_messages():
    salon = nouveau_commerce("Barber Ali")
    code = code_de(salon)
    coupe = prestation(salon, "Coupe", 14)
    scanner(code, prenom="Yanis", numero="0611220007", prestation_id=coupe["id"], accord=True)
    reculer(code, "+33611220007", 14)

    vue = salon.get("/api/sms").json()
    assert vue["mode"] == "simulation" and vue["quota"] == 300 and vue["utilises"] == 0 and vue["heure"] == 10
    assert vue["prevus"]["total"] == 1 and vue["prevus"]["liste"][0]["prenom"] == "Yanis"
    assert vue["journal"]["total"] == 0

    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    vue = salon.get("/api/sms").json()
    assert vue["prevus"]["total"] == 0 and vue["utilises"] == 1
    ligne = vue["journal"]["sms"][0]
    assert ligne["prenom"] == "Yanis" and ligne["statut"] == "simule" and ligne["telephone"] == "06 11 22 00 07"
    assert ligne["texte"].startswith("Barber Ali : Bonjour Yanis, cela fait 2 semaines depuis votre coupe.")

    assert salon.put("/api/sms/reglages", json={"heure": 7}).status_code == 422
    assert salon.put("/api/sms/reglages", json={"heure": 9}).json()["heure"] == 9
    assert salon.get("/api/sms").json()["heure"] == 9

    autre = nouveau_commerce("Autre")
    assert autre.get("/api/sms").json()["journal"]["total"] == 0
    assert telephone_ferme().get("/api/sms").status_code == 401


def telephone_ferme():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


def test_la_semaine_passee_et_a_venir():
    from datetime import date, timedelta
    salon = nouveau_commerce("Studio Nour")
    code = code_de(salon)
    trois = prestation(salon, "Remplissage", 21)
    scanner(code, prenom="Lea", numero="0611220008", prestation_id=trois["id"], accord=True)  # relance dans 21 jours
    scanner(code, prenom="Ines", numero="0611220009", prestation_id=trois["id"], accord=True)
    reculer(code, "+33611220009", 21)  # relance due : partira à la prochaine tournée
    salon.post("/api/sms/tournee")

    def tous(vue):
        return [(j["date"], x["prenom"], x["etat"]) for j in vue["jours"] for x in j["sms"]]

    vue = salon.get("/api/sms/semaine").json()
    lundi = date.fromisoformat(vue["debut"])
    assert lundi.weekday() == 0 and len(vue["jours"]) == 6 and vue["debut"] == vue["cette_semaine"]
    with SessionLocal() as db:
        commerce = db.get(Commerce, id_commerce(code))
        jour_lea = moteur.jour_d_envoi(date.today() + timedelta(days=21), commerce)
    # Inès : partie aujourd'hui (simulée), visible cette semaine si on n'est pas dimanche.
    if date.today().weekday() < 6:
        assert (date.today().isoformat(), "Ines", "Simulé") in tous(vue)

    # Léa : prévue dans 3 semaines, sur le bon jour.
    vue = salon.get(f"/api/sms/semaine?debut={jour_lea.isoformat()}").json()
    assert (jour_lea.isoformat(), "Lea", "Prévu") in tous(vue)
    lea = next(x for j in vue["jours"] for x in j["sms"] if x["prenom"] == "Lea")
    assert lea["prestation"] == "Remplissage" and lea["texte"].startswith("Studio Nour : Bonjour Lea, cela fait 3 semaines")

    # On ne remonte pas avant l'inscription, on ne va pas à plus d'un an.
    avant = salon.get("/api/sms/semaine?debut=2020-01-06").json()
    assert avant["debut"] == avant["depuis"]
    loin = salon.get("/api/sms/semaine?debut=2035-01-01").json()
    assert loin["debut"] == loin["jusqu_a"] and all(j["sms"] == [] for j in loin["jours"])
    # Un autre commerce ne voit rien.
    assert all(j["sms"] == [] for j in nouveau_commerce().get(f"/api/sms/semaine?debut={jour_lea}").json()["jours"])


def test_l_heure_annoncee_est_celle_du_vrai_depart():
    """Le serveur passe toutes les 10 minutes, calé sur l'horloge : l'écran annonce l'heure exacte."""
    from datetime import datetime
    from app import sms as moteur
    from app.models import Commerce
    salon = Commerce(nom="X", metier="barbier", sms_heure=8, jours_fermes="")

    def a(h, m, s=0):
        return datetime(2026, 12, 22, h, m, s, tzinfo=moteur.PARIS)

    jour = a(0, 0).date()
    assert moteur.heure_de_depart(salon, jour, a(15, 17)) == "15:20"
    assert moteur.heure_de_depart(salon, jour, a(15, 20)) == "15:30", "le passage de 15 h 20 vient de commencer"
    assert moteur.heure_de_depart(salon, jour, a(7, 12)) == "08:00", "pas avant l'heure du commerçant"
    assert moteur.heure_de_depart(salon, a(0, 0).date().replace(day=23), a(15, 17)) == "08:00"
    # Après le dernier passage (19 h 50), ça part le lendemain matin, pas à 20 h.
    assert moteur.prochaine_tournee(salon, a(19, 45)).day == 22
    assert moteur.prochaine_tournee(salon, a(19, 55)) == datetime(2026, 12, 23, 8, 0, tzinfo=moteur.PARIS)
