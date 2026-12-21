"""Les e-mails de Fidia : bienvenue, mot de passe, bilan du lundi, réponses, SMS presque finis, affiche."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app import courriel
from app.db import SessionLocal
from app.mails import tournee_mails
from app.main import app
from app.models import Client, Commerce, Reponse, Sms, Visite, maintenant

from test_scenarios import code_de, id_commerce, nouveau_commerce, prestation

PARIS = ZoneInfo("Europe/Paris")
NUMEROS = iter(range(10**6))


def mails_pour(email: str) -> list:
    return [m for m in courriel.ENVOYES if m["To"] == email]


def html_de(message) -> str:
    return message.get_body(preferencelist=("html",)).get_content()


def texte_de(message) -> str:
    return message.get_body(preferencelist=("plain",)).get_content()


def email_de(salon) -> str:
    return salon.get("/api/moi").json()["email"]


def test_bienvenue_a_l_inscription():
    salon = nouveau_commerce("Studio Nour")
    recus = mails_pour(email_de(salon))
    assert [m["Subject"].split(" ", 1)[1] for m in recus[:1]] == ["est votre code Fidia"], "d'abord le code"
    assert len(recus) == 2, "puis le bienvenue, une fois l'e-mail confirmé"
    m = recus[1]
    assert m["Subject"] == "Bienvenue sur Fidia, Studio Nour"
    assert "logo-mail.png" in html_de(m) and "Posez votre affiche" in html_de(m)
    assert "Studio Nour" in texte_de(m), "la version texte existe aussi"


def test_mot_de_passe_change_apres_le_lien():
    import re
    salon = nouveau_commerce("Barber Ilyes")
    email = email_de(salon)
    TestClient(app).post("/api/auth/oubli", json={"email": email})
    lien = mails_pour(email)[-1]
    assert lien["Subject"] == "Votre nouveau mot de passe Fidia" and "Choisir mon mot de passe" in html_de(lien)
    jeton = re.search(r"nouveau=([\w-]+)", texte_de(lien)).group(1)
    assert TestClient(app).post("/api/auth/nouveau-mot-de-passe",
                                json={"jeton": jeton, "mot_de_passe": "unautremotdepasse"}).status_code == 200
    change = mails_pour(email)[-1]
    assert change["Subject"] == "Votre mot de passe Fidia a été changé"
    assert "/connexion?oubli=1" in html_de(change)


def ajouter_reponse(commerce_id: int, texte: str, sorte: str = "autre", il_y_a: timedelta = timedelta(minutes=5),
                    prenom: str | None = None) -> None:
    with SessionLocal() as db:
        client_id = None
        if prenom:
            c = Client(commerce_id=commerce_id, prenom=prenom, telephone=f"+33698{next(NUMEROS):06d}")
            db.add(c)
            db.flush()
            client_id = c.id
        db.add(Reponse(commerce_id=commerce_id, client_id=client_id, telephone="+33612345678", texte=texte,
                       sorte=sorte, recue_le=maintenant() - il_y_a))
        db.commit()


def test_reponses_regroupees_et_pas_plus_d_un_mail_toutes_les_2_heures():
    salon = nouveau_commerce("Onglerie Rose")
    email = email_de(salon)
    cid = id_commerce(code_de(salon))
    ajouter_reponse(cid, "Oui jeudi si possible", prenom="Sarah")
    ajouter_reponse(cid, "Je passe samedi", prenom="Ines")
    ajouter_reponse(cid, "STOP", sorte="stop")
    ajouter_reponse(cid, "Une vieille réponse", il_y_a=timedelta(days=3))
    moment = maintenant()
    with SessionLocal() as db:
        assert tournee_mails(db, moment, cid)["reponses"] == 1
    m = mails_pour(email)[-1]
    assert m["Subject"] == "2 clients ont répondu à vos SMS"
    assert "Sarah" in html_de(m) and "Je passe samedi" in html_de(m)
    assert "STOP" not in texte_de(m) and "vieille" not in texte_de(m)

    # Une nouvelle réponse 1 h plus tard : pas de mail tout de suite…
    ajouter_reponse(cid, "Merci beaucoup !", prenom="Nora")
    with SessionLocal() as db:
        assert tournee_mails(db, moment + timedelta(hours=1), cid)["reponses"] == 0
        # … mais 2 heures après le premier, oui : et seulement la nouvelle.
        assert tournee_mails(db, moment + timedelta(hours=2, minutes=1), cid)["reponses"] == 1
    m = mails_pour(email)[-1]
    assert m["Subject"] == "Nora a répondu à votre SMS" and "Merci beaucoup" in texte_de(m)
    with SessionLocal() as db:
        assert tournee_mails(db, moment + timedelta(hours=5), cid)["reponses"] == 0, "rien de nouveau"


def test_sms_presque_finis_une_fois_par_mois():
    salon = nouveau_commerce("Garage Sud", "garage")
    email = email_de(salon)
    cid = id_commerce(code_de(salon))
    moment = maintenant()
    with SessionLocal() as db:
        for i in range(269):
            db.add(Sms(commerce_id=cid, sorte="relance", texte="x", expediteur="court", telephone="+33711119999",
                       morceaux=1, statut="envoye", le=moment - timedelta(minutes=1)))
        db.commit()
        assert tournee_mails(db, moment, cid)["sms"] == 0, "269 sur 300 : pas encore 90 %"
        db.add(Sms(commerce_id=cid, sorte="relance", texte="x", expediteur="court", telephone="+33711119999",
                   morceaux=1, statut="envoye", le=moment - timedelta(minutes=1)))
        db.commit()
        assert tournee_mails(db, moment, cid)["sms"] == 1
        assert tournee_mails(db, moment, cid)["sms"] == 0, "une seule fois par mois"
    m = mails_pour(email)[-1]
    assert m["Subject"] == "Plus que 30 SMS ce mois-ci" and "270 SMS envoyés sur 300" in texte_de(m)


def vieillir(cid: int, jours: int) -> None:
    with SessionLocal() as db:
        c = db.get(Commerce, cid)
        c.cree_le = maintenant() - timedelta(days=jours)
        db.commit()


def a_midi(jours: int = 0) -> datetime:
    jour = (maintenant().astimezone(PARIS) + timedelta(days=jours)).date()
    return datetime.combine(jour, time(12), PARIS)


def test_affiche_jamais_scannee_apres_3_jours():
    salon = nouveau_commerce("Belle Peau", "institut")
    email = email_de(salon)
    cid = id_commerce(code_de(salon))
    with SessionLocal() as db:
        assert tournee_mails(db, a_midi(), cid)["affiches"] == 0, "trop tôt"
    vieillir(cid, 4)
    with SessionLocal() as db:
        assert tournee_mails(db, a_midi(), cid)["affiches"] == 1
        assert tournee_mails(db, a_midi(), cid)["affiches"] == 0, "une seule fois"
    assert mails_pour(email)[-1]["Subject"] == "Votre affiche Fidia vous attend"

    # Déjà scannée : pas de mail. Et un vieux compte n'en reçoit jamais.
    autre = nouveau_commerce("Pattes et Poils", "toiletteur")
    code = code_de(autre)
    TestClient(app).post(f"/api/c/{code}/visite", json={"prenom": "Lou", "telephone": "0698765432", "accord_sms": True})
    vieillir(id_commerce(code), 4)
    vieux = nouveau_commerce("Optique Vue", "opticien")
    vieillir(id_commerce(code_de(vieux)), 40)
    with SessionLocal() as db:
        assert tournee_mails(db, a_midi(), id_commerce(code))["affiches"] == 0
        assert tournee_mails(db, a_midi(), id_commerce(code_de(vieux)))["affiches"] == 0


def lundi_9h() -> datetime:
    ici = maintenant().astimezone(PARIS)
    lundi = ici.date() - timedelta(days=ici.weekday())
    return datetime.combine(lundi, time(9), PARIS)


def semaine_avec_retours(salon, retours: int) -> int:
    """La semaine dernière : des relances le mardi, et `retours` clients revenus le jeudi."""
    cid = id_commerce(code_de(salon))
    gel = prestation(salon, "Gel bilan", 21, prix=4500)
    lundi = lundi_9h()
    mardi, jeudi = lundi - timedelta(days=6), lundi - timedelta(days=4)
    with SessionLocal() as db:
        db.get(Commerce, cid).cree_le = lundi - timedelta(days=30)
        for i in range(3):
            c = Client(commerce_id=cid, prenom=f"Cliente{i}", telephone=f"+3369900{cid % 1000:03d}{i:02d}", accord_sms=True)
            db.add(c)
            db.flush()
            db.add(Visite(client_id=c.id, commerce_id=cid, prestation_id=gel["id"], prestation_nom="Gel bilan",
                          le=mardi - timedelta(days=25)))
            db.add(Sms(commerce_id=cid, client_id=c.id, sorte="relance", texte="x", expediteur="court",
                       telephone=c.telephone, morceaux=1, statut="envoye", le=mardi))
            if i < retours:
                db.add(Visite(client_id=c.id, commerce_id=cid, prestation_id=gel["id"], prestation_nom="Gel bilan", le=jeudi))
        db.commit()
    return cid


def test_bilan_seulement_quand_la_semaine_est_bonne():
    bonne = nouveau_commerce("Barbeur Bilan", "barbier")
    cid = semaine_avec_retours(bonne, 2)
    with SessionLocal() as db:
        assert tournee_mails(db, lundi_9h() - timedelta(hours=2), cid)["bilans"] == 0, "pas avant 8 h"
        assert tournee_mails(db, lundi_9h(), cid)["bilans"] == 1
        assert tournee_mails(db, lundi_9h() + timedelta(hours=3), cid)["bilans"] == 0, "une fois par semaine"
    m = mails_pour(email_de(bonne))[-1]
    assert m["Subject"] == "Votre semaine Fidia : 2 clients revenus"
    assert "90 €" in html_de(m) and "2 clients" in texte_de(m)

    mauvaise = nouveau_commerce("Barbeur Calme", "barbier")
    cid2 = semaine_avec_retours(mauvaise, 0)
    with SessionLocal() as db:
        assert tournee_mails(db, lundi_9h(), cid2)["bilans"] == 0
    assert not any("semaine" in m["Subject"] for m in mails_pour(email_de(mauvaise)))

    # Désactivé dans Mon commerce : rien.
    coupee = nouveau_commerce("Barbeur Muet", "barbier")
    moi = coupee.get("/api/moi").json()
    assert coupee.put("/api/moi", json={"nom": moi["nom"], "ville": moi["ville"], "lien_avis_google": "",
                                        "bilan_mail": False}).json()["bilan_mail"] is False
    cid3 = semaine_avec_retours(coupee, 3)
    with SessionLocal() as db:
        assert tournee_mails(db, lundi_9h(), cid3)["bilans"] == 0
