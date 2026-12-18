"""Tests de l'API Fidia. Lancer avec : pytest"""
import sqlite3

from fastapi.testclient import TestClient

from app.config import DATABASE_URL
from app.main import app
from app.routers import affiche as module_affiche

# La base temporaire que l'application utilise pendant les tests (préparée par conftest.py).
# On la lit depuis la config de l'appli : surtout ne pas réimporter conftest, qui en créerait une seconde.
FICHIER = DATABASE_URL.removeprefix("sqlite:///")


# ---------- Migration automatique ----------

def test_les_colonnes_nouvelles_sont_ajoutees_a_une_ancienne_base():
    with sqlite3.connect(FICHIER) as cx:
        colonnes_prestations = {l[1] for l in cx.execute("PRAGMA table_info(prestations)")}
        colonnes_commerces = {l[1] for l in cx.execute("PRAGMA table_info(commerces)")}
        ancienne = cx.execute("SELECT nom, categorie, rythme_jours FROM prestations WHERE id = 1").fetchone()
    assert "categorie" in colonnes_prestations
    assert {"formule", "code_public", "affiche_couleur", "logo_donnees"} <= colonnes_commerces
    assert ancienne == ("Coupe", "", 28)


# ---------- Inscription ----------

def test_inscription_prepare_les_prestations_par_categorie(connecte):
    moi = connecte.get("/api/moi").json()
    categories = {p["categorie"] for p in moi["prestations"]}
    assert {"Remplissages", "Poses", "Soins"} <= categories
    assert any(p["rythme_jours"] == 0 for p in moi["prestations"]), "la dépose n'envoie pas de SMS"


def test_inscription_retient_la_formule_du_site(client):
    r = client.post("/api/auth/inscription", json={
        "email": "formule@test.fr", "mot_de_passe": "motdepasse", "nom": "Barbier",
        "metier": "barbier", "formule": "annuel",
    })
    assert r.status_code == 201
    with sqlite3.connect(FICHIER) as cx:
        assert cx.execute("SELECT formule FROM commerces WHERE email='formule@test.fr'").fetchone() == ("annuel",)


def test_formule_inconnue_ignoree(client):
    r = client.post("/api/auth/inscription", json={
        "email": "bidon@test.fr", "mot_de_passe": "motdepasse", "nom": "X", "metier": "garage", "formule": "gratuit",
    })
    assert r.status_code == 201
    with sqlite3.connect(FICHIER) as cx:
        assert cx.execute("SELECT formule FROM commerces WHERE email='bidon@test.fr'").fetchone() == ("",)


def test_email_deja_pris(client):
    corps = {"email": "double@test.fr", "mot_de_passe": "motdepasse", "nom": "A", "metier": "barbier"}
    assert client.post("/api/auth/inscription", json=corps).status_code == 201
    r = client.post("/api/auth/inscription", json=corps)
    assert r.status_code == 409
    assert "existe déjà" in r.json()["detail"]


def test_erreurs_en_francais(client):
    r = client.post("/api/auth/inscription", json={"email": "a@b.fr", "mot_de_passe": "court", "nom": "A", "metier": "barbier"})
    assert r.status_code == 422
    assert r.json()["detail"] == "Le mot de passe doit faire au moins 8 caractères."


# ---------- Connexion ----------

def test_connexion_et_deconnexion(client):
    client.post("/api/auth/inscription", json={"email": "co@test.fr", "mot_de_passe": "motdepasse", "nom": "A", "metier": "barbier"})
    client.post("/api/auth/deconnexion")
    assert client.get("/api/moi").status_code == 401
    assert client.post("/api/auth/connexion", json={"email": "CO@test.fr", "mot_de_passe": "motdepasse"}).status_code == 200
    assert client.get("/api/moi").status_code == 200


def test_trop_d_essais_bloque_la_connexion(client):
    client.post("/api/auth/inscription", json={"email": "bloque@test.fr", "mot_de_passe": "motdepasse", "nom": "A", "metier": "barbier"})
    for _ in range(5):
        r = client.post("/api/auth/connexion", json={"email": "bloque@test.fr", "mot_de_passe": "mauvais!!"})
        assert r.status_code == 401
    r = client.post("/api/auth/connexion", json={"email": "bloque@test.fr", "mot_de_passe": "motdepasse"})
    assert r.status_code == 429
    assert "Trop d'essais" in r.json()["detail"]


