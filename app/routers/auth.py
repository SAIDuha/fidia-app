"""Inscription, connexion, déconnexion et mot de passe oublié du commerçant."""
import hashlib
import logging
import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import courriel
from ..anti_essais import depasse, effacer, minutes_avant_essai, noter_erreur
from ..config import URL_PUBLIQUE
from ..db import get_db
from ..metiers import PRESTATIONS_PAR_DEFAUT
from ..models import Commerce, JetonMotDePasse, Prestation, maintenant
from ..schemas import CommerceSortie, Connexion, Inscription
from ..security import fermer_session, hasher_mot_de_passe, ouvrir_session, verifier_mot_de_passe
from .commerce import en_sortie

router = APIRouter(prefix="/api/auth", tags=["Compte"])


@router.post("/inscription", response_model=CommerceSortie, status_code=status.HTTP_201_CREATED)
def inscription(donnees: Inscription, response: Response, db: Session = Depends(get_db)) -> CommerceSortie:
    deja = db.scalar(select(Commerce).where(Commerce.email == donnees.email))
    if deja is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Un compte existe déjà avec cet e-mail.")

    commerce = Commerce(
        email=donnees.email,
        mot_de_passe_hash=hasher_mot_de_passe(donnees.mot_de_passe),
        nom=donnees.nom,
        metier=donnees.metier,
        ville=donnees.ville,
        formule=donnees.formule,
    )
    # On propose tout de suite les prestations habituelles du métier, modifiables ensuite.
    for categorie, nom, prix_euros, rythme in PRESTATIONS_PAR_DEFAUT.get(donnees.metier, []):
        commerce.prestations.append(
            Prestation(nom=nom, prix_centimes=prix_euros * 100, rythme_jours=rythme, categorie=categorie)
        )

    db.add(commerce)
    db.commit()
    db.refresh(commerce)
    ouvrir_session(response, commerce.id)
    return en_sortie(commerce)


@router.post("/connexion", response_model=CommerceSortie)
def connexion(
    donnees: Connexion, request: Request, response: Response, db: Session = Depends(get_db)
) -> CommerceSortie:
    email = donnees.email.strip().lower()
    cles = ("email:" + email, "ip:" + (request.client.host if request.client else "?"))
    attente = minutes_avant_essai(*cles)
    if attente:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Trop d'essais. Réessayez dans {attente} minute{'s' if attente > 1 else ''}.",
        )
    commerce = db.scalar(select(Commerce).where(Commerce.email == email))
    if commerce is None or not verifier_mot_de_passe(donnees.mot_de_passe, commerce.mot_de_passe_hash):
        noter_erreur(*cles)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="E-mail ou mot de passe incorrect.")
    effacer(*cles)
    ouvrir_session(response, commerce.id)
    return en_sortie(commerce)


@router.post("/deconnexion", status_code=status.HTTP_204_NO_CONTENT)
def deconnexion() -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    fermer_session(response)
    return response


# ---------- Mot de passe oublié ----------
# 1. Le commerçant donne son e-mail : s'il a un compte, il reçoit un lien valable 1 heure.
#    La réponse est toujours la même, pour ne pas révéler quelles adresses ont un compte.
# 2. Le lien ouvre la page de connexion, qui demande le nouveau mot de passe, puis connecte.

journal = logging.getLogger("fidia.auth")
DUREE_LIEN = timedelta(hours=1)


class Oubli(BaseModel):
    email: str = Field(max_length=255)


class NouveauMotDePasse(BaseModel):
    jeton: str = Field(min_length=20, max_length=200)
    mot_de_passe: str = Field(min_length=8, max_length=128)


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


def envoyer_lien(destinataire: str, nom: str, lien: str) -> None:
    try:
        courriel.envoyer(destinataire, "Votre nouveau mot de passe Fidia", (
            f"Bonjour,\n\nVous avez demandé un nouveau mot de passe pour {nom} sur Fidia.\n\n"
            f"Choisissez-le ici (lien valable 1 heure, une seule fois) :\n{lien}\n\n"
            "Si ce n'est pas vous, ignorez simplement cet e-mail : votre mot de passe ne change pas.\n\nFidia"
        ))
    except Exception:
        journal.exception("Envoi de l'e-mail de mot de passe impossible")


@router.post("/oubli")
def oubli(donnees: Oubli, request: Request, taches: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    email = donnees.email.strip().lower()
    reponse = {"ok": True}
    ip = request.client.host if request.client else "?"
    # Au plus 3 liens par heure et par adresse, 20 par IP : on ne sert pas à inonder une boîte mail.
    if depasse("oubli-ip:" + ip, 20, 3600) or depasse("oubli:" + email, 3, 3600):
        return reponse
    commerce = db.scalar(select(Commerce).where(Commerce.email == email))
    if commerce is None:
        return reponse
    jeton = secrets.token_urlsafe(32)
    db.add(JetonMotDePasse(commerce_id=commerce.id, empreinte=empreinte(jeton), expire_le=maintenant() + DUREE_LIEN))
    db.commit()
    lien = f"{URL_PUBLIQUE or str(request.base_url).rstrip('/')}/connexion?nouveau={jeton}"
    taches.add_task(envoyer_lien, commerce.email, commerce.nom, lien)
    return reponse


@router.post("/nouveau-mot-de-passe", response_model=CommerceSortie)
def nouveau_mot_de_passe(donnees: NouveauMotDePasse, response: Response, db: Session = Depends(get_db)) -> CommerceSortie:
    jeton = db.scalar(select(JetonMotDePasse).where(JetonMotDePasse.empreinte == empreinte(donnees.jeton)))
    expire = jeton.expire_le if jeton else None
    if expire is not None and expire.tzinfo is None:
        expire = expire.replace(tzinfo=maintenant().tzinfo)
    if jeton is None or jeton.utilise_le is not None or expire < maintenant():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail="Ce lien n'est plus valable. Demandez-en un nouveau avec « Mot de passe oublié ».")
    commerce = db.get(Commerce, jeton.commerce_id)
    commerce.mot_de_passe_hash = hasher_mot_de_passe(donnees.mot_de_passe)
    # Ce lien et tous les autres liens encore ouverts de ce compte ne servent plus.
    for autre in db.scalars(select(JetonMotDePasse).where(JetonMotDePasse.commerce_id == commerce.id,
                                                          JetonMotDePasse.utilise_le.is_(None))):
        autre.utilise_le = maintenant()
    db.commit()
    effacer("email:" + commerce.email)
    ouvrir_session(response, commerce.id)
    return en_sortie(commerce)
