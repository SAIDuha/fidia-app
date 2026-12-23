"""L'envoi et la réception des vrais SMS, par OVH (SMS_MODE=ovh).

- Relance : envoyée depuis un numéro court à 5 chiffres (« senderForResponse ») : le client peut répondre.
  Un numéro court n'a pas le droit d'envoyer un lien : la relance n'en contient pas.
- Message d'accueil : il contient un lien, il part donc depuis un nom d'expéditeur (OVH_EXPEDITEUR, ex. FIDIA),
  qu'il faut avoir créé et fait valider chez OVH. Le nom du commerce est déjà dans le texte.
- OVH ajoute « STOP au 36xxx » aux SMS partis d'un nom, mais pas à ceux du numéro court : là, c'est Fidia qui l'écrit.
- Les réponses : Fidia va les chercher chez OVH à chaque tournée (pas besoin d'adresse publique).
- Les STOP envoyés au numéro d'OVH arrivent dans sa liste noire : Fidia la relit et coupe les SMS de ces clients.
"""
from __future__ import annotations

import logging

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import config
from .models import Client
from .sms import INCERTAIN, NUMERO_REFUSE, Envoyeur

journal = logging.getLogger("fidia.ovh")


class OvhPasPret(RuntimeError):
    pass


def client_ovh():
    """La connexion à l'API OVH, avec les clés du fichier .env."""
    manque = [n for n in ("OVH_APPLICATION_KEY", "OVH_APPLICATION_SECRET", "OVH_CONSUMER_KEY") if not getattr(config, n)]
    if manque:
        raise OvhPasPret("Il manque dans .env : " + ", ".join(manque))
    try:
        import ovh
    except ImportError as exc:  # pragma: no cover - dépend de l'installation
        raise OvhPasPret("Le module « ovh » n'est pas installé : pip install -r requirements.txt") from exc
    return ovh.Client(endpoint=config.OVH_ENDPOINT, application_key=config.OVH_APPLICATION_KEY,
                      application_secret=config.OVH_APPLICATION_SECRET, consumer_key=config.OVH_CONSUMER_KEY,
                      timeout=(10, 25))  # OVH muet : on n'attend pas 3 minutes (réglage d'origine)


def compte_sms(client) -> str:
    if config.OVH_SMS_COMPTE:
        return config.OVH_SMS_COMPTE
    comptes = client.get("/sms")
    if not comptes:
        raise OvhPasPret("Aucun compte SMS sur ce compte OVH : commandez des crédits SMS d'abord.")
    return comptes[0]


def corps_envoi(telephone: str, texte: str, expediteur: str) -> dict:
    corps = {
        "message": texte,
        "receivers": [telephone],
        "noStopClause": False,      # SMS commercial : OVH ajoute la mention STOP
        "priority": "high",
        "validityPeriod": 2880,     # le SMS est abandonné s'il n'a pas pu partir en 48 h
        "coding": "7bit",
        "charset": "UTF-8",
    }
    if expediteur == "court":
        corps["senderForResponse"] = True
    else:
        if not config.OVH_EXPEDITEUR:
            raise OvhPasPret("Pas de nom d'expéditeur (OVH_EXPEDITEUR) : un SMS avec un lien ne peut pas partir "
                             "d'un numéro court.")
        corps["sender"] = config.OVH_EXPEDITEUR
    return corps


def peut_etre_parti(exc: Exception) -> bool:
    """La demande est arrivée chez OVH, mais sa réponse s'est perdue ou est illisible : le SMS est peut-être parti."""
    import requests
    from ovh.exceptions import HTTPError, InvalidResponse
    if isinstance(exc, InvalidResponse):
        return True
    if not isinstance(exc, HTTPError):
        return False
    cause = next((a for a in exc.args if isinstance(a, Exception)), None)
    if isinstance(cause, requests.exceptions.ConnectTimeout):
        return False
    # « NewConnectionError » : la connexion n'a jamais été ouverte, donc rien n'est parti.
    return "NewConnectionError" not in str(cause) and "NameResolutionError" not in str(cause)


