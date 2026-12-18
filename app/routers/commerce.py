"""Le profil du commerce et ses prestations."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from ..comptoir import tableau
from ..db import get_db
from ..metiers import METIERS
from ..models import Commerce, Prestation
from ..schemas import CommerceModif, CommerceSortie, PrestationEntree, PrestationSortie
from ..security import commerce_connecte

router = APIRouter(prefix="/api", tags=["Commerce"])


def en_sortie(commerce: Commerce) -> CommerceSortie:
    return CommerceSortie(
        id=commerce.id,
        email=commerce.email,
        nom=commerce.nom,
        metier=commerce.metier,
        metier_libelle=METIERS.get(commerce.metier, commerce.metier),
        ville=commerce.ville,
        lien_avis_google=commerce.lien_avis_google,
        prestations=[
            PrestationSortie(
                id=p.id, nom=p.nom, prix_centimes=p.prix_centimes,
                rythme_jours=p.rythme_jours, categorie=p.categorie or "",
            )
            for p in commerce.prestations
        ],
    )


@router.get("/metiers")
def liste_metiers() -> list[dict[str, str]]:
    return [{"code": code, "libelle": libelle} for code, libelle in METIERS.items()]


@router.get("/comptoir")
def comptoir(
    periode: str = Query("mois", pattern="^(semaine|mois|annee)$"),
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    """Le tableau de bord : ce que Fidia a rapporté, ce qu'il y a à faire, aujourd'hui et les jours à venir."""
    return tableau(commerce, db, periode)


@router.get("/moi", response_model=CommerceSortie)
def moi(commerce: Commerce = Depends(commerce_connecte)) -> CommerceSortie:
    return en_sortie(commerce)


@router.put("/moi", response_model=CommerceSortie)
def modifier_moi(
    donnees: CommerceModif,
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> CommerceSortie:
    commerce.nom = donnees.nom
    commerce.metier = donnees.metier
    commerce.ville = donnees.ville
    commerce.lien_avis_google = donnees.lien_avis_google
    db.commit()
    db.refresh(commerce)
    return en_sortie(commerce)


def _prestation_du_commerce(prestation_id: int, commerce: Commerce, db: Session) -> Prestation:
    prestation = db.get(Prestation, prestation_id)
    if prestation is None or prestation.commerce_id != commerce.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Prestation introuvable.")
    return prestation


@router.post("/prestations", response_model=PrestationSortie, status_code=status.HTTP_201_CREATED)
def ajouter_prestation(
    donnees: PrestationEntree,
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> PrestationSortie:
    prestation = Prestation(commerce_id=commerce.id, **donnees.model_dump())
    db.add(prestation)
    db.commit()
    db.refresh(prestation)
    return PrestationSortie(id=prestation.id, **donnees.model_dump())


@router.put("/prestations/{prestation_id}", response_model=PrestationSortie)
def modifier_prestation(
    prestation_id: int,
    donnees: PrestationEntree,
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> PrestationSortie:
    prestation = _prestation_du_commerce(prestation_id, commerce, db)
    prestation.nom = donnees.nom
    prestation.prix_centimes = donnees.prix_centimes
    prestation.rythme_jours = donnees.rythme_jours
    prestation.categorie = donnees.categorie
    db.commit()
    return PrestationSortie(id=prestation.id, **donnees.model_dump())


@router.delete("/prestations/{prestation_id}", status_code=status.HTTP_204_NO_CONTENT)
def supprimer_prestation(
    prestation_id: int,
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> Response:
    prestation = _prestation_du_commerce(prestation_id, commerce, db)
    db.delete(prestation)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
