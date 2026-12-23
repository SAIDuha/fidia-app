"""L'agenda Fidia (facultatif) : le commerçant note ses rendez-vous.

- Deux rendez-vous qui se chevauchent : refusé, sauf si le commerce reçoit plusieurs clients en même
  temps (réglage « places »).
- Un client qui a un rendez-vous à venir n'est pas relancé (voir clientes.lignes).
- « Venu » ajoute sa visite, et son tampon, à la date du rendez-vous.
"""
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import sms as moteur
from ..carte import a_une_recompense, nombre_tampons, nouveau_code_recompense, tampons_sur_carte
from ..db import get_db, une_a_la_fois
from ..metiers import duree_de
from ..models import Client, Commerce, RendezVous, Visite, maintenant
from ..security import commerce_connecte
from .client import PARIS, nombre_visites, normaliser_mobile
from .clientes import aujourd_hui_paris, en_paris, telephone_lisible

router = APIRouter(prefix="/api/agenda", tags=["Agenda"])


class NouveauClient(BaseModel):
    prenom: str = Field(min_length=1, max_length=40)
    telephone: str = Field(min_length=10, max_length=30)

    @field_validator("prenom")
    @classmethod
    def propre(cls, v: str) -> str:
        v = " ".join(v.split())
        return v[:1].upper() + v[1:]


class RdvEntree(BaseModel):
    client_id: int | None = None
    nouveau: NouveauClient | None = None
    prestation_id: int | None = None
    jour: date
    heure: str = Field(pattern=r"^\d{1,2}:\d{2}$")
    duree: int = Field(default=60, ge=15, le=480)


def debut_de(jour: date, heure: str) -> datetime:
    h, m = (int(x) for x in heure.split(":"))
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise HTTPException(422, detail="Heure invalide.")
    return datetime.combine(jour, time(h, m), PARIS).astimezone(timezone.utc)


def utc(moment: datetime) -> datetime:
    """En base, toutes les dates sont en UTC (SQLite ne garde pas le fuseau)."""
    return moment.astimezone(timezone.utc)


def h_fr(moment: datetime) -> str:
    return f"{moment.hour} h" + (f" {moment.minute:02d}" if moment.minute else "")


def paris(moment: datetime) -> datetime:
    return en_paris(moment)


def sortie(r: RendezVous) -> dict:
    debut = paris(r.debut)
    if r.venu_le:
        etat = "venu"
    elif r.absent_le:
        etat = "absent"
    elif debut + timedelta(minutes=r.duree) <= datetime.now(PARIS):
        etat = "a_verifier"   # l'heure est passée et personne n'a dit « venu »
    else:
        etat = "a_venir"
    return {
        "id": r.id, "jour": debut.date().isoformat(), "heure": debut.strftime("%H:%M"), "duree": r.duree,
        "client": {"id": r.client.id, "prenom": r.client.prenom, "nom": r.client.nom or "",
                   "telephone": telephone_lisible(r.client.telephone)},
        "prestation_id": r.prestation_id, "prestation": r.prestation_nom or "", "etat": etat, "par_sms": bool(r.par_sms),
    }


