"""Ce que voit le client quand il scanne l'affiche : sa carte de fidélité et l'enregistrement de sa visite.

Routes publiques (pas de compte) : le client est reconnu par un cookie propre à chaque commerce.
"""
import re
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..anti_essais import depasse
from ..carte import (
    a_une_recompense, nombre_tampons, nouveau_code_recompense, prestations_proposees,
    recompense_case, recompense_courte, recompense_gagnee, tampons_sur_carte, titre_carte,
)
from ..config import BASE_DIR, COOKIE_SECURE
from ..db import get_db
from ..metiers import METIERS
from ..models import Client, Commerce, Visite, maintenant
from ..rdv import marquer_venu
from ..triche import refus_tampon

router = APIRouter(tags=["Page client"])

PARIS = ZoneInfo("Europe/Paris")
DUREE_COOKIE = 2 * 365 * 24 * 3600  # deux ans
NOUVEAUX_CLIENTS_PAR_HEURE = 20     # par adresse IP, contre les inscriptions en rafale


def nom_cookie(code: str) -> str:
    return "fidia_c_" + code


def normaliser_mobile(brut: str) -> str | None:
    """« 06 12 34 56 78 », « +33 6… » ou « 0033 6… » donnent +33612345678. Mobiles français seulement."""
    chiffres = re.sub(r"[\s.\-()]", "", brut or "")
    if chiffres.startswith("+33"):
        chiffres = "0" + chiffres[3:]
    elif chiffres.startswith("0033"):
        chiffres = "0" + chiffres[4:]
    if re.fullmatch(r"0[67]\d{8}", chiffres):
        return "+33" + chiffres[1:]
    return None


class VisiteEntree(BaseModel):
    prenom: str = Field(default="", max_length=40)
    telephone: str = Field(default="", max_length=30)
    prestation_id: int | None = None
    accord_sms: bool = False

    @field_validator("prenom")
    @classmethod
    def prenom_propre(cls, valeur: str) -> str:
        return " ".join(valeur.split())


def commerce_par_code(code: str, db: Session) -> Commerce:
    commerce = db.scalar(select(Commerce).where(Commerce.code_public == code))
    if commerce is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ce lien n'existe pas.")
    return commerce


def client_du_cookie(request: Request, commerce: Commerce, db: Session) -> Client | None:
    jeton = request.cookies.get(nom_cookie(commerce.code_public))
    if not jeton:
        return None
    return db.scalar(select(Client).where(Client.jeton == jeton, Client.commerce_id == commerce.id))


def debut_du_jour_paris() -> datetime:
    aujourd_hui = datetime.now(PARIS).date()
    return datetime.combine(aujourd_hui, time.min, tzinfo=PARIS).astimezone(timezone.utc)


def nombre_visites(client: Client, db: Session) -> int:
    return db.scalar(select(func.count(Visite.id)).where(Visite.client_id == client.id)) or 0


def deja_venu_aujourd_hui(client: Client, db: Session) -> bool:
    return bool(db.scalar(
        select(func.count(Visite.id)).where(Visite.client_id == client.id, Visite.le >= debut_du_jour_paris())
    ))


def etat_client(client: Client, commerce: Commerce, db: Session) -> dict:
    n = nombre_tampons(commerce)
    derniere = db.scalar(select(Visite).where(Visite.client_id == client.id).order_by(Visite.le.desc()).limit(1))
    return {
        "prenom": client.prenom,
        "tampons": tampons_sur_carte(nombre_visites(client, db), n),
        "derniere_prestation_id": derniere.prestation_id if derniere else None,
        "derniere_prestation_nom": derniere.prestation_nom if derniere else "",
        "derniere_visite_le": derniere.le.isoformat() if derniere else None,
        "code_recompense": derniere.code_recompense if derniere else "",
        "deja_aujourdhui": deja_venu_aujourd_hui(client, db),
        "accord_sms": client.accord_sms and not client.stop,
        # Avis Google : proposé à partir de la 2e visite, tant qu'il n'a pas ouvert le lien.
        "proposer_avis": avis_possible(commerce) and client.avis_clique_le is None and nombre_visites(client, db) >= 2,
    }


