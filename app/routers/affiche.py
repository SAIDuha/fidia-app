"""L'affiche QR du commerce : réglages, logo du commerçant et QR code."""
import base64
import binascii
import io
import re

import segno
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..affiche import COULEURS, PHRASES, RECOMPENSES
from ..carte import TAMPONS_POSSIBLES, ids_proposes, nombre_tampons, titre_carte
from ..config import URL_PUBLIQUE
from ..metiers import METIERS
from ..db import get_db
from ..models import Commerce, nouveau_code_public
from ..security import commerce_connecte

router = APIRouter(tags=["Affiche"])

LOGO_TAILLE_MAX = 1_000_000  # 1 Mo
LOGO_TYPES = {"image/png", "image/jpeg", "image/webp"}
_DATA_URL = re.compile(r"^data:(image/[a-z]+);base64,(.+)$", re.S)


MODELES = ("classique", "telephone")


class AfficheModif(BaseModel):
    couleur: str = "ink"
    phrase: str = "creneau"
    phrase_perso: str = Field(default="", max_length=80)
    recompense: str = ""
    recompense_perso: str = Field(default="", max_length=40)
    modele: str | None = None   # absent = inchangé
    # Page client : nombre de tampons et prestations proposées (None = toutes).
    tampons: int = 10
    page_prestations: list[int] | None = None

    @field_validator("modele")
    @classmethod
    def modele_connu(cls, valeur: str | None) -> str | None:
        if valeur is not None and valeur not in MODELES:
            raise ValueError("Modèle d'affiche inconnu.")
        return valeur

    @field_validator("tampons")
    @classmethod
    def tampons_possibles(cls, valeur: int) -> int:
        if valeur not in TAMPONS_POSSIBLES:
            raise ValueError("La carte compte 5, 8 ou 10 tampons.")
        return valeur

    @field_validator("couleur")
    @classmethod
    def couleur_connue(cls, valeur: str) -> str:
        if valeur not in COULEURS:
            raise ValueError("Couleur inconnue.")
        return valeur

    @field_validator("phrase")
    @classmethod
    def phrase_connue(cls, valeur: str) -> str:
        if valeur not in PHRASES and valeur != "perso":
            raise ValueError("Phrase inconnue.")
        return valeur

    @field_validator("recompense")
    @classmethod
    def recompense_connue(cls, valeur: str) -> str:
        if valeur and valeur not in RECOMPENSES and valeur != "perso":
            raise ValueError("Récompense inconnue.")
        return valeur

    @field_validator("phrase_perso", "recompense_perso")
    @classmethod
    def sans_espaces_autour(cls, valeur: str) -> str:
        return valeur.strip()


class LogoEntree(BaseModel):
    image: str  # « data:image/png;base64,... »


def assurer_code_public(commerce: Commerce, db: Session) -> str:
    """Les comptes créés avant l'affiche n'ont pas encore de code : on leur en donne un."""
    if not commerce.code_public:
        commerce.code_public = nouveau_code_public()
        db.commit()
    return commerce.code_public


def lien_scan(request: Request, code: str) -> str:
    # En ligne, l'adresse est fixée (URL_PUBLIQUE) : une affiche imprimée doit toujours pointer au bon endroit.
    base = URL_PUBLIQUE or str(request.base_url).rstrip("/")
    return base + "/c/" + code


def etat_affiche(commerce: Commerce, request: Request, db: Session) -> dict:
    code = assurer_code_public(commerce, db)
    return {
        "couleur": commerce.affiche_couleur or "ink",
        "modele": commerce.affiche_modele or "classique",
        "metier": commerce.metier,
        "phrase": commerce.affiche_phrase or "creneau",
        "phrase_perso": commerce.affiche_phrase_perso or "",
        "recompense": commerce.affiche_recompense or "",
        "recompense_perso": commerce.affiche_recompense_perso or "",
        "a_un_logo": bool(commerce.logo_donnees),
        "lien_scan": lien_scan(request, code),
        "code": code,
        "metier_libelle": "" if commerce.metier == "autre" else METIERS.get(commerce.metier, ""),
        "tampons": nombre_tampons(commerce),
        "titre_carte": titre_carte(commerce),
        "page_prestations": ids_proposes(commerce),
        "phrases": [{"code": c, "debut": d, "fin": f} for c, (d, f) in PHRASES.items()],
        "recompenses": [{"code": c, "gros": g, "detail": d, "libelle": l} for c, (g, d, l) in RECOMPENSES.items()],
    }


@router.get("/api/affiche")
def lire_affiche(request: Request, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    return etat_affiche(commerce, request, db)


@router.put("/api/affiche")
def modifier_affiche(
    donnees: AfficheModif,
    request: Request,
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> dict:
    commerce.affiche_couleur = donnees.couleur
    commerce.affiche_phrase = donnees.phrase
    commerce.affiche_phrase_perso = donnees.phrase_perso
    commerce.affiche_recompense = donnees.recompense
    commerce.affiche_recompense_perso = donnees.recompense_perso
    commerce.carte_tampons = donnees.tampons
    if donnees.modele is not None:
        commerce.affiche_modele = donnees.modele
    if donnees.page_prestations is None:
        commerce.page_prestations = ""
    else:
        a_moi = {p.id for p in commerce.prestations}
        commerce.page_prestations = ",".join(str(i) for i in donnees.page_prestations if i in a_moi)
    db.commit()
    return etat_affiche(commerce, request, db)


@router.put("/api/affiche/logo", status_code=status.HTTP_204_NO_CONTENT)
def envoyer_logo(donnees: LogoEntree, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> Response:
    trouve = _DATA_URL.match(donnees.image.strip())
    if not trouve or trouve.group(1) not in LOGO_TYPES:
        raise HTTPException(422, detail="Le logo doit être une image PNG, JPEG ou WebP.")
    try:
        octets = base64.b64decode(trouve.group(2), validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, detail="Cette image est illisible.")
    if len(octets) > LOGO_TAILLE_MAX:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Le logo est trop lourd (1 Mo maximum).")
    commerce.logo_donnees = octets
    commerce.logo_type = trouve.group(1)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/api/affiche/logo", status_code=status.HTTP_204_NO_CONTENT)
def retirer_logo(commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> Response:
    commerce.logo_donnees = None
    commerce.logo_type = ""
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/affiche/logo")
def lire_logo(commerce: Commerce = Depends(commerce_connecte)) -> Response:
    if not commerce.logo_donnees:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Pas de logo.")
    return Response(
        content=commerce.logo_donnees,
        media_type=commerce.logo_type or "image/png",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/api/affiche/qr.svg")
def qr_code(request: Request, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> Response:
    """Le QR code du commerce. Niveau de correction « H » : il reste lisible avec le logo Fidia au centre."""
    code = assurer_code_public(commerce, db)
    qr = segno.make_qr(lien_scan(request, code), error="h")
    tampon = io.BytesIO()
    qr.save(tampon, kind="svg", scale=10, border=0, dark="#14161A", xmldecl=False, omitsize=True)
    return Response(content=tampon.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})
