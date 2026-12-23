"""Ce qui rend Fidia fiable : jamais deux fois le même SMS, une panne ne bloque pas le reste, sauvegarde, alertes,
et un commerce ne voit jamais les données d'un autre."""
import threading
from datetime import datetime, timedelta, timezone

import pytest
import requests
from aide import inscrire
from fastapi.testclient import TestClient
from ovh.exceptions import HTTPError
from sqlalchemy import create_engine, delete, func, select

from app import config, courriel, sauvegarde, sms as moteur, veille
from app.db import SessionLocal, engine, seul_a_tourner
from app.main import app, tournee_une_fois
from app.models import Client, Commerce, RendezVous, Repere, Reponse, Sms, Visite
from app.ovh import peut_etre_parti, relever_reponses

POSTGRES = engine.dialect.name == "postgresql"
MIDI = datetime(2026, 12, 8, 11, 0, tzinfo=timezone.utc)  # un mardi, midi à Paris
_n = {"tel": 0, "mail": 0}


@pytest.fixture(autouse=True)
def table_rase():
    """Chaque test part d'une base sans client dû ailleurs, et sans alerte déjà envoyée."""
    with SessionLocal() as db:
        db.execute(delete(Repere))
        for table in (Reponse, Sms, RendezVous, Visite, Client):  # SQLite ne vide pas tout seul ce qui en dépend
            db.execute(delete(table))
        db.commit()
    courriel.ENVOYES.clear()


def tel() -> str:
    _n["tel"] += 1
    return f"+3369{_n['tel']:07d}"


def salon(client) -> int:
    return client.get("/api/moi").json()["id"]


def client_du(commerce_id: int, prenom="Sarah", telephone=None, accord=True) -> int:
    """Un client venu il y a 60 jours : sa relance est due."""
    with SessionLocal() as db:
        c = Client(commerce_id=commerce_id, prenom=prenom, telephone=telephone or tel(), accord_sms=accord, origine="affiche")
        db.add(c)
        db.flush()
        p = next(p for p in db.get(Commerce, commerce_id).prestations if 0 < p.rythme_jours < 60)
        db.add(Visite(client_id=c.id, commerce_id=commerce_id, prestation_id=p.id, prestation_nom=p.nom, le=MIDI - timedelta(days=60)))
        db.commit()
        return c.id


class Poste(moteur.Envoyeur):
    mode = "ovh"

    def __init__(self, reponse=(True, "")):
        self.partis, self.reponse = [], reponse

    def envoyer(self, telephone, texte, expediteur, nom):
        self.partis.append(telephone)
        return self.reponse(telephone) if callable(self.reponse) else self.reponse


def tourner(poste, moment=MIDI):
    with SessionLocal() as db:
        return moteur.tournee(db, moment, poste)


def statuts():
    with SessionLocal() as db:
        return [(s.statut, s.cle is not None) for s in db.scalars(select(Sms).where(Sms.client_id.is_not(None)).order_by(Sms.id))]


# ---------- Les SMS ----------

def test_le_sms_est_reserve_avant_de_partir(connecte):
    """Si le serveur s'arrête pendant l'envoi, le client ne reçoit pas deux fois le SMS."""
    client_du(salon(connecte))

    class Coupure(BaseException):
        pass

    def coupe(_):
        raise Coupure

    with pytest.raises(Coupure):
        tourner(Poste(coupe))
    assert statuts() == [("encours", True)]
    poste = Poste()
    tourner(poste, MIDI + timedelta(minutes=20))
    assert poste.partis == []
    with SessionLocal() as db:
        s = db.scalars(select(Sms).where(Sms.client_id.is_not(None))).one()
        assert s.statut == "echec" and "arrêté pendant l'envoi" in s.erreur


def test_un_commerce_qui_plante_ne_bloque_pas_les_autres(connecte):
    premier = salon(connecte)
    client_du(premier)
    autre = TestClient(app)
    inscrire(autre, {"email": "apres@test.fr", "mot_de_passe": "motdepasse", "nom": "Après", "metier": "barbier"})
    bon = tel()
    client_du(salon(autre), telephone=bon)
    vrai = moteur.a_relancer

    def capricieux(commerce, *a, **k):
        if commerce.id == premier:
            raise ValueError("donnée abîmée")
        return vrai(commerce, *a, **k)

    moteur.a_relancer = capricieux
    try:
        poste = Poste()
        bilan = tourner(poste)
    finally:
        moteur.a_relancer = vrai
    assert poste.partis == [bon] and bilan["plantes"] == 1