def avis_possible(commerce: Commerce) -> bool:
    return bool(commerce.avis_actif and (commerce.lien_avis_google or "").startswith("https://"))


def page_publique(commerce: Commerce) -> dict:
    return {
        "nom": commerce.nom,
        "metier": "" if commerce.metier == "autre" else METIERS.get(commerce.metier, ""),
        "metier_code": commerce.metier or "autre",  # pour les petits dessins du métier (comme sur l'affiche)
        "ville": commerce.ville or "",
        "couleur": commerce.affiche_couleur or "ink",
        "logo": bool(commerce.logo_donnees),
        "titre": titre_carte(commerce),
        "recompense": a_une_recompense(commerce),
        "recompense_courte": recompense_courte(commerce),
        "recompense_gagnee": recompense_gagnee(commerce),
        "recompense_case": recompense_case(commerce),
        "tampons": nombre_tampons(commerce),
        "prestations": [{"id": p.id, "nom": p.nom} for p in prestations_proposees(commerce)],
    }


@router.get("/c/{code}", include_in_schema=False)
def page_scan(code: str, db: Session = Depends(get_db)) -> FileResponse:
    commerce_par_code(code, db)
    return FileResponse(BASE_DIR / "web" / "c.html", headers={"Cache-Control": "no-store"})


