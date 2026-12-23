"""Le grand test : des histoires complètes, comme dans la vraie vie d'un commerce.

Chaque test raconte une situation du début à la fin (une onglerie qui s'inscrit, une cliente qui revient
cinq fois, un carnet Excel mal rangé, une cliente importée qui finit par scanner l'affiche…) et vérifie
ce que le commerçant et la cliente voient à chaque étape.

Lancer seulement ce fichier : python -m pytest tests/test_scenarios.py -v
"""
import io
import itertools
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Client, Commerce, Visite

PARIS = ZoneInfo("Europe/Paris")
_compteur = itertools.count(1)


# ---------- Petits outils pour raconter les histoires ----------

def nouveau_commerce(nom="Lina Ongles", metier="onglerie") -> TestClient:
    """Un commerçant qui vient de s'inscrire, connecté, dans son propre navigateur."""
    navigateur = TestClient(app)
    from aide import inscrire
    r = inscrire(navigateur, {
        "email": f"scenario{next(_compteur)}@test.fr", "mot_de_passe": "motdepasse",
        "nom": nom, "metier": metier, "ville": "Strasbourg",
    })
    assert r.status_code == 201, r.text
    return navigateur


def telephone_de_cliente() -> TestClient:
    """Le téléphone d'une cliente : un navigateur à part, sans compte."""
    return TestClient(app)


def code_de(commerce: TestClient) -> str:
    return commerce.get("/api/affiche").json()["code"]


def regler(commerce: TestClient, **reglages) -> dict:
    """Change quelques réglages de l'affiche et de la page client, en gardant les autres."""
    actuel = commerce.get("/api/affiche").json()
    corps = {k: actuel[k] for k in ("couleur", "phrase", "phrase_perso", "recompense", "recompense_perso", "tampons")}
    corps["page_prestations"] = None
    corps.update(reglages)
    r = commerce.put("/api/affiche", json=corps)
    assert r.status_code == 200, r.text
    return r.json()


def prestation(commerce: TestClient, nom: str, rythme: int, prix: int = 3000) -> dict:
    r = commerce.post("/api/prestations", json={"nom": nom, "prix_centimes": prix, "rythme_jours": rythme, "categorie": "Test"})
    assert r.status_code == 201, r.text
    return r.json()


def scanner(code, telephone=None, prenom=None, numero=None, prestation_id=None, accord=False):
    """La cliente scanne l'affiche et valide. Sans numéro : elle est reconnue par son cookie."""
    telephone = telephone or telephone_de_cliente()
    corps = {"prestation_id": prestation_id}
    if numero:
        corps.update(prenom=prenom, telephone=numero, accord_sms=accord)
    return telephone, telephone.post(f"/api/c/{code}/visite", json=corps)


def id_commerce(code: str) -> int:
    with SessionLocal() as db:
        return db.query(Commerce).filter(Commerce.code_public == code).one().id


def reculer(code: str, numero_international: str, jours: float) -> None:
    """Fait comme si les visites de cette cliente avaient eu lieu « jours » plus tôt."""
    with SessionLocal() as db:
        cid = id_commerce(code)
        cliente = db.query(Client).filter(Client.commerce_id == cid, Client.telephone == numero_international).one()
        for v in db.query(Visite).filter(Visite.client_id == cliente.id):
            v.le = v.le - timedelta(days=jours)
        cliente.cree_le = cliente.cree_le - timedelta(days=jours)
        db.commit()


def creer_en_masse(code: str, n: int, prestation_id: int | None, il_y_a_jours: int, accord=True, debut=0) -> None:
    """Des clientes déjà venues, ajoutées directement en base (bien plus rapide que n scans)."""
    with SessionLocal() as db:
        cid = id_commerce(code)
        quand = datetime.now(timezone.utc) - timedelta(days=il_y_a_jours)
        for i in range(debut, debut + n):
            cliente = Client(commerce_id=cid, prenom=f"Cliente{i:04d}", telephone=f"+3361{i:07d}", accord_sms=accord)
            db.add(cliente)
            db.flush()
            db.add(Visite(client_id=cliente.id, commerce_id=cid, prestation_id=prestation_id,
                          prestation_nom="Remplissage" if prestation_id else "Autre", le=quand))
        db.commit()


def aujourd_hui() -> date:
    return datetime.now(PARIS).date()


def trouver(commerce: TestClient, texte: str) -> dict:
    trouvees = commerce.get(f"/api/clients/recherche?q={texte}").json()["clients"]
    assert trouvees, f"personne pour « {texte} »"
    return trouvees[0]


def toutes(commerce: TestClient) -> dict:
    """Toutes les clientes, avec leur colonne : {prénom: ligne}."""
    resultat = {}
    for colonne in ("aujourdhui", "semaine", "plus_tard", "sans"):
        for c in commerce.get(f"/api/clients/liste?colonne={colonne}&par=200").json()["clients"]:
            resultat[c["prenom"]] = dict(c, colonne=colonne)
    return resultat


def envoyer_fichier(commerce: TestClient, contenu: bytes, nom: str):
    return commerce.post(f"/api/import/lire?nom={nom}", content=contenu, headers={"Content-Type": "application/octet-stream"})


def lignes_choisies(lu: dict) -> list[dict]:
    ch = lu["devine"]
    def case(ligne, cle):
        return ligne[ch[cle]] if ch[cle] is not None else ""
    return [{"prenom": case(l, "prenom"), "nom": case(l, "nom"), "telephone": case(l, "telephone")} for l in lu["lignes"]]


def importer(commerce: TestClient, contenu: bytes, nom: str = "carnet.csv") -> dict:
    lu = envoyer_fichier(commerce, contenu, nom)
    assert lu.status_code == 200, lu.text
    r = commerce.post("/api/import/ajouter", json={
        "origine": "fichier", "fichier": nom, "certifie": True, "clientes": lignes_choisies(lu.json())})
    assert r.status_code == 200, r.text
    return r.json()