def verifier_creneau(commerce: Commerce, db: Session, debut: datetime, duree: int, sauf: int | None = None) -> None:
    debut = paris(debut)
    jour = debut.date()
    raison = moteur.raison_sans_sms(commerce, jour)
    if raison:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Ce jour-là, le commerce est fermé ({raison.lower()}).")
    fin = debut + timedelta(minutes=duree)
    ouverture = datetime.combine(jour, time(commerce.heure_ouverture or 9), PARIS)
    fermeture = datetime.combine(jour, time(0), PARIS) + timedelta(hours=commerce.heure_fermeture or 19)
    if debut < ouverture or fin > fermeture:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail=f"En dehors de vos horaires ({commerce.heure_ouverture or 9} h – {commerce.heure_fermeture or 19} h).")
    # Qui est déjà là à ce moment ? On compte, minute par minute, les rendez-vous qui se chevauchent.
    debut_jour = datetime.combine(jour, time(0), PARIS)
    autres = [r for r in db.scalars(select(RendezVous).where(
        RendezVous.commerce_id == commerce.id,
        RendezVous.debut >= utc(debut_jour - timedelta(hours=8)), RendezVous.debut < utc(debut_jour + timedelta(days=1))))
        if r.id != sauf]
    places = max(1, commerce.places or 1)
    chevauchent = [r for r in autres if paris(r.debut) < fin and debut < paris(r.debut) + timedelta(minutes=r.duree)]
    if len(chevauchent) >= places:
        # Au pire moment, combien sont là en même temps ?
        pire = max(sum(1 for r in chevauchent if paris(r.debut) <= m < paris(r.debut) + timedelta(minutes=r.duree))
                   for m in [debut] + [paris(r.debut) for r in chevauchent if debut <= paris(r.debut) < fin])
        if pire >= places:
            r = chevauchent[0]
            d = paris(r.debut)
            fin_r = d + timedelta(minutes=r.duree)
            raise HTTPException(status.HTTP_409_CONFLICT, detail=(
                f"Ce créneau est déjà pris par {r.client.prenom} ({h_fr(d)} – {h_fr(fin_r)}). Choisissez une autre heure."))


def client_pour(commerce: Commerce, db: Session, donnees: RdvEntree) -> Client:
    if donnees.client_id is not None:
        client = db.get(Client, donnees.client_id)
        if client is None or client.commerce_id != commerce.id:
            raise HTTPException(404, detail="Client introuvable.")
        return client
    if donnees.nouveau is None:
        raise HTTPException(422, detail="Choisissez un client.")
    numero = normaliser_mobile(donnees.nouveau.telephone)
    if numero is None:
        raise HTTPException(422, detail="Ce numéro n'est pas un portable français (06 ou 07).")
    client = db.scalar(select(Client).where(Client.commerce_id == commerce.id, Client.telephone == numero))
    if client is None:
        client = Client(commerce_id=commerce.id, prenom=donnees.nouveau.prenom, telephone=numero, origine="main")
        db.add(client)
        db.flush()
    return client


def prestation_de(commerce: Commerce, prestation_id: int | None):
    if prestation_id is None:
        return None
    p = next((p for p in commerce.prestations if p.id == prestation_id), None)
    if p is None:
        raise HTTPException(422, detail="Cette prestation n'existe pas.")
    return p


