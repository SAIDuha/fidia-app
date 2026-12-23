"""La tournée des SMS : chaque jour, Fidia relance les clients au bon moment, tout seul.

Deux sortes de SMS :
- la relance (« Répondez OUI »), envoyée depuis un numéro court à 5 chiffres pour que le client puisse répondre ;
- le message d'accueil après un import, envoyé au nom du commerce, car il contient un lien
  (un numéro court n'a pas le droit d'envoyer de lien).

Règles, pour chaque commerce :
- seulement du lundi au samedi, entre l'heure choisie par le commerçant (10 h par défaut) et 20 h, heure de Paris ;
- jamais sans l'accord du client, jamais après un STOP ;
- une seule relance par visite : si le client ne revient pas, on ne le relance pas en boucle ;
- un seul message d'accueil par client, jamais deux ;
- au-delà du quota du mois, rien ne part : le SMS est noté « quota » et repart quand il y a de nouveau des SMS.

En mode « simulation » (par défaut), rien ne part vraiment : chaque SMS est seulement noté dans le journal.
"""
from __future__ import annotations

import heapq
import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config
from .config import SMS_MODE, SMS_QUOTA_MOIS, URL_PUBLIQUE
from .feries import ferie, jour_sans_sms  # noqa: F401  (ferie : utilisé par les écrans)
from .feries import feries as feries_de  # noqa: F401  (calendrier des fermetures)
from .models import Client, Commerce, Sms, maintenant

journal = logging.getLogger("fidia.sms")
PARIS = ZoneInfo("Europe/Paris")
METIERS_DISCRETS = {"maquillage"}
HEURE_FIN = 20  # plus aucun SMS à partir de 20 h
# SMS parti du numéro court : OVH n'ajoute PAS la mention STOP (vérifié sur de vrais SMS le 22/12/2026).
# On l'écrit donc nous-mêmes : le client répond STOP à ce numéro et Fidia coupe ses SMS.
MENTION_STOP_COURT = "STOP = plus de SMS"
# SMS parti d'un nom (FIDIA) : on ne peut pas y répondre, OVH ajoute « STOP au 36xxx » à la fin. On ne l'écrit pas,
# mais on garde sa place pour compter juste le nombre de SMS. En simulation, on l'écrit pour voir le vrai texte.
MENTION_STOP = "" if SMS_MODE == "ovh" else "STOP au 36180"
PLACE_STOP = " STOP au 36180" if SMS_MODE == "ovh" else ""

# Les caractères qui tiennent dans un SMS « simple » (160 caractères). Un seul autre caractère
# (une émoticône, un « ç » majuscule mal codé…) fait passer le message à 70 caractères par SMS.
GSM7 = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_DOUBLE = set("^{}\\[~]|€")  # comptent pour deux