def test_panne_on_arrete_vite_puis_on_reessaie_sans_doublon(connecte):
    for _ in range(5):
        client_du(salon(connecte))
    poste = Poste((False, "Not enough credits"))
    tourner(poste)
    assert len(poste.partis) == 3, "trois refus de suite : inutile d'essayer les autres"
    poste = Poste((False, "Not enough credits"))
    tourner(poste, MIDI + timedelta(minutes=10))
    assert len(poste.partis) == 2, "les trois premiers attendent une heure"
    poste = Poste()
    tourner(poste, MIDI + timedelta(minutes=90))
    assert len(poste.partis) == 5
    assert statuts() == [("envoye", True)] * 5, "les essais ratés ne restent pas à l'écran"


def test_numero_refuse_trois_fois_on_arrete(connecte):
    client_du(salon(connecte))
    poste = Poste((False, "Numéro refusé par OVH"))
    for jour in range(3):
        tourner(poste, MIDI + timedelta(days=jour))
    tourner(poste, MIDI + timedelta(days=3))
    assert len(poste.partis) == 3


def test_reponse_perdue_on_ne_renvoie_pas(connecte):
    client_du(salon(connecte))
    tourner(Poste((False, "Réponse non reçue d'OVH : délai")))
    poste = Poste()
    tourner(poste, MIDI + timedelta(hours=3))
    assert poste.partis == [] and statuts() == [("echec", True)]


def test_reconnaitre_un_sms_peut_etre_parti():
    delai = requests.exceptions.ReadTimeout("Read timed out")
    assert peut_etre_parti(HTTPError("Low HTTP request failed error", delai))
    assert not peut_etre_parti(HTTPError("x", requests.exceptions.ConnectTimeout("connect")))
    assert not peut_etre_parti(HTTPError("x", requests.exceptions.ConnectionError("NewConnectionError: refused")))
    assert not peut_etre_parti(RuntimeError("Not enough credits"))


def test_stop_recu_pendant_la_tournee(connecte):
    """Il répond STOP pendant qu'on écrit aux autres : son SMS ne part pas."""
    commerce = salon(connecte)
    ids = [client_du(commerce) for _ in range(2)]

    def stop(_):
        with SessionLocal() as db:
            for i in ids:
                db.get(Client, i).stop = True
            db.commit()
        return True, ""

    poste = Poste(stop)
    tourner(poste)
    assert len(poste.partis) == 1


class OvhRecu:
    def __init__(self, recus, efface=True):
        self.recus, self.efface = recus, efface

    def get(self, chemin):
        if chemin == "/sms":
            return ["sms-test-1"]
        if chemin.endswith("/incoming"):
            return list(self.recus)
        r = self.recus[int(chemin.rsplit("/", 1)[1])]
        if isinstance(r, Exception):
            raise r
        return r

    def post(self, chemin, **corps):
        return {"invalidReceivers": []}

    def delete(self, chemin):
        if not self.efface:
            raise RuntimeError("OVH en panne")
        self.recus.pop(int(chemin.rsplit("/", 1)[1]), None)


def test_reponse_jamais_rangee_deux_fois_meme_apres_redemarrage(connecte):
    numero = tel()
    client_du(salon(connecte), telephone=numero)
    tourner(Poste())
    recu = {"sender": numero, "message": "Oui", "creationDatetime": (MIDI + timedelta(minutes=5)).isoformat()}
    ovh = OvhRecu({6: ValueError("illisible"), 7: recu}, efface=False)
    for _ in range(2):  # « vues » vide à chaque fois : comme après un redémarrage
        with SessionLocal() as db:
            relever_reponses(db, ovh, vues={})
    with SessionLocal() as db:
        assert db.scalar(select(func.count(Reponse.id)).where(Reponse.telephone == numero)) == 1


# ---------- Deux choses en même temps (vrai Postgres seulement) ----------

