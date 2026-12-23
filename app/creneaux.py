"""La relance qui remplit l'agenda : le SMS propose 3 heures libres, le client répond par une lettre.

    Salon Lina : Bonjour Sarah, on vous garde une place ?
    A = jeudi 10h
    B = samedi 16h
    C = lundi 15h
    D = autre

- A, B ou C : le rendez-vous est noté dans l'agenda, et confirmé par SMS ;
- D : Fidia propose 3 autres heures. Encore D : le commerçant rappelle (« À traiter ») ;
- l'heure a été prise entre-temps : Fidia s'excuse et en propose d'autres ;
- une phrase au lieu d'une lettre : « À traiter », le commerçant lit.

Seulement si le commerce utilise l'agenda Fidia. Sinon, la relance reste « Répondez OUI ».
"""
from __future__ import annotations

import logging
import re
import secrets
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import config, sms as moteur
from .metiers import duree_de
from .models import Client, Commerce, Proposition, RendezVous, Reponse, Sms, Visite, maintenant

journal = logging.getLogger("fidia.creneaux")

LETTRES = "ABCD"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
DELAI_MINIMUM = timedelta(hours=4)     # le client lit son SMS quand il peut : jamais une heure trop proche
PAS = 30                               # on propose des heures rondes : 10h, 10h30…
HORIZON = 30                           # jours ; d'habitude 7 suffisent, plus si l'agenda est plein ou fermé
VALIDITE = timedelta(days=7)           # au-delà, une lettre ne veut plus rien dire
MAX_PROPOSITIONS = 4                   # par relance : on ne harcèle pas quelqu'un à qui on prend ses heures


def en_base(moment: datetime, db: Session) -> datetime:
    moment = moteur.en_utc(moment)
    return moment.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else moment


def local(moment: datetime) -> datetime:
    """L'heure de Paris, sans fuseau : c'est elle qu'on compare et qu'on affiche."""
    return moteur.heure_paris(moment).replace(tzinfo=None)


# ---------- Trouver des heures libres ----------

