"""Inscription avec code de confirmation : on n'entre pas sans le code reçu par e-mail."""
from datetime import timedelta

from aide import code_recu
from fastapi.testclient import TestClient

from app import courriel
from app.db import SessionLocal
from app.main import app
from app.models import CodeEmail, Commerce

N = iter(range(10000))


def corps(email=None, mot_de_passe="motdepasse"):
    return {"email": email or f"confirme{next(N)}@test.fr", "mot_de_passe": mot_de_passe, "nom": "Salon Nour", "metier": "coiffure"}


def mails_pour(email):
    return [m for m in courriel.ENVOYES if m["To"] == email]


def test_sans_le_code_on_n_entre_pas():
    nav = TestClient(app)
    c = corps()
    r = nav.post("/api/auth/inscription", json=c)
    assert r.status_code == 201 and r.json() == {"a_confirmer": True, "email": c["email"]}
    assert nav.get("/api/moi").status_code == 401, "pas connecté avant le code"
    code = code_recu(c["email"])
    assert len(mails_pour(c["email"])) == 1, "seulement le code, pas encore le bienvenue"
    # Le bon mot de passe ne suffit pas non plus.
    r = TestClient(app).post("/api/auth/connexion", json={"email": c["email"], "mot_de_passe": "motdepasse"})
    assert r.status_code == 403 and "Confirmez" in r.json()["detail"]

    faux = "000000" if code != "000000" else "111111"
    r = nav.post("/api/auth/confirmer", json={"email": c["email"], "code": faux})
    assert r.status_code == 400 and "Encore 4 essais" in r.json()["detail"]
    r = nav.post("/api/auth/confirmer", json={"email": c["email"], "code": " ".join(code)})  # espaces tolérés
    assert r.status_code == 200 and r.json()["nom"] == "Salon Nour"
    assert nav.get("/api/moi").status_code == 200
    assert mails_pour(c["email"])[-1]["Subject"] == "Bienvenue sur Fidia, Salon Nour"
    # Le code ne sert qu'une fois ; ensuite la connexion normale marche.
    assert nav.post("/api/auth/confirmer", json={"email": c["email"], "code": code}).status_code == 409
    assert TestClient(app).post("/api/auth/connexion", json={"email": c["email"], "mot_de_passe": "motdepasse"}).status_code == 200


def test_5_essais_puis_nouveau_code():
    nav = TestClient(app)
    c = corps()
    nav.post("/api/auth/inscription", json=c)
    code = code_recu(c["email"])
    faux = "000000" if code != "000000" else "111111"
    for _ in range(4):
        assert nav.post("/api/auth/confirmer", json={"email": c["email"], "code": faux}).status_code == 400
    assert nav.post("/api/auth/confirmer", json={"email": c["email"], "code": faux}).status_code == 429
    assert nav.post("/api/auth/confirmer", json={"email": c["email"], "code": code}).status_code == 429, "même le bon est bloqué"
    # Renvoyer : pas avant 60 secondes…
    avant = len(mails_pour(c["email"]))
    nav.post("/api/auth/renvoyer-code", json={"email": c["email"]})
    assert len(mails_pour(c["email"])) == avant
    with SessionLocal() as db:
        for x in db.query(CodeEmail).all():
            x.cree_le = x.cree_le - timedelta(minutes=2)
        db.commit()
    nav.post("/api/auth/renvoyer-code", json={"email": c["email"]})
    assert len(mails_pour(c["email"])) == avant + 1
    nouveau = code_recu(c["email"])
    if nouveau != code:
        assert nav.post("/api/auth/confirmer", json={"email": c["email"], "code": code}).status_code == 400, "l'ancien ne marche plus"
    assert nav.post("/api/auth/confirmer", json={"email": c["email"], "code": nouveau}).status_code == 200


def test_code_expire():
    nav = TestClient(app)
    c = corps()
    nav.post("/api/auth/inscription", json=c)
    code = code_recu(c["email"])
    with SessionLocal() as db:
        x = db.query(CodeEmail).order_by(CodeEmail.id.desc()).first()
        x.expire_le = x.expire_le - timedelta(minutes=30)
        db.commit()
    r = nav.post("/api/auth/confirmer", json={"email": c["email"], "code": code})
    assert r.status_code == 400 and "expiré" in r.json()["detail"]


def test_un_compte_jamais_confirme_ne_bloque_pas_l_adresse():
    """Quelqu'un s'inscrit avec l'adresse d'un autre sans pouvoir la confirmer : le vrai propriétaire peut quand même s'inscrire."""
    email = f"vrai{next(N)}@test.fr"
    TestClient(app).post("/api/auth/inscription", json=corps(email, "piratepirate"))
    nav = TestClient(app)
    assert nav.post("/api/auth/inscription", json=corps(email, "monvraimotdepasse")).status_code == 201
    assert nav.post("/api/auth/confirmer", json={"email": email, "code": code_recu(email)}).status_code == 200
    assert TestClient(app).post("/api/auth/connexion", json={"email": email, "mot_de_passe": "piratepirate"}).status_code == 401
    with SessionLocal() as db:
        assert db.query(Commerce).filter(Commerce.email == email).count() == 1
    # Une fois confirmé, l'adresse est vraiment prise.
    assert TestClient(app).post("/api/auth/inscription", json=corps(email)).status_code == 409


def test_les_adresses_bizarres():
    nav = TestClient(app)
    v = nav.post("/api/auth/verifier-email", json={"email": "sarah@gmial.com"}).json()
    assert v["ok"] and v["suggestion"] == "sarah@gmail.com"
    assert nav.post("/api/auth/verifier-email", json={"email": "sarah@hotmail.con"}).json()["suggestion"] == "sarah@hotmail.com"
    v = nav.post("/api/auth/verifier-email", json={"email": "contact@salon-nour.fr"}).json()
    assert v["ok"] and v["suggestion"] is None, "une adresse pro passe sans rien dire"
    v = nav.post("/api/auth/verifier-email", json={"email": "robot@yopmail.com"}).json()
    assert not v["ok"] and "temporaires" in v["erreur"]
    assert nav.post("/api/auth/inscription", json=corps("robot@yopmail.com")).status_code == 422
    assert not nav.post("/api/auth/verifier-email", json={"email": "sarah@@gmail..com"}).json()["ok"]


def test_les_anciens_comptes_restent_confirmes():
    """Les commerçants inscrits avant le code ne sont pas bloqués (Barbeur, Zak…)."""
    with SessionLocal() as db:
        anciens = db.query(Commerce).filter(Commerce.email_confirme.is_(False)).count()
        total = db.query(Commerce).count()
    assert anciens < total
