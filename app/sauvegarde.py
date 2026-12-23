"""La sauvegarde : chaque nuit, toute la base part par e-mail à l'équipe, dans un fichier chiffré.

Le fichier ne s'ouvre qu'avec SAUVEGARDE_CLE (une longue phrase, dans les réglages de Render et gardée ailleurs aussi).
Sans cette clé, personne ne peut le lire, même en volant la boîte mail : et vous non plus si vous la perdez.

Remettre une sauvegarde dans une base VIDE :
    python -m app.sauvegarde fidia-2026-12-24.sauvegarde
(avec DATABASE_URL et SAUVEGARDE_CLE dans .env). La commande refuse d'écrire dans une base qui contient déjà des données.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, insert, select, text

from . import config
from .db import Base, SessionLocal, engine
from .models import Repere, maintenant

journal = logging.getLogger("fidia.sauvegarde")

ENTETE = b"FIDIA1"
PASSAGERES = {"jetons_mot_de_passe", "codes_email"}  # valables quelques minutes : inutiles dans une sauvegarde
HEURE = 3                       # à partir de 3 h du matin (Paris)
TAILLE_MAX = 15 * 1024 * 1024   # au-delà, une boîte mail peut refuser


class SauvegardeImpossible(RuntimeError):
    pass


def _coffre(sel: bytes, cle: str | None = None):
    from cryptography.fernet import Fernet
    cle = cle or config.SAUVEGARDE_CLE
    if len(cle) < 16:
        raise SauvegardeImpossible("SAUVEGARDE_CLE doit faire au moins 16 caractères.")
    return Fernet(base64.urlsafe_b64encode(hashlib.scrypt(cle.encode(), salt=sel, n=2 ** 14, r=8, p=1, dklen=32)))


def _ecrire(v):
    if isinstance(v, datetime):
        return {"$dt": (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat()}
    if isinstance(v, date):
        return {"$d": v.isoformat()}
    if isinstance(v, (bytes, memoryview)):
        return {"$b": base64.b64encode(bytes(v)).decode()}
    raise TypeError(type(v))


def _relire(o: dict):
    if "$dt" in o:
        return datetime.fromisoformat(o["$dt"])
    if "$d" in o:
        return date.fromisoformat(o["$d"])
    if "$b" in o:
        return base64.b64decode(o["$b"])
    return o


def fabriquer(cle: str | None = None) -> tuple[bytes, dict[str, int]]:
    """Le fichier chiffré, et le nombre de lignes par table. Toutes les tables sont lues au même instant."""
    contenu = {"le": maintenant().isoformat(), "tables": {}}
    with engine.connect() as cx:
        if engine.dialect.name == "postgresql":
            cx = cx.execution_options(isolation_level="REPEATABLE READ")
        for table in Base.metadata.sorted_tables:
            if table.name not in PASSAGERES:
                contenu["tables"][table.name] = [dict(l) for l in cx.execute(select(table)).mappings()]
    nombres = {nom: len(lignes) for nom, lignes in contenu["tables"].items()}
    sel = os.urandom(16)
    clair = gzip.compress(json.dumps(contenu, default=_ecrire, ensure_ascii=False).encode())
    return ENTETE + sel + _coffre(sel, cle).encrypt(clair), nombres


def ouvrir(fichier: bytes, cle: str | None = None) -> dict:
    from cryptography.fernet import InvalidToken
    if not fichier.startswith(ENTETE):
        raise SauvegardeImpossible("Ce fichier n'est pas une sauvegarde Fidia.")
    debut = len(ENTETE)
    try:
        clair = _coffre(fichier[debut:debut + 16], cle).decrypt(fichier[debut + 16:])
    except InvalidToken as exc:
        raise SauvegardeImpossible("Mauvaise SAUVEGARDE_CLE, ou fichier abîmé.") from exc
    return json.loads(gzip.decompress(clair), object_hook=_relire)


def _completer(table, ligne: dict) -> dict:
    """Une colonne ajoutée après coup peut être vide sur de vieilles lignes, alors qu'une base neuve l'exige remplie."""
    for c in table.columns:
        if not c.nullable and not c.primary_key and ligne.get(c.name) is None and c.default is not None:
            ligne[c.name] = c.default.arg(None) if c.default.is_callable else c.default.arg
    return ligne


def remettre(fichier: bytes, cible=None, cle: str | None = None) -> dict[str, int]:
    """Remet tout dans une base vide. En cas d'erreur, rien n'est écrit."""
    cible = cible or engine
    contenu = ouvrir(fichier, cle)
    Base.metadata.create_all(bind=cible)
    nombres = {}
    with cible.begin() as cx:
        commerces = Base.metadata.tables["commerces"]
        if cx.scalar(select(func.count()).select_from(commerces)):
            raise SauvegardeImpossible("Cette base contient déjà des commerces : on n'écrit jamais par-dessus.")
        cx.execute(Base.metadata.tables["reperes"].delete())
        for table in Base.metadata.sorted_tables:
            connues = {c.name for c in table.columns}
            lignes = [_completer(table, {k: v for k, v in l.items() if k in connues}) for l in contenu["tables"].get(table.name, [])]
            for i in range(0, len(lignes), 500):
                cx.execute(insert(table), lignes[i:i + 500])
            nombres[table.name] = len(lignes)
            if lignes and "id" in connues and cible.dialect.name == "postgresql":
                # Sinon le prochain client créé reprendrait le numéro 1, déjà pris.
                cx.execute(text(f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), (SELECT max(id) FROM {table.name}))"))
    return nombres


def chaque_nuit(moment: datetime | None = None) -> bool:
    """Appelée à chaque tournée : fait la sauvegarde du jour si elle n'est pas faite. Vrai si elle est partie."""
    from . import courriel
    from .sms import heure_paris
    from .veille import prevenir

    ici = heure_paris(moment or maintenant())
    if ici.hour < HEURE:
        return False
    if not config.SAUVEGARDE_CLE:
        if config.SMS_MODE == "ovh":  # en ligne seulement
            prevenir("sauvegarde-eteinte", "les sauvegardes ne sont pas allumées", "Si la base se perdait, tout serait perdu.",
                     "ajoutez SAUVEGARDE_CLE dans Render (une longue phrase), et gardez-la aussi ailleurs.", timedelta(days=7))
        return False
    aujourd_hui = ici.date().isoformat()
    with SessionLocal() as db:
        repere = db.get(Repere, "sauvegarde")
        if repere and repere.valeur == aujourd_hui:
            return False
    try:
        fichier, nombres = fabriquer()
        if len(fichier) > TAILLE_MAX:
            raise SauvegardeImpossible(f"elle est devenue trop grosse pour un e-mail ({len(fichier) // 1048576} Mo)")
        ouvrir(fichier)  # on la relit tout de suite : une sauvegarde illisible ne sert à rien
        resume = f"{nombres['commerces']} commerces, {nombres['clients']} clients, {nombres['rendez_vous']} rendez-vous."
        courriel.envoyer(config.CONTACT_EMAIL, f"Sauvegarde Fidia du {ici:%d/%m/%Y}",
                         f"{resume}\n\nLe fichier joint est chiffré : il s'ouvre seulement avec SAUVEGARDE_CLE.\n"
                         "Gardez les 30 derniers jours et supprimez les plus vieux.",
                         piece=(f"fidia-{aujourd_hui}.sauvegarde", fichier))
    except Exception as exc:
        journal.exception("Sauvegarde impossible")
        prevenir("sauvegarde", "la sauvegarde de cette nuit a raté", f"Raison : {type(exc).__name__}"
                 + (f", {exc}" if isinstance(exc, SauvegardeImpossible) else ""),
                 "Fidia réessaie toutes les 10 minutes. Si ce mail revient demain, montrez-le à Claude.", timedelta(hours=12))
        return False
    with SessionLocal() as db:
        db.merge(Repere(nom="sauvegarde", le=maintenant(), valeur=aujourd_hui))
        db.commit()
    journal.info("Sauvegarde envoyée : %s", resume)
    return True


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        with open(sys.argv[1], "rb") as f:
            faits = remettre(f.read())
    except SauvegardeImpossible as exc:
        sys.exit(f"Impossible : {exc}")
    print("Base remise en place :", ", ".join(f"{n} {t}" for t, n in faits.items() if n))
