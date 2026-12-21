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
from ..models import CodeEmail, Commerce, JetonMotDePasse, Prestation, maintenant
from ..schemas import CommerceSortie, Connexion, Inscription
from ..security import fermer_session, hasher_mot_de_passe, ouvrir_session, verifier_mot_de_passe
from .commerce import en_sortie

router = APIRouter(prefix="/api/auth", tags=["Compte"])


# ---------- Inscription, avec un code à 6 chiffres envoyé par e-mail ----------
# Le compte est créé tout de suite, mais on n'y entre qu'avec le code reçu par e-mail.
# Tant que l'e-mail n'est pas confirmé, personne ne peut s'y connecter.

DUREE_CODE = timedelta(minutes=15)
ESSAIS_CODE = 5
ATTENTE_RENVOI = timedelta(seconds=60)


class VerifEmail(BaseModel):
    email: str = Field(max_length=255)


class Confirmation(BaseModel):
    email: str = Field(max_length=255)
    code: str = Field(min_length=1, max_length=20)


def empreinte_code(commerce_id: int, code: str) -> str:
    return hashlib.sha256(f"{commerce_id}:{code}".encode()).hexdigest()


def nouveau_code(commerce: Commerce, db: Session) -> str:
    """Crée un code (et rend les anciens inutilisables)."""
    for ancien in db.scalars(select(CodeEmail).where(CodeEmail.commerce_id == commerce.id, CodeEmail.utilise_le.is_(None))):
        ancien.utilise_le = maintenant()
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(CodeEmail(commerce_id=commerce.id, empreinte=empreinte_code(commerce.id, code),
                     expire_le=maintenant() + DUREE_CODE))
    db.commit()
    return code


def envoyer_code(destinataire: str, nom: str, code: str) -> None:
    from .. import mails
    mails.code_confirmation(destinataire, nom, code)


def a_l_heure(moment):
    return moment if moment is None or moment.tzinfo else moment.replace(tzinfo=maintenant().tzinfo)


@router.post("/verifier-email")
def verifier_email(donnees: VerifEmail) -> dict:
    """Pendant l'inscription : l'adresse est-elle bizarre ? (faute de frappe, adresse jetable, domaine sans boîte mail)"""
    from ..verif_email import verifier
    erreur, suggestion = verifier(donnees.email)
    return {"ok": erreur is None, "erreur": erreur, "suggestion": suggestion}


@router.post("/inscription", status_code=status.HTTP_201_CREATED)
def inscription(donnees: Inscription, request: Request, taches: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    from ..verif_email import verifier
    erreur, _ = verifier(donnees.email)
    if erreur:
        raise HTTPException(422, detail=erreur)
    ip = request.client.host if request.client else "?"
    if depasse("inscription-ip:" + ip, 30, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="Trop d'inscriptions depuis cette connexion. Réessayez plus tard.")
    deja = db.scalar(select(Commerce).where(Commerce.email == donnees.email))
    if deja is not None:
        if deja.email_confirme is not False:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Un compte existe déjà avec cet e-mail.")
        # Un compte jamais confirmé ne vaut rien : on le remplace (sinon on pourrait « bloquer » l'adresse d'un autre).
        db.delete(deja)
        db.commit()

    commerce = Commerce(
        email=donnees.email,
        mot_de_passe_hash=hasher_mot_de_passe(donnees.mot_de_passe),
        nom=donnees.nom,
        metier=donnees.metier,
        ville=donnees.ville,
        formule=donnees.formule,
        email_confirme=False,
    )
    # On propose tout de suite les prestations habituelles du métier, modifiables ensuite.
    for categorie, nom, prix_euros, rythme in PRESTATIONS_PAR_DEFAUT.get(donnees.metier, []):
        commerce.prestations.append(
            Prestation(nom=nom, prix_centimes=prix_euros * 100, rythme_jours=rythme, categorie=categorie)
        )
    db.add(commerce)
    db.commit()
    db.refresh(commerce)
    code = nouveau_code(commerce, db)
    taches.add_task(envoyer_code, commerce.email, commerce.nom, code)
    return {"a_confirmer": True, "email": commerce.email}


@router.post("/confirmer", response_model=CommerceSortie)
def confirmer(donnees: Confirmation, response: Response, taches: BackgroundTasks, db: Session = Depends(get_db)) -> CommerceSortie:
    email = donnees.email.strip().lower()
    code = "".join(ch for ch in donnees.code if ch.isdigit())
    commerce = db.scalar(select(Commerce).where(Commerce.email == email))
    if commerce is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Ce code n'est pas le bon.")
    if commerce.email_confirme is not False:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Cet e-mail est déjà confirmé : connectez-vous.")
    actuel = db.scalar(select(CodeEmail).where(CodeEmail.commerce_id == commerce.id, CodeEmail.utilise_le.is_(None))
                       .order_by(CodeEmail.id.desc()))
    if actuel is None or a_l_heure(actuel.expire_le) < maintenant():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Ce code a expiré. Demandez-en un nouveau.")
    if actuel.essais >= ESSAIS_CODE:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="Trop d'essais. Demandez un nouveau code.")
    if not secrets.compare_digest(actuel.empreinte, empreinte_code(commerce.id, code)):
        actuel.essais += 1
        db.commit()
        reste = ESSAIS_CODE - actuel.essais
        if reste <= 0:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="Trop d'essais. Demandez un nouveau code.")
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail=f"Ce code n'est pas le bon. Encore {reste} essai{'s' if reste > 1 else ''}.")
    actuel.utilise_le = maintenant()
    commerce.email_confirme = True
    db.commit()
    ouvrir_session(response, commerce.id)
    from .. import mails
    taches.add_task(mails.bienvenue, commerce)
    return en_sortie(commerce)


