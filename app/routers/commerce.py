"""Le profil du commerce et ses prestations."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from ..comptoir import tableau
from ..db import get_db
from ..creneaux import par_lien
from ..metiers import METIERS, duree_de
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
        avis_actif=bool(commerce.avis_actif),
        agenda_actif=bool(commerce.agenda_actif),
        heure_ouverture=commerce.heure_ouverture or 9,
        heure_fermeture=commerce.heure_fermeture or 19,
        pause_debut=commerce.pause_debut or 0,
        pause_fin=commerce.pause_fin or 0,
        places=commerce.places or 1,
        bilan_mail=commerce.bilan_mail is not False,
        delai_tampons_jours=3 if commerce.delai_tampons_jours is None else commerce.delai_tampons_jours,
        relance_lien=par_lien(),
        prestations=[
            PrestationSortie(
                id=p.id, nom=p.nom, prix_centimes=p.prix_centimes,
                rythme_jours=p.rythme_jours, categorie=p.categorie or "", duree=duree_de(p),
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
    commerce.ville = donnees.ville
    commerce.lien_avis_google = donnees.lien_avis_google
    commerce.avis_actif = donnees.avis_actif
    ouverture = commerce.heure_ouverture if donnees.heure_ouverture is None else donnees.heure_ouverture
    fermeture = commerce.heure_fermeture if donnees.heure_fermeture is None else donnees.heure_fermeture
    if fermeture <= ouverture:
        raise HTTPException(422, detail="L'heure de fermeture doit être après l'ouverture.")
    commerce.heure_ouverture, commerce.heure_fermeture = ouverture, fermeture
    if donnees.pause_debut == 0:
        commerce.pause_debut = commerce.pause_fin = None
    elif donnees.pause_debut is not None:
        if not donnees.pause_fin or donnees.pause_fin <= donnees.pause_debut:
            raise HTTPException(422, detail="La fin de la pause doit être après son début.")
        commerce.pause_debut, commerce.pause_fin = donnees.pause_debut, donnees.pause_fin
    if donnees.agenda_actif is not None:
        commerce.agenda_actif = donnees.agenda_actif
    if donnees.places is not None:
        commerce.places = donnees.places
    if donnees.bilan_mail is not None:
        commerce.bilan_mail = donnees.bilan_mail
    if donnees.delai_tampons_jours is not None:
        commerce.delai_tampons_jours = donnees.delai_tampons_jours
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
    return PrestationSortie(id=prestation.id, **{**donnees.model_dump(), "duree": duree_de(prestation)})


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
    if donnees.duree is not None:
        prestation.duree = donnees.duree
    db.commit()
    return PrestationSortie(id=prestation.id, **{**donnees.model_dump(), "duree": duree_de(prestation)})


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