def xlsx(lignes: list[list]) -> bytes:
    from openpyxl import Workbook
    classeur = Workbook()
    feuille = classeur.active
    for l in lignes:
        feuille.append(l)
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()


# =====================================================================
# 1. La vie d'une cliente fidèle, du premier scan à la carte pleine
# =====================================================================

def test_histoire_complete_d_une_cliente_fidele():
    lina = nouveau_commerce()
    regler(lina, recompense="dixieme", tampons=5)
    code = code_de(lina)
    remplissage = prestation(lina, "Remplissage test", 21)

    # Premier passage : elle tape son prénom et son numéro, et accepte les SMS.
    tel, r = scanner(code, prenom="Sarah", numero="06 11 22 33 44", prestation_id=remplissage["id"], accord=True)
    assert r.status_code == 200
    assert r.json()["tampons"] == 1 and r.json()["nouvelle_visite"] is True

    # Le commerçant la voit, avec son prochain SMS dans 21 jours (colonne « plus tard »).
    sarah = trouver(lina, "sarah")
    assert sarah["prochain_sms"] == (aujourd_hui() + timedelta(days=21)).isoformat()
    assert toutes(lina)["Sarah"]["colonne"] == "plus_tard"

    # Elle rescanne le même jour : pas de deuxième tampon.
    _, r = scanner(code, telephone=tel, prestation_id=remplissage["id"])
    assert r.json()["tampons"] == 1 and r.json()["nouvelle_visite"] is False

    # Elle revient 4 fois, un jour différent à chaque fois, reconnue par son téléphone.
    for visite in range(2, 6):
        reculer(code, "+33611223344", 3)
        _, r = scanner(code, telephone=tel, prestation_id=remplissage["id"])
        assert r.json()["tampons"] == visite
    assert r.json()["carte_pleine"] is True
    gagne = r.json()["code_recompense"]
    assert len(gagne) == 4

    # Au comptoir : le code est vérifié, puis utilisé une seule fois.
    v = lina.get(f"/api/codes/{gagne.lower()}").json()
    assert v["prenom"] == "Sarah" and v["utilise_le"] is None
    assert lina.post(f"/api/codes/{gagne}/utiliser").status_code == 200
    assert lina.post(f"/api/codes/{gagne}/utiliser").status_code == 409

    # Sa fiche raconte tout ça.
    fiche = lina.get(f"/api/clients/{sarah['id']}").json()
    assert fiche["visites"] == 5 and fiche["cartes_gagnees"] == 1
    assert fiche["habituelle"] == "Remplissage test"
    assert fiche["historique"]["pages"] == 2, "5 visites + 4 par page"
    assert any(x["code"] == gagne and x["code_utilise"] for x in fiche["historique"]["visites"])

    # Visite suivante : une nouvelle carte commence.
    reculer(code, "+33611223344", 3)
    _, r = scanner(code, telephone=tel, prestation_id=remplissage["id"])
    assert r.json()["tampons"] == 1 and r.json()["code_recompense"] == ""


def test_carte_sans_recompense_ne_donne_pas_de_code():
    salon = nouveau_commerce()
    regler(salon, recompense="", tampons=5)
    code = code_de(salon)
    tel, _ = scanner(code, prenom="Inès", numero="0700000001")
    for _ in range(4):
        reculer(code, "+33700000001", 2)
        _, r = scanner(code, telephone=tel)
    assert r.json()["tampons"] == 5 and r.json()["code_recompense"] == ""
    assert salon.get("/api/c/" + code).json()["commerce"]["titre"] == "Vos visites chez Lina Ongles."


def test_changer_la_taille_de_la_carte_en_cours_de_route():
    salon = nouveau_commerce()
    regler(salon, recompense="moins10", tampons=10)
    code = code_de(salon)
    tel, _ = scanner(code, prenom="Léa", numero="0700000002")
    for _ in range(6):
        reculer(code, "+33700000002", 2)
        scanner(code, telephone=tel)
    assert trouver(salon, "lea")["tampons"] == 7
    regler(salon, tampons=5)
    lea = trouver(salon, "lea")
    assert lea["tampons_total"] == 5 and lea["tampons"] == 2, "7 visites sur des cartes de 5 : 2e carte, 2 tampons"


# =====================================================================
# 2. Le téléphone de la cliente : reconnaissance, téléphone prêté, « Ce n'est pas moi »
# =====================================================================

def test_telephone_prete_et_ce_n_est_pas_moi():
    salon = nouveau_commerce()
    code = code_de(salon)
    tel, _ = scanner(code, prenom="Sarah", numero="0700000010")
    assert tel.get(f"/api/c/{code}").json()["client"]["prenom"] == "Sarah"

    # Sa sœur prend le même téléphone le lendemain et tape SON numéro : c'est la sœur qui est tamponnée.
    reculer(code, "+33700000010", 1)
    _, r = scanner(code, telephone=tel, prenom="Yasmine", numero="0700000011")
    assert r.json()["prenom"] == "Yasmine" and r.json()["tampons"] == 1
    assert tel.get(f"/api/c/{code}").json()["client"]["prenom"] == "Yasmine", "le téléphone suit la dernière"

    # « Ce n'est pas moi » : le téléphone n'est plus reconnu.
    assert tel.post(f"/api/c/{code}/oublier").status_code == 204
    tel.cookies.clear()
    assert tel.get(f"/api/c/{code}").json()["client"] is None
    assert trouver(salon, "sarah")["visites"] == 1, "Sarah n'a rien perdu"