def morceaux(texte: str) -> int:
    """Combien de SMS ce texte va compter (et coûter)."""
    if all(c in GSM7 or c in GSM7_DOUBLE for c in texte):
        longueur = sum(2 if c in GSM7_DOUBLE else 1 for c in texte)
        return 1 if longueur <= 160 else -(-longueur // 153)
    return 1 if len(texte) <= 70 else -(-len(texte) // 67)


def avec_place_stop(texte: str) -> str:
    """Le texte, plus la mention STOP qu'OVH ajoutera s'il doit l'ajouter (pour compter juste)."""
    return texte if texte.endswith(MENTION_STOP_COURT) else texte + PLACE_STOP


def sans_accents_rares(texte: str) -> str:
    """Remplace les quelques lettres françaises qui feraient passer le SMS à 70 caractères."""
    remplacer = {"ç": "c", "ê": "e", "ë": "e", "î": "i", "ï": "i", "ô": "o", "û": "u", "â": "a",
                 "À": "A", "È": "E", "Ê": "E", "Î": "I", "Ô": "O", "Û": "U", "’": "'", "«": "\"", "»": "\""}
    return "".join(remplacer.get(c, c) for c in texte)


def texte_duree(jours: int) -> str:
    if jours % 365 == 0:
        n, un, plusieurs = jours // 365, "an", "ans"
    elif jours % 30 == 0:
        n, un, plusieurs = jours // 30, "mois", "mois"
    elif jours % 7 == 0:
        n, un, plusieurs = jours // 7, "semaine", "semaines"
    else:
        n, un, plusieurs = jours, "jour", "jours"
    return f"{n} {un if n == 1 else plusieurs}"


def prestation_ecrite(commerce: Commerce, prestation: str) -> str:
    """Ce qu'on ose écrire dans un SMS. En dermopigmentation, jamais la prestation : quelqu'un d'autre peut le lire."""
    return "" if commerce.metier in METIERS_DISCRETS else prestation


def texte_relance(commerce_nom: str, prenom: str, prestation: str, jours: int) -> str:
    """Le SMS de relance. Il part d'un numéro court : il commence donc par le nom du commerce."""
    quoi = f"votre {prestation.lower()}" if prestation else "votre dernière visite"
    texte = (f"{commerce_nom} : Bonjour {prenom}, cela fait {texte_duree(jours)} depuis {quoi}. "
             f"Un créneau cette semaine ? Répondez OUI. {MENTION_STOP_COURT}")
    return sans_accents_rares(texte)


def lien_carte(commerce: Commerce, client: Client) -> str:
    return f"{URL_PUBLIQUE or 'http://127.0.0.1:8000'}/c/{commerce.code_public}?j={client.jeton}"


def texte_accueil(commerce_nom: str, prenom: str, lien: str | None) -> str:
    if not lien:  # sans nom d'expéditeur validé, le SMS part du numéro court, qui n'accepte pas les liens
        return sans_accents_rares(
            f"Bonjour {prenom}, c'était un plaisir de vous accueillir chez {commerce_nom}. "
            f"Au plaisir de vous revoir ! {MENTION_STOP_COURT}"
        )
    return sans_accents_rares(
        f"Bonjour {prenom}, c'était un plaisir de vous accueillir chez {commerce_nom}. "
        f"Votre carte de fidélité vous attend ici : {lien} {MENTION_STOP}".strip()
    )


def accueil_sans_lien() -> bool:
    """Vrai tant qu'on envoie pour de vrai sans nom d'expéditeur validé chez OVH (OVH_EXPEDITEUR vide)."""
    return SMS_MODE == "ovh" and not config.OVH_EXPEDITEUR


# ---------- Quand peut-on envoyer ----------

def heure_paris(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo("UTC"))
    return moment.astimezone(PARIS)


def jours_fermes(commerce: Commerce) -> set[int]:
    return {int(x) for x in (commerce.jours_fermes or "").split(",") if x.strip().isdigit()}


def raison_sans_sms(commerce: Commerce, jour: date) -> str | None:
    """Pourquoi rien ne part ce jour-là (None : on peut envoyer). Dimanche, jour férié, ou commerce fermé."""
    nom_ferie = ferie(jour)
    if nom_ferie:
        return nom_ferie
    if jour.weekday() == 6:
        return "Dimanche"
    if jour.weekday() in jours_fermes(commerce):
        return "Fermé"
    for f in commerce.fermetures:
        if f.debut <= jour <= f.fin:
            return "Fermé"
    return None


def ferme_ce_jour(commerce: Commerce, jour: date) -> bool:
    return raison_sans_sms(commerce, jour) is not None


def peut_envoyer(commerce: Commerce, moment: datetime) -> bool:
    """Hors dimanches, jours fériés et fermetures du commerce, entre l'heure du commerçant et 20 h (Paris)."""
    ici = heure_paris(moment)
    return not ferme_ce_jour(commerce, ici.date()) and (commerce.sms_heure or 10) <= ici.hour < HEURE_FIN


UTC = ZoneInfo("UTC")


def en_utc(moment: datetime) -> datetime:
    return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(UTC)


def debut_du_mois(moment: datetime, db: Session) -> datetime:
    """Le 1er du mois à minuit (Paris), dans la forme que la base sait comparer."""
    ici = heure_paris(moment)
    debut = datetime.combine(ici.date().replace(day=1), time(0), PARIS).astimezone(UTC)
    return debut.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else debut


def sms_du_mois(commerce: Commerce, db: Session, moment: datetime) -> int:
    """SMS comptés ce mois-ci (envoyés ou simulés ; pas ceux bloqués par le quota ou en échec)."""
    debut = debut_du_mois(moment, db)
    total = db.scalar(select(func.coalesce(func.sum(Sms.morceaux), 0)).where(
        Sms.commerce_id == commerce.id, Sms.le >= debut, Sms.statut.in_(("simule", "envoye")),
    ))
    return int(total or 0)


# ---------- Qui relancer ----------

# Les anciens clients importés : au plus 5 relances par jour. Sinon, 200 anciens clients recevraient leur SMS
# le même matin : le commerçant ne pourrait pas tous les recevoir, et son mois de SMS serait vidé.
REPRISES_PAR_JOUR = 5
ACCUEIL_AVANT_REPRISE = timedelta(days=7)  # pas de relance juste après le petit mot d'accueil


def cle_relance(l: dict) -> str:
    return f"{'reprise' if l['_reprise'] else 'relance'}:{l['id']}:{l['derniere_visite']}"


def jour_reprise(l: dict) -> date:
    """Le premier jour où un ancien client importé peut être relancé."""
    prevu = date.fromisoformat(l["prochain_sms"])
    if l["_accueil_le"] is None:
        return prevu
    return max(prevu, heure_paris(l["_accueil_le"] + ACCUEIL_AVANT_REPRISE).date())


def reprises_du_jour(commerce: Commerce, db: Session, moment: datetime) -> int:
    """Combien de places il reste aujourd'hui pour les anciens clients importés."""
    minuit = en_utc(datetime.combine(heure_paris(moment).date(), time(0), PARIS))
    if db.bind.dialect.name == "sqlite":
        minuit = minuit.replace(tzinfo=None)
    parties = db.scalar(select(func.count(Sms.id)).where(
        Sms.commerce_id == commerce.id, Sms.cle.like("reprise:%"), Sms.le >= minuit)) or 0
    return max(0, REPRISES_PAR_JOUR - parties)


def a_relancer(commerce: Commerce, db: Session, jour: date, moment: datetime | None = None) -> list[dict]:
    """Les clients dont le SMS est dû aujourd'hui (ou en retard), avec leur accord, pas encore relancés
    pour leur dernière visite."""
    from .routers.clientes import lignes  # import tardif : évite une boucle entre modules

    deja = set(db.scalars(select(Sms.cle).where(Sms.commerce_id == commerce.id, Sms.cle.is_not(None))))
    resultat = []
    grille = None
    if commerce.agenda_actif:  # la relance propose 3 heures libres de l'agenda
        from .creneaux import Grille, preparer
        moment = moment or maintenant()
        grille = Grille(commerce, db, moment)
    dues = []
    reprises = []
    for l in lignes(commerce, db):
        if not l["accord"] or not l["prochain_sms"] or date.fromisoformat(l["prochain_sms"]) > jour or cle_relance(l) in deja:
            continue
        if l["_reprise"]:
            if jour_reprise(l) <= jour:
                reprises.append(l)
        else:
            dues.append(l)
    # Les plus récents d'abord : ce sont eux qui ont le plus de chances de revenir.
    reprises.sort(key=lambda l: (l["prochain_sms"], l["id"]), reverse=True)
    if reprises:
        dues += reprises[:reprises_du_jour(commerce, db, moment or maintenant())]
    for l in dues:
        cle = cle_relance(l)
        jours = (date.fromisoformat(l["prochain_sms"]) - date.fromisoformat(l["derniere_visite"])).days
        resultat.append({
            "client_id": l["id"], "prenom": l["prenom"], "telephone": l["_tel"], "cle": cle,
            "prestation": l["derniere_prestation"], "prevu_le": l["prochain_sms"],
            "texte": texte_relance(commerce.nom, l["prenom"], prestation_ecrite(commerce, l["derniere_prestation"]), max(1, jours)),
        })
        if grille:
            heures, duree = grille.proposer(l["id"], l["derniere_prestation"], moment)
            if heures:  # agenda plein pour un mois : on garde « Répondez OUI »
                resultat[-1].update(heures=heures, duree=duree, **preparer(commerce.nom, l["prenom"], heures, moment))
    return resultat


def accueils_a_envoyer(commerce: Commerce, db: Session) -> list[dict]:
    """Les clients importés dont le commerçant a demandé le message d'accueil, pas encore envoyé."""
    clients = db.scalars(select(Client).where(
        Client.commerce_id == commerce.id, Client.accueil_le.is_not(None),
        Client.accueil_envoye_le.is_(None), Client.stop.is_(False),
    ).order_by(Client.id)).all()
    return [{
        "client_id": c.id, "prenom": c.prenom, "telephone": c.telephone, "cle": f"accueil:{c.id}",
        "prestation": "",
        "expediteur": "court" if accueil_sans_lien() else "nom",
        "texte": texte_accueil(commerce.nom, c.prenom, None if accueil_sans_lien() else lien_carte(commerce, c)),
    } for c in clients]


# ---------- Envoyer ----------

NUMERO_REFUSE = "Numéro refusé"      # ce numéro ne marche pas : inutile d'insister
INCERTAIN = "Réponse non reçue"      # peut-être parti, peut-être pas : on ne renvoie pas
ECHECS_MAX = 3                       # un numéro refusé 3 fois en 30 jours : on arrête
ATTENTE_APRES_ECHEC = timedelta(hours=1)


class Envoyeur:
    """Ce qui envoie vraiment. En simulation, rien ne part."""

    mode = "simulation"

    def envoyer(self, telephone: str, texte: str, expediteur: str, nom_commerce: str) -> tuple[bool, str]:
        return True, ""


def envoyeur_du_moment() -> Envoyeur:
    if SMS_MODE == "ovh":
        from .ovh import EnvoyeurOvh
        return EnvoyeurOvh()
    return Envoyeur()


def tournee_commerce(commerce: Commerce, db: Session, moment: datetime | None = None,
                     envoyeur: Envoyeur | None = None, forcer: bool = False) -> dict:
    """Envoie ce qui doit partir maintenant pour ce commerce. « forcer » ignore l'heure (bouton de test)."""
    moment = en_utc(moment or maintenant())
    bilan = {"envoyes": 0, "quota": 0, "echecs": 0, "hors_horaires": False}
    if not forcer and not peut_envoyer(commerce, moment):
        bilan["hors_horaires"] = True
        return bilan

    utilises = sms_du_mois(commerce, db, moment)
    a_faire = [("accueil", x["expediteur"], x) for x in accueils_a_envoyer(commerce, db)] + \
              [("relance", x.get("expediteur", "court"), x) for x in a_relancer(commerce, db, heure_paris(moment).date(), moment)]
    if a_faire and envoyeur is None:
        envoyeur = envoyeur_du_moment()  # on ne contacte le fournisseur que s'il y a quelque chose à envoyer
    recents = echecs_recents(commerce, db, moment)
    rates_de_suite = 0
    for sorte, expediteur, x in a_faire:
        essais, dernier = recents.get((x["client_id"], sorte), (0, None))
        if essais >= ECHECS_MAX or (dernier and moment - dernier < ATTENTE_APRES_ECHEC):
            continue  # déjà raté : on n'insiste pas à chaque passage
        n = morceaux(avec_place_stop(x["texte"]))
        if utilises + n > SMS_QUOTA_MOIS:
            # Pas de clé : il repartira à la prochaine tournée s'il y a de nouveau des SMS.
            deja_note = db.scalar(select(Sms.id).where(
                Sms.commerce_id == commerce.id, Sms.client_id == x["client_id"], Sms.sorte == sorte,
                Sms.statut == "quota", Sms.le >= debut_du_mois(moment, db)))
            if not deja_note:
                db.add(Sms(commerce_id=commerce.id, client_id=x["client_id"], sorte=sorte, texte=x["texte"],
                           expediteur=expediteur, telephone=x["telephone"], morceaux=n, statut="quota",
                           prestation=x["prestation"], le=moment))
            bilan["quota"] += 1
            continue
        # Il a pu dire STOP, ou être supprimé, pendant qu'on écrivait aux autres.
        if db.scalar(select(Client.stop).where(Client.id == x["client_id"])) is not False:
            continue
        # D'abord réservé dans la base (la clé est unique), ensuite seulement envoyé : si deux serveurs tournent en
        # même temps (mise en ligne) ou si celui-ci s'arrête au milieu, le client ne reçoit jamais deux fois le SMS.
        sms = Sms(commerce_id=commerce.id, client_id=x["client_id"], sorte=sorte, texte=x["texte"],
                  expediteur=expediteur, telephone=x["telephone"], morceaux=n, statut="encours",
                  cle=x["cle"], prestation=x["prestation"], le=moment)
        # Un essai raté d'avant (panne, plus de crédits) laisse sa place : l'écran ne se remplit pas de doublons.
        db.execute(delete(Sms).where(Sms.commerce_id == commerce.id, Sms.client_id == x["client_id"], Sms.sorte == sorte,
                                     Sms.statut == "echec", Sms.cle.is_(None), Sms.erreur.not_like(NUMERO_REFUSE + "%")))
        db.add(sms)
        try:
            db.commit()
        except IntegrityError:  # une autre tournée s'en occupe
            db.rollback()
            continue
        resultat = envoyeur.envoyer(x["telephone"], x["texte"], expediteur, commerce.nom)
        ok, erreur = resultat[0], resultat[1]
        incertain = not ok and erreur.startswith(INCERTAIN)
        sms.statut = ("simule" if envoyeur.mode == "simulation" else "envoye") if ok else "echec"
        sms.erreur = erreur[:300]
        if not ok and not incertain:
            sms.cle = None  # pas parti, c'est sûr : on pourra réessayer
        if ok or incertain:
            if sorte == "accueil":
                db.get(Client, x["client_id"]).accueil_envoye_le = moment
            if x.get("heures"):
                from .creneaux import noter_proposition
                noter_proposition(db, commerce.id, x["client_id"], sms.id, x["heures"], x["duree"], x["prestation"], moment=moment, code=x["code"])
        db.commit()
        if ok:
            utilises += n
            rates_de_suite = 0
            bilan["envoyes"] += 1
        else:
            bilan["echecs"] += 1
            bilan["erreur"] = erreur[:300]
            if not erreur.startswith(NUMERO_REFUSE):
                rates_de_suite += 1
            if rates_de_suite >= 3:
                break  # OVH est en panne ou il n'y a plus de crédits : les suivants rateraient aussi
    db.commit()
    return bilan


def echecs_recents(commerce: Commerce, db: Session, moment: datetime) -> dict:
    """Par client : combien de fois son SMS a été refusé ces 30 derniers jours, et quand pour la dernière fois.
    Une panne d'OVH ou des crédits vides ne comptent pas comme un essai (ce n'est pas la faute du numéro)."""
    debut = en_utc(moment - timedelta(days=30))
    if db.bind.dialect.name == "sqlite":
        debut = debut.replace(tzinfo=None)
    vus: dict = {}
    for client_id, sorte, le, erreur in db.execute(select(Sms.client_id, Sms.sorte, Sms.le, Sms.erreur).where(
            Sms.commerce_id == commerce.id, Sms.statut == "echec", Sms.le >= debut).order_by(Sms.le)):
        essais, _ = vus.get((client_id, sorte), (0, None))
        vus[(client_id, sorte)] = (essais + (1 if erreur.startswith(NUMERO_REFUSE) else 0), en_utc(le))
    return vus


def terminer_interrompus(db: Session, moment: datetime | None = None) -> int:
    """Le serveur s'est arrêté pendant un envoi : on ne sait pas si le SMS est parti. On le dit, sans le renvoyer."""
    limite = en_utc(moment or maintenant()) - timedelta(minutes=15)
    if db.bind.dialect.name == "sqlite":
        limite = limite.replace(tzinfo=None)
    n = db.execute(update(Sms).where(Sms.statut == "encours", Sms.le < limite).values(
        statut="echec", erreur=INCERTAIN + " : le serveur s'est arrêté pendant l'envoi")).rowcount
    db.commit()
    return n or 0


def tournee(db: Session, moment: datetime | None = None, envoyeur: Envoyeur | None = None) -> dict:
    """La tournée de tous les commerces. Appelée toute seule par le serveur toutes les quelques minutes."""
    moment = moment or maintenant()
    total = {"commerces": 0, "envoyes": 0, "quota": 0, "echecs": 0, "plantes": 0, "erreur": ""}
    terminer_interrompus(db, moment)
    for commerce_id in db.scalars(select(Commerce.id).order_by(Commerce.id)).all():
        try:
            commerce = db.get(Commerce, commerce_id)
            if commerce is None:
                continue
            bilan = tournee_commerce(commerce, db, moment, envoyeur)
        except Exception as exc:  # un commerce qui plante n'empêche jamais les autres de recevoir leurs clients
            db.rollback()
            journal.exception("La tournée a échoué pour le commerce %s", commerce_id)
            total["plantes"] += 1
            total["erreur"] = f"commerce {commerce_id} : {type(exc).__name__}"
            continue
        total["commerces"] += 1
        total["erreur"] = bilan.get("erreur") or total["erreur"]
        for k in ("envoyes", "quota", "echecs"):
            total[k] += bilan[k]
    return total


def prevus_aujourd_hui(commerce: Commerce, db: Session, moment: datetime | None = None) -> list[dict]:
    """Ce qui partira à la prochaine tournée (pour l'écran du commerçant)."""
    moment = moment or maintenant()
    return [dict(x, sorte="accueil") for x in accueils_a_envoyer(commerce, db)] + \
           [dict(x, sorte="relance") for x in a_relancer(commerce, db, heure_paris(moment).date(), moment)]


def prochain_passage(moment: datetime | None = None) -> datetime:
    """Le prochain passage de la tournée. Calé sur l'horloge (15 h 20, 15 h 30…) : on peut donc l'annoncer."""
    pas = (config.SMS_TOURNEE_MINUTES or 10) * 60
    secondes = en_utc(moment or maintenant()).timestamp()
    return datetime.fromtimestamp((secondes // pas + 1) * pas, PARIS)


def heure_de_depart(commerce: Commerce, jour: date, moment: datetime | None = None) -> str:
    """L'heure exacte où partira un SMS prévu ce jour-là (« 15:20 »)."""
    matin = datetime.combine(jour, time(commerce.sms_heure or 10), PARIS)
    return max(matin, prochain_passage(moment)).strftime("%H:%M") if heure_paris(moment or maintenant()).date() == jour \
        else matin.strftime("%H:%M")


def prochaine_tournee(commerce: Commerce, moment: datetime | None = None) -> datetime:
    """Le prochain moment où des SMS peuvent partir pour ce commerce."""
    ici = heure_paris(moment or maintenant())
    for decalage in range(0, 400):  # assez pour passer de longues vacances
        jour = ici.date() + timedelta(days=decalage)
        debut = datetime.combine(jour, time(commerce.sms_heure or 10), PARIS)
        fin = datetime.combine(jour, time(HEURE_FIN), PARIS)
        if ferme_ce_jour(commerce, jour):
            continue
        if prochain_passage(ici) < fin:  # après le dernier passage de la journée : le lendemain
            return max(debut, ici)
    return ici


def jour_d_envoi(prevu: date | None, commerce: Commerce, moment: datetime | None = None) -> date:
    """Le jour où un SMS prévu partira vraiment : pas avant la prochaine tournée, jamais un dimanche ni un jour férié."""
    premier = prochaine_tournee(commerce, moment).date()
    jour = max(prevu or premier, premier)
    for _ in range(400):
        if not ferme_ce_jour(commerce, jour):
            break
        jour += timedelta(days=1)
    return jour


def etaler(reprises: list[dict], commerce: Commerce, db: Session, moment: datetime) -> dict[int, date]:
    """Le jour de départ de chaque ancien client importé, 5 par jour au plus, comme le fera la tournée."""
    departs: dict[int, date] = {}
    if not reprises:
        return departs
    attente = sorted(reprises, key=jour_reprise)
    prets: list[tuple[int, int]] = []  # le plus récent sort en premier
    jour = jour_d_envoi(None, commerce, moment)
    places = reprises_du_jour(commerce, db, moment) if jour == heure_paris(moment).date() else REPRISES_PAR_JOUR
    i = 0
    while i < len(attente) or prets:
        if not prets and jour_reprise(attente[i]) > jour:
            suivant = jour_d_envoi(jour_reprise(attente[i]), commerce, moment)
            if suivant == jour:
                break
            jour, places = suivant, REPRISES_PAR_JOUR
        while i < len(attente) and jour_reprise(attente[i]) <= jour:
            heapq.heappush(prets, (-date.fromisoformat(attente[i]["prochain_sms"]).toordinal(), -attente[i]["id"]))
            i += 1
        for _ in range(min(places, len(prets))):
            departs[-heapq.heappop(prets)[1]] = jour
        jour, places = jour_d_envoi(jour + timedelta(days=1), commerce, moment), REPRISES_PAR_JOUR
    return departs


def prevus_par_jour(commerce: Commerce, db: Session, moment: datetime | None = None) -> dict[date, list[dict]]:
    """Tous les SMS prévus (une relance par client au plus, plus les messages d'accueil), rangés par jour d'envoi."""
    from .routers.clientes import lignes

    moment = moment or maintenant()
    deja = set(db.scalars(select(Sms.cle).where(Sms.commerce_id == commerce.id, Sms.cle.is_not(None))))
    jours: dict[date, list[dict]] = {}
    for x in accueils_a_envoyer(commerce, db):
        jours.setdefault(jour_d_envoi(None, commerce, moment), []).append(dict(x, sorte="accueil"))
    attendus = [l for l in lignes(commerce, db) if l["accord"] and l["prochain_sms"] and cle_relance(l) not in deja]
    departs = etaler([l for l in attendus if l["_reprise"]], commerce, db, moment)
    for l in attendus:
        prevu = date.fromisoformat(l["prochain_sms"])
        jours_rythme = (prevu - date.fromisoformat(l["derniere_visite"])).days
        jours.setdefault(departs.get(l["id"]) or jour_d_envoi(prevu, commerce, moment), []).append({
            "sorte": "relance", "client_id": l["id"], "prenom": l["prenom"], "telephone": l["_tel"],
            "prestation": l["derniere_prestation"],
            "texte": texte_relance(commerce.nom, l["prenom"], prestation_ecrite(commerce, l["derniere_prestation"]), max(1, jours_rythme)),
        })
    return jours
