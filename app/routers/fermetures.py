"""Les fermetures du commerce : jours fermés chaque semaine et vacances. Aucun SMS ne part ces jours-là."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import sms as moteur
from ..db import get_db
from ..models import Commerce, Fermeture
from ..security import commerce_connecte
from .clientes import aujourd_hui_paris, lignes

router = APIRouter(prefix="/api/fermetures", tags=["Fermetures"])

DUREE_MAX = 120  # jours d'affilée au plus


class Semaine(BaseModel):
    jours: list[int] = Field(default_factory=list, max_length=6)


class NouvelleFermeture(BaseModel):
    debut: date
    fin: date
    motif: str = Field(default="", max_length=80)


def reouverture(commerce: Commerce, apres: date) -> date:
    jour = apres + timedelta(days=1)
    for _ in range(400):
        if not moteur.ferme_ce_jour(commerce, jour):
            break
        jour += timedelta(days=1)
    return jour


def sms_dans(commerce: Commerce, db: Session, debut: date, fin: date) -> int:
    """Combien de relances étaient prévues pendant ces jours (elles partiront à la réouverture)."""
    debut = max(debut, aujourd_hui_paris())
    return sum(1 for l in lignes(commerce, db)
               if l["accord"] and l["prochain_sms"] and debut <= date.fromisoformat(l["prochain_sms"]) <= fin)


def vue(commerce: Commerce, db: Session) -> dict:
    aujourd_hui = aujourd_hui_paris()
    return {
        "aujourdhui": aujourd_hui.isoformat(),
        "jours_fermes": sorted(moteur.jours_fermes(commerce)),
        "fermetures": [
            {"id": f.id, "debut": f.debut.isoformat(), "fin": f.fin.isoformat(), "motif": f.motif or "",
             "reouverture": reouverture(commerce, f.fin).isoformat()}
            for f in commerce.fermetures if f.fin >= aujourd_hui
        ],
        "feries": {j.isoformat(): nom for annee in (aujourd_hui.year, aujourd_hui.year + 1)
                   for j, nom in moteur.feries_de(annee).items()},
    }


@router.get("")
def lire(commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    return vue(commerce, db)


@router.put("/semaine")
def semaine(donnees: Semaine, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    jours = sorted({j for j in donnees.jours if 0 <= j <= 5})  # le dimanche est toujours sans SMS
    if len(jours) >= 6:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Il faut au moins un jour ouvert dans la semaine.")
    commerce.jours_fermes = ",".join(str(j) for j in jours)
    db.commit()
    return vue(commerce, db)


@router.get("/apercu")
def apercu(debut: date, fin: date, commerce: Commerce = Depends(commerce_connecte),
           db: Session = Depends(get_db)) -> dict:
    if fin < debut:
        debut, fin = fin, debut
    return {"sms": sms_dans(commerce, db, debut, fin), "reouverture": reouverture(commerce, fin).isoformat()}


@router.post("", status_code=status.HTTP_201_CREATED)
def ajouter(donnees: NouvelleFermeture, commerce: Commerce = Depends(commerce_connecte),
            db: Session = Depends(get_db)) -> dict:
    debut, fin = sorted((donnees.debut, donnees.fin))
    aujourd_hui = aujourd_hui_paris()
    if fin < aujourd_hui:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Ces jours sont déjà passés.")
    if (fin - debut).days + 1 > DUREE_MAX:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Une fermeture dure au plus {DUREE_MAX} jours.")
    if debut > aujourd_hui + timedelta(days=730):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="C'est un peu loin : deux ans au plus.")
    # Une fermeture qui touche ou chevauche une autre : on les fusionne.
    for f in list(commerce.fermetures):
        if f.debut <= fin + timedelta(days=1) and debut <= f.fin + timedelta(days=1):
            debut, fin = min(debut, f.debut), max(fin, f.fin)
            commerce.fermetures.remove(f)
    if (fin - debut).days + 1 > DUREE_MAX:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Une fermeture dure au plus {DUREE_MAX} jours.")
    commerce.fermetures.append(Fermeture(debut=debut, fin=fin, motif=donnees.motif.strip()))
    db.commit()
    return vue(commerce, db)


@router.delete("/{fermeture_id}")
def rouvrir(fermeture_id: int, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    f = next((x for x in commerce.fermetures if x.id == fermeture_id), None)
    if f is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Fermeture introuvable.")
    commerce.fermetures.remove(f)
    db.commit()
    return vue(commerce, db)