def test_le_prenom_tape_corrige_la_fiche():
    salon = nouveau_commerce()
    code = code_de(salon)
    scanner(code, prenom="sara", numero="0700000020")
    reculer(code, "+33700000020", 1)
    scanner(code, prenom="Sarah", numero="07 00 00 00 20")
    trouvees = salon.get("/api/clients/recherche?q=sar").json()["clients"]
    assert len(trouvees) == 1 and trouvees[0]["prenom"] == "Sarah" and trouvees[0]["visites"] == 2


def test_un_cookie_d_un_autre_commerce_ne_sert_a_rien():
    a, b = nouveau_commerce("Salon A"), nouveau_commerce("Salon B")
    tel, _ = scanner(code_de(a), prenom="Nora", numero="0700000030")
    assert tel.get(f"/api/c/{code_de(b)}").json()["client"] is None


# =====================================================================
# 3. L'accord pour les SMS (RGPD)
# =====================================================================

def test_accord_sms_jamais_force_et_stop_respecte():
    salon = nouveau_commerce()
    code = code_de(salon)
    relance = prestation(salon, "Soin relance", 30)

    tel, _ = scanner(code, prenom="Chloé", numero="0700000040", prestation_id=relance["id"], accord=False)
    chloe = trouver(salon, "chloe")
    assert chloe["prochain_sms"] is None and chloe["sans_sms"] == "Pas d'accord SMS"

    # Elle coche la case à sa visite suivante.
    reculer(code, "+33700000040", 2)
    scanner(code, telephone=tel, prenom="Chloé", numero="0700000040", prestation_id=relance["id"], accord=True)
    assert trouver(salon, "chloe")["prochain_sms"] is not None

    # Le commerçant coupe les SMS (elle le lui a demandé) : plus aucun SMS.
    fiche = salon.put(f"/api/clients/{chloe['id']}", json={"prenom": "Chloé", "couper_sms": True}).json()
    assert fiche["prochain_sms"] is None and fiche["sans_sms"] == "A répondu STOP" and fiche["accord_sms"] is False

    # Le commerçant ne peut pas redonner l'accord à sa place : il n'y a pas de bouton pour ça.
    fiche = salon.put(f"/api/clients/{chloe['id']}", json={"prenom": "Chloé"}).json()
    assert fiche["accord_sms"] is False

    # Mais si elle recoche elle-même la case au scan, son accord compte de nouveau.
    reculer(code, "+33700000040", 2)
    scanner(code, telephone=tel, prenom="Chloé", numero="0700000040", prestation_id=relance["id"], accord=True)
    assert trouver(salon, "chloe")["prochain_sms"] is not None


def test_prestation_sans_relance():
    salon = nouveau_commerce()
    code = code_de(salon)
    depose = prestation(salon, "Dépose test", 0)
    scanner(code, prenom="Manon", numero="0700000050", prestation_id=depose["id"], accord=True)
    manon = trouver(salon, "manon")
    assert manon["prochain_sms"] is None and manon["sans_sms"] == "Prestation sans relance"
    assert toutes(salon)["Manon"]["colonne"] == "sans"


# =====================================================================
# 4. Qui revient quand : les colonnes, les mois, les pages
# =====================================================================

def test_chaque_cliente_dans_la_bonne_colonne():
    salon = nouveau_commerce()
    code = code_de(salon)
    dix = prestation(salon, "Tous les 10 jours", 10)
    quarante = prestation(salon, "Tous les 40 jours", 40)

    scanner(code, prenom="Enretard", numero="0700000061", prestation_id=dix["id"], accord=True)
    reculer(code, "+33700000061", 12)                 # SMS prévu il y a 2 jours : à relancer aujourd'hui
    scanner(code, prenom="Pile", numero="0700000062", prestation_id=dix["id"], accord=True)
    reculer(code, "+33700000062", 10)                 # SMS prévu aujourd'hui
    scanner(code, prenom="Bientot", numero="0700000063", prestation_id=dix["id"], accord=True)
    reculer(code, "+33700000063", 7)                  # dans 3 jours : cette semaine
    scanner(code, prenom="Loin", numero="0700000064", prestation_id=quarante["id"], accord=True)   # dans 40 jours
    scanner(code, prenom="Muette", numero="0700000065", prestation_id=dix["id"], accord=False)     # pas d'accord

    t = toutes(salon)
    assert t["Enretard"]["colonne"] == "aujourdhui"
    assert t["Pile"]["colonne"] == "aujourdhui"
    assert t["Bientot"]["colonne"] == "semaine"
    assert t["Loin"]["colonne"] == "plus_tard"
    assert t["Muette"]["colonne"] == "sans"

    vue = salon.get("/api/clients/vue").json()
    assert vue["total"] == 5
    assert vue["colonnes"] == {"aujourdhui": 2, "semaine": 1, "plus_tard": 1, "sans": 1}
    mois = (aujourd_hui() + timedelta(days=40)).strftime("%Y-%m")
    assert [m["cle"] for m in vue["mois"]] == [mois]
    assert salon.get(f"/api/clients/liste?colonne=plus_tard&mois={mois}").json()["total"] == 1
    assert salon.get(f"/api/clients/liste?colonne=plus_tard&mois={mois}%2B").json()["total"] == 1
    assert salon.get("/api/clients/liste?colonne=plus_tard&mois=2099-01").json()["total"] == 0

    # Les plus en retard d'abord.
    ordre = [c["prenom"] for c in salon.get("/api/clients/liste?colonne=aujourdhui").json()["clients"]]
    assert ordre == ["Enretard", "Pile"]


