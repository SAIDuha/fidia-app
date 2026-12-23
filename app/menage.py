"""Le ménage : un client qui n'est pas revenu depuis 3 ans est supprimé, avec ses passages,
ses SMS et ses réponses. C'est ce que promet la page Confidentialité."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .models import Client, NumeroStop, Proposition, RendezVous, Reponse, Sms, Visite, empreinte_numero, maintenant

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
        db.execute(delete(Proposition).where(Proposition.client_id.in_(lot)))
        db.execute(delete(Reponse).where((Reponse.client_id.in_(lot)) | (Reponse.sms_id.in_(sms))))
        db.execute(delete(Sms).where(Sms.client_id.in_(lot)))
        db.execute(delete(RendezVous).where(RendezVous.client_id.in_(lot)))
        db.execute(delete(Visite).where(Visite.client_id.in_(lot)))
        db.execute(delete(Client).where(Client.id.in_(lot)))
    if ids:
        db.commit()
    return len(ids)


def supprimer_client(client: Client, db: Session) -> None:
    """Le commerçant supprime un client : sa fiche, ses visites, ses rendez-vous et ses réponses disparaissent.
    Ses SMS restent comptés dans le mois (ils ont été payés), mais sans numéro, sans texte et sans nom."""
    numero = empreinte_numero(client.telephone)
    db.execute(delete(NumeroStop).where(NumeroStop.commerce_id == client.commerce_id, NumeroStop.empreinte == numero))
    if client.stop:  # il ne voulait plus de SMS : on s'en souvient, sans garder son numéro
        db.add(NumeroStop(commerce_id=client.commerce_id, empreinte=numero))
    sms = select(Sms.id).where(Sms.client_id == client.id)
    db.execute(delete(Proposition).where(Proposition.client_id == client.id))
    db.execute(delete(Reponse).where((Reponse.client_id == client.id) | (Reponse.sms_id.in_(sms))))
    db.execute(update(Sms).where(Sms.client_id == client.id)
               .values(client_id=None, telephone="", texte="", cle=None, prestation=""))
    db.execute(delete(RendezVous).where(RendezVous.client_id == client.id))
    db.execute(delete(Visite).where(Visite.client_id == client.id))
    db.execute(delete(Client).where(Client.id == client.id))
    db.commit()


def supprimer_non_confirmes(db: Session, moment: datetime | None = None) -> int:
    """Les comptes dont l'e-mail n'a jamais été confirmé, 7 jours après : supprimés (ils n'ont rien)."""
    from .models import CodeEmail, Commerce, Prestation, maintenant
    limite = (moment or maintenant()) - timedelta(days=7)
    if db.bind.dialect.name == "sqlite":
        limite = limite.replace(tzinfo=None)
    ids = list(db.scalars(select(Commerce.id).where(Commerce.email_confirme.is_(False), Commerce.cree_le < limite)))
    if ids:
        db.execute(delete(CodeEmail).where(CodeEmail.commerce_id.in_(ids)))
        db.execute(delete(Prestation).where(Prestation.commerce_id.in_(ids)))
        db.execute(delete(Commerce).where(Commerce.id.in_(ids)))
        db.commit()
    return len(ids)
