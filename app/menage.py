"""Le ménage : un client qui n'est pas revenu depuis 3 ans est supprimé, avec ses passages,
ses SMS et ses réponses. C'est ce que promet la page Confidentialité."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .models import Client, RendezVous, Reponse, Sms, Visite, maintenant

DUREE_CONSERVATION = timedelta(days=3 * 365)


def _utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def clients_trop_anciens(db: Session, moment: datetime | None = None) -> list[int]:
    limite = (moment or maintenant()) - DUREE_CONSERVATION
    lignes = db.execute(
        select(Client.id, Client.cree_le, func.max(Visite.le))
        .outerjoin(Visite, Visite.client_id == Client.id)
        .group_by(Client.id, Client.cree_le)
    ).all()
    # La dernière trace du client : son dernier passage, ou son arrivée s'il n'est jamais passé.
    return [i for i, cree, derniere in lignes if _utc(derniere or cree) < limite]


def oublier_anciens(db: Session, moment: datetime | None = None) -> int:
    ids = clients_trop_anciens(db, moment)
    for debut in range(0, len(ids), 500):
        lot = ids[debut:debut + 500]
        sms = select(Sms.id).where(Sms.client_id.in_(lot))
        db.execute(delete(Reponse).where((Reponse.client_id.in_(lot)) | (Reponse.sms_id.in_(sms))))
        db.execute(delete(Sms).where(Sms.client_id.in_(lot)))
        db.execute(delete(RendezVous).where(RendezVous.client_id.in_(lot)))
        db.execute(delete(Visite).where(Visite.client_id.in_(lot)))
        db.execute(delete(Client).where(Client.id.in_(lot)))
    if ids:
        db.commit()
    return len(ids)