def test_des_milliers_de_clientes_page_par_page():
    salon = nouveau_commerce()
    code = code_de(salon)
    remplissage = prestation(salon, "Remplissage masse", 21)
    creer_en_masse(code, 1200, remplissage["id"], il_y_a_jours=30)      # toutes en retard
    creer_en_masse(code, 300, remplissage["id"], il_y_a_jours=2, debut=5000)   # dans 19 jours

    vue = salon.get("/api/clients/vue").json()
    assert vue["total"] == 1500 and vue["colonnes"]["aujourdhui"] == 1200 and vue["colonnes"]["plus_tard"] == 300

    vues = set()
    page, pages = 0, None
    while pages is None or page < pages:
        r = salon.get(f"/api/clients/liste?colonne=aujourdhui&par=100&page={page}").json()
        pages = r["pages"]
        vues.update(c["id"] for c in r["clients"])
        page += 1
    assert pages == 12 and len(vues) == 1200, "chaque cliente une fois, aucune oubliée"
    assert salon.get("/api/clients/liste?colonne=aujourdhui&par=100&page=50").json()["clients"] == []

    # La recherche reste limitée à 30 résultats, avec le vrai total.
    r = salon.get("/api/clients/recherche?q=cliente").json()
    assert r["total"] == 1500 and len(r["clients"]) == 30
    assert salon.get("/api/clients/recherche?q=Cliente0042").json()["clients"][0]["prenom"] == "Cliente0042"


# =====================================================================
# 5. La recherche et la fiche
# =====================================================================

def test_recherche_comme_au_comptoir():
    salon = nouveau_commerce()
    code = code_de(salon)
    scanner(code, prenom="Inès", numero="06 12 34 56 78")
    scanner(code, prenom="Sinead", numero="06 98 76 54 32")
    scanner(code, prenom="Agnès", numero="07 11 11 11 11")

    def prenoms(q):
        return [c["prenom"] for c in salon.get(f"/api/clients/recherche?q={q}").json()["clients"]]

    assert prenoms("ines") == ["Inès"], "sans accents"
    assert prenoms("INES") == ["Inès"]
    assert prenoms("nes")[0] in ("Inès", "Agnès") and set(prenoms("nes")) == {"Inès", "Agnès"}
    assert prenoms("in")[0] == "Inès", "ceux qui commencent par le texte d'abord"
    assert prenoms("06 12 34") == ["Inès"], "le numéro tapé avec des espaces"
    assert prenoms("5678") == ["Inès"]
    assert prenoms("+33698") == ["Sinead"]
    assert prenoms("i") == [], "au moins 2 lettres"
    assert prenoms("zzz") == []


def test_fiche_historique_et_habitude():
    salon = nouveau_commerce()
    code = code_de(salon)
    gel = prestation(salon, "Gel", 21)
    pieds = prestation(salon, "Pieds", 30)
    tel, _ = scanner(code, prenom="Camille", numero="0700000070", prestation_id=gel["id"])
    for p in (pieds, gel, pieds, pieds, gel, gel, gel, pieds):
        reculer(code, "+33700000070", 5)
        scanner(code, telephone=tel, prestation_id=p["id"])
    camille = trouver(salon, "camille")
    fiche = salon.get(f"/api/clients/{camille['id']}").json()
    assert fiche["visites"] == 9
    assert fiche["habituelle"] == "Gel", "5 gels contre 4 pieds"
    assert fiche["derniere_prestation"] == "Pieds"
    assert fiche["historique"]["pages"] == 3
    derniere_page = salon.get(f"/api/clients/{camille['id']}?page=2").json()["historique"]
    assert len(derniere_page["visites"]) == 1 and derniere_page["visites"][0]["prestation"] == "Gel"
    # Une page trop loin rend la dernière, sans erreur.
    assert salon.get(f"/api/clients/{camille['id']}?page=99").json()["historique"]["page"] == 2


def test_modifier_une_fiche():
    salon = nouveau_commerce()
    code = code_de(salon)
    scanner(code, prenom="jade", numero="0700000080")
    jade = trouver(salon, "jade")
    fiche = salon.put(f"/api/clients/{jade['id']}", json={"prenom": "  Jade  ", "nom": " Moreau "}).json()
    assert fiche["prenom"] == "Jade" and fiche["nom"] == "Moreau"
    assert trouver(salon, "moreau")["id"] == jade["id"], "on la retrouve par son nom"
    r = salon.put(f"/api/clients/{jade['id']}", json={"prenom": "   "})
    assert r.status_code == 422 and "prénom" in r.json()["detail"]


def test_ajouter_une_visite_a_la_main():
    salon = nouveau_commerce()
    regler(salon, recompense="dixieme", tampons=5)
    code = code_de(salon)
    gel = prestation(salon, "Gel main", 21)
    scanner(code, prenom="Zoé", numero="0700000090")
    zoe = trouver(salon, "zoe")

    assert salon.post(f"/api/clients/{zoe['id']}/visites", json={"prestation_id": None}).status_code == 409
    for _ in range(4):
        reculer(code, "+33700000090", 1)
        fiche = salon.post(f"/api/clients/{zoe['id']}/visites", json={"prestation_id": gel["id"]}).json()
    assert fiche["tampons"] == 5 and fiche["historique"]["visites"][0]["code"], "la 5e visite donne un code"
    autre = nouveau_commerce("Ailleurs")
    sa_prestation = prestation(autre, "Pas à moi", 10)
    reculer(code, "+33700000090", 1)
    r = salon.post(f"/api/clients/{zoe['id']}/visites", json={"prestation_id": sa_prestation["id"]})
    assert r.status_code == 422


# =====================================================================
# 6. La page client : erreurs et réglages
# =====================================================================

