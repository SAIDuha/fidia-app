"""Les chiffres du Comptoir : ce que Fidia a rapporté au commerçant.

La règle, la même partout : un client compte comme « revenu grâce à Fidia » quand il revient
(un scan de l'affiche) dans les 30 jours après un SMS de relance. Chaque SMS compte au plus un retour :
la première visite qui suit. L'argent ramené, c'est le prix de la prestation de cette visite.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import sms as moteur
from .config import SMS_QUOTA_MOIS
from .models import Client, Commerce, Prestation, Reponse, Sms, Visite, maintenant
from .routers.clientes import en_paris

JOURS_POUR_COMPTER = 30
ABONNEMENT_CENTIMES = 4900
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS_COURTS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


@dataclass
class Retour:
    visite: Visite
    sms: Sms
    jour: date
    centimes: int


def debut_periode(periode: str, jour: date) -> date:
    if periode == "semaine":
        return jour - timedelta(days=jour.weekday())
    if periode == "annee":
        return jour.replace(month=1, day=1)
    return jour.replace(day=1)


def periode_precedente(periode: str, debut: date) -> date:
    if periode == "semaine":
        return debut - timedelta(days=7)
    if periode == "annee":
        return debut.replace(year=debut.year - 1)
    return (debut - timedelta(days=1)).replace(day=1)


def fin_periode(periode: str, debut: date) -> date:
    """Le dernier jour de la période."""
    if periode == "semaine":
        return debut + timedelta(days=6)
    if periode == "annee":
        return debut.replace(month=12, day=31)
    suivant = (debut.replace(day=28) + timedelta(days=4)).replace(day=1)
    return suivant - timedelta(days=1)


def en_base(moment: datetime, db: Session) -> datetime:
    return moment.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else moment


def minuit(jour: date) -> datetime:
    return datetime.combine(jour, time(0), moteur.PARIS).astimezone(moteur.UTC)


def euros(centimes: int) -> int:
    return round(centimes / 100)


def tableau(commerce: Commerce, db: Session, periode: str = "mois", moment: datetime | None = None) -> dict:
    moment = moment or maintenant()
    aujourd_hui = moteur.heure_paris(moment).date()
    if periode not in ("semaine", "mois", "annee"):
        periode = "mois"
    debut = debut_periode(periode, aujourd_hui)
    fin = fin_periode(periode, debut)
    avant = periode_precedente(periode, debut)
    # On charge tout ce qui peut compter, depuis le début de la période précédente (moins 30 jours).
    depuis = en_base(minuit(avant - timedelta(days=JOURS_POUR_COMPTER)), db)

    prix = {p.id: p.prix_centimes or 0 for p in commerce.prestations}
    prix_par_nom = {p.nom: p.prix_centimes or 0 for p in commerce.prestations}
    clients = {c.id: c for c in db.scalars(select(Client).where(Client.commerce_id == commerce.id))}
    relances = db.scalars(select(Sms).where(
        Sms.commerce_id == commerce.id, Sms.sorte == "relance", Sms.statut.in_(("simule", "envoye")),
        Sms.le >= depuis).order_by(Sms.le)).all()
    visites = db.scalars(select(Visite).where(Visite.commerce_id == commerce.id, Visite.le >= depuis)
                         .order_by(Visite.le)).all()

    # Les retours : la première visite dans les 30 jours après chaque relance.
    visites_par_client: dict[int, list[Visite]] = {}
    for v in visites:
        visites_par_client.setdefault(v.client_id, []).append(v)
    retours: list[Retour] = []
    retour_de_sms: dict[int, Retour] = {}
    deja_compte: set[int] = set()
    for s in relances:
        limite = s.le + timedelta(days=JOURS_POUR_COMPTER)
        for v in visites_par_client.get(s.client_id or -1, []):
            if v.le > s.le and v.le <= limite and v.id not in deja_compte:
                centimes = prix.get(v.prestation_id or -1, prix_par_nom.get(v.prestation_nom, 0))
                r = Retour(v, s, en_paris(v.le).date(), centimes)
                retours.append(r)
                retour_de_sms[s.id] = r
                deja_compte.add(v.id)
                break
            if v.le > limite:
                break

    def dans(jour: date, de: date, a: date) -> bool:
        return de <= jour <= a

    # La période actuelle et la même durée de la période précédente, jour par jour (ou mois par mois sur l'année).
    if periode == "annee":
        points = [(debut.replace(month=m), MOIS_COURTS[m - 1]) for m in range(1, 13)]
        cle = lambda j: j.month  # noqa: E731
    else:
        nb = (fin - debut).days + 1
        points = [(debut + timedelta(days=i), None) for i in range(nb)]
        cle = lambda j: (j - debut).days if dans(j, debut, fin) else (j - avant).days  # noqa: E731
    gains_actuels: dict[int, int] = {}
    gains_avant: dict[int, int] = {}
    fin_avant = debut - timedelta(days=1)
    for r in retours:
        if dans(r.jour, debut, fin):
            gains_actuels[cle(r.jour)] = gains_actuels.get(cle(r.jour), 0) + r.centimes
        elif dans(r.jour, avant, fin_avant):
            k = r.jour.month if periode == "annee" else (r.jour - avant).days
            gains_avant[k] = gains_avant.get(k, 0) + r.centimes
    courbe, cumul, cumul_avant = [], 0, 0
    jour_index_aujourdhui = None
    for i, (jour, etiquette) in enumerate(points):
        k = jour.month if periode == "annee" else i
        cumul_avant += gains_avant.get(k, 0)
        passe = (jour.month <= aujourd_hui.month) if periode == "annee" else jour <= aujourd_hui
        if passe:
            cumul += gains_actuels.get(k, 0)
            jour_index_aujourdhui = i
        if periode == "annee":
            etiquette = MOIS_COURTS[jour.month - 1]
        elif periode == "semaine":
            etiquette = f"{JOURS_COURTS[jour.weekday()]} {jour.day}"
        else:
            etiquette = f"{jour.day} {MOIS_COURTS[jour.month - 1]}"
        courbe.append({"etiquette": etiquette, "euros": euros(cumul) if passe else None, "avant": euros(cumul_avant)})
    gain = sum(r.centimes for r in retours if dans(r.jour, debut, aujourd_hui))
    i_auj = jour_index_aujourdhui if jour_index_aujourdhui is not None else 0
    gain_avant_meme_jour = courbe[i_auj]["avant"] * 100 if courbe else 0

    # Les relancés de la période et ce qu'ils sont devenus.
    relances_periode = [s for s in relances if dans(en_paris(s.le).date(), debut, aujourd_hui)]
    par_client: dict[int, Sms] = {}
    for s in relances_periode:
        if s.client_id:
            par_client[s.client_id] = s  # la plus récente
    revenus_liste, pas_encore = [], []
    for cid, s in sorted(par_client.items(), key=lambda x: x[1].le, reverse=True):
        nom = clients[cid].prenom if cid in clients else "Client supprimé"
        r = next((retour_de_sms[x.id] for x in relances_periode if x.client_id == cid and x.id in retour_de_sms), None)
        if r:
            revenus_liste.append({"prenom": nom, "jour": r.jour.isoformat(), "prestation": r.visite.prestation_nom or "Autre",
                                  "euros": euros(r.centimes)})
        else:
            expire = en_paris(s.le).date() + timedelta(days=JOURS_POUR_COMPTER) < aujourd_hui
            pas_encore.append({"prenom": nom, "relance_le": en_paris(s.le).date().isoformat(), "expire": expire})
    revenus_liste.sort(key=lambda x: x["jour"], reverse=True)
    relances_nb = len(par_client)

    # Par prestation : relances, retours, argent.
    stats_presta: dict[str, dict] = {p.nom: {"nom": p.nom, "prix": euros(p.prix_centimes or 0), "relances": 0,
                                             "retours": 0, "centimes": 0} for p in commerce.prestations}
    for s in par_client.values():
        nom = s.prestation or "Autre"
        stats_presta.setdefault(nom, {"nom": nom, "prix": 0, "relances": 0, "retours": 0, "centimes": 0})
        stats_presta[nom]["relances"] += 1
    for r in retours:
        if dans(r.jour, debut, aujourd_hui):
            nom = r.visite.prestation_nom or "Autre"
            stats_presta.setdefault(nom, {"nom": nom, "prix": euros(r.centimes), "relances": 0, "retours": 0, "centimes": 0})
            stats_presta[nom]["retours"] += 1
            stats_presta[nom]["centimes"] += r.centimes
    prestations = sorted(stats_presta.values(), key=lambda x: (-x["centimes"], -x["retours"], x["nom"]))
    for p in prestations:
        p["euros"] = euros(p.pop("centimes"))
        p["taux"] = round(100 * min(p["retours"], p["relances"]) / p["relances"]) if p["relances"] else None

    # Les OUI de la période.
    reponses = db.scalars(select(Reponse).where(
        Reponse.commerce_id == commerce.id, Reponse.recue_le >= en_base(minuit(debut), db))).all()
    oui = {r.client_id for r in reponses if r.sorte == "oui" and r.client_id}

    # À traiter : les réponses qui attendent la gérante (les OUI d'abord).
    attente = db.scalars(select(Reponse).where(
        Reponse.commerce_id == commerce.id, Reponse.sorte != "stop", Reponse.traitee_le.is_(None))
        .order_by(Reponse.recue_le.desc())).all()
    attente = sorted(attente, key=lambda r: r.sorte != "oui")
    sms_de = {s.id: s for s in db.scalars(select(Sms).where(Sms.id.in_(list({r.sms_id for r in attente if r.sms_id}))))} \
        if attente else {}
    a_traiter = [{
        "id": r.id, "prenom": clients[r.client_id].prenom if r.client_id in clients else "Client supprimé",
        "telephone": en_lisible(r.telephone), "texte": r.texte, "sorte": r.sorte,
        "recue_le": en_paris(r.recue_le).isoformat(timespec="minutes"),
        "sms": sms_de[r.sms_id].texte if r.sms_id in sms_de else "",
    } for r in attente[:30]]

    # Aujourd'hui : passages, retours, réponses, SMS, du plus récent au plus ancien.
    de_jour = en_base(minuit(aujourd_hui), db)
    visites_jour = [v for v in visites if v.le >= de_jour]
    retours_jour = {r.visite.id: r for r in retours if r.jour == aujourd_hui}
    premieres = {cid for cid, liste in visites_par_client.items() if liste and liste[0].le >= de_jour
                 and cid in clients and en_paris(clients[cid].cree_le).date() == aujourd_hui}
    evenements = []
    for v in visites_jour:
        nom = clients[v.client_id].prenom if v.client_id in clients else "Client"
        if v.id in retours_jour:
            evenements.append({"heure": v.le, "sorte": "retour", "prenom": nom,
                               "texte": f"retour grâce à Fidia · {v.prestation_nom or 'Autre'}",
                               "euros": euros(retours_jour[v.id].centimes)})
        else:
            quoi = "premier passage" if v.client_id in premieres and visites_par_client[v.client_id][0].id == v.id else "passage"
            evenements.append({"heure": v.le, "sorte": "passage", "prenom": nom,
                               "texte": f"{quoi} · {v.prestation_nom or 'Autre'}", "euros": None})
    for r in reponses:
        if r.recue_le >= de_jour:
            nom = clients[r.client_id].prenom if r.client_id in clients else "Client"
            evenements.append({"heure": r.recue_le, "sorte": "stop" if r.sorte == "stop" else "reponse", "prenom": nom,
                               "texte": f"a répondu « {r.texte[:60]} »", "euros": None})
    sms_jour = db.scalars(select(Sms).where(Sms.commerce_id == commerce.id, Sms.le >= de_jour,
                                            Sms.statut.in_(("simule", "envoye")))).all()
    paquets: dict[tuple[str, str], list[Sms]] = {}
    for s in sms_jour:
        paquets.setdefault((s.sorte, en_paris(s.le).strftime("%H:%M")), []).append(s)
    for (sorte, _), liste in paquets.items():
        noms = [clients[s.client_id].prenom for s in liste if s.client_id in clients]
        quoi = {"relance": "a relancé", "confirme": "a confirmé le rendez-vous de", "creneaux": "a proposé d'autres heures à",
                "rappel": "a prévenu que vous rappelez"}.get(sorte, "a envoyé le message d'accueil à")
        evenements.append({"heure": liste[0].le, "sorte": "sms", "prenom": "Fidia",
                           "texte": f"{quoi} {len(liste)} client{'s' if len(liste) > 1 else ''} : " + ", ".join(noms[:8])
                           + (f" et {len(noms) - 8} autres" if len(noms) > 8 else ""), "euros": None})
    evenements.sort(key=lambda e: e["heure"], reverse=True)
    for e in evenements:
        e["heure"] = en_paris(e["heure"]).strftime("%H:%M")

    # Les 7 prochains jours.
    prevus = moteur.prevus_par_jour(commerce, db, moment)
    semaine = []
    for i in range(1, 8):
        jour = aujourd_hui + timedelta(days=i)
        liste = prevus.get(jour, [])
        semaine.append({"date": jour.isoformat(), "jour": JOURS_COURTS[jour.weekday()], "ferme": moteur.ferme_ce_jour(commerce, jour),
                        "ferie": moteur.raison_sans_sms(commerce, jour),
                        "prenoms": [x["prenom"] for x in liste]})

    # Les SMS du mois.
    mois_debut = en_base(minuit(aujourd_hui.replace(day=1)), db)
    sms_mois = db.scalars(select(Sms).where(Sms.commerce_id == commerce.id, Sms.le >= mois_debut)).all()
    comptes = {"relances": 0, "accueils": 0, "bloques": 0}
    for s in sms_mois:
        if s.statut == "quota":
            comptes["bloques"] += 1
        elif s.statut in ("simule", "envoye"):
            comptes["accueils" if s.sorte == "accueil" else "relances"] += s.morceaux
    utilises = comptes["relances"] + comptes["accueils"]
    jours_mois = (fin_periode("mois", aujourd_hui.replace(day=1)) - aujourd_hui.replace(day=1)).days + 1
    projection = round(utilises / aujourd_hui.day * jours_mois) if utilises else 0

    return {
        "periode": periode,
        "titre_periode": {"semaine": "cette semaine", "annee": f"en {aujourd_hui.year}",
                          "mois": f"en {MOIS[aujourd_hui.month - 1]}"}[periode],
        "periode_avant": {"semaine": "la semaine dernière", "annee": f"{aujourd_hui.year - 1}",
                          "mois": MOIS[avant.month - 1]}[periode],
        "aujourd_hui": aujourd_hui.isoformat(),
        "jours_pour_compter": JOURS_POUR_COMPTER,
        "abonnement": euros(ABONNEMENT_CENTIMES),
        "gain": euros(gain),
        "gain_avant": euros(gain_avant_meme_jour),
        "fois_abonnement": round(gain / ABONNEMENT_CENTIMES, 1) if gain else 0,
        "courbe": courbe,
        "index_aujourdhui": i_auj,
        "relances": relances_nb,
        "oui": len(oui),
        "revenus": len(revenus_liste),
        "taux": round(100 * len(revenus_liste) / relances_nb) if relances_nb else None,
        "revenus_liste": revenus_liste,
        "pas_encore": pas_encore,
        "retours": [{"jour": r.jour.isoformat(), "prenom": clients[r.visite.client_id].prenom
                     if r.visite.client_id in clients else "Client supprimé",
                     "prestation": r.visite.prestation_nom or "Autre", "euros": euros(r.centimes),
                     "sms_le": en_paris(r.sms.le).date().isoformat()}
                    for r in sorted(retours, key=lambda r: r.visite.le, reverse=True) if dans(r.jour, debut, aujourd_hui)],
        "prestations": prestations,
        "a_traiter": {"total": len(attente), "liste": a_traiter},
        "jour": {
            "passages": len(visites_jour), "grace_a_fidia": len(retours_jour),
            "sms": sum(1 for s in sms_jour if s.sorte == "relance"),
            "evenements": evenements[:60],
        },
        "semaine": semaine,
        "sms": {"utilises": utilises, "quota": SMS_QUOTA_MOIS, "projection": projection, **comptes},
        # Avis Google : les clients qui ont ouvert le lien depuis leur carte.
        "avis": {
            "actif": bool(commerce.avis_actif and (commerce.lien_avis_google or "").startswith("https://")),
            "periode": db.scalar(select(func.count(Client.id)).where(
                Client.commerce_id == commerce.id, Client.avis_clique_le >= en_base(minuit(debut), db))) or 0,
            "total": db.scalar(select(func.count(Client.id)).where(
                Client.commerce_id == commerce.id, Client.avis_clique_le.is_not(None))) or 0,
        },
        "demarrage": {
            "clients": len(clients),
            "prestations": len(commerce.prestations),
            "visites": db.scalar(select(Visite.id).where(Visite.commerce_id == commerce.id).limit(1)) is not None,
        },
    }


def en_lisible(numero: str) -> str:
    from .routers.clientes import telephone_lisible
    return telephone_lisible(numero)
