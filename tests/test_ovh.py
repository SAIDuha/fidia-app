"""Le branchement OVH, sans appeler OVH : un faux client OVH note ce qu'on lui demande."""
from datetime import datetime, timedelta, timezone

import pytest

from app import config, ovh
from app.db import SessionLocal
from app.models import Client, Commerce

from test_scenarios import code_de, id_commerce, nouveau_commerce, prestation, reculer, scanner, trouver


class FauxOvh:
    def __init__(self, recus=None, liste_noire=None, refuser=False):
        self.envois, self.effaces = [], []
        self.recus = recus or {}
        self.liste_noire = liste_noire or []
        self.refuser = refuser

    def get(self, chemin):
        if chemin == "/sms":
            return ["sms-test-1"]
        if chemin.endswith("/incoming"):
            return list(self.recus)
        if "/incoming/" in chemin:
            return self.recus[int(chemin.rsplit("/", 1)[1])]
        if chemin.endswith("/blacklists"):
            return self.liste_noire
        if chemin == "/sms/sms-test-1":
            return {"creditsLeft": 97}
        raise AssertionError(chemin)

    def post(self, chemin, **corps):
        if self.refuser:
            raise RuntimeError("Not enough credits")
        self.envois.append((chemin, corps))
        return {"totalCreditsRemoved": 1, "invalidReceivers": [], "ids": [1], "validReceivers": corps["receivers"]}

    def delete(self, chemin):
        self.effaces.append(chemin)


def test_la_relance_part_du_numero_court_et_l_accueil_du_nom(monkeypatch):
    monkeypatch.setattr(config, "OVH_EXPEDITEUR", "FIDIA")
    faux = FauxOvh()
    envoyeur = ovh.EnvoyeurOvh(faux)
    assert envoyeur.compte == "sms-test-1" and ovh.credits(faux) == 97

    assert envoyeur.envoyer("+33611110001", "Salon : Bonjour Sarah… Répondez OUI.", "court", "Salon") == (True, "")
    chemin, corps = faux.envois[-1]
    assert chemin == "/sms/sms-test-1/jobs" and corps["senderForResponse"] is True and "sender" not in corps
    assert corps["receivers"] == ["+33611110001"] and corps["noStopClause"] is False

    envoyeur.envoyer("+33611110001", "Bonjour… https://fidia.fr/c/X?j=Y", "nom", "Salon")
    assert faux.envois[-1][1]["sender"] == "FIDIA" and "senderForResponse" not in faux.envois[-1][1]


def test_sans_nom_d_expediteur_le_message_avec_lien_ne_part_pas(monkeypatch):
    monkeypatch.setattr(config, "OVH_EXPEDITEUR", "")
    with pytest.raises(ovh.OvhPasPret):
        ovh.corps_envoi("+33611110001", "lien", "nom")


def test_un_refus_d_ovh_est_note_comme_pas_parti():
    envoyeur = ovh.EnvoyeurOvh(FauxOvh(refuser=True))
    ok, erreur = envoyeur.envoyer("+33611110001", "texte", "court", "Salon")
    assert ok is False and "credits" in erreur


def test_la_tournee_en_vrai_marque_les_sms_envoyes():
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel", 21)
    scanner(code, prenom="Sarah", numero="0611110002", prestation_id=gel["id"], accord=True)
    reculer(code, "+33611110002", 21)
    faux = FauxOvh()
    from app import sms as moteur
    with SessionLocal() as db:
        bilan = moteur.tournee_commerce(db.get(Commerce, id_commerce(code)), db, forcer=True,
                                        envoyeur=ovh.EnvoyeurOvh(faux))
    assert bilan["envoyes"] == 1 and len(faux.envois) == 1
    vue = salon.get("/api/sms").json()
    assert vue["journal"]["sms"][0]["statut"] == "envoye"


def test_les_reponses_sont_relevees_puis_effacees_chez_ovh():
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel", 21)
    scanner(code, prenom="Ines", numero="0611110003", prestation_id=gel["id"], accord=True)
    reculer(code, "+33611110003", 21)
    salon.post("/api/sms/tournee")
    faux = FauxOvh(recus={41: {"sender": "+33611110003", "message": "Oui !!", "creationDatetime": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}})
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux) == 1
    assert faux.effaces == ["/sms/sms-test-1/incoming/41"]
    vue = salon.get("/api/reponses").json()
    assert vue["comptes"]["traiter"] == 1 and vue["traiter"][0]["texte"] == "Oui !!"


def test_la_liste_noire_d_ovh_coupe_les_sms():
    salon = nouveau_commerce()
    code = code_de(salon)
    scanner(code, prenom="Manon", numero="0611110004", accord=True)
    with SessionLocal() as db:
        assert ovh.relire_liste_noire(db, FauxOvh(liste_noire=["+33611110004", "0033699999999"])) >= 1
        manon = db.get(Client, trouver(salon, "manon")["id"])
        assert manon.stop is True
        assert ovh.relire_liste_noire(db, FauxOvh(liste_noire=["+33611110004"])) == 0, "déjà coupé"


