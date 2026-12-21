"""Demandes des commerçants dont le métier n'est pas dans la liste."""
import logging
import re

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from .. import mails
from ..config import CONTACT_EMAIL
from ..db import get_db
from ..models import DemandeMetier
from ..schemas import DemandeMetierEntree

router = APIRouter(prefix="/api", tags=["Demandes"])
logger = logging.getLogger("fidia")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.post("/demandes-metier", status_code=status.HTTP_201_CREATED)
def nouvelle_demande(donnees: DemandeMetierEntree, taches: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    demande = DemandeMetier(description=donnees.description, contact=donnees.contact, moment=donnees.moment)
    db.add(demande)
    db.commit()
    logger.warning(
        "Nouvelle demande de métier n°%s : %s (contact : %s, plutôt %s)",
        demande.id, demande.description, demande.contact, demande.moment or "n'importe quand",
    )
    # Le visiteur a laissé un e-mail : il reçoit la confirmation « on vous contacte sous 48 h ».
    contact = donnees.contact.strip()
    par_email = bool(EMAIL.match(contact))
    if par_email:
        taches.add_task(mails.demande_recue, contact.lower(), demande.description, demande.moment)
    # L'équipe est prévenue à chaque fois, pour rappeler sous 48 h.
    taches.add_task(mails.nouvelle_demande_equipe, CONTACT_EMAIL, demande.id, demande.description,
                    demande.contact, demande.moment)
    return {"statut": "recue", "email": par_email}