@router.get("")
def semaine(debut: date | None = None, commerce: Commerce = Depends(commerce_connecte),
            db: Session = Depends(get_db)) -> dict:
    aujourd_hui = aujourd_hui_paris()
    lundi = (debut or aujourd_hui)
    lundi = lundi - timedelta(days=lundi.weekday())
    de = datetime.combine(lundi, time(0), PARIS)
    rdv = db.scalars(select(RendezVous).where(
        RendezVous.commerce_id == commerce.id, RendezVous.debut >= utc(de), RendezVous.debut < utc(de + timedelta(days=6)),
    ).order_by(RendezVous.debut)).all()
    jours = []
    for i in range(6):
        j = lundi + timedelta(days=i)
        raison = moteur.raison_sans_sms(commerce, j)
        jours.append({"date": j.isoformat(), "ferme": raison, "aujourdhui": j == aujourd_hui})
    return {
        "lundi": lundi.isoformat(), "aujourdhui": aujourd_hui.isoformat(),
        "ouverture": commerce.heure_ouverture or 9, "fermeture": commerce.heure_fermeture or 19,
        "places": commerce.places or 1, "jours": jours,
        "pause": [commerce.pause_debut, commerce.pause_fin] if commerce.pause_debut else None,
        "rendez_vous": [sortie(r) for r in rdv],
        "prestations": [{"id": p.id, "nom": p.nom, "duree": duree_de(p)} for p in commerce.prestations],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def ajouter(donnees: RdvEntree, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    debut = debut_de(donnees.jour, donnees.heure)
    une_a_la_fois(db, commerce.id)
    verifier_creneau(commerce, db, debut, donnees.duree)
    client = client_pour(commerce, db, donnees)
    p = prestation_de(commerce, donnees.prestation_id)
    r = RendezVous(commerce_id=commerce.id, client_id=client.id, prestation_id=p.id if p else None,
                   prestation_nom=p.nom if p else "", debut=debut, duree=donnees.duree)
    db.add(r)
    db.commit()
    db.refresh(r)
    return sortie(r)


class Deplacement(BaseModel):
    jour: date
    heure: str = Field(pattern=r"^\d{1,2}:\d{2}$")
    duree: int = Field(default=60, ge=15, le=480)
    prestation_id: int | None = None


def rdv_a_moi(rdv_id: int, commerce: Commerce, db: Session) -> RendezVous:
    r = db.get(RendezVous, rdv_id)
    if r is None or r.commerce_id != commerce.id:
        raise HTTPException(404, detail="Rendez-vous introuvable.")
    return r


@router.put("/{rdv_id}")
def deplacer(rdv_id: int, donnees: Deplacement, commerce: Commerce = Depends(commerce_connecte),
             db: Session = Depends(get_db)) -> dict:
    r = rdv_a_moi(rdv_id, commerce, db)
    if r.venu_le:
        raise HTTPException(409, detail="Ce client est déjà venu : ce rendez-vous ne se déplace plus.")
    debut = debut_de(donnees.jour, donnees.heure)
    une_a_la_fois(db, commerce.id)
    verifier_creneau(commerce, db, debut, donnees.duree, sauf=r.id)
    p = prestation_de(commerce, donnees.prestation_id)
    r.debut, r.duree, r.absent_le = debut, donnees.duree, None
    r.prestation_id, r.prestation_nom = (p.id, p.nom) if p else (None, "")
    db.commit()
    return sortie(r)


@router.post("/{rdv_id}/venu")
def venu(rdv_id: int, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Le client est venu : sa visite (et son tampon) est ajoutée à la date du rendez-vous."""
    une_a_la_fois(db, commerce.id)  # deux clics de suite : un seul tampon
    r = rdv_a_moi(rdv_id, commerce, db)
    if r.venu_le:
        return sortie(r)
    debut = paris(r.debut)
    if debut.date() > aujourd_hui_paris():
        raise HTTPException(409, detail="Ce rendez-vous n'a pas encore eu lieu.")
    client = r.client
    jour_debut = datetime.combine(debut.date(), time(0), PARIS)
    deja = db.scalar(select(Visite.id).where(Visite.client_id == client.id, Visite.le >= utc(jour_debut),
                                             Visite.le < utc(jour_debut + timedelta(days=1))).limit(1))
    if deja is None:  # un seul tampon par jour, même s'il a aussi scanné l'affiche
        n = nombre_tampons(commerce)
        visite = Visite(client_id=client.id, commerce_id=commerce.id, prestation_id=r.prestation_id,
                        prestation_nom=r.prestation_nom or "Autre", le=utc(paris(r.debut)))
        if a_une_recompense(commerce) and tampons_sur_carte(nombre_visites(client, db) + 1, n) == n:
            visite.code_recompense = nouveau_code_recompense()
        db.add(visite)
    r.venu_le, r.absent_le = maintenant(), None
    db.commit()
    return sortie(r)


@router.post("/{rdv_id}/absent")
def absent(rdv_id: int, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Il n'est pas venu : pas de visite ni de tampon, et Fidia peut de nouveau le relancer."""
    r = rdv_a_moi(rdv_id, commerce, db)
    if r.venu_le:
        raise HTTPException(409, detail="Ce client est déjà noté comme venu.")
    if paris(r.debut) > datetime.now(PARIS):
        raise HTTPException(409, detail="Ce rendez-vous n'a pas encore eu lieu.")
    r.absent_le = maintenant()
    db.commit()
    return sortie(r)


@router.delete("/{rdv_id}", status_code=status.HTTP_204_NO_CONTENT)
def annuler(rdv_id: int, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> Response:
    r = rdv_a_moi(rdv_id, commerce, db)
    if r.venu_le:
        raise HTTPException(409, detail="Ce client est déjà venu : le rendez-vous reste dans l'historique.")
    db.delete(r)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
