"""La relance avec 3 heures libres : le client répond A, B, C ou D, et l'agenda se remplit tout seul."""
from datetime import datetime, time, timedelta, timezone

import pytest

from app import creneaux, courriel, ovh, reponses, sms as moteur
from app.db import SessionLocal
from app.models import Client, Commerce, Proposition, RendezVous, Sms

from test_agenda_plus import regler
from test_ovh import FauxOvh
from test_scenarios import code_de, id_commerce, nouveau_commerce, prestation, reculer, scanner, trouver


def relancer(n=1, nom="Salon Lina", numero="06970000{:02d}", base=0, **reglages):
    """Un salon avec agenda et n clients relancés à l'instant."""
    salon = nouveau_commerce(nom)
    regler(salon, agenda_actif=True, **reglages)
    code = code_de(salon)
    coupe = prestation(salon, "Coupe secrete", 21)
    numeros = [numero.format(base + i) for i in range(n)]
    for i, tel in enumerate(numeros):
        scanner(code, prenom=f"Cli{chr(97 + i)}", numero=tel, prestation_id=coupe["id"], accord=True)
        reculer(code, "+33" + tel[1:], 22)
    assert salon.post("/api/sms/tournee").json()["envoyes"] == n
    return salon, code, numeros


def repondre(tel, texte, **plus):
    with SessionLocal() as db:
        r = reponses.recevoir(db, tel, texte, **plus)
        return r.sorte, r.issue, r.suite, r.traitee_le is not None


def rdvs(code):
    with SessionLocal() as db:
        return [(creneaux.local(r.debut), r.duree, r.par_sms) for r in db.query(RendezVous).filter(
            RendezVous.commerce_id == id_commerce(code)).order_by(RendezVous.id)]


def offres(code):
    with SessionLocal() as db:
        return [p.heures() for p in db.query(Proposition).filter(
            Proposition.commerce_id == id_commerce(code)).order_by(Proposition.id)]


def test_lire_une_lettre():
    for texte, attendu in {"A": "A", "b": "B", " C. ": "C", "D !": "D", "Oui la B merci": "B", "réponse A svp": "A", "je prends C": "C",
                           "autre": "autre", "D autre": "D"}.items():
        assert creneaux.lettre_de(texte) == attendu, texte
    for texte in ("A quelle heure ?", "A ou B", "d'accord", "D accord", "Oui", "à demain", "B mais plutôt 11h", "E", "c est possible le soir ?", "?"):
        assert creneaux.lettre_de(texte) is None, texte


def test_le_sms_propose_3_heures_libres():
    salon, code, _ = relancer()
    with SessionLocal() as db:
        s = db.query(Sms).filter(Sms.commerce_id == id_commerce(code)).one()
    assert s.texte.startswith("Salon Lina : Bonjour Clia, on vous garde une place ?\nA = ")
    assert "\nD = autre\n" in s.texte and s.texte.endswith("STOP = plus de SMS")
    assert "secrete" not in s.texte.lower(), "la prestation n'est jamais écrite"
    assert s.morceaux == 1
    [heures] = offres(code)
    assert len(heures) == 3 and heures == sorted(heures) and len({h.date() for h in heures}) == 3
    for h in heures:
        assert h >= creneaux.local(datetime.now(timezone.utc)) + timedelta(hours=4)
        assert time(9) <= h.time() <= time(18) and h.weekday() != 6


def test_a_note_le_rendez_vous_et_confirme():
    salon, code, [tel] = relancer(base=1)
    [heures] = offres(code)
    sorte, issue, suite, traitee = repondre(tel, "B")
    assert (sorte, traitee) == ("oui", True) and issue.startswith("Rendez-vous noté")
    assert suite.startswith("C'est noté Clia : ") and "Salon Lina" in suite
    assert rdvs(code) == [(heures[1], 60, True)]
    vue = salon.get("/api/reponses").json()
    assert vue["a_traiter"] == 0 and vue["traites"][0]["suite"] == suite
    agenda = salon.get(f"/api/agenda?debut={heures[1].date()}").json()
    assert agenda["rendez_vous"][0]["par_sms"] is True and agenda["rendez_vous"][0]["prestation"] == "Coupe secrete"
    # Il insiste : pas de deuxième rendez-vous, le commerçant lit.
    assert repondre(tel, "A")[3] is False and len(rdvs(code)) == 1