@pytest.mark.parametrize("corps, message", [
    ({"prenom": "", "telephone": "0611111111"}, "prénom"),
    ({"prenom": "Sarah", "telephone": "03 88 12 34 56"}, "portable"),
    ({"prenom": "Sarah", "telephone": "06 12"}, "portable"),
    ({}, "prénom et votre téléphone"),
])
def test_erreurs_au_scan(corps, message):
    salon = nouveau_commerce()
    r = telephone_de_cliente().post(f"/api/c/{code_de(salon)}/visite", json=corps)
    assert r.status_code == 422 and message in r.json()["detail"]


def test_scan_d_un_qr_inconnu():
    assert telephone_de_cliente().get("/api/c/nexistepas").status_code == 404
    assert telephone_de_cliente().post("/api/c/nexistepas/visite", json={}).status_code == 404


def test_la_page_ne_propose_que_les_prestations_choisies():
    salon = nouveau_commerce()
    autre = nouveau_commerce("Autre")
    a = prestation(salon, "Proposée", 21)
    b = prestation(salon, "Cachée", 21)
    pirate = prestation(autre, "Pirate", 21)
    reglages = regler(salon, page_prestations=[a["id"], pirate["id"]])
    assert reglages["page_prestations"] == [a["id"]], "la prestation d'un autre commerce est ignorée"
    noms = [p["nom"] for p in telephone_de_cliente().get(f"/api/c/{code_de(salon)}").json()["commerce"]["prestations"]]
    assert "Proposée" in noms and "Cachée" not in noms
    r = telephone_de_cliente().post(f"/api/c/{code_de(salon)}/visite",
                                    json={"prenom": "Lou", "telephone": "0700000100", "prestation_id": pirate["id"]})
    assert r.status_code == 422


def test_trop_d_inscriptions_d_un_coup():
    salon = nouveau_commerce()
    code = code_de(salon)
    for i in range(20):
        _, r = scanner(code, prenom=f"Robot{i}", numero=f"07{i:08d}")
        assert r.status_code == 200
    _, r = scanner(code, prenom="Robot20", numero="0799999999")
    assert r.status_code == 429
    # Une cliente déjà connue passe toujours.
    reculer(code, "+33700000003", 1)
    _, r = scanner(code, prenom="Robot3", numero="0700000003")
    assert r.status_code == 200


# =====================================================================
# 7. Ajouter des clientes : tous les fichiers qu'on peut recevoir
# =====================================================================

def test_csv_google_sheets_virgules_utf8():
    salon = nouveau_commerce()
    lu = envoyer_fichier(salon, "Prénom,Nom,Téléphone\nSarah,Benali,0611223344\nInès,,+33755667788\n".encode("utf-8"), "export.csv").json()
    assert lu["devine"] == {"prenom": 0, "nom": 1, "telephone": 2, "visite": None, "prestation": None}
    assert lu["lignes"][1][0] == "Inès"


def test_csv_excel_francais_points_virgules_windows():
    salon = nouveau_commerce()
    lu = envoyer_fichier(salon, "Prénom;Portable\nInès;06.55.66.77.88\nLéa;0033612984503\n".encode("cp1252"), "excel.csv").json()
    assert lu["lignes"][0][0] == "Inès", "les accents de Windows sont relus"
    a = salon.post("/api/import/analyser", json={"clientes": lignes_choisies(lu)}).json()
    assert a["pretes"] == 2


def test_csv_avec_tabulations_et_bom():
    salon = nouveau_commerce()
    lu = envoyer_fichier(salon, "﻿Nom\tMobile\nNora\t0612345678\n".encode("utf-8"), "tab.txt").json()
    assert lu["colonnes"] == ["Nom", "Mobile"]
    assert lu["devine"]["prenom"] == 0 and lu["devine"]["telephone"] == 1, "seulement « Nom » : il sert de prénom"


def test_excel_sans_titres_avec_lignes_et_colonnes_vides():
    salon = nouveau_commerce()
    contenu = xlsx([
        [None, None, None, None],
        ["Sarah", None, 611223344, None],          # Excel a perdu le 0
        [None, None, None, None],
        ["CAMILLE", None, "07 81 44 92 10", None],
        ["léa", None, 33612984503, None],          # 33 sans le +
    ])
    lu = envoyer_fichier(salon, contenu, "carnet.xlsx").json()
    assert lu["colonnes"] == ["Colonne 1", "Colonne 2"], "colonnes vides retirées, pas de ligne de titres"
    assert len(lu["lignes"]) == 3
    r = salon.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "carnet.xlsx", "certifie": True,
                                                 "clientes": lignes_choisies(lu)}).json()
    assert r["ajoutees"] == 3
    assert trouver(salon, "camille")["prenom"] == "Camille", "« CAMILLE » devient « Camille »"
    assert trouver(salon, "lea")["telephone"] == "06 12 98 45 03"


def test_excel_export_planity_avec_plein_de_colonnes():
    salon = nouveau_commerce()
    contenu = xlsx([
        ["ID", "Civilité", "Prénom", "Nom de famille", "E-mail", "Téléphone mobile", "Date de naissance", "Notes"],
        [1, "Mme", "Sarah", "Benali", "s@x.fr", "+33 6 11 22 33 44", "01/01/1990", ""],
        [2, "Mme", "Inès", "Klein", "i@x.fr", "07 55 66 77 88", "", "VIP"],
    ])
    lu = envoyer_fichier(salon, contenu, "planity.xlsx").json()
    assert lu["colonnes"][lu["devine"]["prenom"]] == "Prénom"
    assert lu["colonnes"][lu["devine"]["nom"]] == "Nom de famille"
    assert lu["colonnes"][lu["devine"]["telephone"]] == "Téléphone mobile"


