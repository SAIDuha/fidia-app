"""Métier pas dans la liste : la demande est enregistrée, le visiteur et l'équipe reçoivent un e-mail."""
from fastapi.testclient import TestClient

from app import courriel
from app.config import CONTACT_EMAIL
from app.main import app


def mails_pour(email: str) -> list:
    return [m for m in courriel.ENVOYES if m["To"] == email]


def texte_de(message) -> str:
    return message.get_body(preferencelist=("plain",)).get_content()


def test_demande_avec_email_envoie_la_confirmation_48h():
    nav = TestClient(app)
    avant_equipe = len(mails_pour(CONTACT_EMAIL))
    r = nav.post("/api/demandes-metier", json={"description": "Fleuriste", "contact": "Rose.Fleurs@Exemple.fr", "moment": "matin"})
    assert r.status_code == 201
    assert r.json() == {"statut": "recue", "email": True}
    recus = mails_pour("rose.fleurs@exemple.fr")
    assert len(recus) == 1
    assert "48 h" in recus[0]["Subject"]
    texte = texte_de(recus[0])
    assert "Fleuriste" in texte and "le matin" in texte
    equipe = mails_pour(CONTACT_EMAIL)
    assert len(equipe) == avant_equipe + 1
    assert "Fleuriste" in equipe[-1]["Subject"]
    assert "rose.fleurs@exemple.fr" in texte_de(equipe[-1])


def test_demande_avec_telephone_previent_seulement_l_equipe():
    nav = TestClient(app)
    avant = len(courriel.ENVOYES)
    avant_equipe = len(mails_pour(CONTACT_EMAIL))
    r = nav.post("/api/demandes-metier", json={"description": "Cordonnier", "contact": "06 12 34 56 78", "moment": "soir"})
    assert r.status_code == 201
    assert r.json()["email"] is False
    assert len(courriel.ENVOYES) == avant + 1, "un seul mail : celui de l'équipe"
    equipe = mails_pour(CONTACT_EMAIL)
    assert len(equipe) == avant_equipe + 1
    assert "le soir" in texte_de(equipe[-1])


def test_demande_sans_moment():
    nav = TestClient(app)
    r = nav.post("/api/demandes-metier", json={"description": "Kiné", "contact": "kine@exemple.fr"})
    assert r.status_code == 201
    texte = texte_de(mails_pour("kine@exemple.fr")[-1])
    assert "de préférence" not in texte
