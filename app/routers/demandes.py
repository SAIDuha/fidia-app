"""Demandes des commerçants dont le métier n'est pas dans la liste."""
import logging

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import DemandeMetier
from ..schemas import DemandeMetierEntree

router = APIRouter(prefix="/api", tags=["Demandes"])
logger = logging.getLogger("fidia")


@router.post("/demandes-metier", status_code=status.HTTP_201_CREATED)
def nouvelle_demande(donnees: DemandeMetierEntree, db: Session = Depends(get_db)) -> dict[str, str]:
    demande = DemandeMetier(description=donnees.description, contact=donnees.contact, moment=donnees.moment)
    db.add(demande)
    db.commit()
    # Visible dans le terminal en attendant un écran d'administration.
    logger.warning(
        "Nouvelle demande de métier n°%s : %s (contact : %s, plutôt %s)",
        demande.id, demande.description, demande.contact, demande.moment or "n'importe quand",
    )
    return {"statut": "recue"}