def test_sans_cles_ovh_on_le_dit_clairement(monkeypatch):
    monkeypatch.setattr(config, "OVH_APPLICATION_KEY", "")
    with pytest.raises(ovh.OvhPasPret, match="OVH_APPLICATION_KEY"):
        ovh.client_ovh()


def test_une_reponse_sans_sms_de_fidia_reste_chez_ovh():
    faux = FauxOvh(recus={7: {"sender": "+33600000777", "message": "OUI"}})
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux) == 0
    assert faux.effaces == []


def test_sans_nom_valide_l_accueil_part_du_numero_court_sans_lien(monkeypatch):
    from app import sms as moteur
    monkeypatch.setattr(moteur, "SMS_MODE", "ovh")
    monkeypatch.setattr(config, "OVH_EXPEDITEUR", "")
    salon = nouveau_commerce("Onglerie Zak")
    lot = salon.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "clientes": [
        {"prenom": "Zak", "telephone": "0699770001"}]}).json()
    salon.post(f"/api/import/{lot['id']}/accueil")
    with SessionLocal() as db:
        commerce = db.get(Commerce, id_commerce(code_de(salon)))
        a_faire = moteur.accueils_a_envoyer(commerce, db)
    assert len(a_faire) == 1 and a_faire[0]["expediteur"] == "court"
    assert "http" not in a_faire[0]["texte"] and "chez Onglerie Zak" in a_faire[0]["texte"]
    monkeypatch.setattr(config, "OVH_EXPEDITEUR", "FIDIA")
    with SessionLocal() as db:
        a_faire = moteur.accueils_a_envoyer(db.get(Commerce, id_commerce(code_de(salon))), db)
    assert a_faire[0]["expediteur"] == "nom" and "/c/" in a_faire[0]["texte"]


def relancee(prenom, numero):
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel", 21)
    scanner(code, prenom=prenom, numero=numero, prestation_id=gel["id"], accord=True)
    reculer(code, "+33" + numero[1:], 21)
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    return salon


def test_une_vieille_reponse_n_est_pas_collee_a_un_sms_plus_recent():
    """Le « Oui » de vendredi ne répond pas au SMS de mardi : il reste chez OVH."""
    salon = relancee("Said", "0611110021")
    vieux = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()
    faux = FauxOvh(recus={51: {"sender": "+33611110021", "message": "Oui", "creationDatetime": vieux}})
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux) == 0
    assert faux.effaces == [] and salon.get("/api/reponses").json()["comptes"]["traiter"] == 0


def test_la_reponse_garde_sa_vraie_date():
    salon = relancee("Lina", "0611110022")
    recue = datetime.now(timezone.utc) + timedelta(hours=3)
    faux = FauxOvh(recus={52: {"sender": "+33611110022", "message": "Oui", "creationDatetime": recue.isoformat()}})
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux) == 1
    r = salon.get("/api/reponses").json()["traiter"][0]
    assert abs(datetime.fromisoformat(r["recue_le"]) - recue) < timedelta(minutes=1)
    assert r["sms"]["sorte"] == "relance"


def test_un_vieux_stop_est_quand_meme_respecte():
    salon = relancee("Manon", "0611110023")
    vieux = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()
    faux = FauxOvh(recus={53: {"sender": "+33611110023", "message": "STOP", "creationDatetime": vieux}})
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux) == 1
        assert db.get(Client, trouver(salon, "manon")["id"]).stop is True
    assert salon.get("/api/reponses").json()["stop"][0]["sms"] is None


def test_la_date_d_ovh_se_lit_avec_ou_sans_fuseau():
    attendu = datetime(2026, 12, 18, 11, 56, tzinfo=timezone.utc)
    for texte in ("2026-12-18T12:56:00+01:00", "2026-12-18T12:56:00", "2026-12-18T11:56:00Z"):
        assert ovh.moment_recu({"creationDatetime": texte}) == attendu
    assert ovh.moment_recu({}) is None


def test_les_sms_du_numero_court_portent_la_mention_stop():
    from app import sms as moteur
    for texte in (moteur.texte_relance("Barbeur", "Said", "Coupe", 21), moteur.texte_accueil("Barbeur", "Said", None)):
        assert texte.endswith("STOP = plus de SMS") and moteur.morceaux(moteur.avec_place_stop(texte)) == 1


def test_une_reponse_n_est_jamais_rangee_deux_fois():
    """On lit OVH toutes les 30 secondes : si l'effacement échoue, la réponse ne doit pas revenir en double."""
    salon = relancee("Zoe", "0611110024")
    recue = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()

    class EffacementEnPanne(FauxOvh):
        panne = True

        def delete(self, chemin):
            if self.panne:
                raise RuntimeError("OVH en panne")
            super().delete(chemin)

    faux = EffacementEnPanne(recus={61: {"sender": "+33611110024", "message": "Oui", "creationDatetime": recue}})
    vues = {}
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux, vues) == 1  # rangée, même si l'effacement a échoué
        faux.panne = False
        assert ovh.relever_reponses(db, faux, vues) == 0
    assert faux.effaces == ["/sms/sms-test-1/incoming/61"]
    assert salon.get("/api/reponses").json()["comptes"]["traiter"] == 1