def test_d_propose_autre_chose_puis_on_rappelle():
    salon, code, [tel] = relancer(base=2)
    _, _, suite, traitee = repondre(tel, "d")
    assert traitee and suite.startswith("D'accord Clia. Et sinon :\nA = ")
    premieres, secondes = offres(code)
    assert not set(premieres) & set(secondes), "que des heures nouvelles"
    sorte, issue, suite, traitee = repondre(tel, "D")
    assert sorte == "oui" and issue.startswith("À rappeler") and not traitee and "vous rappelle" in suite
    assert rdvs(code) == [] and salon.get("/api/reponses/compte").json()["a_traiter"] == 1
    # 3 SMS en tout, pas un de plus même s'il renvoie D.
    repondre(tel, "D")
    with SessionLocal() as db:
        assert db.query(Sms).filter(Sms.commerce_id == id_commerce(code)).count() == 3


def test_deuxieme_choix_accepte():
    _, code, [tel] = relancer(base=3)
    repondre(tel, "D")
    repondre(tel, "C")
    assert rdvs(code) == [(offres(code)[1][2], 60, True)]


def test_heure_prise_entre_temps():
    salon, code, [tel] = relancer(base=4)
    h = offres(code)[0][0]
    r = salon.post("/api/agenda", json={"nouveau": {"prenom": "Vite", "telephone": "0697000099"}, "jour": h.date().isoformat(),
                                        "heure": h.strftime("%H:%M")})
    assert r.status_code == 201, r.text
    _, issue, suite, traitee = repondre(tel, "A")
    assert suite.startswith("Désolé Clia, cette heure n'est plus libre") and traitee and "d'être prise" in issue
    assert h not in offres(code)[1]
    repondre(tel, "A")
    assert len(rdvs(code)) == 2


def test_chacun_ses_heures():
    _, code, tels = relancer(6, base=10)
    toutes = [h for o in offres(code) for h in o]
    assert len(toutes) == 18 and len(set(toutes)) == 18
    for t in tels:
        repondre(t, "A")
    assert len(rdvs(code)) == 6


def test_une_phrase_un_oui_ou_un_stop():
    salon, code, tels = relancer(3, base=20)
    assert repondre(tels[0], "Plutôt le soir la semaine prochaine ?") == ("autre", "", "", False)
    repondre(tels[0], "C")  # il se décide ensuite : ça marche encore
    assert repondre(tels[1], "Oui")[3] is False
    assert repondre(tels[2], "STOP")[0] == "stop"
    assert len(rdvs(code)) == 1


def test_la_duree_reglee_par_le_commercant():
    """Une prestation de 2 h 30 : Fidia cherche un trou de 2 h 30, sans déborder sur midi ni sur la fermeture."""
    salon = nouveau_commerce("Derma")
    regler(salon, agenda_actif=True, pause_debut=720, pause_fin=840)
    code = code_de(salon)
    p = prestation(salon, "Sourcils poil a poil", 21)
    assert p["duree"] == 60
    assert salon.put(f"/api/prestations/{p['id']}", json={**p, "duree": 150}).json()["duree"] == 150
    # Un ancien écran qui n'envoie pas la durée ne la remet pas à zéro.
    assert salon.put(f"/api/prestations/{p['id']}", json={"nom": p["nom"], "prix_centimes": 0, "rythme_jours": 21}).json()["duree"] == 150
    scanner(code, prenom="Julie", numero="0697000030", prestation_id=p["id"], accord=True)
    reculer(code, "+33697000030", 22)
    salon.post("/api/sms/tournee")
    for h in offres(code)[0]:
        fin = h + timedelta(minutes=150)
        assert fin.time() <= time(19) and (fin.time() <= time(12) or h.time() >= time(14))
    repondre("0697000030", "A")
    assert rdvs(code)[-1][1:] == (150, True)