@pytest.mark.skipif(not POSTGRES, reason="SQLite ne sait pas faire deux choses à la fois")
def test_deux_tournees_en_meme_temps_un_seul_sms(connecte):
    for _ in range(12):
        client_du(salon(connecte))
    poste, depart = Poste(), threading.Barrier(2)

    def une():
        depart.wait()
        tourner(poste)

    fils = [threading.Thread(target=une) for _ in range(2)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert len(poste.partis) == 12 == len(set(poste.partis))


@pytest.mark.skipif(not POSTGRES, reason="SQLite ne sait pas faire deux choses à la fois")
def test_une_seule_personne_prend_l_heure(connecte):
    commerce = salon(connecte)
    clients = [client_du(commerce) for _ in range(6)]
    jour = datetime.now(moteur.PARIS).date() + timedelta(days=7)
    while moteur.jour_sans_sms(jour):
        jour += timedelta(days=1)
    codes, depart = [], threading.Barrier(6)

    def un(client_id):
        depart.wait()
        codes.append(connecte.post("/api/agenda", json={"client_id": client_id, "jour": jour.isoformat(), "heure": "10:00", "duree": 60}).status_code)

    fils = [threading.Thread(target=un, args=(c,)) for c in clients]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert sorted(codes) == [201] + [409] * 5
    with SessionLocal() as db:
        assert db.scalar(select(func.count(RendezVous.id)).where(RendezVous.commerce_id == commerce)) == 1


@pytest.mark.skipif(not POSTGRES, reason="verrou de Postgres")
def test_un_seul_serveur_fait_la_tournee():
    with seul_a_tourner() as a:
        with seul_a_tourner() as b:
            assert a and not b
    with seul_a_tourner() as c:
        assert c


# ---------- Sauvegarde ----------

CLE = "une longue phrase de test pour les sauvegardes"


def test_sauvegarde_puis_restauration_a_l_identique(connecte, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SAUVEGARDE_CLE", CLE)
    commerce = salon(connecte)
    numero = tel()
    client_du(commerce, "Éloïse", telephone=numero)
    with SessionLocal() as db:
        db.get(Commerce, commerce).logo_donnees = b"\x89PNG\x00\xff"
        db.commit()
    fichier, nombres = sauvegarde.fabriquer()
    assert numero.encode() not in fichier and "Éloïse".encode() not in fichier

    if POSTGRES:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as cx:
            cx.exec_driver_sql("DROP DATABASE IF EXISTS fidia_test_retour")
            cx.exec_driver_sql("CREATE DATABASE fidia_test_retour")
        cible = create_engine(engine.url.set(database="fidia_test_retour"))
    else:
        cible = create_engine(f"sqlite:///{tmp_path / 'retour.db'}")
    faits = sauvegarde.remettre(fichier, cible)
    assert {t: n for t, n in faits.items() if n and t != "reperes"} == {t: n for t, n in nombres.items() if n and t != "reperes"}
    with cible.connect() as cx:
        c = cx.execute(select(Client.prenom, Client.telephone, Client.commerce_id).where(Client.telephone == numero)).one()
        assert tuple(c) == ("Éloïse", numero, commerce)
        assert cx.scalar(select(Commerce.logo_donnees).where(Commerce.id == commerce)) == b"\x89PNG\x00\xff"
    with cible.begin() as cx:  # on peut continuer à travailler dedans : les numéros ne se marchent pas dessus
        cx.execute(Client.__table__.insert().values(commerce_id=commerce, prenom="Neuve", telephone=tel(), jeton="neuf"))
    with pytest.raises(sauvegarde.SauvegardeImpossible, match="contient déjà"):
        sauvegarde.remettre(fichier, cible)
    cible.dispose()


def test_mauvaise_cle_ou_fichier_abime(connecte):
    fichier, _ = sauvegarde.fabriquer(CLE)
    with pytest.raises(sauvegarde.SauvegardeImpossible):
        sauvegarde.ouvrir(fichier, "une autre phrase assez longue")
    with pytest.raises(sauvegarde.SauvegardeImpossible):
        sauvegarde.ouvrir(fichier[:-9] + b"xxxxxxxxx", CLE)


def test_une_sauvegarde_par_nuit(connecte, monkeypatch):
    monkeypatch.setattr(config, "SAUVEGARDE_CLE", CLE)
    nuit = datetime(2026, 12, 9, 2, 30, tzinfo=timezone.utc)  # 3 h 30 à Paris
    assert not sauvegarde.chaque_nuit(nuit - timedelta(hours=1))
    assert sauvegarde.chaque_nuit(nuit)
    assert not sauvegarde.chaque_nuit(nuit + timedelta(hours=5))
    assert sauvegarde.chaque_nuit(nuit + timedelta(days=1))
    mail = courriel.ENVOYES[-1]
    piece = next(mail.iter_attachments())
    assert mail["To"] == config.CONTACT_EMAIL and piece.get_filename() == "fidia-2026-12-10.sauvegarde"
    assert "clients" in sauvegarde.ouvrir(piece.get_payload(decode=True), CLE)["tables"]


def test_sauvegarde_ratee_on_previent(connecte, monkeypatch):
    monkeypatch.setattr(config, "SAUVEGARDE_CLE", "trop court")
    courriel.ENVOYES.clear()
    assert not sauvegarde.chaque_nuit(MIDI) and not sauvegarde.chaque_nuit(MIDI)
    assert [m["Subject"] for m in courriel.ENVOYES] == ["Alerte Fidia : la sauvegarde de cette nuit a raté"]


# ---------- Alertes ----------

def test_alerte_credits_bas_une_fois_par_jour():
    class Ovh:
        def get(self, chemin):
            return ["x"] if chemin == "/sms" else {"creditsLeft": 12}
    for _ in range(3):
        veille.regarder_credits(Ovh())
    assert [m["Subject"] for m in courriel.ENVOYES] == ["Alerte Fidia : plus que 12 crédits SMS"]


def test_alerte_si_les_sms_ne_partent_pas():
    veille.bilan_tournee({"echecs": 3, "erreur": "Not enough credits"})
    assert "des SMS ne partent pas" in courriel.ENVOYES[-1]["Subject"]


def test_page_qui_plante_message_propre_et_alerte_sans_donnee_client(connecte, monkeypatch):
    from app.routers import agenda

    def casse(*_):
        raise ValueError("Sarah 0612345678")
    monkeypatch.setattr(agenda, "aujourd_hui_paris", casse)
    r = TestClient(app, raise_server_exceptions=False, cookies=connecte.cookies).get("/api/agenda")
    assert r.status_code == 500 and "équipe Fidia est prévenue" in r.json()["detail"]
    texte = courriel.ENVOYES[-1].get_body(("plain",)).get_content()
    assert "/api/agenda" in texte and "ValueError" in texte and "Sarah" not in texte and "0612345678" not in texte


def test_etat_pour_la_surveillance(client, monkeypatch):
    assert client.get("/api/etat").status_code == 200 and client.head("/api/etat").status_code == 200
    monkeypatch.setattr(config, "SMS_TOURNEE_MINUTES", 10)
    monkeypatch.setitem(veille._passage, "tournee", veille.time.monotonic() - 3600)
    assert client.get("/api/etat").status_code == 503


def test_la_tournee_complete_passe_meme_si_les_envois_plantent(monkeypatch):
    def casse(*_):
        raise RuntimeError("panne")
    faits = []
    monkeypatch.setattr(moteur, "tournee", casse)
    monkeypatch.setattr("app.mails.tournee_mails", lambda db: faits.append("mails") or {})
    monkeypatch.setattr("app.menage.oublier_anciens", lambda db: faits.append("menage") or 0)
    tournee_une_fois()
    assert faits == ["mails", "menage"]


# ---------- Sécurité ----------

def test_changer_le_mot_de_passe_deconnecte_les_autres_appareils(connecte):
    email = connecte.get("/api/moi").json()["email"]
    vole = TestClient(app, cookies=connecte.cookies)
    assert vole.get("/api/moi").status_code == 200
    connecte.post("/api/auth/oubli", json={"email": email})
    import re
    jeton = re.search(r"nouveau=([\w-]+)", courriel.ENVOYES[-1].get_body(("plain",)).get_content()).group(1)
    assert connecte.post("/api/auth/nouveau-mot-de-passe", json={"jeton": jeton, "mot_de_passe": "nouveaumotdepasse"}).status_code == 200
    assert vole.get("/api/moi").status_code == 401
    assert connecte.get("/api/moi").status_code == 200


def test_un_commerce_ne_touche_jamais_aux_donnees_d_un_autre(connecte):
    commerce = salon(connecte)
    cid = client_du(commerce, "Secrète")
    tourner(Poste())
    with SessionLocal() as db:
        rdv = RendezVous(commerce_id=commerce, client_id=cid, debut=MIDI, duree=60, prestation_nom="")
        rep = Reponse(commerce_id=commerce, client_id=cid, telephone="+33600000000", texte="Oui", sorte="oui")
        db.add_all([rdv, rep])
        db.commit()
        rid, pid = rdv.id, rep.id
    presta = connecte.get("/api/moi").json()["prestations"][0]
    ferme = connecte.post("/api/fermetures", json={"debut": "2027-08-01", "fin": "2027-08-10", "motif": "Congés"})
    assert ferme.status_code == 201, ferme.text
    with SessionLocal() as db:
        from app.models import Fermeture
        fid = db.scalar(select(Fermeture.id).where(Fermeture.commerce_id == commerce))

    voleur = TestClient(app)
    inscrire(voleur, {"email": f"voleur{_n['tel']}@test.fr", "mot_de_passe": "motdepasse", "nom": "Voleur", "metier": "barbier"})
    corps_rdv = {"jour": "2027-03-02", "heure": "10:00", "duree": 60}
    essais = [
        ("GET", f"/api/clients/{cid}", None), ("PUT", f"/api/clients/{cid}", {"prenom": "Pris"}),
        ("DELETE", f"/api/clients/{cid}", None), ("POST", f"/api/clients/{cid}/visites", {}),
        ("PUT", f"/api/agenda/{rid}", corps_rdv), ("POST", f"/api/agenda/{rid}/venu", None),
        ("POST", f"/api/agenda/{rid}/absent", None), ("DELETE", f"/api/agenda/{rid}", None),
        ("POST", "/api/agenda", {**corps_rdv, "client_id": cid}),
        ("POST", f"/api/reponses/{pid}/traitee", {}), ("DELETE", f"/api/prestations/{presta['id']}", None),
        ("PUT", f"/api/prestations/{presta['id']}", {"nom": "Pris", "prix_centimes": 1, "rythme_jours": 1, "categorie": ""}),
        ("DELETE", f"/api/fermetures/{fid}", None),
    ]
    for methode, adresse, corps in essais:
        r = voleur.request(methode, adresse, json=corps)
        assert r.status_code == 404, f"{methode} {adresse} : {r.status_code} {r.text}"
    for adresse in ("/api/clients/vue", "/api/clients/liste?colonne=aujourdhui", "/api/comptoir", "/api/sms", "/api/sms/semaine", "/api/reponses"):
        r = voleur.get(adresse)
        assert r.status_code == 200 and "Secrète" not in r.text, adresse


def test_sans_connexion_aucune_page_privee():
    """Toute adresse de l'API qui n'est pas volontairement publique demande d'être connecté."""
    publiques = ("/api/auth/", "/api/c/", "/api/r/", "/api/sante", "/api/etat", "/api/diagnostic", "/api/metiers", "/api/demandes-metier", "/api/sms/entrant", "/api/docs")
    inconnu, vues = TestClient(app), 0
    for chemin, methodes in app.openapi()["paths"].items():
        if not chemin.startswith("/api/") or chemin.startswith(publiques):
            continue
        for methode in methodes:
            adresse = re_chiffres(chemin)
            r = inconnu.request(methode.upper(), adresse, json={})
            assert r.status_code == 401, f"{methode} {chemin} : {r.status_code}"
            vues += 1
    assert vues > 30


def re_chiffres(chemin: str) -> str:
    import re
    return re.sub(r"\{\w+\}", "1", chemin)


def test_envoi_enorme_refuse_et_consignes_de_securite(client):
    r = client.post("/api/auth/connexion", content=b"x" * (3 * 1024 * 1024 + 1))
    assert r.status_code == 413
    r = client.get("/connexion")
    assert r.headers["x-frame-options"] == "SAMEORIGIN" and r.headers["x-content-type-options"] == "nosniff"


def test_formulaire_public_limite(client):
    corps = {"description": "Toiletteur", "contact": "victime@test.fr", "moment": ""}
    codes = [client.post("/api/demandes-metier", json=corps).status_code for _ in range(4)]
    assert codes == [201, 201, 429, 429]


@pytest.mark.skipif(not POSTGRES, reason="droits de Postgres")
def test_l_api_publique_de_la_base_ne_lit_rien(connecte):
    from sqlalchemy import text
    client_du(salon(connecte))
    with engine.connect() as cx:
        cx.execute(text("DROP ROLE IF EXISTS visiteur_test"))
        cx.execute(text("CREATE ROLE visiteur_test"))
        cx.execute(text("GRANT USAGE ON SCHEMA public TO visiteur_test"))
        cx.execute(text("GRANT SELECT ON ALL TABLES IN SCHEMA public TO visiteur_test"))
        assert cx.scalar(text("SELECT count(*) FROM clients")) > 0
        cx.execute(text("SET LOCAL ROLE visiteur_test"))
        assert cx.scalar(text("SELECT count(*) FROM clients")) == 0
        assert cx.scalar(text("SELECT count(*) FROM commerces")) == 0
        cx.rollback()
