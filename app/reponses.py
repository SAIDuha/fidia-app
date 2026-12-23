"""Les réponses des clients aux SMS : « OUI », « STOP », ou autre chose.

Le client répond au numéro court. Le fournisseur (OVH) transmet la réponse à Fidia, qui la range :
- OUI : le client veut un créneau, il va dans « À traiter » (en haut) ;
- STOP : plus aucun SMS pour lui, automatiquement (la loi l'exige) ;
- autre chose : il va aussi dans « À traiter », la gérante lira.

Le numéro court est le même pour tous les commerces : la réponse va au commerce qui a écrit en dernier à ce numéro.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Client, Reponse, Sms, maintenant
from .routers.client import normaliser_mobile

journal = logging.getLogger("fidia.reponses")

MOTS_STOP = {"stop", "arret", "arreter", "arrete", "desabonner", "desabonnement", "desinscrire", "unsubscribe", "stopsms"}
MOTS_OUI = {"oui", "ouii", "ouiii", "ouais", "ouai", "yes", "yep", "daccord", "dac", "ok", "okay", "volontiers", "go"}


def mots(texte: str) -> list[str]:
    simple = unicodedata.normalize("NFD", texte.lower())
    simple = "".join(c for c in simple if unicodedata.category(c) != "Mn").replace("'", "").replace("’", "")
    return re.findall(r"[a-z0-9]+", simple)


def sorte_de(texte: str) -> str:
    """STOP si le message commence par STOP (ou un mot de la même famille), OUI s'il commence par oui,
    sinon « autre ». « Oui mais pas avant lundi » est un OUI : la gérante lira la suite."""
    liste = mots(texte)
    if not liste:
        return "autre"
    if liste[0] in MOTS_STOP or (len(liste) <= 3 and any(m in MOTS_STOP for m in liste)):
        return "stop"
    if liste[0] in MOTS_OUI or (liste[0] == "ok" and len(liste) > 1 and liste[1] in MOTS_OUI):
        return "oui"
    if liste[0] in ("d", "bien") and len(liste) > 1 and liste[1] in ("accord", "sur"):
        return "oui"
    return "autre"


def recevoir(db: Session, telephone_brut: str, texte: str, moment: datetime | None = None,
             envoyeur=None, ident: str | None = None) -> Reponse | None:
    """Range une réponse reçue. Renvoie None si on ne sait pas à quel commerce elle va (aucun SMS envoyé à ce numéro).

    « moment » est la date où le client a répondu : la réponse va au dernier SMS parti AVANT, jamais à un SMS
    parti après. Un STOP est toujours respecté, même si on ne retrouve pas le SMS auquel il répond."""
    telephone = normaliser_mobile(telephone_brut or "")
    texte = (texte or "").strip()[:640]
    if not telephone or not texte:
        return None
    if ident:  # déjà rangée, mais pas effacée chez OVH (serveur redémarré entre les deux) : jamais deux fois
        deja = db.scalars(select(Reponse).where(Reponse.ident_ovh == ident, Reponse.telephone == telephone)).first()
        if deja:
            return deja
    sorte = sorte_de(texte)
    requete = select(Sms).where(Sms.telephone == telephone, Sms.statut.in_(("simule", "envoye", "encours"))) \
        .order_by(Sms.le.desc(), Sms.id.desc()).limit(1)
    dernier = db.scalars(requete).first()
    repond_a = dernier
    if moment is not None:
        limite = moment + timedelta(minutes=2)  # petite marge : les horloges d'OVH et de Fidia peuvent différer
        if db.bind.dialect.name == "sqlite":
            limite = limite.replace(tzinfo=None)
        repond_a = db.scalars(requete.where(Sms.le <= limite)).first()
        if repond_a or sorte != "stop":
            dernier = repond_a
    if not dernier:
        return None
    client = db.get(Client, dernier.client_id) if dernier.client_id else None
    if client is None or client.commerce_id != dernier.commerce_id:
        client = db.scalars(select(Client).where(Client.commerce_id == dernier.commerce_id,
                                                 Client.telephone == telephone)).first()
    moment = moment or maintenant()
    reponse = Reponse(commerce_id=dernier.commerce_id, client_id=client.id if client else None, sms_id=repond_a.id if repond_a else None,
                      telephone=telephone, texte=texte, sorte=sorte, recue_le=moment, ident_ovh=ident)
    if sorte == "stop":
        reponse.traitee_le = moment  # rien à faire pour la gérante
        if client:
            client.stop = True
    db.add(reponse)
    db.commit()
    if sorte != "stop":  # une lettre en réponse aux heures proposées : Fidia note le rendez-vous et confirme
        try:
            from .creneaux import traiter
            traiter(db, reponse, client, envoyeur)
        except Exception:  # la réponse est déjà rangée : au pire, le commerçant la lit lui-même
            db.rollback()
            journal.exception("Réponse automatique impossible")
    return reponse