def test_les_habitudes_du_client():
    salon = nouveau_commerce("Habitude")
    regler(salon, agenda_actif=True)
    code = code_de(salon)
    p = prestation(salon, "Coupe", 21)
    scanner(code, prenom="Sam", numero="0697000031", prestation_id=p["id"], accord=True)
    from app.models import Visite
    with SessionLocal() as db:
        c = db.query(Client).filter(Client.commerce_id == id_commerce(code)).one()
        db.query(Visite).filter(Visite.client_id == c.id).delete()
        for k in (4, 7, 10):  # toujours un jeudi à 16 h
            jour = datetime.now(moteur.PARIS).date() - timedelta(weeks=k)
            jour -= timedelta(days=(jour.weekday() - 3) % 7)
            db.add(Visite(client_id=c.id, commerce_id=c.commerce_id, prestation_id=p["id"], prestation_nom="Coupe",
                          le=datetime.combine(jour, time(16), moteur.PARIS).astimezone(timezone.utc)))
        db.commit()
        g = creneaux.Grille(db.get(Commerce, c.commerce_id), db, datetime(2027, 3, 8, 9, tzinfo=timezone.utc))
        heures, _ = g.proposer(c.id, "Coupe", datetime(2027, 3, 8, 9, tzinfo=timezone.utc))
    assert datetime(2027, 3, 11, 16) in heures


def test_confirmation_pas_partie(monkeypatch):
    salon, code, [tel] = relancer(base=32)
    _, issue, suite, traitee = repondre(tel, "A", envoyeur=ovh.EnvoyeurOvh(FauxOvh(refuser=True)))
    assert len(rdvs(code)) == 1 and suite == "" and not traitee and "prévenez votre client" in issue


def test_par_ovh_en_vrai():
    _, code, [tel] = relancer(base=33)
    faux = FauxOvh(recus={7: {"sender": "+33" + tel[1:], "message": "A",
                              "creationDatetime": datetime.now(timezone.utc).isoformat()}})
    with SessionLocal() as db:
        assert ovh.relever_reponses(db, faux, {}) == 1
    assert len(rdvs(code)) == 1 and len(faux.envois) == 1
    assert "C'est noté" in str(faux.envois[0]) and "senderForResponse" in str(faux.envois[0])


def test_les_longs_noms_tiennent_dans_un_sms():
    h = [datetime(2026, 12, 30, 10, 30), datetime(2026, 12, 31, 16, 30), datetime(2027, 1, 2, 17, 30)]
    for nom in ("Lina", "Institut Belle Peau et Beauté de Strasbourg", "X" * 120):
        t = creneaux.texte_relance(nom, "Marie-Christine", h, datetime(2026, 12, 22, 9, tzinfo=timezone.utc))
        assert moteur.morceaux(t) == 1 and "STOP" in t and "C = " in t, t
        assert moteur.morceaux(creneaux.texte_confirme(nom, "Marie-Christine", h[0])) == 1
        assert moteur.morceaux(creneaux.texte_rappel(nom, "Marie-Christine")) == 1


def test_sans_agenda_rien_ne_change():
    salon = nouveau_commerce()
    code = code_de(salon)
    p = prestation(salon, "Coupe", 21)
    scanner(code, prenom="Ali", numero="0697000040", prestation_id=p["id"], accord=True)
    reculer(code, "+33697000040", 22)
    salon.post("/api/sms/tournee")
    assert offres(code) == []
    assert repondre("0697000040", "A") == ("autre", "", "", False)


def test_client_supprime_avec_ses_propositions():
    salon, code, [tel] = relancer(base=41)
    assert salon.delete(f"/api/clients/{trouver(salon, 'clia')['id']}").status_code == 200
    assert offres(code) == []


def test_l_ecran_de_la_semaine_montre_le_vrai_modele():
    salon = nouveau_commerce("Semaine")
    regler(salon, agenda_actif=True)
    code = code_de(salon)
    p = prestation(salon, "Coupe", 21)
    scanner(code, prenom="Eva", numero="0697000042", prestation_id=p["id"], accord=True)
    reculer(code, "+33697000042", 22)
    vues = [salon.get("/api/sms/semaine").json(), salon.get(
        f"/api/sms/semaine?debut={(datetime.now(moteur.PARIS).date() + timedelta(days=7)).isoformat()}").json()]
    textes = [x["texte"] for v in vues for j in v["jours"] for x in j["sms"]]
    assert textes and all("on vous garde une place ?\nA = " in t for t in textes)
