"""Importer ses anciens clients avec leur dernière visite : Fidia les relance au bon moment, petit à petit."""
from datetime import date, datetime, timedelta, timezone

from app import sms as moteur
from app.db import SessionLocal
from app.models import Client, Commerce, Sms, Visite
from app.routers.importer import date_importee

from test_scenarios import code_de, envoyer_fichier, id_commerce, nouveau_commerce, prestation, scanner, trouver, xlsx

AUJ = datetime.now(moteur.PARIS).date()


def j(n):
    return (AUJ - timedelta(days=n)).strftime("%d/%m/%Y")


def ajouter(salon, clientes, accord=True):
    r = salon.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "accord": accord, "clientes": clientes})
    assert r.status_code == 200, r.text
    return r.json()


def test_lire_les_dates():
    for texte, attendu in {"12/03/2025": (2025, 3, 12), "1.3.25": (2025, 3, 1), "2025-03-12": (2025, 3, 12),
                           "2025-03-12 14:30:00": (2025, 3, 12), "12/03/2025 14:30": (2025, 3, 12), "12 mars 2025": (2025, 3, 12),
                           "1er août 2025": (2025, 8, 1), "Févr. 2025": (2025, 2, 1), "03/2025": (2025, 3, 1), "45728": (2025, 3, 12)}.items():
        assert date_importee(texte) == date(*attendu), texte
    for texte in ("", "bientôt", "31/02/2025", "12/03/1985", "01/01/2099", "0612345678", "25/2025", "coupe 2025"):
        assert date_importee(texte) is None, texte


def test_fidia_trouve_la_date_et_la_prestation():
    salon = nouveau_commerce("Derma")
    p = prestation(salon, "Sourcils", 365)
    lu = envoyer_fichier(salon, xlsx([
        ["Prénom", "Portable", "Date de naissance", "Soin réalisé", "Dernier passage"],
        ["Julie", "0612000001", datetime(1990, 5, 2), "Sourcils poil à poil", datetime(2025, 11, 3)],
        ["Emma", "0612000002", datetime(1988, 1, 9), "sourcils", datetime(2025, 10, 7)]]), "carnet.xlsx").json()
    assert lu["devine"]["visite"] == 4, "pas la date de naissance"
    assert lu["devine"]["prestation"] == 3
    clientes = [{"prenom": l[0], "telephone": l[1], "visite": l[4], "prestation": l[3]} for l in lu["lignes"]]
    a = salon.post("/api/import/analyser", json={"clientes": clientes}).json()
    assert a["datees"] == 2 and a["a_relancer"] == 2
    ajouter(salon, clientes)
    c = trouver(salon, "julie")
    assert c["derniere_visite"] == "2025-11-03" and c["derniere_prestation"] == "Sourcils" and c["visites"] == 0
    assert c["prochain_sms"] >= max(AUJ, date(2025, 11, 3) + timedelta(days=p["rythme_jours"])).isoformat()


def test_sans_accord_personne_ne_recoit_rien():
    salon = nouveau_commerce()
    p = prestation(salon, "Coupe", 21)
    ajouter(salon, [{"prenom": "Lou", "telephone": "0612000010", "visite": j(40), "prestation_id": p["id"]}], accord=False)
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 0
    assert trouver(salon, "lou")["accord"] is False


def test_cinq_par_jour_les_plus_recents_d_abord():
    salon = nouveau_commerce("Etale")
    p = prestation(salon, "Coupe", 21)
    r = ajouter(salon, [{"prenom": f"Cli{chr(97 + i)}", "telephone": f"06120001{i:02d}", "visite": j(30 + i), "prestation_id": p["id"]}
                        for i in range(12)])
    assert r["a_relancer"] == 12
    # Un client du comptoir en retard passe toujours, en plus des 5.
    code = code_de(salon)
    from test_scenarios import reculer
    scanner(code, prenom="Habitue", numero="0612000199", prestation_id=p["id"], accord=True)
    reculer(code, "+33612000199", 22)
    with SessionLocal() as db:
        commerce = db.get(Commerce, id_commerce(code))
        prevus = moteur.prevus_par_jour(commerce, db)
        par_jour = [sum(1 for x in v if x["prenom"].startswith("Cli")) for _, v in sorted(prevus.items())]
    assert [n for n in par_jour if n] == [5, 5, 2], "l'écran annonce le même étalement"
    fiche_loin = trouver(salon, "clil")
    assert fiche_loin["prochain_sms"] > AUJ.isoformat(), "la liste Clients aussi : le dernier attend son tour"
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 6
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 0, "la tournée suivante du même jour n'en rajoute pas"
    assert trouver(salon, "clia")["sans_sms"].startswith("Relancé le")
    with SessionLocal() as db:
        noms = {s.texte.split("Bonjour ")[1].split(",")[0] for s in db.query(Sms).filter(Sms.commerce_id == id_commerce(code))}
        assert noms == {"Clia", "Clib", "Clic", "Clid", "Clie", "Habitue"}
        db.query(Sms).filter(Sms.commerce_id == id_commerce(code)).update({"le": datetime.now(timezone.utc) - timedelta(days=1)})
        db.commit()
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 5, "le lendemain, les 5 suivants"


