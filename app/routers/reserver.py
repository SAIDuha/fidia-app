"""La page où le client choisit son heure : fidiapro.fr/r/<code>, le lien reçu par SMS.

- elle s'ouvre sans compte : le code du lien (8 caractères au hasard) dit qui est le client ;
- Fidia connaît déjà sa prestation ; il peut en choisir une autre, et les heures changent avec la durée ;
- il voit seulement des heures vraiment libres, réserve, puis peut déplacer ou annuler jusqu'à 4 h avant ;
- ouvrir le lien ne réserve jamais rien : les téléphones ouvrent parfois les liens tout seuls pour les prévisualiser.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import creneaux, sms as moteur
from ..anti_essais import depasse
from ..config import BASE_DIR
from ..db import get_db, une_a_la_fois
from ..metiers import duree_de
from ..models import Client, Commerce, Proposition, RendezVous, Reponse, maintenant
from .agenda import verifier_creneau

router = APIRouter(tags=["Page de réservation"])

VALIDITE = timedelta(days=60)
AVANT = creneaux.DELAI_MINIMUM       # on ne déplace ni n'annule plus à la dernière minute
MARGE = timedelta(hours=2)           # il peut laisser la page ouverte un moment avant de choisir


class Lien:
    """Tout ce que dit un code : le commerce, le client, sa prestation, son rendez-vous s'il en a un."""

    def __init__(self, code: str, db: Session):
        self.db = db
        self.p = db.scalar(select(Proposition).where(Proposition.code == code.strip().upper()))
        if self.p is None:
            raise HTTPException(404, detail="Ce lien n'existe pas ou n'est plus valable.")
        self.commerce = db.get(Commerce, self.p.commerce_id)
        self.client = db.get(Client, self.p.client_id)
        self.rdv = db.scalars(select(RendezVous).where(
            RendezVous.client_id == self.client.id, RendezVous.venu_le.is_(None), RendezVous.absent_le.is_(None),
            RendezVous.debut >= creneaux.en_base(maintenant(), db)).order_by(RendezVous.debut).limit(1)).first()

    @property
    def ouvert(self) -> bool:
        return bool(self.commerce.agenda_actif) and moteur.en_utc(self.p.cree_le) >= maintenant() - VALIDITE

    @property
    def modifiable(self) -> bool:
        """Seulement un rendez-vous pris ici (pas ceux notés par le commerçant), et pas au dernier moment."""
        return bool(self.rdv and self.rdv.par_sms and self.commerce.agenda_actif
                    and moteur.en_utc(self.rdv.debut) > maintenant() + AVANT)

    def prestation(self, prestation_id: int | None):
        if prestation_id is not None:
            choisie = next((x for x in self.commerce.prestations if x.id == prestation_id), None)
            if choisie is None:
                raise HTTPException(422, detail="Cette prestation n'existe plus. Choisissez-en une autre.")
            return choisie
        nom = self.rdv.prestation_nom if self.rdv else self.p.prestation_nom
        return next((x for x in self.commerce.prestations if x.nom == nom), None)

    def grille(self) -> creneaux.Grille:
        return creneaux.Grille(self.commerce, self.db, sauf_client=self.client.id, sauf_rdv=self.rdv.id if self.rdv else None)


def presta(p) -> dict | None:
    return {"id": p.id, "nom": p.nom, "duree": duree_de(p)} if p else None


def vue_rdv(lien: Lien) -> dict | None:
    if lien.rdv is None:
        return None
    return {"quand": creneaux.local(lien.rdv.debut).isoformat(timespec="minutes"), "duree": lien.rdv.duree,
            "prestation": lien.rdv.prestation_nom or "", "modifiable": lien.modifiable}


@router.get("/r/{code}", include_in_schema=False)
def page(code: str) -> FileResponse:
    return FileResponse(BASE_DIR / "web" / "r.html", headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                                              "X-Robots-Tag": "noindex"})


