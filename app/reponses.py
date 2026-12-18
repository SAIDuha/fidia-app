"""Les réponses des clients aux SMS : « OUI », « STOP », ou autre chose.

Le client répond au numéro court. Le fournisseur (OVH) transmet la réponse à Fidia, qui la range :
- OUI : le client veut un créneau, il va dans « À traiter » (en haut) ;
- STOP : plus aucun SMS pour lui, automatiquement (la loi l'exige) ;
- autre chose : il va aussi dans « À traiter », la gérante lira.

Le numéro court est le même pour tous les commerces : la réponse va au commerce qui a écrit en dernier à ce numéro.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Client, Reponse, Sms, maintenant
from .routers.client import normaliser_mobile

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


def recevoir(db: Session, telephone_brut: str, texte: str, moment: datetime | None = None) -> Reponse | None:
    """Range une réponse reçue. Renvoie None si on ne sait pas à quel commerce elle va (aucun SMS envoyé à ce numéro)."""
    telephone = normaliser_mobile(telephone_brut or "")
    texte = (texte or "").strip()[:640]
    if not telephone or not texte:
        return None
    dernier = db.scalars(select(Sms).where(Sms.telephone == telephone, Sms.statut.in_(("simule", "envoye")))
                         .order_by(Sms.le.desc(), Sms.id.desc()).limit(1)).first()
    if not dernier:
        return None
    client = db.get(Client, dernier.client_id) if dernier.client_id else None
    if client is None or client.commerce_id != dernier.commerce_id:
        client = db.scalars(select(Client).where(Client.commerce_id == dernier.commerce_id,
                                                 Client.telephone == telephone)).first()
    sorte = sorte_de(texte)
    moment = moment or maintenant()
    reponse = Reponse(commerce_id=dernier.commerce_id, client_id=client.id if client else None, sms_id=dernier.id,
                      telephone=telephone, texte=texte, sorte=sorte, recue_le=moment)
    if sorte == "stop":
        reponse.traitee_le = moment  # rien à faire pour la gérante
        if client:
            client.stop = True
    db.add(reponse)
    db.commit()
    return reponse
