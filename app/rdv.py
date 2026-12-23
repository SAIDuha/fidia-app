"""Le lien entre un passage au comptoir et l'agenda."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Client, RendezVous, maintenant


def marquer_venu(client: Client, db: Session) -> None:
    """Le client tamponne (affiche ou à la main) : son rendez-vous du jour passe tout seul à « Venu ».
    Seulement s'il a commencé, ou s'il commence dans les deux heures : on peut arriver en avance."""
    from .routers.client import debut_du_jour_paris
    for r in db.scalars(select(RendezVous).where(
            RendezVous.client_id == client.id, RendezVous.venu_le.is_(None),
            RendezVous.debut >= debut_du_jour_paris(), RendezVous.debut <= maintenant() + timedelta(hours=2))):
        r.venu_le, r.absent_le = maintenant(), None