@pytest.mark.parametrize("contenu, nom, statut, morceau", [
    (b"", "vide.csv", 422, "vide"),
    (b"Prenom;Telephone\n", "titres.csv", 422, "titres"),
    (b"xx", "vieux.xls", 422, ".xlsx"),
    (b"xx", "photo.png", 422, "Excel"),
    (b"pas un excel", "faux.xlsx", 422, "ne s'ouvre pas"),
    (b"a" * (2 * 1024 * 1024 + 1), "gros.csv", 413, "trop lourd"),
])
def test_fichiers_refuses(contenu, nom, statut, morceau):
    salon = nouveau_commerce()
    r = envoyer_fichier(salon, contenu, nom)
    assert r.status_code == statut and morceau in r.json()["detail"]


def test_fichier_trop_long():
    salon = nouveau_commerce()
    lignes = "Prénom;Portable\n" + "".join(f"C{i};06{i:08d}\n" for i in range(5001))
    r = envoyer_fichier(salon, lignes.encode(), "long.csv")
    assert r.status_code == 422 and "5000" in r.json()["detail"]


@pytest.mark.parametrize("numero, attendu", [
    ("06 11 22 33 44", "+33611223344"),
    ("06.11.22.33.44", "+33611223344"),
    ("06-11-22-33-44", "+33611223344"),
    ("+33 6 11 22 33 44", "+33611223344"),
    ("0033611223344", "+33611223344"),
    ("611223344", "+33611223344"),
    ("33611223344", "+33611223344"),
    ("(06) 11 22 33 44", "+33611223344"),
    ("03 88 12 34 56", None),
    ("06 11 22", None),
    ("", None),
    ("+44 7700 900123", None),
])
def test_tous_les_formats_de_numero(numero, attendu):
    from app.routers.importer import numero_importe
    assert numero_importe(numero) == attendu


def test_import_complet_avec_tri():
    salon = nouveau_commerce()
    code = code_de(salon)
    scanner(code, prenom="Inès", numero="0755667788")   # déjà venue par l'affiche
    carnet = (
        "Prénom;Nom;Portable\n"
        "Sarah;Benali;06 11 22 33 44\n"
        "Inès;Klein;07 55 66 77 88\n"        # déjà chez vous
        "Sarah;Benali;0611223344\n"          # en double dans le fichier
        "Nora;;03 88 12 34 56\n"             # fixe
        ";Sans;06 99 99 99 99\n"             # sans prénom
        "Camille;Roth;\n"                    # sans numéro
        "jade;MOREAU;0612121212\n"
    ).encode("utf-8")
    lu = envoyer_fichier(salon, carnet, "carnet.csv").json()
    a = salon.post("/api/import/analyser", json={"clientes": lignes_choisies(lu)}).json()
    assert (a["pretes"], a["deja"], a["invalides"]) == (2, 2, 3)
    assert {x["raison"] for x in a["exemples_invalides"]} == {"pas un portable", "sans prénom"}

    # Le commerçant choisit une mauvaise colonne pour le prénom : les comptes changent.
    mauvais = [dict(l, prenom=l["nom"]) for l in lignes_choisies(lu)]
    a2 = salon.post("/api/import/analyser", json={"clientes": mauvais}).json()
    assert a2["pretes"] != a["pretes"]

    r = salon.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "carnet.csv", "certifie": True,
                                                 "clientes": lignes_choisies(lu)}).json()
    assert (r["ajoutees"], r["deja"], r["invalides"]) == (2, 2, 3)
    jade = trouver(salon, "jade")
    assert jade["prenom"] == "Jade" and jade["nom"] == "Moreau" and jade["origine"] == "import"
    ines = trouver(salon, "ines")
    assert ines["origine"] == "affiche" and ines["nom"] == "", "Inès venue par l'affiche n'est pas touchée"
    assert salon.get("/api/clients/vue").json()["origines"] == {"affiche": 1, "import": 2, "main": 0}

    # Réimporter le même fichier n'ajoute rien.
    r = salon.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "carnet.csv", "certifie": True,
                                                 "clientes": lignes_choisies(lu)})
    assert r.status_code == 422


def test_sans_la_case_rien_n_est_ajoute():
    salon = nouveau_commerce()
    r = salon.post("/api/import/ajouter", json={"origine": "main", "certifie": False,
                                                 "clientes": [{"prenom": "Sarah", "telephone": "0611223344"}]})
    assert r.status_code == 422 and "Ce sont mes clients" in r.json()["detail"]
    assert salon.get("/api/clients/vue").json()["total"] == 0


def test_les_importees_restent_sans_sms_jusqu_a_leur_accord():
    salon = nouveau_commerce()
    importer(salon, "Prénom;Portable\nSarah;0611223344\nInès;0755667788\n".encode())
    vue = salon.get("/api/clients/vue").json()
    assert vue["colonnes"]["sans"] == 2 and vue["colonnes"]["aujourdhui"] == 0
    sarah = trouver(salon, "sarah")
    assert sarah["sans_sms"] == "Pas encore d'accord SMS" and sarah["visites"] == 0 and sarah["tampons"] == 0


# =====================================================================
# 8. Le message d'accueil et le lien vers la carte
# =====================================================================