# ---------- Prestations ----------

def test_prestation_avec_categorie_et_sans_sms(connecte):
    r = connecte.post("/api/prestations", json={"nom": "Nail art", "prix_centimes": 1000, "rythme_jours": 0, "categorie": "  Extras  "})
    assert r.status_code == 201
    p = r.json()
    assert p["categorie"] == "Extras" and p["rythme_jours"] == 0
    r = connecte.put(f"/api/prestations/{p['id']}", json={"nom": "Nail art", "prix_centimes": 1200, "rythme_jours": 21, "categorie": "Bijoux"})
    assert r.status_code == 200
    moi = connecte.get("/api/moi").json()
    modifiee = [x for x in moi["prestations"] if x["id"] == p["id"]][0]
    assert (modifiee["prix_centimes"], modifiee["rythme_jours"], modifiee["categorie"]) == (1200, 21, "Bijoux")
    assert connecte.delete(f"/api/prestations/{p['id']}").status_code == 204


def test_on_ne_touche_pas_aux_prestations_d_un_autre(connecte):
    autre = TestClient(app)
    autre.post("/api/auth/inscription", json={"email": "voisin@test.fr", "mot_de_passe": "motdepasse", "nom": "Voisin", "metier": "barbier"})
    sa_prestation = autre.get("/api/moi").json()["prestations"][0]["id"]
    r = connecte.put(f"/api/prestations/{sa_prestation}", json={"nom": "Pirate", "prix_centimes": 0, "rythme_jours": 7})
    assert r.status_code == 404
    assert connecte.delete(f"/api/prestations/{sa_prestation}").status_code == 404


# ---------- Affiche et QR ----------

def test_le_qr_pointe_vers_l_adresse_publique(connecte, monkeypatch):
    monkeypatch.setattr(module_affiche, "URL_PUBLIQUE", "https://app.fidia.fr")
    lien = connecte.get("/api/affiche").json()["lien_scan"]
    assert lien.startswith("https://app.fidia.fr/c/")


def test_qr_svg_et_page_de_scan(connecte):
    r = connecte.get("/api/affiche/qr.svg")
    assert r.status_code == 200 and r.text.lstrip().startswith("<svg")
    code = connecte.get("/api/affiche").json()["code"]
    page = connecte.get(f"/c/{code}")
    assert page.status_code == 200 and "cl-page" in page.text
    assert connecte.get("/c/inconnu").status_code == 404


# ---------- Adresses propres du site vitrine ----------