@router.post("/renvoyer-code")
def renvoyer_code(donnees: VerifEmail, request: Request, taches: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    """Un nouveau code (au plus 1 par minute, 6 par heure). Réponse toujours identique."""
    email = donnees.email.strip().lower()
    reponse = {"ok": True, "attente": int(ATTENTE_RENVOI.total_seconds())}
    commerce = db.scalar(select(Commerce).where(Commerce.email == email))
    if commerce is None or commerce.email_confirme is not False:
        return reponse
    dernier = db.scalar(select(CodeEmail).where(CodeEmail.commerce_id == commerce.id).order_by(CodeEmail.id.desc()))
    if dernier is not None and a_l_heure(dernier.cree_le) > maintenant() - ATTENTE_RENVOI:
        return reponse
    ip = request.client.host if request.client else "?"
    if depasse("code:" + email, 6, 3600) or depasse("code-ip:" + ip, 30, 3600):
        return reponse
    code = nouveau_code(commerce, db)
    taches.add_task(envoyer_code, commerce.email, commerce.nom, code)
    return reponse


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
    if commerce.email_confirme is False:
        # Bon mot de passe, mais l'e-mail n'est pas encore prouvé : on renvoie un code (pas plus d'un par minute).
        dernier = db.scalar(select(CodeEmail).where(CodeEmail.commerce_id == commerce.id).order_by(CodeEmail.id.desc()))
        if dernier is None or a_l_heure(dernier.cree_le) <= maintenant() - ATTENTE_RENVOI:
            code = nouveau_code(commerce, db)
            envoyer_code(commerce.email, commerce.nom, code)  # tout de suite : une erreur HTTP annule les tâches de fond
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            detail=f"Confirmez d'abord votre e-mail : un code vous a été envoyé à {commerce.email}.")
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
    from .. import mails
    mails.mot_de_passe_oublie(destinataire, nom, lien)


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
def nouveau_mot_de_passe(donnees: NouveauMotDePasse, response: Response, taches: BackgroundTasks,
                         db: Session = Depends(get_db)) -> CommerceSortie:
    jeton = db.scalar(select(JetonMotDePasse).where(JetonMotDePasse.empreinte == empreinte(donnees.jeton)))
    expire = jeton.expire_le if jeton else None
    if expire is not None and expire.tzinfo is None:
        expire = expire.replace(tzinfo=maintenant().tzinfo)
    if jeton is None or jeton.utilise_le is not None or expire < maintenant():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail="Ce lien n'est plus valable. Demandez-en un nouveau avec « Mot de passe oublié ».")
    commerce = db.get(Commerce, jeton.commerce_id)
    commerce.mot_de_passe_hash = hasher_mot_de_passe(donnees.mot_de_passe)
    commerce.email_confirme = True  # le lien est arrivé dans sa boîte : l'e-mail est prouvé
    # Ce lien et tous les autres liens encore ouverts de ce compte ne servent plus.
    for autre in db.scalars(select(JetonMotDePasse).where(JetonMotDePasse.commerce_id == commerce.id,
                                                          JetonMotDePasse.utilise_le.is_(None))):
        autre.utilise_le = maintenant()
    db.commit()
    effacer("email:" + commerce.email)
    ouvrir_session(response, commerce.id)
    from .. import mails
    taches.add_task(mails.mot_de_passe_change, commerce, maintenant())
    return en_sortie(commerce)