class Grille:
    """Les heures libres d'un commerce. Se souvient de ce qu'elle vient de proposer : deux clients relancés
    le même matin ne reçoivent pas les mêmes heures (sauf s'il ne reste rien d'autre)."""

    def __init__(self, commerce: Commerce, db: Session, moment: datetime | None = None,
                 sauf_client: int | None = None, sauf_rdv: int | None = None):
        self.commerce, self.db = commerce, db
        moment = moment or maintenant()
        self.places = max(1, commerce.places or 1)
        self.ouverture = (commerce.heure_ouverture or 9) * 60
        self.fermeture = (commerce.heure_fermeture or 19) * 60
        self.pause = (commerce.pause_debut, commerce.pause_fin) if commerce.pause_debut and commerce.pause_fin else None
        self.pris: dict[date, list[tuple[int, int]]] = {}
        self.offerts: dict[date, list[tuple[int, int]]] = {}
        self.raisons: dict[date, bool] = {}
        for r in db.scalars(select(RendezVous).where(
                RendezVous.commerce_id == commerce.id, RendezVous.debut >= en_base(moment - timedelta(days=1), db))):
            if r.id != sauf_rdv:
                self._noter(self.pris, local(r.debut), r.duree)
        for p in db.scalars(select(Proposition).where(
                Proposition.commerce_id == commerce.id, Proposition.etat == "ouverte",
                Proposition.cree_le >= en_base(moment - timedelta(days=2), db))):
            for h in p.heures() if p.client_id != sauf_client else []:
                self._noter(self.offerts, h, p.duree)

    @staticmethod
    def _noter(ou: dict, debut: datetime, duree: int) -> None:
        d = debut.hour * 60 + debut.minute
        ou.setdefault(debut.date(), []).append((d, d + duree))

    def ouvert(self, jour: date) -> bool:
        if jour not in self.raisons:
            self.raisons[jour] = moteur.raison_sans_sms(self.commerce, jour) is None
        return self.raisons[jour]

    def en_pause(self, debut: int, fin: int) -> bool:
        """La pause choisie par le commerçant : Fidia n'y propose jamais rien (lui peut toujours y noter quelqu'un)."""
        return bool(self.pause and debut < self.pause[1] and fin > self.pause[0])

    def _place(self, occupes: list[tuple[int, int]], debut: int, fin: int) -> bool:
        proches = [(a, b) for a, b in occupes if a < fin and debut < b]
        if len(proches) < self.places:
            return True
        return max(sum(1 for a, b in proches if a <= m < b)
                   for m in [debut] + [a for a, _ in proches if a >= debut]) < self.places

    def _candidats(self, duree: int, depart: datetime, exclure: set[datetime], offerts: bool,
                   tous: int = 0) -> list[datetime]:
        trouves, jours = [], 0
        premier = depart + DELAI_MINIMUM
        for i in range(tous or HORIZON):
            jour = depart.date() + timedelta(days=i)
            if not self.ouvert(jour):
                continue
            occupes = self.pris.get(jour, []) + (self.offerts.get(jour, []) if offerts else [])
            avant = len(trouves)
            for m in range(self.ouverture, self.fermeture - duree + 1, PAS):
                quand = datetime.combine(jour, time(0)) + timedelta(minutes=m)
                if quand < premier or quand in exclure:
                    continue
                if self.en_pause(m, m + duree):
                    continue
                if self._place(occupes, m, m + duree):
                    trouves.append(quand)
            jours += len(trouves) > avant
            if not tous and i >= 6 and jours >= 3:
                break
        return trouves

    def habitude(self, client_id: int) -> tuple[int | None, int | None]:
        """Son jour et son heure d'habitude, appris de ses passages (au moins deux)."""
        passages = [local(v) for v in self.db.scalars(select(Visite.le).where(Visite.client_id == client_id))]
        if len(passages) < 2:
            return None, None
        jour, fois = Counter(p.weekday() for p in passages).most_common(1)[0]
        return (jour if fois >= 2 else None), int(median(p.hour * 60 + p.minute for p in passages))

    def duree(self, prestation: str) -> int:
        """Combien de temps dure cette prestation (réglage du commerçant, sinon habituel du métier)."""
        return duree_de(next((p for p in self.commerce.prestations if p.nom == prestation), None))

    def libres(self, duree: int, depart: datetime, jours: int = 21) -> list[datetime]:
        """Toutes les heures libres des prochaines semaines (la page où le client choisit)."""
        return self._candidats(duree, depart, set(), False, jours)

    def proposer(self, client_id: int, prestation: str, moment: datetime, exclure=()) -> tuple[list[datetime], int]:
        """Jusqu'à 3 heures libres, sur des jours différents si possible, dans l'ordre du calendrier."""
        duree = self.duree(prestation)
        depart = local(moment)
        libres: list[datetime] = []
        for offerts in (True, False):
            libres = self._candidats(duree, depart, set(exclure), offerts)
            if len(libres) >= 3:
                break
        jour_prefere, heure_preferee = self.habitude(client_id)
        # Sans habitude connue : un matin, un après-midi, une fin de journée, dans un ordre qui change selon le client.
        cibles = [10 * 60, 15 * 60, 17 * 60 + 30]
        cibles = cibles[client_id % 3:] + cibles[:client_id % 3]
        if heure_preferee is not None:
            cibles = [heure_preferee] + sorted(cibles, key=lambda c: -abs(c - heure_preferee))[:2]
        choisies: list[datetime] = []
        for k in range(min(3, len(libres))):
            def note(h: datetime) -> float:
                n = abs(h.hour * 60 + h.minute - cibles[k]) / 60 + 0.6 * (h.date() - depart.date()).days
                n += 8 * sum(1 for c in choisies if c.date() == h.date())
                return n - (5 if k == 0 and h.weekday() == jour_prefere else 0)
            choisies.append(min((h for h in libres if h not in choisies), key=note))
        choisies.sort()
        for h in choisies:
            self._noter(self.offerts, h, duree)
        return choisies, duree


