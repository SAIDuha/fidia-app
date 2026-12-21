"""Mot de passe oublié : un lien par e-mail, valable 1 heure, une seule fois."""
import re
from datetime import timedelta

from fastapi.testclient import TestClient

from app import courriel
from app.db import SessionLocal
from app.main import app
from app.models import JetonMotDePasse

from test_scenarios import nouveau_commerce


def email_de(salon) -> str:
    return salon.get("/api/moi").json()["email"]


def dernier_lien() -> str:
    texte = courriel.ENVOYES[-1].get_body(preferencelist=("plain",)).get_content()
    return re.search(r"/connexion\?nouveau=([\w-]+)", texte).group(1)


def test_le_parcours_complet():
    salon = nouveau_commerce("Barber Yanis")
    email = email_de(salon)
    visiteur = TestClient(app)
    avant = len(courriel.ENVOYES)
    assert visiteur.post("/api/auth/oubli", json={"email": email.upper()}).json() == {"ok": True}
    assert len(courriel.ENVOYES) == avant + 1
    message = courriel.ENVOYES[-1]
    assert message["To"] == email and "Barber Yanis" in message.get_body(preferencelist=("plain",)).get_content()
    jeton = dernier_lien()

    assert visiteur.post("/api/auth/nouveau-mot-de-passe", json={"jeton": jeton, "mot_de_passe": "court"}).status_code == 422
    r = visiteur.post("/api/auth/nouveau-mot-de-passe", json={"jeton": jeton, "mot_de_passe": "nouveaumotdepasse"})
    assert r.status_code == 200 and r.json()["nom"] == "Barber Yanis"
    assert visiteur.get("/api/moi").status_code == 200, "connecté directement"

    # Le lien ne sert qu'une fois ; l'ancien mot de passe ne marche plus, le nouveau oui.
    assert visiteur.post("/api/auth/nouveau-mot-de-passe", json={"jeton": jeton, "mot_de_passe": "encoreunautre"}).status_code == 400
    autre = TestClient(app)
    assert autre.post("/api/auth/connexion", json={"email": email, "mot_de_passe": "motdepasse"}).status_code == 401
    assert autre.post("/api/auth/connexion", json={"email": email, "mot_de_passe": "nouveaumotdepasse"}).status_code == 200


def test_une_adresse_inconnue_ne_se_devine_pas():
    avant = len(courriel.ENVOYES)
    r = TestClient(app).post("/api/auth/oubli", json={"email": "personne@nulle-part.fr"})
    assert r.json() == {"ok": True} and len(courriel.ENVOYES) == avant


def test_un_lien_trop_vieux_ne_marche_plus():
    salon = nouveau_commerce()
    TestClient(app).post("/api/auth/oubli", json={"email": email_de(salon)})
    jeton = dernier_lien()
    with SessionLocal() as db:
        j = db.query(JetonMotDePasse).order_by(JetonMotDePasse.id.desc()).first()
        j.expire_le = j.expire_le - timedelta(hours=2)
        db.commit()
    r = TestClient(app).post("/api/auth/nouveau-mot-de-passe", json={"jeton": jeton, "mot_de_passe": "nouveaumotdepasse"})
    assert r.status_code == 400 and "plus valable" in r.json()["detail"]


def test_pas_plus_de_3_liens_par_heure():
    salon = nouveau_commerce()
    email = email_de(salon)
    avant = len(courriel.ENVOYES)
    for _ in range(5):
        TestClient(app).post("/api/auth/oubli", json={"email": email})
    assert len(courriel.ENVOYES) - avant == 3


def test_un_faux_jeton():
    r = TestClient(app).post("/api/auth/nouveau-mot-de-passe", json={"jeton": "x" * 40, "mot_de_passe": "nouveaumotdepasse"})
    assert r.status_code == 400