def test_adresse_inscription_garde_la_formule(client):
    r = client.get("/inscription?formule=annuel", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/inscription.html?formule=annuel"


# ---------- Page client : scan, carte de fidélité, visites ----------

from datetime import timedelta  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Client, Commerce, Visite, maintenant  # noqa: E402
from app.routers.client import normaliser_mobile  # noqa: E402


def code_de(client):
    return client.get("/api/affiche").json()["code"]


def un_visiteur():
    """Le téléphone d'un client : un navigateur à part, sans compte."""
    return TestClient(app)


def test_numeros_de_portable():
    assert normaliser_mobile("06 12 34 56 78") == "+33612345678"
    assert normaliser_mobile("+33 7 12 34 56 78") == "+33712345678"
    assert normaliser_mobile("0033612345678") == "+33612345678"
    assert normaliser_mobile("06.12.34.56.78") == "+33612345678"
    assert normaliser_mobile("01 23 45 67 89") is None   # fixe
    assert normaliser_mobile("0612") is None


def test_premiere_visite_puis_reconnaissance(connecte):
    code = code_de(connecte)
    prestation = connecte.get("/api/moi").json()["prestations"][0]
    tel = un_visiteur()

    page = tel.get(f"/api/c/{code}").json()
    assert page["client"] is None
    assert page["commerce"]["nom"] == "Lina Ongles"

    r = tel.post(f"/api/c/{code}/visite", json={
        "prenom": "Sarah", "telephone": "06 12 34 56 78", "prestation_id": prestation["id"], "accord_sms": True,
    })
    assert r.status_code == 200, r.text
    assert r.json()["tampons"] == 1 and r.json()["nouvelle_visite"] is True

    # Le même téléphone est reconnu ; un 2e scan le même jour ne donne pas de 2e tampon.
    page = tel.get(f"/api/c/{code}").json()
    assert page["client"]["prenom"] == "Sarah"
    assert page["client"]["derniere_prestation_id"] == prestation["id"]
    r = tel.post(f"/api/c/{code}/visite", json={"prestation_id": None})
    assert r.json()["nouvelle_visite"] is False and r.json()["tampons"] == 1

    # « Ce n'est pas moi » : plus reconnu.
    tel.post(f"/api/c/{code}/oublier")
    assert tel.get(f"/api/c/{code}").json()["client"] is None


def test_sans_numero_ni_cookie(connecte):
    r = un_visiteur().post(f"/api/c/{code_de(connecte)}/visite", json={"prestation_id": None})
    assert r.status_code == 422
    assert r.json()["detail"] == "Indiquez votre prénom et votre téléphone."


def test_numero_fixe_refuse(connecte):
    r = un_visiteur().post(f"/api/c/{code_de(connecte)}/visite", json={"prenom": "Léa", "telephone": "03 88 00 00 00"})
    assert r.status_code == 422
    assert "portable" in r.json()["detail"]


def test_accord_sms_jamais_coche_par_defaut(connecte):
    code = code_de(connecte)
    un_visiteur().post(f"/api/c/{code}/visite", json={"prenom": "Inès", "telephone": "0711223344"})
    with SessionLocal() as db:
        client = db.query(Client).filter(Client.telephone == "+33711223344").one()
        assert client.accord_sms is False


def test_prestation_d_un_autre_commerce_refusee(connecte):
    autre = TestClient(app)
    autre.post("/api/auth/inscription", json={"email": "autre-com@test.fr", "mot_de_passe": "motdepasse", "nom": "B", "metier": "barbier"})
    sa_prestation = autre.get("/api/moi").json()["prestations"][0]["id"]
    r = un_visiteur().post(f"/api/c/{code_de(connecte)}/visite", json={
        "prenom": "Léa", "telephone": "0699887766", "prestation_id": sa_prestation,
    })
    assert r.status_code == 422


def test_reglages_de_la_page_client(connecte):
    reglages = connecte.get("/api/affiche").json()
    mes_ids = [p["id"] for p in connecte.get("/api/moi").json()["prestations"]]
    corps = {k: reglages[k] for k in ("couleur", "phrase", "phrase_perso", "recompense_perso")}
    corps.update({"recompense": "dixieme", "tampons": 8, "page_prestations": mes_ids[:2] + [999999]})
    r = connecte.put("/api/affiche", json=corps)
    assert r.status_code == 200
    assert r.json()["page_prestations"] == mes_ids[:2], "un id qui n'est pas à moi est ignoré"
    page = un_visiteur().get(f"/api/c/{code_de(connecte)}").json()["commerce"]
    assert page["titre"] == "La 8e visite vous est offerte."
    assert page["tampons"] == 8 and page["recompense"] is True
    assert page["recompense_gagnee"] == "Votre 8e visite est offerte."
    assert page["recompense_courte"] == "la 8e offerte"
    assert page["recompense_case"] == "offert"
    assert [p["id"] for p in page["prestations"]] == mes_ids[:2]

    corps["recompense"] = "moins10"
    connecte.put("/api/affiche", json=corps)
    page = un_visiteur().get(f"/api/c/{code_de(connecte)}").json()["commerce"]
    assert page["recompense_case"] == "-10 %" and page["recompense_gagnee"] == "-10 % sur cette visite."

    corps["tampons"] = 7
    assert connecte.put("/api/affiche", json=corps).status_code == 422


def test_carte_pleine(connecte):
    code = code_de(connecte)
    reglages = connecte.get("/api/affiche").json()
    corps = {k: reglages[k] for k in ("couleur", "phrase", "phrase_perso", "recompense_perso")}
    corps.update({"recompense": "moins10", "tampons": 5, "page_prestations": None})
    connecte.put("/api/affiche", json=corps)

    tel = un_visiteur()
    tel.post(f"/api/c/{code}/visite", json={"prenom": "Nora", "telephone": "0655443322"})
    # 3 visites plus anciennes, les jours précédents
    with SessionLocal() as db:
        client = db.query(Client).filter(Client.telephone == "+33655443322").one()
        for jours in (3, 2, 1):
            db.add(Visite(client_id=client.id, commerce_id=client.commerce_id, prestation_nom="Autre",
                          le=maintenant() - timedelta(days=jours)))
        # la visite d'aujourd'hui passe à hier, pour pouvoir revenir aujourd'hui
        aujourd_hui = db.query(Visite).filter(Visite.client_id == client.id).order_by(Visite.le.desc()).first()
        aujourd_hui.le = maintenant() - timedelta(hours=30)
        db.commit()
    r = tel.post(f"/api/c/{code}/visite", json={"prestation_id": None}).json()
    assert r["tampons"] == 5 and r["carte_pleine"] is True
    assert len(r["code_recompense"]) == 4, "un code à montrer au comptoir"


# ---------- Onglet Clientes et codes de récompense ----------

def trois_clientes(connecte):
    code = code_de(connecte)
    prestations = connecte.get("/api/moi").json()["prestations"]
    avec_relance = next(p for p in prestations if p["rythme_jours"] > 0)
    sans_relance = next(p for p in prestations if p["rythme_jours"] == 0)
    un_visiteur().post(f"/api/c/{code}/visite", json={
        "prenom": "Sarah", "telephone": "0611111111", "prestation_id": avec_relance["id"], "accord_sms": True})
    un_visiteur().post(f"/api/c/{code}/visite", json={
        "prenom": "Inès", "telephone": "0622222222", "prestation_id": avec_relance["id"], "accord_sms": False})
    un_visiteur().post(f"/api/c/{code}/visite", json={
        "prenom": "Léa", "telephone": "0633333333", "prestation_id": sans_relance["id"], "accord_sms": True})
    return avec_relance, sans_relance


def tout_le_monde(connecte):
    """Toutes les clientes, colonne par colonne."""
    trouvees = {}
    for colonne in ("aujourdhui", "semaine", "plus_tard", "sans"):
        r = connecte.get(f"/api/clients/liste?colonne={colonne}&par=50").json()
        for c in r["clients"]:
            trouvees[c["prenom"]] = dict(c, colonne=colonne)
    return trouvees


def test_vue_et_colonnes_des_clientes(connecte):
    avec_relance, _ = trois_clientes(connecte)
    vue = connecte.get("/api/clients/vue").json()
    assert vue["total"] == 3
    assert sum(vue["colonnes"].values()) == 3 and vue["colonnes"]["sans"] == 2

    par_nom = tout_le_monde(connecte)
    assert set(par_nom) == {"Sarah", "Inès", "Léa"}
    from datetime import date
    attendu = (date.fromisoformat(vue["aujourdhui"]) + timedelta(days=avec_relance["rythme_jours"])).isoformat()
    assert par_nom["Sarah"]["prochain_sms"] == attendu
    assert par_nom["Sarah"]["telephone"] == "06 11 11 11 11"
    assert par_nom["Inès"]["prochain_sms"] is None and par_nom["Inès"]["sans_sms"] == "Pas d'accord SMS"
    assert par_nom["Léa"]["prochain_sms"] is None and par_nom["Léa"]["sans_sms"] == "Prestation sans relance"
    if par_nom["Sarah"]["colonne"] == "plus_tard":
        assert [m["cle"] for m in vue["mois"]] == [attendu[:7]]


def test_liste_par_pages(connecte):
    trois_clientes(connecte)
    r = connecte.get("/api/clients/liste?colonne=sans&par=1&page=1").json()
    assert r["total"] == 2 and r["pages"] == 2 and len(r["clients"]) == 1
    assert connecte.get("/api/clients/liste?colonne=nimporte").status_code == 422


def test_recherche_sans_accents_et_par_numero(connecte):
    trois_clientes(connecte)
    assert [c["prenom"] for c in connecte.get("/api/clients/recherche?q=ines").json()["clients"]] == ["Inès"]
    assert [c["prenom"] for c in connecte.get("/api/clients/recherche?q=0633").json()["clients"]] == ["Léa"]
    assert connecte.get("/api/clients/recherche?q=s").json()["clients"] == []


def test_fiche_modifier_et_ajouter_une_visite(connecte):
    avec_relance, _ = trois_clientes(connecte)
    sarah = connecte.get("/api/clients/recherche?q=sarah").json()["clients"][0]
    f = connecte.get(f"/api/clients/{sarah['id']}").json()
    assert f["visites"] == 1 and f["cartes_gagnees"] == 0 and f["habituelle"] == avec_relance["nom"]
    assert len(f["historique"]["visites"]) == 1

    # Déjà tamponnée aujourd'hui : pas de deuxième tampon
    assert connecte.post(f"/api/clients/{sarah['id']}/visites", json={"prestation_id": None}).status_code == 409
    with SessionLocal() as db:
        v = db.query(Visite).filter(Visite.client_id == sarah["id"]).one()
        v.le = maintenant() - timedelta(days=2)
        db.commit()
    f = connecte.post(f"/api/clients/{sarah['id']}/visites", json={"prestation_id": avec_relance["id"]}).json()
    assert f["visites"] == 2

    f = connecte.put(f"/api/clients/{sarah['id']}", json={"prenom": "Sara", "couper_sms": True}).json()
    assert f["prenom"] == "Sara" and f["prochain_sms"] is None and f["sans_sms"] == "A répondu STOP"


def test_historique_par_pages(connecte):
    tel = un_visiteur()
    tel.post(f"/api/c/{code_de(connecte)}/visite", json={"prenom": "Maya", "telephone": "0677777777"})
    with SessionLocal() as db:
        client = db.query(Client).filter(Client.telephone == "+33677777777").one()
        for jours in range(1, 10):
            db.add(Visite(client_id=client.id, commerce_id=client.commerce_id, prestation_nom="Autre",
                          le=maintenant() - timedelta(days=jours * 20)))
        db.commit()
        ident = client.id
    f = connecte.get(f"/api/clients/{ident}?page=2").json()
    assert f["visites"] == 10 and f["historique"]["pages"] == 3 and len(f["historique"]["visites"]) == 2


def test_les_clientes_d_un_autre_commerce_restent_cachees(connecte):
    autre = TestClient(app)
    autre.post("/api/auth/inscription", json={"email": "cache@test.fr", "mot_de_passe": "motdepasse", "nom": "C", "metier": "barbier"})
    un_visiteur().post(f"/api/c/{code_de(autre)}/visite", json={"prenom": "Karim", "telephone": "0644444444"})
    assert "Karim" not in tout_le_monde(connecte)
    assert connecte.get("/api/clients/recherche?q=karim").json()["clients"] == []
    with SessionLocal() as db:
        karim = db.query(Client).filter(Client.prenom == "Karim").one().id
    assert connecte.get(f"/api/clients/{karim}").status_code == 404


def test_code_de_recompense_utilisable_une_seule_fois(connecte):
    code = code_de(connecte)
    reglages = connecte.get("/api/affiche").json()
    corps = {k: reglages[k] for k in ("couleur", "phrase", "phrase_perso", "recompense_perso")}
    corps.update({"recompense": "dixieme", "tampons": 5, "page_prestations": None})
    connecte.put("/api/affiche", json=corps)

    tel = un_visiteur()
    tel.post(f"/api/c/{code}/visite", json={"prenom": "Nina", "telephone": "0655555555"})
    with SessionLocal() as db:
        client = db.query(Client).filter(Client.telephone == "+33655555555").one()
        for jours in (4, 3, 2):
            db.add(Visite(client_id=client.id, commerce_id=client.commerce_id, prestation_nom="Autre",
                          le=maintenant() - timedelta(days=jours)))
        premiere = db.query(Visite).filter(Visite.client_id == client.id).order_by(Visite.le.desc()).first()
        premiere.le = maintenant() - timedelta(days=5)
        db.commit()
    gagne = tel.post(f"/api/c/{code}/visite", json={"prestation_id": None}).json()["code_recompense"]
    assert len(gagne) == 4

    v = connecte.get(f"/api/codes/{gagne.lower()}").json()
    assert v["prenom"] == "Nina" and v["utilise_le"] is None
    assert connecte.post(f"/api/codes/{gagne}/utiliser").status_code == 200
    assert connecte.get(f"/api/codes/{gagne}").json()["utilise_le"] is not None
    assert connecte.post(f"/api/codes/{gagne}/utiliser").status_code == 409
    assert connecte.get("/api/codes/ZZZZ").status_code == 404


# ---------- Ajouter des clientes : import d'un fichier ou à la main ----------

CSV_CARNET = (
    "Prénom;Nom;Portable;Dernier RDV\n"
    "Sarah;Benali;06 11 22 33 44;03/12/2026\n"
    "INÈS;;0755667788;\n"
    "Nora;Haddad;03 88 12 34 56;\n"          # fixe : laissée de côté
    ";Sans prénom;06 99 88 77 66;\n"          # sans prénom : laissée de côté
    "Sarah;Benali;06 11 22 33 44;\n"          # en double dans le fichier
).encode("cp1252")


def lire_carnet(connecte, contenu=CSV_CARNET, nom="carnet.csv"):
    return connecte.post(f"/api/import/lire?nom={nom}", content=contenu,
                         headers={"Content-Type": "application/octet-stream"})


def lignes_du_carnet(r):
    ch = r["devine"]
    return [{"prenom": l[ch["prenom"]], "nom": l[ch["nom"]] if ch["nom"] is not None else "",
             "telephone": l[ch["telephone"]]} for l in r["lignes"]]


def test_import_trouve_les_colonnes(connecte):
    r = lire_carnet(connecte)
    assert r.status_code == 200
    r = r.json()
    assert r["colonnes"] == ["Prénom", "Nom", "Portable", "Dernier RDV"]
    assert r["devine"] == {"prenom": 0, "nom": 1, "telephone": 2}
    assert len(r["lignes"]) == 5


def test_import_excel_sans_titres_et_zero_perdu(connecte):
    import io
    from openpyxl import Workbook
    classeur = Workbook()
    feuille = classeur.active
    feuille.append(["Léa", 612984503])        # Excel a mangé le 0
    feuille.append(["Camille", "07 81 44 92 10"])
    tampon = io.BytesIO()
    classeur.save(tampon)
    r = lire_carnet(connecte, tampon.getvalue(), "liste.xlsx").json()
    assert r["colonnes"] == ["Colonne 1", "Colonne 2"]
    assert r["devine"]["telephone"] == 1 and r["devine"]["prenom"] == 0
    a = connecte.post("/api/import/analyser", json={"clientes": lignes_du_carnet(r)}).json()
    assert a["pretes"] == 2


def test_import_refuse_les_vieux_excel(connecte):
    r = lire_carnet(connecte, b"xxxx", "vieux.xls")
    assert r.status_code == 422 and ".xlsx" in r.json()["detail"]


def test_import_trie_et_certifie(connecte):
    code = code_de(connecte)
    # Une cliente déjà venue par l'affiche
    un_visiteur().post(f"/api/c/{code}/visite", json={"prenom": "Inès", "telephone": "0755667788"})
    clientes = lignes_du_carnet(lire_carnet(connecte).json())

    a = connecte.post("/api/import/analyser", json={"clientes": clientes}).json()
    assert (a["pretes"], a["deja"], a["invalides"]) == (1, 2, 2)

    refuse = connecte.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "carnet.csv", "certifie": False, "clientes": clientes})
    assert refuse.status_code == 422

    r = connecte.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "carnet.csv", "certifie": True, "clientes": clientes}).json()
    assert (r["ajoutees"], r["deja"], r["invalides"]) == (1, 2, 2)
    assert r["accueil"]["exemple"].startswith("Bonjour Sarah, c'était un plaisir de vous accueillir")
    assert "STOP" in r["accueil"]["exemple"] and "?j=" in r["accueil"]["exemple"]

    vue = connecte.get("/api/clients/vue").json()
    assert vue["origines"] == {"affiche": 1, "import": 1, "main": 0}
    sarah = connecte.get("/api/clients/recherche?q=benali").json()["clients"][0]
    assert sarah["prenom"] == "Sarah" and sarah["nom"] == "Benali" and sarah["origine"] == "import"
    assert sarah["sans_sms"] == "Pas encore d'accord SMS" and sarah["tampons"] == 0
    fiche = connecte.get(f"/api/clients/{sarah['id']}").json()
    assert fiche["arrivee"]["origine"] == "import" and fiche["arrivee"]["fichier"] == "carnet.csv"
    # Inès, venue par l'affiche, garde sa fiche telle quelle
    ines = connecte.get("/api/clients/recherche?q=ines").json()["clients"][0]
    assert ines["origine"] == "affiche" and ines["visites"] == 1


