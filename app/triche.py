"""Anti-triche sur la page client : on ne remplit pas sa carte depuis son canapé.

1. Tampon seulement quand le commerce est ouvert (horaires, jours fermés, fermetures), avec 1 h de marge.
2. Un délai minimum entre deux tampons (3 jours par défaut, réglable dans Mon commerce > Infos).
3. Quand le commerçant vérifie un code de récompense, les tampons louches de la carte sont signalés.

Le commerçant, lui, peut toujours ajouter une visite à la main depuis la fiche client.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import Client, Commerce, Visite

PARIS = ZoneInfo("Europe/Paris")
MARGE_HEURES = 1  # un client peut scanner un peu avant l'ouverture ou juste après la fermeture
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def maintenant_paris() -> datetime:
    return datetime.now(PARIS)


def en_paris(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(PARIS)


def date_fr(jour: date) -> str:
    return f"{jour.day} {MOIS[jour.month - 1]}"


def delai(commerce: Commerce) -> int:
    return 3 if commerce.delai_tampons_jours is None else commerce.delai_tampons_jours


def jour_ferme(commerce: Commerce, jour: date) -> bool:
    fermes = {int(x) for x in (commerce.jours_fermes or "").split(",") if x.strip().isdigit()}
    if jour.weekday() in fermes:
        return True
    return any(f.debut <= jour <= f.fin for f in commerce.fermetures)


def heure_ouverte(commerce: Commerce, moment: datetime) -> bool:
    ouverture = commerce.heure_ouverture if commerce.heure_ouverture is not None else 9
    fermeture = commerce.heure_fermeture or 19
    heure = moment.hour + moment.minute / 60
    return ouverture - MARGE_HEURES <= heure < fermeture + MARGE_HEURES


def refus_tampon(commerce: Commerce, client: Client, db: Session, moment: datetime | None = None) -> str | None:
    """Pourquoi ce scan ne donne pas de tampon (None : tout va bien). Le cas « déjà venu aujourd'hui » est géré à part."""
    if not config.CONTROLE_TAMPONS:
        return None
    ici = en_paris(moment) if moment else maintenant_paris()
    if jour_ferme(commerce, ici.date()) or not heure_ouverte(commerce, ici):
        return f"Le tampon se fait pendant votre visite chez {commerce.nom}, quand le commerce est ouvert."
    jours = delai(commerce)
    if jours > 0 and client.id is not None:
        derniere = db.scalar(select(Visite.le).where(Visite.client_id == client.id).order_by(Visite.le.desc()).limit(1))
        if derniere is not None:
            jour_derniere = en_paris(derniere).date()
            prochain = jour_derniere + timedelta(days=jours)
            if jour_derniere < ici.date() < prochain:
                return (f"Votre dernier tampon date du {date_fr(jour_derniere)}. "
                        f"Le prochain est possible à partir du {date_fr(prochain)}.")
    return None


def tampons_de_la_carte(commerce: Commerce, visite: Visite, nombre: int, db: Session) -> list[dict]:
    """Les tampons qui ont rempli la carte de ce code, avec ce qui paraît louche (pour le commerçant)."""
    visites = list(db.scalars(
        select(Visite).where(Visite.client_id == visite.client_id, Visite.le <= visite.le)
        .order_by(Visite.le.desc()).limit(nombre)
    ))
    visites.reverse()
    seuil = max(delai(commerce), 2)
    sortie = []
    precedent: date | None = None
    for v in visites:
        ici = en_paris(v.le)
        rapproche = precedent is not None and (ici.date() - precedent).days < seuil
        hors = jour_ferme(commerce, ici.date()) or not heure_ouverte(commerce, ici)
        sortie.append({"le": ici.date().isoformat(), "heure": ici.strftime("%H:%M"),
                       "rapproche": rapproche, "hors_horaires": hors})
        precedent = ici.date()
    return sortie