# ---------- Les textes ----------

def h_sms(h: datetime) -> str:
    return f"{h.hour}h" + (f"{h.minute:02d}" if h.minute else "")


def _lignes(heures: list[datetime], depart: datetime, court: bool) -> str:
    lignes = []
    for lettre, h in zip(LETTRES, heures):
        jour = JOURS[h.weekday()][:3 if court else None]
        if (h.date() - local(depart).date()).days >= 7 or h.date() == local(depart).date():
            jour += f" {h.day}"  # « mardi » tout court pourrait être le mauvais mardi
        lignes.append(f"{lettre} = {jour} {h_sms(h)}")
    lignes.append(f"{LETTRES[len(heures)]} = autre")
    return "\n".join(lignes)


def _qui_tient(essais: list[str]) -> str:
    """Le premier texte qui tient dans un seul SMS (sinon le plus court)."""
    essais = [moteur.sans_accents_rares(t) for t in essais]
    return next((t for t in essais if moteur.morceaux(t) == 1), essais[-1])


def texte_relance(nom: str, prenom: str, heures: list[datetime], depart: datetime) -> str:
    stop = moteur.MENTION_STOP_COURT
    long, court = _lignes(heures, depart, False), _lignes(heures, depart, True)
    return _qui_tient([
        f"{nom} : Bonjour {prenom}, on vous garde une place ?\n{long}\nRépondez par une lettre. {stop}",
        f"{nom} : Bonjour {prenom}, on vous garde une place ?\n{court}\nRépondez par une lettre. {stop}",
        f"{nom} : {prenom}, une place ?\n{court}\nRépondez par une lettre. {stop}",
        f"{nom[:40]} : une place ?\n{court}\nRépondez par une lettre. {stop}",
    ])


def texte_autres(prenom: str, heures: list[datetime], depart: datetime, prise: bool) -> str:
    debut = f"Désolé {prenom}, cette heure n'est plus libre. Il reste :" if prise else f"D'accord {prenom}. Et sinon :"
    return _qui_tient([f"{debut}\n{_lignes(heures, depart, c)}\nRépondez par une lettre." for c in (False, True)])


def par_lien() -> bool:
    """Le SMS contient un lien vers la page où choisir son heure. Il faut un nom d'expéditeur validé (OVH_EXPEDITEUR) :
    un numéro à 5 chiffres n'a pas le droit d'envoyer un lien. En attendant : A, B, C, D."""
    return bool(config.OVH_EXPEDITEUR)


def nouveau_code() -> str:
    return "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(8))


def adresse(code: str) -> str:
    return f"{moteur.URL_PUBLIQUE or 'http://127.0.0.1:8000'}/r/{code}"


def texte_lien(nom: str, prenom: str, code: str) -> str:
    lien = adresse(code)
    essais = [f"{nom} : Bonjour {prenom}, on vous garde une place ? Choisissez votre heure : {lien}",
              f"{nom[:40]} : on vous garde une place ? Votre heure : {lien}"]
    essais = [f"{moteur.sans_accents_rares(t)} {moteur.MENTION_STOP}".strip() for t in essais]
    return next((t for t in essais if moteur.morceaux(moteur.avec_place_stop(t)) == 1), essais[-1])


def preparer(nom: str, prenom: str, heures: list[datetime], depart: datetime) -> dict:
    """Le SMS de relance : son texte, d'où il part, et le code de la page du client."""
    code = nouveau_code()
    if par_lien():
        return {"texte": texte_lien(nom, prenom, code), "expediteur": "nom", "code": code}
    return {"texte": texte_relance(nom, prenom, heures, depart), "expediteur": "court", "code": code}


def date_longue(h: datetime) -> str:
    return f"{JOURS[h.weekday()]} {h.day} {MOIS[h.month - 1]} à {h_sms(h)}"


