"""Aide pour les tests : s'inscrire ET confirmer l'e-mail avec le code reçu (comme un vrai commerçant)."""
import re

from app import courriel


def code_recu(email: str) -> str:
    for message in reversed(courriel.ENVOYES):
        if message["To"] == email and "code Fidia" in message["Subject"]:
            return re.search(r"\b(\d{6})\b", message["Subject"]).group(1)
    raise AssertionError(f"aucun code reçu pour {email}")


def inscrire(navigateur, corps: dict):
    """Inscription + confirmation : le navigateur est ensuite connecté. Renvoie la réponse de l'inscription."""
    r = navigateur.post("/api/auth/inscription", json=corps)
    if r.status_code == 201:
        email = corps["email"].strip().lower()
        c = navigateur.post("/api/auth/confirmer", json={"email": email, "code": code_recu(email)})
        assert c.status_code == 200, c.text
    return r