def test_une_vraie_visite_remplace_l_ancienne():
    salon = nouveau_commerce()
    p = prestation(salon, "Coupe", 21)
    ajouter(salon, [{"prenom": "Rita", "telephone": "0612000020", "visite": j(60), "prestation_id": p["id"]}])
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    scanner(code_de(salon), prenom="Rita", numero="0612000020", prestation_id=p["id"], accord=True)
    c = trouver(salon, "rita")
    assert c["visites"] == 1 and c["derniere_visite"] == AUJ.isoformat()
    assert c["prochain_sms"] == (AUJ + timedelta(days=21)).isoformat()


def test_ceux_qu_on_ne_relance_pas():
    salon = nouveau_commerce()
    p, sans = prestation(salon, "Coupe", 21), prestation(salon, "Cadeau", 0)
    ajouter(salon, [{"prenom": "Vieux", "telephone": "0612000030", "visite": j(1200), "prestation_id": p["id"]},
                    {"prenom": "Inconnu", "telephone": "0612000031", "visite": j(60)},
                    {"prenom": "Jamais", "telephone": "0612000032", "visite": j(60), "prestation_id": sans["id"]},
                    {"prenom": "Futur", "telephone": "0612000033", "visite": "01/01/2099", "prestation_id": p["id"]}])
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 0
    assert trouver(salon, "vieux")["sans_sms"] == "Vu il y a plus de 3 ans"
    assert trouver(salon, "inconnu")["sans_sms"] == "Prestation inconnue"
    assert trouver(salon, "jamais")["sans_sms"] == "Prestation sans relance"
    assert trouver(salon, "futur")["sans_sms"] == "Aucune visite"


def test_pas_deux_sms_le_meme_jour_avec_l_accueil():
    salon = nouveau_commerce()
    p = prestation(salon, "Coupe", 21)
    r = ajouter(salon, [{"prenom": "Mina", "telephone": "0612000040", "visite": j(60), "prestation_id": p["id"]}])
    salon.post(f"/api/import/{r['id']}/accueil")
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    with SessionLocal() as db:
        c = db.query(Client).filter(Client.import_id == r["id"]).one()
        assert db.query(Sms).filter(Sms.client_id == c.id).one().sorte == "accueil"
        c.accueil_le = datetime.now(timezone.utc) - timedelta(days=8)
        db.commit()
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1, "la relance part une semaine après"


def test_stop_reste_stop():
    salon = nouveau_commerce()
    p = prestation(salon, "Coupe", 21)
    qui = {"prenom": "Nono", "telephone": "0612000050", "visite": j(60), "prestation_id": p["id"]}
    ajouter(salon, [qui])
    with SessionLocal() as db:
        c = db.query(Client).filter(Client.telephone == "+33612000050").one()
        c.stop = True
        db.commit()
        cid = c.id
    salon.delete(f"/api/clients/{cid}")
    assert ajouter(salon, [qui])["a_relancer"] == 0
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 0


def test_gros_fichier():
    """3 000 anciens clients : l'écran reste rapide."""
    import time
    salon = nouveau_commerce("Gros")
    p = prestation(salon, "Coupe", 21)
    ajouter(salon, [{"prenom": "Client", "telephone": f"0613{i:06d}", "visite": j(25 + i % 700), "prestation_id": p["id"]} for i in range(3000)])
    debut = time.monotonic()
    assert salon.get("/api/sms/semaine").status_code == 200
    assert time.monotonic() - debut < 4


def test_metier_maquillage():
    from app.metiers import METIERS, PRESTATIONS_PAR_DEFAUT
    assert set(PRESTATIONS_PAR_DEFAUT) == set(METIERS)


def test_dermopigmentation_le_sms_ne_dit_pas_la_prestation():
    salon = nouveau_commerce("Derma")
    p = prestation(salon, "Camouflage de cicatrices", 365)
    with SessionLocal() as db:
        db.get(Commerce, id_commerce(code_de(salon))).metier = "maquillage"
        db.commit()
    ajouter(salon, [{"prenom": "Julie", "telephone": "0612000060", "visite": j(400), "prestation_id": p["id"]}])
    assert salon.post("/api/sms/tournee").json()["envoyes"] == 1
    with SessionLocal() as db:
        texte = db.query(Sms).filter(Sms.commerce_id == id_commerce(code_de(salon))).one().texte
    assert "cicatrice" not in texte.lower() and "votre dernière visite" in texte
