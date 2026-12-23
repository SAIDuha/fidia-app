"""Mots de passe et sessions.

Mots de passe : PBKDF2-SHA256 (bibliothèque standard de Python, aucune dépendance).
Session : un jeton signé (JWT) rangé dans un cookie que le JavaScript ne peut pas lire.
"""
import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .config import COOKIE_SECURE, SECRET_KEY, SESSION_JOURS
from .db import get_db
from .models import Commerce

NOM_COOKIE = "fidia_session"
_ITERATIONS = 600_000


def hasher_mot_de_passe(mot_de_passe: str) -> str:
    sel = os.urandom(16)
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, _ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        _ITERATIONS,
        base64.b64encode(sel).decode(),
        base64.b64encode(empreinte).decode(),
    )


def verifier_mot_de_passe(mot_de_passe: str, stocke: str) -> bool:
    try:
        algo, iterations, sel_b64, empreinte_b64 = stocke.split("$")
        if algo != "pbkdf2_sha256":
            return False
        sel = base64.b64decode(sel_b64)
        attendu = base64.b64decode(empreinte_b64)
        calcule = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calcule, attendu)


def marque_mot_de_passe(commerce: Commerce) -> str:
    """Change avec le mot de passe : le changer déconnecte donc tous les autres appareils."""
    return hmac.new(SECRET_KEY.encode(), commerce.mot_de_passe_hash.encode(), hashlib.sha256).hexdigest()[:16]


def ouvrir_session(response: Response, commerce: Commerce) -> None:
    expire = datetime.now(timezone.utc) + timedelta(days=SESSION_JOURS)
    jeton = jwt.encode({"sub": str(commerce.id), "exp": expire, "m": marque_mot_de_passe(commerce)}, SECRET_KEY, algorithm="HS256")
    response.set_cookie(
        NOM_COOKIE,
        jeton,
        max_age=SESSION_JOURS * 24 * 3600,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def fermer_session(response: Response) -> None:
    response.delete_cookie(NOM_COOKIE, path="/")


def commerce_connecte(
    fidia_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> Commerce:
    """Renvoie le commerce connecté, ou une erreur 401 s'il n'y a pas de session valable."""
    non_connecte = HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Vous n'êtes pas connecté.")
    if not fidia_session:
        raise non_connecte
    try:
        donnees = jwt.decode(fidia_session, SECRET_KEY, algorithms=["HS256"])
        commerce_id = int(donnees["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise non_connecte
    commerce = db.get(Commerce, commerce_id)
    if commerce is None or not hmac.compare_digest(str(donnees.get("m", "")), marque_mot_de_passe(commerce)):
        raise non_connecte
    return commerce