def texte_confirme(nom: str, prenom: str, h: datetime) -> str:
    return _qui_tient([f"C'est noté {prenom} : {date_longue(h)} chez {nom}. A {JOURS[h.weekday()]} !",
                       f"C'est noté {prenom} : {date_longue(h)}, {nom[:60]}."])


def texte_rappel(nom: str, prenom: str) -> str:
    return _qui_tient([f"C'est noté {prenom}, {nom} vous rappelle pour trouver une heure.",
                       f"C'est noté {prenom}, on vous rappelle pour trouver une heure."])


# ---------- Lire la réponse ----------

POLIS = {"bonjour", "bonsoir", "salut", "merci", "svp", "stp", "ok", "okay", "oui", "parfait", "super", "top", "bien", "alors",
         "la", "le", "reponse", "option", "choix", "lettre", "je", "prends", "prend", "choisis", "veux", "vais", "prendre",
         "pour", "moi", "sil", "vous", "te", "plait", "beaucoup", "bonne", "journee", "soiree", "autre"}


def lettre_de(texte: str) -> str | None:
    """« A », « b. », « Oui la C merci » donnent une lettre. « A quelle heure ? », « A ou B », « d'accord » : non,
    le commerçant lira. On ne prend jamais un rendez-vous sur un doute."""
    from .reponses import mots
    reste = [m for m in mots(texte) if m not in POLIS]
    if len(reste) == 1 and re.fullmatch("[a-d]", reste[0]):
        return reste[0].upper()
    return "autre" if not reste and mots(texte) == ["autre"] else None


# ---------- Répondre ----------

def _envoyer(db: Session, commerce: Commerce, client: Client, sorte: str, texte: str, envoyeur) -> Sms | None:
    """Envoie la réponse de Fidia et la note dans le journal. None : elle n'est pas partie."""
    moment = maintenant()
    n = moteur.morceaux(texte)
    if moteur.sms_du_mois(commerce, db, moment) + n > moteur.SMS_QUOTA_MOIS:
        statut, erreur = "quota", ""
    else:
        try:
            envoyeur = envoyeur or moteur.envoyeur_du_moment()
            ok, erreur = envoyeur.envoyer(client.telephone, texte, "court", commerce.nom)
            statut = "echec" if not ok else "simule" if envoyeur.mode == "simulation" else "envoye"
        except Exception as exc:
            journal.warning("Réponse automatique impossible : %s", exc)
            statut, erreur = "echec", str(exc)
    sms = Sms(commerce_id=commerce.id, client_id=client.id, sorte=sorte, texte=texte, expediteur="court",
              telephone=client.telephone, morceaux=n, statut=statut, erreur=erreur[:300], le=moment)
    db.add(sms)
    db.commit()
    return sms if statut in ("simule", "envoye") else None


def noter_proposition(db: Session, commerce_id: int, client_id: int, sms_id: int, heures: list[datetime], duree: int,
                      prestation: str, tour: int = 1, moment: datetime | None = None, code: str | None = None) -> None:
    db.add(Proposition(code=code or nouveau_code(), commerce_id=commerce_id, client_id=client_id, sms_id=sms_id, duree=duree, tour=tour,
                       creneaux=",".join(h.strftime("%Y-%m-%dT%H:%M") for h in heures), prestation_nom=prestation,
                       cree_le=moment or maintenant()))


def traiter(db: Session, reponse: Reponse, client: Client | None, envoyeur=None) -> None:
    """Le client vient de répondre. Si c'est une lettre, Fidia s'en occupe ; sinon, rien : le commerçant lira."""
    commerce = db.get(Commerce, reponse.commerce_id)
    if client is None or client.stop or not commerce.agenda_actif or reponse.sms_id is None:
        return
    p = db.scalars(select(Proposition).where(
        Proposition.client_id == client.id, Proposition.sms_id == reponse.sms_id, Proposition.etat == "ouverte",
        Proposition.cree_le >= en_base(maintenant() - VALIDITE, db))).first()
    lettre = lettre_de(reponse.texte) if p else None
    if lettre is None:
        return
    heures = p.heures()
    i = len(heures) if lettre == "autre" else LETTRES.index(lettre)
    if i > len(heures):
        return
    a_venir = db.scalar(select(func.count(RendezVous.id)).where(
        RendezVous.client_id == client.id, RendezVous.venu_le.is_(None), RendezVous.debut >= en_base(maintenant(), db)))
    if a_venir:  # le commerçant lui en a déjà donné un : on ne décide pas à sa place
        reponse.issue = "A déjà un rendez-vous dans l'agenda. À voir ensemble."
        db.commit()
        return

    if i < len(heures) and _reserver(db, commerce, client, p, heures[i], reponse, envoyeur):
        return
    _autres_heures(db, commerce, client, p, reponse, envoyeur, prise=i < len(heures))