@router.get("/api/r/{code}")
def lire(code: str, response: Response, prestation_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    response.headers["Cache-Control"] = "no-store"
    lien = Lien(code, db)
    choisie = lien.prestation(prestation_id)
    heures = []
    if lien.ouvert and lien.rdv is None:
        grille, duree = lien.grille(), duree_de(choisie)
        limite = creneaux.local(maintenant()) + MARGE
        if prestation_id is None or (choisie and choisie.nom == lien.p.prestation_nom):
            possibles = set(grille.libres(duree, creneaux.local(maintenant()) - creneaux.DELAI_MINIMUM, creneaux.HORIZON))
            heures = [h for h in lien.p.heures() if h in possibles and h >= limite]
        if len(heures) < 3:  # certaines sont parties (ou autre prestation) : on en trouve de nouvelles
            heures, _ = grille.proposer(lien.client.id, choisie.nom if choisie else "", maintenant())
    return {
        "commerce": {"nom": lien.commerce.nom, "ville": lien.commerce.ville or ""},
        "prenom": lien.client.prenom, "ouvert": lien.ouvert, "rdv": vue_rdv(lien),
        "prestation": presta(choisie), "prestations": [presta(x) for x in lien.commerce.prestations],
        "heures": [h.isoformat(timespec="minutes") for h in heures],
    }


@router.get("/api/r/{code}/heures")
def toutes_les_heures(code: str, response: Response, prestation_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    """Les 3 prochaines semaines, jour par jour (sans les dimanches), avec les heures libres."""
    response.headers["Cache-Control"] = "no-store"
    lien = Lien(code, db)
    if not (lien.ouvert or lien.modifiable):
        raise HTTPException(409, detail="Ce lien n'est plus valable.")
    choisie = lien.prestation(prestation_id)
    ici = creneaux.local(maintenant())
    par_jour: dict = {}
    for h in lien.grille().libres(duree_de(choisie), ici):
        par_jour.setdefault(h.date(), []).append(h.strftime("%H:%M"))
    jours = [ici.date() + timedelta(days=i) for i in range(21)]
    return {"prestation": presta(choisie),
            "jours": [{"date": j.isoformat(), "heures": par_jour.get(j, [])} for j in jours if j.weekday() != 6]}


class Choix(BaseModel):
    prestation_id: int | None = None
    quand: datetime


def noter_reponse(lien: Lien, texte: str, issue: str, sorte: str, traitee: bool) -> None:
    """Le commerçant le voit dans ses Réponses et le reçoit par e-mail, comme une réponse par SMS."""
    lien.db.add(Reponse(commerce_id=lien.commerce.id, client_id=lien.client.id, sms_id=lien.p.sms_id, telephone=lien.client.telephone,
                        texte=texte, sorte=sorte, issue=issue, traitee_le=maintenant() if traitee else None))


def freiner(code: str) -> None:
    if depasse("resa:" + code.upper(), 20, 3600):
        raise HTTPException(429, detail="Trop de changements d'un coup. Réessayez dans une heure.")


@router.post("/api/r/{code}/reserver")
def reserver(code: str, donnees: Choix, db: Session = Depends(get_db)) -> dict:
    freiner(code)
    lien = Lien(code, db)
    # Une réservation à la fois par commerce : deux clients ne peuvent pas prendre la même heure à la même seconde.
    une_a_la_fois(db, lien.commerce.id)
    db.expire_all()
    lien = Lien(code, db)  # relu une fois seul : un double clic ne prend pas deux rendez-vous
    if lien.rdv and not lien.modifiable:
        raise HTTPException(409, detail=f"Vous avez déjà un rendez-vous. Pour le changer, contactez {lien.commerce.nom}.")
    if not (lien.ouvert or lien.modifiable):
        raise HTTPException(409, detail=f"Ce lien n'est plus valable. Contactez {lien.commerce.nom}.")
    choisie = lien.prestation(donnees.prestation_id)
    duree = duree_de(choisie)
    quand = donnees.quand.replace(tzinfo=None, second=0, microsecond=0)
    ici = creneaux.local(maintenant())
    pris = HTTPException(409, detail="Cette heure vient d'être prise. Choisissez-en une autre.")
    if quand < ici + MARGE or quand not in lien.grille().libres(duree, ici - creneaux.DELAI_MINIMUM, creneaux.HORIZON + 1):
        raise pris
    debut = quand.replace(tzinfo=moteur.PARIS).astimezone(timezone.utc)
    try:
        verifier_creneau(lien.commerce, db, debut, duree, sauf=lien.rdv.id if lien.rdv else None)
    except HTTPException:
        raise pris
    quoi = creneaux.date_longue(quand)
    if lien.rdv:
        if creneaux.local(lien.rdv.debut) == quand and lien.rdv.duree == duree and lien.rdv.prestation_nom == (choisie.nom if choisie else ""):
            return vue_rdv(lien)  # deux clics de suite : rien de nouveau
        lien.rdv.debut, lien.rdv.duree = debut, duree
        lien.rdv.prestation_id, lien.rdv.prestation_nom = (choisie.id, choisie.nom) if choisie else (None, "")
        noter_reponse(lien, f"A choisi {quoi}", f"Rendez-vous déplacé : {quoi}.", "oui", True)
    else:
        lien.rdv = RendezVous(commerce_id=lien.commerce.id, client_id=lien.client.id, prestation_id=choisie.id if choisie else None,
                              prestation_nom=choisie.nom if choisie else "", debut=debut, duree=duree, par_sms=True)
        db.add(lien.rdv)
        noter_reponse(lien, f"A choisi {quoi}", f"Rendez-vous noté : {quoi}.", "oui", True)
    lien.p.etat = "prise"
    db.commit()
    return vue_rdv(lien)


@router.post("/api/r/{code}/annuler")
def annuler(code: str, db: Session = Depends(get_db)) -> dict:
    freiner(code)
    lien = Lien(code, db)
    une_a_la_fois(db, lien.commerce.id)
    db.expire_all()
    lien = Lien(code, db)
    if lien.rdv is None:
        return {"annule": True}
    if not lien.modifiable:
        raise HTTPException(409, detail=f"Pour annuler, contactez {lien.commerce.nom}.")
    quoi = creneaux.date_longue(creneaux.local(lien.rdv.debut))
    db.delete(lien.rdv)
    noter_reponse(lien, "A annulé son rendez-vous", f"Rendez-vous annulé : {quoi}. L'heure est de nouveau libre.", "autre", False)
    db.commit()
    return {"annule": True}


@router.get("/r/{code}/rendez-vous.ics", include_in_schema=False)
def calendrier(code: str, db: Session = Depends(get_db)) -> Response:
    lien = Lien(code, db)
    if lien.rdv is None:
        raise HTTPException(404, detail="Pas de rendez-vous.")

    def propre(t: str) -> str:
        return " ".join(t.split()).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")

    debut = moteur.en_utc(lien.rdv.debut)
    f = "%Y%m%dT%H%M%SZ"
    texte = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Fidia//FR", "BEGIN:VEVENT", f"UID:rdv-{lien.rdv.id}@fidiapro.fr",
                         f"DTSTAMP:{maintenant().strftime(f)}", f"DTSTART:{debut.strftime(f)}",
                         f"DTEND:{(debut + timedelta(minutes=lien.rdv.duree)).strftime(f)}",
                         f"SUMMARY:{propre('Rendez-vous ' + lien.commerce.nom)}", f"LOCATION:{propre(lien.commerce.nom + ', ' + (lien.commerce.ville or ''))}",
                         "END:VEVENT", "END:VCALENDAR", ""])
    return Response(texte, media_type="text/calendar; charset=utf-8", headers={"Cache-Control": "no-store"})
