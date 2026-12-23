"""La veille : Fidia prévient l'équipe par e-mail quand quelque chose ne va pas, sans attendre qu'un commerçant appelle.

- SMS refusés, OVH qui ne répond plus, crédits SMS bas, e-mails ou page en erreur, sauvegarde ratée ;
- /api/etat, pour une surveillance extérieure (UptimeRobot…) : si le serveur entier tombe, lui ne peut plus écrire.
Chaque alerte ne part qu'une fois par période (table « reperes »), même si le serveur redémarre.
"""
from __future__ import annotations

import logging
import time
import traceback
from datetime import datetime, timedelta, timezone

from sqlalchemy import text as sql
from sqlalchemy.exc import IntegrityError

from . import config
from .db import SessionLocal, engine
from .models import Repere, maintenant

journal = logging.getLogger("fidia.veille")

CREDITS_BAS = 50
PANNE_OVH = 30 * 60           # secondes sans lire les réponses avant de prévenir
_passage = {"tournee": time.monotonic(), "ovh_ok": time.monotonic()}


def _utc(m: datetime) -> datetime:
    return m if m.tzinfo else m.replace(tzinfo=timezone.utc)


def pas_plus_souvent(nom: str, delai: timedelta, valeur: str = "") -> bool:
    """Vrai une seule fois par période."""
    with SessionLocal() as db:
        repere = db.get(Repere, nom[:60])
        if repere and _utc(repere.le) > maintenant() - delai:
            return False
        if repere is None:
            repere = Repere(nom=nom[:60])
            db.add(repere)
        repere.le, repere.valeur = maintenant(), valeur[:300]
        try:
            db.commit()
        except IntegrityError:  # l'autre serveur vient de le noter
            return False
    return True


def prevenir(nom: str, titre: str, explication: str, a_faire: str, delai: timedelta = timedelta(hours=6)) -> bool:
    """Un e-mail à l'équipe (CONTACT_EMAIL). Ne fait jamais planter l'appelant."""
    from . import mails
    try:
        if not pas_plus_souvent("alerte:" + nom, delai, titre):
            return False
        journal.error("ALERTE %s : %s — %s", nom, titre, explication)
        sujet = f"Alerte Fidia : {titre}"
        corps = mails.para(mails.e(explication)) + mails.para(f"{mails.gras('À faire :')} {mails.e(a_faire)}")
        return mails.envoyer(config.CONTACT_EMAIL, sujet, f"{titre}\n\n{explication}\n\nÀ faire : {a_faire}",
                             mails.page(sujet, "Alerte", mails.e(titre), corps))
    except Exception:
        journal.exception("Alerte « %s » impossible à envoyer", nom)
        return False


# ---------- Ce que la tournée signale ----------

def tournee_passee() -> None:
    _passage["tournee"] = time.monotonic()


def bilan_tournee(bilan: dict) -> None:
    if bilan.get("echecs"):
        prevenir("sms", "des SMS ne partent pas", f"{bilan['echecs']} SMS refusé(s) au dernier passage. Raison donnée : {bilan.get('erreur') or 'inconnue'}",
                 "regardez vos crédits SMS chez OVH. Fidia réessaie tout seul dans une heure.", timedelta(hours=3))
    if bilan.get("plantes"):
        prevenir("tournee", "la tournée a échoué pour un commerce", f"{bilan['plantes']} commerce(s) touché(s) ({bilan.get('erreur')}). Les autres ont été servis.",
                 "ouvrez les logs de Render et envoyez l'erreur à Claude.")


def ovh_repond() -> None:
    _passage["ovh_ok"] = time.monotonic()


def ovh_muet(exc: Exception) -> None:
    if time.monotonic() - _passage["ovh_ok"] > PANNE_OVH:
        prevenir("ovh", "OVH ne répond plus", f"Les réponses des clients ne sont plus lues depuis 30 minutes ({type(exc).__name__}).",
                 "vérifiez que les clés OVH sont toujours valables. Rien n'est perdu : les réponses attendent chez OVH.")


def regarder_credits(client=None) -> None:
    from .ovh import credits
    reste = float(credits(client) or 0)
    if reste < CREDITS_BAS:
        prevenir("credits-0" if reste < 5 else "credits", f"plus que {reste:.0f} crédits SMS", "Sans crédits, plus aucun SMS ne part, pour aucun commerce.",
                 "rachetez des crédits SMS chez OVH.", timedelta(days=1))


def page_en_erreur(methode: str, chemin: str, exc: Exception) -> None:
    """Sans le message de l'erreur : il pourrait contenir le nom ou le numéro d'un client."""
    ici = [f"{f.filename.rsplit('/app/', 1)[-1]}:{f.lineno} ({f.name})" for f in traceback.extract_tb(exc.__traceback__) if "/app/" in f.filename][-3:]
    prevenir(f"page:{chemin}"[:50], "une page a planté", f"{methode} {chemin} : {type(exc).__name__}. Endroit : {' > '.join(ici) or 'inconnu'}",
             "copiez ce mail à Claude pour corriger.")


# ---------- /api/etat ----------

def etat() -> tuple[bool, dict]:
    """Tout va bien ? La base répond, et la tournée des SMS est passée récemment."""
    try:
        with engine.connect() as cx:
            cx.execute(sql("SELECT 1"))
        base = True
    except Exception:
        base = False
    minutes = config.SMS_TOURNEE_MINUTES
    tournee = minutes <= 0 or time.monotonic() - _passage["tournee"] < max(30, 3 * minutes) * 60
    return base and tournee, {"base": base, "tournee": tournee}