def test_ajout_a_la_main(connecte):
    r = connecte.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "clientes": [
        {"prenom": "rania", "nom": "", "telephone": "06 02 33 18 74"}]}).json()
    assert r["ajoutees"] == 1
    rania = connecte.get("/api/clients/recherche?q=rania").json()["clients"][0]
    assert rania["prenom"] == "Rania" and rania["origine"] == "main"
    vide = connecte.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "clientes": [
        {"prenom": "Rania", "telephone": "06 02 33 18 74"}]})
    assert vide.status_code == 422, "déjà là : rien de nouveau à ajouter"


def test_message_d_accueil_une_seule_fois(connecte):
    clientes = lignes_du_carnet(lire_carnet(connecte).json())
    r = connecte.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "c.csv", "certifie": True, "clientes": clientes}).json()
    a = connecte.post(f"/api/import/{r['id']}/accueil").json()
    assert a == {"preparees": 2, "envoi": "en_attente"}
    assert connecte.post(f"/api/import/{r['id']}/accueil").status_code == 409
    sarah = connecte.get("/api/clients/recherche?q=sarah").json()["clients"][0]
    assert connecte.get(f"/api/clients/{sarah['id']}").json()["arrivee"]["accueil_le"] is not None
    assert connecte.post("/api/import/9999/accueil").status_code == 404