class EnvoyeurOvh(Envoyeur):
    mode = "ovh"

    def __init__(self, client=None):
        self.client = client or client_ovh()
        self.compte = compte_sms(self.client)

    def envoyer(self, telephone: str, texte: str, expediteur: str, nom_commerce: str) -> tuple[bool, str]:
        try:
            r = self.client.post(f"/sms/{self.compte}/jobs", **corps_envoi(telephone, texte, expediteur))
        except Exception as exc:  # erreur OVH : noté dans le journal, le SMS est marqué « Pas parti »
            journal.warning("Envoi OVH refusé : %s", exc)
            if peut_etre_parti(exc):
                return False, f"{INCERTAIN} d'OVH : {exc}"[:300]
            return False, (str(exc) or type(exc).__name__)[:300]
        if r.get("invalidReceivers"):
            return False, f"{NUMERO_REFUSE} par OVH"
        return True, ""


def moment_recu(recu: dict) -> datetime | None:
    """La vraie date de réception donnée par OVH, en heure universelle. Sans fuseau, c'est l'heure de Paris."""
    try:
        moment = datetime.fromisoformat(str(recu.get("creationDatetime") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo("Europe/Paris"))
    return moment.astimezone(timezone.utc)


def effacer(client, compte: str, ident) -> None:
    try:
        client.delete(f"/sms/{compte}/incoming/{ident}")
    except Exception as exc:  # on réessaiera au prochain passage
        journal.warning("Réponse OVH %s pas effacée : %s", ident, exc)


def relever_reponses(db: Session, client=None, vues: dict | None = None) -> int:
    """Va chercher chez OVH les SMS reçus (réponses au numéro court), les range dans Fidia, puis les efface chez OVH.
    Une réponse qu'on ne peut rattacher à aucun SMS de Fidia reste chez OVH.

    « vues » retient, d'un passage à l'autre, les réponses déjà lues : comme on passe chaque minute, on ne relit pas
    les mêmes, et une réponse rangée dont l'effacement a échoué n'est jamais rangée deux fois."""
    from .reponses import recevoir

    client = client or client_ovh()
    compte = compte_sms(client)
    vues = vues if vues is not None else {}
    n = 0
    for ident in client.get(f"/sms/{compte}/incoming"):
        if ident in vues:
            if vues[ident] == "rangee":
                effacer(client, compte, ident)
            continue
        try:
            recu = client.get(f"/sms/{compte}/incoming/{ident}")
            rangee = recevoir(db, str(recu.get("sender", "")), str(recu.get("message", "")),
                              moment_recu(recu), envoyeur=EnvoyeurOvh(client), ident=str(ident))
        except Exception:  # une réponse illisible ne bloque pas les suivantes : on la relira au prochain passage
            db.rollback()
            journal.exception("Réponse OVH %s illisible", ident)
            continue
        if rangee is None:
            vues[ident] = "inconnue"
            continue  # personne à qui la rattacher (ex. réponse à un SMS de test) : on la laisse chez OVH
        n += 1
        vues[ident] = "rangee"
        effacer(client, compte, ident)
    return n


def relire_liste_noire(db: Session, client=None) -> int:
    """Les numéros qui ont envoyé STOP au numéro d'OVH : plus aucun SMS, dans tous les commerces."""
    from .routers.client import normaliser_mobile

    client = client or client_ovh()
    compte = compte_sms(client)
    numeros = {normaliser_mobile(str(x)) for x in client.get(f"/sms/{compte}/blacklists")}
    numeros.discard(None)
    numeros.discard("")
    if not numeros:
        return 0
    res = db.execute(update(Client).where(Client.telephone.in_(list(numeros)), Client.stop.is_(False))
                     .values(stop=True))
    db.commit()
    return res.rowcount or 0


def credits(client=None) -> float:
    client = client or client_ovh()
    return client.get(f"/sms/{compte_sms(client)}").get("creditsLeft", 0)