def test_histoire_d_une_cliente_importee():
    """Importée, elle reçoit le message, ouvre sa carte chez elle, accepte les SMS, puis vient au comptoir."""
    salon = nouveau_commerce("Onglerie Saïd")
    code = code_de(salon)
    gel = prestation(salon, "Gel accueil", 21)
    r = importer(salon, "Prénom;Nom;Portable\nSarah;Benali;0611223344\nInès;;0755667788\n".encode())
    # L'aperçu montre le SMS exactement comme il partira : « ï » devient « i » pour tenir dans un SMS simple.
    assert "Bonjour Sarah, c'était un plaisir de vous accueillir chez Onglerie Said." in r["accueil"]["exemple"]

    # Le message d'accueil : une seule fois.
    assert salon.post(f"/api/import/{r['id']}/accueil").json()["preparees"] == 2
    assert salon.post(f"/api/import/{r['id']}/accueil").status_code == 409

    # Le lien qu'elle reçoit (on le reconstruit à partir de son jeton).
    with SessionLocal() as db:
        jeton = db.query(Client).filter(Client.commerce_id == id_commerce(code), Client.telephone == "+33611223344").one().jeton
    tel = telephone_de_cliente()

    # Chez elle : elle ouvre le lien. Reconnue, aucune visite, aucun tampon.
    page = tel.get(f"/api/c/{code}?j={jeton}").json()
    assert page["depuis_lien"] is True and page["client"]["prenom"] == "Sarah"
    assert page["client"]["tampons"] == 0 and page["client"]["accord_sms"] is False
    # Elle rouvre le lien dix fois : toujours rien.
    for _ in range(10):
        tel.get(f"/api/c/{code}?j={jeton}")
    assert trouver(salon, "benali")["visites"] == 0

    # Elle accepte les SMS.
    assert tel.post(f"/api/c/{code}/accord", json={"accord_sms": True}).json()["accord_sms"] is True
    sarah = trouver(salon, "benali")
    assert sarah["sans_sms"] == "Aucune visite", "accord donné, mais pas encore venue : rien à calculer"

    # Au comptoir, elle scanne l'affiche : son téléphone la reconnaît, premier tampon.
    _, r = scanner(code, telephone=tel, prestation_id=gel["id"])
    assert r.json()["tampons"] == 1
    sarah = trouver(salon, "benali")
    assert sarah["prochain_sms"] == (aujourd_hui() + timedelta(days=21)).isoformat()
    assert toutes(salon)["Sarah"]["colonne"] == "plus_tard"
    fiche = salon.get(f"/api/clients/{sarah['id']}").json()
    assert fiche["origine"] == "import" and fiche["arrivee"]["premiere_visite"] == aujourd_hui().isoformat()
    assert fiche["arrivee"]["accueil_le"] is not None

    # Inès, elle, n'a jamais ouvert le lien : elle scanne et tape son numéro.
    _, r = scanner(code, prenom="Inès", numero="07 55 66 77 88", prestation_id=gel["id"], accord=True)
    assert r.json()["tampons"] == 1
    assert len(salon.get("/api/clients/recherche?q=ines").json()["clients"]) == 1, "pas de doublon"
    assert salon.get("/api/clients/vue").json()["origines"]["import"] == 2


def test_un_lien_ne_marche_que_chez_son_commerce():
    a, b = nouveau_commerce("A"), nouveau_commerce("B")
    importer(a, "Prénom;Portable\nSarah;0611223344\n".encode())
    with SessionLocal() as db:
        jeton = db.query(Client).filter(Client.commerce_id == id_commerce(code_de(a)), Client.telephone == "+33611223344").one().jeton
    page = telephone_de_cliente().get(f"/api/c/{code_de(b)}?j={jeton}").json()
    assert page["client"] is None and page["depuis_lien"] is False
    assert telephone_de_cliente().get(f"/api/c/{code_de(a)}?j=nimportequoi").json()["client"] is None


def test_ajout_a_la_main_puis_message():
    salon = nouveau_commerce()
    r = salon.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "clientes": [
        {"prenom": "Rania", "nom": "", "telephone": "06 02 33 18 74"},
        {"prenom": "Lou", "nom": "Martin", "telephone": "07 12 12 12 12"},
    ]}).json()
    assert r["ajoutees"] == 2
    assert salon.get("/api/clients/vue").json()["origines"] == {"affiche": 0, "import": 0, "main": 2}
    lou = trouver(salon, "martin")
    fiche = salon.get(f"/api/clients/{lou['id']}").json()
    assert fiche["arrivee"]["origine"] == "main" and fiche["arrivee"]["fichier"] == ""
    assert salon.post(f"/api/import/{r['id']}/accueil").json()["preparees"] == 2


# =====================================================================
# 9. Chacun chez soi : un commerce ne voit jamais les clientes d'un autre
# =====================================================================

def test_cloisons_entre_commerces():
    a, b = nouveau_commerce("Salon A"), nouveau_commerce("Salon B")
    regler(a, recompense="dixieme", tampons=5)
    code_a = code_de(a)
    tel, _ = scanner(code_a, prenom="Secrète", numero="0700000200")
    for _ in range(4):
        reculer(code_a, "+33700000200", 1)
        _, r = scanner(code_a, telephone=tel)
    code_recompense = r.json()["code_recompense"]
    lot = importer(a, "Prénom;Portable\nCachée;0611223344\n".encode())
    secrete = trouver(a, "secrete")

    assert b.get("/api/clients/recherche?q=secrete").json()["clients"] == []
    assert b.get("/api/clients/vue").json()["total"] == 0
    assert b.get(f"/api/clients/{secrete['id']}").status_code == 404
    assert b.put(f"/api/clients/{secrete['id']}", json={"prenom": "Pirate"}).status_code == 404
    assert b.post(f"/api/clients/{secrete['id']}/visites", json={}).status_code == 404
    assert b.get(f"/api/codes/{code_recompense}").status_code == 404
    assert b.post(f"/api/codes/{code_recompense}/utiliser").status_code == 404
    assert b.post(f"/api/import/{lot['id']}/accueil").status_code == 404
    # Le même numéro peut exister dans les deux commerces : ce sont deux fiches différentes.
    importer(b, "Prénom;Portable\nSecrète;0700000200\n".encode())
    assert trouver(b, "secrete")["visites"] == 0 and trouver(a, "secrete")["visites"] == 5