def test_le_lien_d_accueil_ne_donne_pas_de_tampon(connecte):
    code = code_de(connecte)
    connecte.post("/api/import/ajouter", json={"origine": "main", "certifie": True, "clientes": [
        {"prenom": "Sarah", "telephone": "0611223344"}]})
    with SessionLocal() as db:
        # La base est partagée entre les tests : on cherche Sarah dans CE commerce.
        commerce = db.query(Commerce).filter(Commerce.code_public == code).one()
        jeton = db.query(Client).filter(Client.commerce_id == commerce.id, Client.telephone == "+33611223344").one().jeton

    tel = un_visiteur()
    page = tel.get(f"/api/c/{code}?j={jeton}").json()
    assert page["depuis_lien"] is True and page["client"]["prenom"] == "Sarah" and page["client"]["tampons"] == 0
    etat = tel.post(f"/api/c/{code}/accord", json={"accord_sms": True}).json()
    assert etat["accord_sms"] is True and etat["tampons"] == 0
    # Le cookie est posé : plus tard, au comptoir, elle est reconnue sans rien taper.
    assert tel.get(f"/api/c/{code}").json()["client"]["prenom"] == "Sarah"
    assert un_visiteur().get(f"/api/c/{code}?j=faux").json()["client"] is None
    assert un_visiteur().post(f"/api/c/{code}/accord", json={"accord_sms": True}).status_code == 404


def test_cliente_importee_qui_scanne_l_affiche(connecte):
    code = code_de(connecte)
    connecte.post("/api/import/ajouter", json={"origine": "fichier", "fichier": "c.csv", "certifie": True, "clientes": [
        {"prenom": "Sarah", "nom": "Benali", "telephone": "0611223344"}]})
    avant = connecte.get("/api/clients/recherche?q=sarah").json()["clients"][0]

    r = un_visiteur().post(f"/api/c/{code}/visite", json={"prenom": "Sarah", "telephone": "06 11 22 33 44", "accord_sms": True}).json()
    assert r["tampons"] == 1 and r["accord_sms"] is True

    trouvees = connecte.get("/api/clients/recherche?q=sarah").json()["clients"]
    assert len(trouvees) == 1 and trouvees[0]["id"] == avant["id"], "pas de doublon"
    fiche = connecte.get(f"/api/clients/{avant['id']}").json()
    assert fiche["origine"] == "import" and fiche["nom"] == "Benali"
    assert fiche["arrivee"]["premiere_visite"] is not None and fiche["visites"] == 1