@router.get("/c/{code}/avis", include_in_schema=False)
def ouvrir_avis(code: str, request: Request, db: Session = Depends(get_db)) -> RedirectResponse:
    """Le bouton « avis Google » : on note que le client l'a ouvert (pour ne plus le lui proposer et
    pour le compteur du commerçant), puis on l'envoie sur la page Google du commerce."""
    commerce = commerce_par_code(code, db)
    if not avis_possible(commerce):
        return RedirectResponse(f"/c/{code}", status_code=status.HTTP_303_SEE_OTHER)
    client = client_du_cookie(request, commerce, db)
    if client is not None and client.avis_clique_le is None:
        client.avis_clique_le = maintenant()
        db.commit()
    return RedirectResponse(commerce.lien_avis_google, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/c/{code}/logo", include_in_schema=False)
def logo_public(code: str, db: Session = Depends(get_db)) -> Response:
    commerce = commerce_par_code(code, db)
    if not commerce.logo_donnees:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Pas de logo.")
    return Response(
        content=commerce.logo_donnees,
        media_type=commerce.logo_type or "image/png",
        headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


def poser_cookie(response: Response, commerce: Commerce, client: Client) -> None:
    response.set_cookie(
        nom_cookie(commerce.code_public), client.jeton,
        max_age=DUREE_COOKIE, httponly=True, secure=COOKIE_SECURE, samesite="lax", path="/",
    )


@router.get("/api/c/{code}")
def lire_page(
    code: str, request: Request, response: Response,
    j: str = Query("", max_length=64), db: Session = Depends(get_db),
) -> dict:
    """La page du client. Avec « j » (le lien du message d'accueil), la cliente est reconnue sans rien taper.

    Ce lien s'ouvre chez elle, pas au comptoir : il montre sa carte et l'accord SMS, mais ne donne
    jamais de tampon. Les tampons ne se gagnent qu'en scannant l'affiche.
    """
    commerce = commerce_par_code(code, db)
    depuis_lien = False
    client = None
    if j:
        client = db.scalar(select(Client).where(Client.jeton == j, Client.commerce_id == commerce.id))
        if client is not None:
            depuis_lien = True
            poser_cookie(response, commerce, client)
            if client.carte_ouverte_le is None:
                client.carte_ouverte_le = maintenant()
                db.commit()
    if client is None:
        client = client_du_cookie(request, commerce, db)
    return {
        "commerce": page_publique(commerce),
        "client": etat_client(client, commerce, db) if client else None,
        "depuis_lien": depuis_lien,
    }


class AccordEntree(BaseModel):
    accord_sms: bool


@router.post("/api/c/{code}/accord")
def donner_accord(
    code: str, donnees: AccordEntree, request: Request, db: Session = Depends(get_db),
) -> dict:
    """La cliente accepte les SMS depuis sa carte (lien du message d'accueil). Aucun tampon ici."""
    commerce = commerce_par_code(code, db)
    client = client_du_cookie(request, commerce, db)
    if client is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ouvrez le lien reçu par SMS, ou scannez l'affiche.")
    if donnees.accord_sms and not (client.accord_sms and not client.stop):
        client.accord_sms = True
        client.accord_le = maintenant()
        client.stop = False
        db.commit()
    return etat_client(client, commerce, db)


@router.post("/api/c/{code}/visite")
def enregistrer_visite(
    code: str, donnees: VisiteEntree, request: Request, response: Response, db: Session = Depends(get_db)
) -> dict:
    commerce = commerce_par_code(code, db)

    # Qui est-ce ? Un numéro saisi l'emporte sur le cookie (téléphone prêté, nouveau client…).
    if donnees.telephone.strip():
        if not donnees.prenom:
            raise HTTPException(422, detail="Indiquez votre prénom.")
        numero = normaliser_mobile(donnees.telephone)
        if numero is None:
            raise HTTPException(
                422,
                detail="Ce numéro n'est pas un portable français (06 ou 07).",
            )
        client = db.scalar(select(Client).where(Client.commerce_id == commerce.id, Client.telephone == numero))
        if client is None:
            ip = request.client.host if request.client else "?"
            if depasse("scan:" + ip, NOUVEAUX_CLIENTS_PAR_HEURE, 3600):
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail="Trop d'inscriptions d'un coup. Réessayez plus tard.")
            client = Client(commerce_id=commerce.id, prenom=donnees.prenom, telephone=numero)
            db.add(client)
        else:
            client.prenom = donnees.prenom
        # Elle coche la case : son accord à elle compte, même après un STOP.
        if donnees.accord_sms and not (client.accord_sms and not client.stop):
            client.accord_sms = True
            client.accord_le = maintenant()
            client.stop = False
    else:
        client = client_du_cookie(request, commerce, db)
        if client is None:
            raise HTTPException(422, detail="Indiquez votre prénom et votre téléphone.")

    # La prestation doit être une de celles du commerce ; sinon « Autre ».
    prestation = None
    if donnees.prestation_id is not None:
        prestation = next((p for p in commerce.prestations if p.id == donnees.prestation_id), None)
        if prestation is None:
            raise HTTPException(422, detail="Cette prestation n'existe pas.")

    db.flush()
    nouvelle = False
    # Un seul tampon par jour : scanner dix fois ne remplit pas la carte.
    if not deja_venu_aujourd_hui(client, db):
        # Anti-triche : commerce ouvert, et un délai depuis le dernier tampon.
        refus = refus_tampon(commerce, client, db)
        if refus:
            db.commit()  # le prénom et l'accord SMS restent enregistrés
            raise HTTPException(status.HTTP_409_CONFLICT, detail=refus)
        visite = Visite(
            client_id=client.id, commerce_id=commerce.id,
            prestation_id=prestation.id if prestation else None,
            prestation_nom=prestation.nom if prestation else "Autre",
        )
        # Cette visite remplit la carte : un code à montrer au comptoir.
        n = nombre_tampons(commerce)
        if a_une_recompense(commerce) and tampons_sur_carte(nombre_visites(client, db) + 1, n) == n:
            visite.code_recompense = nouveau_code_recompense()
        db.add(visite)
        nouvelle = True
    marquer_venu(client, db)
    db.commit()

    poser_cookie(response, commerce, client)
    etat = etat_client(client, commerce, db)
    etat["nouvelle_visite"] = nouvelle
    etat["carte_pleine"] = nouvelle and etat["tampons"] == nombre_tampons(commerce)
    return etat


@router.post("/api/c/{code}/oublier", status_code=status.HTTP_204_NO_CONTENT)
def oublier(code: str, db: Session = Depends(get_db)) -> Response:
    """« Ce n'est pas moi » : ce téléphone n'est plus reconnu."""
    commerce = commerce_par_code(code, db)
    reponse = Response(status_code=status.HTTP_204_NO_CONTENT)
    reponse.delete_cookie(nom_cookie(commerce.code_public), path="/")
    return reponse