def test_tout_est_ferme_sans_connexion():
    visiteur = TestClient(app)
    for methode, chemin in [
        ("get", "/api/clients/vue"), ("get", "/api/clients/liste?colonne=sans"), ("get", "/api/clients/recherche?q=ab"),
        ("get", "/api/clients/1"), ("put", "/api/clients/1"), ("post", "/api/clients/1/visites"),
        ("get", "/api/codes/ABCD"), ("post", "/api/codes/ABCD/utiliser"),
        ("post", "/api/import/lire?nom=a.csv"), ("post", "/api/import/analyser"), ("post", "/api/import/ajouter"),
        ("post", "/api/import/1/accueil"), ("get", "/api/affiche"), ("get", "/api/moi"),
    ]:
        r = getattr(visiteur, methode)(chemin, json={}) if methode in ("put", "post") and "lire" not in chemin else getattr(visiteur, methode)(chemin)
        assert r.status_code == 401, f"{methode.upper()} {chemin} répond {r.status_code}"


def test_deconnexion_ferme_tout():
    salon = nouveau_commerce()
    assert salon.get("/api/clients/vue").status_code == 200
    salon.post("/api/auth/deconnexion")
    assert salon.get("/api/clients/vue").status_code == 401


# =====================================================================
# 10. Voir ses clients importés : ligne par ligne, filtre, « Mes ajouts »
# =====================================================================

def test_le_fichier_ligne_par_ligne():
    salon = nouveau_commerce()
    scanner(code_de(salon), prenom="Inès", numero="0755667788")
    carnet = ("Prénom;Portable\nSarah;0611223344\nInès;0755667788\nSarah;0611223344\n"
              "Nora;03 88 12 34 56\nLina;06 12 34\n;0699999999\nZoé;\n").encode()
    lu = envoyer_fichier(salon, carnet, "c.csv").json()
    etats = salon.post("/api/import/analyser", json={"clientes": lignes_choisies(lu)}).json()["etats"]
    assert [(e["etat"], e["raison"]) for e in etats] == [
        ("pret", ""),
        ("deja", "déjà chez vous"),
        ("deja", "en double dans le fichier"),
        ("cote", "numéro fixe"),
        ("cote", "numéro incomplet"),
        ("cote", "sans prénom"),
        ("cote", "sans numéro"),
    ]


def test_filtrer_les_importes_et_mes_ajouts():
    salon = nouveau_commerce()
    code = code_de(salon)
    scanner(code, prenom="Affiche", numero="0700000300")
    lot1 = importer(salon, "Prénom;Nom;Portable\nSarah;Benali;0611223344\nInès;;0755667788\nLéa;Roth;0612121212\n".encode(), "carnet.csv")
    lot2 = salon.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "clientes": [
        {"prenom": "Rania", "telephone": "0602331874"}]}).json()

    # Seulement les importés, triés par prénom, avec leur état.
    r = salon.get("/api/clients/filtre?origine=import").json()
    assert r["total"] == 3 and [c["prenom"] for c in r["clients"]] == ["Inès", "Léa", "Sarah"]
    assert all(c["etat"] == "pas_encore" for c in r["clients"])
    assert salon.get("/api/clients/filtre?origine=main").json()["total"] == 1
    assert salon.get("/api/clients/filtre?origine=affiche").json()["total"] == 1
    assert salon.get("/api/clients/filtre?origine=import&q=roth").json()["clients"][0]["prenom"] == "Léa"
    assert salon.get("/api/clients/filtre?origine=import&q=0612").json()["clients"][0]["prenom"] == "Léa"
    p = salon.get("/api/clients/filtre?origine=import&par=2&page=1").json()
    assert p["pages"] == 2 and len(p["clients"]) == 1

    # Sarah ouvre son lien et accepte les SMS ; Inès vient au comptoir.
    with SessionLocal() as db:
        jeton = db.query(Client).filter(Client.commerce_id == id_commerce(code), Client.telephone == "+33611223344").one().jeton
    tel = telephone_de_cliente()
    tel.get(f"/api/c/{code}?j={jeton}")
    tel.get(f"/api/c/{code}?j={jeton}")   # deux fois : comptée une seule fois
    tel.post(f"/api/c/{code}/accord", json={"accord_sms": True})
    scanner(code, prenom="Inès", numero="0755667788")

    r = salon.get(f"/api/clients/filtre?import_id={lot1['id']}").json()
    assert r["comptes"] == {"revenus": 1, "accord": 1, "pas_encore": 1}
    assert [c["prenom"] for c in salon.get(f"/api/clients/filtre?import_id={lot1['id']}&etat=accord").json()["clients"]] == ["Sarah"]
    assert [c["prenom"] for c in salon.get(f"/api/clients/filtre?import_id={lot1['id']}&etat=revenus").json()["clients"]] == ["Inès"]

    ajouts = salon.get("/api/import/ajouts").json()["ajouts"]
    assert [a["id"] for a in ajouts] == [lot2["id"], lot1["id"]], "le plus récent d'abord"
    carnet = ajouts[1]
    assert carnet["fichier"] == "carnet.csv" and carnet["origine"] == "fichier" and carnet["nombre"] == 3
    assert (carnet["cartes_ouvertes"], carnet["accord"], carnet["revenus"]) == (1, 1, 1)
    assert carnet["accueil_le"] is None
    salon.post(f"/api/import/{lot1['id']}/accueil")
    assert salon.get("/api/import/ajouts").json()["ajouts"][1]["accueil_le"] is not None
    assert ajouts[0]["origine"] == "main" and ajouts[0]["nombre"] == 1

    # Un autre commerce ne voit rien de tout ça.
    autre = nouveau_commerce("Autre")
    assert autre.get("/api/import/ajouts").json()["ajouts"] == []
    assert autre.get(f"/api/clients/filtre?import_id={lot1['id']}").json()["total"] == 0
