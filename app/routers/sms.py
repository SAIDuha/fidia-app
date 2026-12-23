"""L'écran Messages du commerçant : ce qui part aujourd'hui, le journal des SMS, le compteur du mois."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import sms as moteur
from ..config import SMS_MODE, SMS_QUOTA_MOIS
from ..db import get_db
from ..models import Client, Commerce, Proposition, Sms
from ..security import commerce_connecte
from .clientes import en_paris, telephone_lisible

router = APIRouter(prefix="/api/sms", tags=["SMS"])


def ligne_journal(s: Sms, prenoms: dict[int, str]) -> dict:
    return {
        "id": s.id,
        "le": en_paris(s.le).isoformat(timespec="minutes"),
        "sorte": s.sorte,
        "prenom": prenoms.get(s.client_id, ""),
        "client_id": s.client_id,
        "telephone": telephone_lisible(s.telephone),
        "texte": s.texte,
        "statut": s.statut,
        "morceaux": s.morceaux,
        "erreur": s.erreur,
    }


@router.get("")
def vue_sms(
    page: int = Query(0, ge=0), par: int = Query(8, ge=1, le=100),
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    prevus = moteur.prevus_aujourd_hui(commerce, db)
    total_journal = db.scalar(select(func.count(Sms.id)).where(Sms.commerce_id == commerce.id)) or 0
    journal = db.scalars(select(Sms).where(Sms.commerce_id == commerce.id)
                         .order_by(Sms.le.desc(), Sms.id.desc()).offset(page * par).limit(par)).all()
    ids = {s.client_id for s in journal if s.client_id}
    prenoms = dict(db.execute(select(Client.id, Client.prenom).where(Client.id.in_(ids))).all()) if ids else {}
    return {
        "mode": SMS_MODE,
        "quota": SMS_QUOTA_MOIS,
        "utilises": moteur.sms_du_mois(commerce, db, moteur.maintenant()),
        "heure": commerce.sms_heure or 10,
        "prochaine": moteur.prochaine_tournee(commerce).isoformat(timespec="minutes"),
        "prevus": {
            "total": len(prevus),
            "sms": sum(moteur.morceaux(moteur.avec_place_stop(x["texte"])) for x in prevus),
            "liste": [{"sorte": x["sorte"], "prenom": x["prenom"], "client_id": x["client_id"],
                       "texte": x["texte"], "morceaux": moteur.morceaux(moteur.avec_place_stop(x["texte"]))} for x in prevus[:50]],
        },
        "journal": {
            "total": total_journal, "page": page, "pages": max(1, -(-total_journal // par)),
            "sms": [ligne_journal(s, prenoms) for s in journal],
        },
    }


ETATS = {"simule": "Simulé", "envoye": "Envoyé", "echec": "Pas parti", "encours": "En cours", "quota": "Bloqué : plus de SMS"}
SEMAINES_EN_AVANCE = 52


def lundi(jour: date) -> date:
    return jour - timedelta(days=jour.weekday())


@router.get("/semaine")
def semaine(
    debut: date | None = None,
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    """Les SMS d'une semaine, du lundi au samedi : partis (journal) les jours passés, prévus les jours à venir.
    Aujourd'hui montre les deux. On ne peut pas remonter avant l'inscription, ni aller à plus d'un an."""
    moment = moteur.maintenant()
    aujourd_hui = moteur.heure_paris(moment).date()
    cette_semaine = lundi(aujourd_hui)
    depuis = lundi(en_paris(commerce.cree_le).date()) if commerce.cree_le else cette_semaine
    jusqu_a = cette_semaine + timedelta(weeks=SEMAINES_EN_AVANCE)
    debut = min(max(lundi(debut or aujourd_hui), depuis), jusqu_a)
    fin = debut + timedelta(days=6)

    # Les SMS déjà notés cette semaine-là.
    de = datetime.combine(debut, time(0), moteur.PARIS).astimezone(moteur.UTC)
    a = datetime.combine(fin, time(0), moteur.PARIS).astimezone(moteur.UTC)
    if db.bind.dialect.name == "sqlite":
        de, a = de.replace(tzinfo=None), a.replace(tzinfo=None)
    notes = db.scalars(select(Sms).where(Sms.commerce_id == commerce.id, Sms.le >= de, Sms.le < a)
                       .order_by(Sms.le, Sms.id)).all()
    ids = {s.client_id for s in notes if s.client_id}
    prenoms = dict(db.execute(select(Client.id, Client.prenom).where(Client.id.in_(ids))).all()) if ids else {}
    # La page où le client choisit son heure, pour les relances déjà parties.
    pages = {i: f"/r/{c}" for i, c in db.execute(select(Proposition.sms_id, Proposition.code).where(
        Proposition.sms_id.in_([s.id for s in notes]), Proposition.code.is_not(None)))} if notes else {}
    partis: dict[date, list[dict]] = {}
    for s in notes:
        ici = en_paris(s.le)
        partis.setdefault(ici.date(), []).append({
            "id": s.id, "client_id": s.client_id, "prenom": prenoms.get(s.client_id, "Client supprimé"),
            "sorte": s.sorte, "prestation": s.prestation, "heure": ici.strftime("%H:%M"),
            "texte": s.texte, "telephone": telephone_lisible(s.telephone), "morceaux": s.morceaux,
            "etat": ETATS.get(s.statut, s.statut), "statut": s.statut, "page": pages.get(s.id),
        })

    prevus = moteur.prevus_par_jour(commerce, db, moment) if fin >= aujourd_hui else {}
    heure = commerce.sms_heure or 10
    grille = None
    if commerce.agenda_actif and prevus:
        from ..creneaux import Grille, preparer
        grille = Grille(commerce, db, moment)
    jours = []
    for i in range(6):  # du lundi au samedi : rien ne part le dimanche
        jour = debut + timedelta(days=i)
        sms = list(partis.get(jour, []))
        if jour >= aujourd_hui:
            for x in sorted(prevus.get(jour, []), key=lambda x: (x["sorte"] != "accueil", x["prenom"])):
                if grille and x["sorte"] == "relance":  # un aperçu : les vraies heures sont choisies à l'envoi
                    depart = max(moteur.en_utc(moment), datetime.combine(jour, time(heure), moteur.PARIS).astimezone(moteur.UTC))
                    libres, _ = grille.proposer(x["client_id"], x["prestation"], depart)
                    if libres:
                        x["texte"] = preparer(commerce.nom, x["prenom"], libres, depart)["texte"]
                sms.append({
                    "id": None, "client_id": x["client_id"], "prenom": x["prenom"], "sorte": x["sorte"],
                    "prestation": x["prestation"], "heure": moteur.heure_de_depart(commerce, jour, moment), "texte": x["texte"],
                    "telephone": telephone_lisible(x["telephone"]), "morceaux": moteur.morceaux(moteur.avec_place_stop(x["texte"])),
                    "etat": "Prévu", "statut": "prevu",
                })
        jours.append({
            "date": jour.isoformat(),
            "moment": "passe" if jour < aujourd_hui else "aujourdhui" if jour == aujourd_hui else "futur",
            "ferie": moteur.raison_sans_sms(commerce, jour),
            "partis": sum(1 for x in sms if x["statut"] in ("simule", "envoye")),
            "prevus": sum(1 for x in sms if x["statut"] == "prevu"),
            "sms": sms,
        })
    return {
        "debut": debut.isoformat(), "cette_semaine": cette_semaine.isoformat(),
        "depuis": depuis.isoformat(), "jusqu_a": jusqu_a.isoformat(),
        "mode": SMS_MODE, "quota": SMS_QUOTA_MOIS, "utilises": moteur.sms_du_mois(commerce, db, moment),
        "heure": heure, "passage": moteur.prochain_passage(moment).isoformat(), "jours": jours,
    }


class Reglages(BaseModel):
    heure: int = Field(ge=8, le=19)


@router.put("/reglages")
def regler(donnees: Reglages, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    commerce.sms_heure = donnees.heure
    db.commit()
    return {"heure": commerce.sms_heure, "prochaine": moteur.prochaine_tournee(commerce).isoformat(timespec="minutes")}


@router.post("/tournee")
def lancer_maintenant(commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Bouton de test : lance la tournée tout de suite, sans attendre l'heure. Seulement en simulation."""
    if SMS_MODE != "simulation":
        raise HTTPException(409, detail="Les vrais SMS partent seuls, à l'heure prévue.")
    return moteur.tournee_commerce(commerce, db, forcer=True)