def _reserver(db, commerce, client, p, h: datetime, reponse, envoyeur) -> bool:
    from fastapi import HTTPException
    from .routers.agenda import verifier_creneau

    debut = h.replace(tzinfo=moteur.PARIS).astimezone(timezone.utc)
    m = h.hour * 60 + h.minute
    if debut <= maintenant() + timedelta(minutes=30) or Grille(commerce, db).en_pause(m, m + p.duree):
        return False
    db.execute(select(Commerce.id).where(Commerce.id == commerce.id).with_for_update())  # une réservation à la fois
    try:
        verifier_creneau(commerce, db, debut, p.duree)
    except HTTPException:
        return False
    presta = next((x for x in commerce.prestations if x.nom == p.prestation_nom), None)
    db.add(RendezVous(commerce_id=commerce.id, client_id=client.id, prestation_id=presta.id if presta else None,
                      prestation_nom=p.prestation_nom or "", debut=debut, duree=p.duree, par_sms=True))
    p.etat = "prise"
    reponse.sorte = "oui"
    reponse.issue = f"Rendez-vous noté : {date_longue(h)}."
    reponse.traitee_le = maintenant()
    db.commit()  # noté d'abord : même si le SMS ne part pas, le rendez-vous est dans l'agenda
    texte = texte_confirme(commerce.nom, client.prenom, h)
    if _envoyer(db, commerce, client, "confirme", texte, envoyeur):
        reponse.suite = texte
    else:
        reponse.issue += " Mais la confirmation n'est pas partie : prévenez votre client."
        reponse.traitee_le = None
    db.commit()
    return True


def _autres_heures(db, commerce, client, p, reponse, envoyeur, prise: bool) -> None:
    anciennes = db.scalars(select(Proposition).where(
        Proposition.client_id == client.id, Proposition.cree_le >= en_base(maintenant() - VALIDITE, db))).all()
    p.etat = "fermee"
    db.commit()
    tour = p.tour if prise else p.tour + 1
    if tour <= 2 and len(anciennes) < MAX_PROPOSITIONS:
        # « Autre » : que des heures nouvelles. Heure prise : celles qui restaient libres peuvent être reproposées.
        deja = set() if prise else {h for x in anciennes for h in x.heures()}
        heures, duree = Grille(commerce, db).proposer(client.id, p.prestation_nom, maintenant(), exclure=deja)
        if heures:
            texte = texte_autres(client.prenom, heures, maintenant(), prise)
            sms = _envoyer(db, commerce, client, "creneaux", texte, envoyeur)
            if sms:
                noter_proposition(db, commerce.id, client.id, sms.id, heures, duree, p.prestation_nom, tour)
                reponse.sorte = "oui"
                reponse.suite = texte
                reponse.issue = ("L'heure choisie venait d'être prise" if prise else "Aucune heure ne lui allait") + \
                    " : Fidia lui en propose d'autres."
                reponse.traitee_le = maintenant()
                db.commit()
                return
    texte = texte_rappel(commerce.nom, client.prenom)
    if _envoyer(db, commerce, client, "rappel", texte, envoyeur):
        reponse.suite = texte
    reponse.sorte = "oui"
    reponse.issue = "À rappeler : veut un rendez-vous, mais les heures proposées ne vont pas."
    db.commit()
