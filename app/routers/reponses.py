"""Les réponses des clients, vues par le commerçant : « À traiter », « Traités », « STOP »."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import reponses as moteur
from ..config import SMS_CLE_ENTRANT, SMS_MODE
from ..db import get_db
from ..models import Client, Commerce, Reponse, Sms, maintenant
from ..security import commerce_connecte
from .clientes import en_paris, sans_accents, telephone_lisible

router = APIRouter(prefix="/api/reponses", tags=["Réponses"])
entrant = APIRouter(tags=["Réponses"])

JOURS_GARDES = 30   # « Traités » et « STOP » montrent les 30 derniers jours (la recherche, tout)
LIMITE = 1000       # au-delà, la recherche aide


def ligne(r: Reponse, client: Client | None, sms: Sms | None) -> dict:
    return {
        "id": r.id,
        "client_id": r.client_id,
        "prenom": client.prenom if client else "Client supprimé",
        "telephone": telephone_lisible(r.telephone),
        "texte": r.texte,
        "sorte": r.sorte,
        "issue": r.issue or "",
        "suite": r.suite or "",
        "recue_le": en_paris(r.recue_le).isoformat(timespec="minutes"),
        "traitee": r.traitee_le is not None,
        "sms": {"texte": sms.texte, "sorte": sms.sorte, "le": en_paris(sms.le).isoformat(timespec="minutes")} if sms else None,
    }


def a_moi(reponse_id: int, commerce: Commerce, db: Session) -> Reponse:
    r = db.get(Reponse, reponse_id)
    if not r or r.commerce_id != commerce.id:
        raise HTTPException(404, detail="Réponse introuvable.")
    return r


def a_traiter(commerce: Commerce, db: Session) -> int:
    return db.scalar(select(func.count(Reponse.id)).where(
        Reponse.commerce_id == commerce.id, Reponse.sorte != "stop", Reponse.traitee_le.is_(None))) or 0


@router.get("")
def vue_reponses(
    q: str = Query("", max_length=60),
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    requete = select(Reponse, Client, Sms).outerjoin(Client, Client.id == Reponse.client_id) \
        .outerjoin(Sms, Sms.id == Reponse.sms_id).where(Reponse.commerce_id == commerce.id)
    cherche = q.strip()
    if cherche:
        pass  # la recherche remonte tout l'historique ; le tri se fait plus bas (accents compris)
    else:
        depuis = maintenant() - timedelta(days=JOURS_GARDES)
        if db.bind.dialect.name == "sqlite":
            depuis = depuis.replace(tzinfo=None)
        requete = requete.where(or_(Reponse.recue_le >= depuis,
                                    (Reponse.sorte != "stop") & Reponse.traitee_le.is_(None)))
    rangs = db.execute(requete.order_by(Reponse.recue_le.desc(), Reponse.id.desc()).limit(None if cherche else LIMITE * 3)).all()
    if cherche:
        cle = sans_accents(cherche).lower()
        chiffres = "".join(c for c in cherche if c.isdigit()).lstrip("0")
        rangs = [x for x in rangs if (x[1] and cle in sans_accents(f"{x[1].prenom} {x[1].nom}").lower())
                 or (len(chiffres) >= 2 and chiffres in x[0].telephone)]
    traiter, traites, stops = [], [], []
    for r, client, sms in rangs:
        l = ligne(r, client, sms)
        (stops if r.sorte == "stop" else traites if r.traitee_le else traiter).append(l)
    traiter.sort(key=lambda l: l["sorte"] != "oui")  # les OUI d'abord, chacun du plus récent au plus ancien
    return {
        "mode": SMS_MODE,
        "jours": JOURS_GARDES,
        "a_traiter": a_traiter(commerce, db),
        "traiter": traiter[:LIMITE], "traites": traites[:LIMITE], "stop": stops[:LIMITE],
        "comptes": {"traiter": len(traiter), "traites": len(traites), "stop": len(stops)},
    }


@router.get("/compte")
def compte(commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Le nombre de réponses à traiter, pour la pastille de l'onglet Messages."""
    return {"a_traiter": a_traiter(commerce, db)}


class Traitee(BaseModel):
    traitee: bool = True


@router.post("/{reponse_id}/traitee")
def marquer(reponse_id: int, donnees: Traitee, commerce: Commerce = Depends(commerce_connecte),
            db: Session = Depends(get_db)) -> dict:
    r = a_moi(reponse_id, commerce, db)
    if r.sorte == "stop":
        raise HTTPException(409, detail="Un STOP n'a rien à traiter : les SMS sont déjà coupés.")
    r.traitee_le = maintenant() if donnees.traitee else None
    db.commit()
    return {"traitee": r.traitee_le is not None, "a_traiter": a_traiter(commerce, db)}


class Simulation(BaseModel):
    texte: str = Field(min_length=1, max_length=640)
    client_id: int | None = None


@router.post("/simuler")
def simuler(donnees: Simulation, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Mode test : fait comme si un client avait répondu. Sans client précisé : le dernier client qui a reçu un SMS."""
    if SMS_MODE != "simulation":
        raise HTTPException(409, detail="Les vraies réponses arrivent toutes seules.")
    requete = select(Sms).where(Sms.commerce_id == commerce.id, Sms.statut.in_(("simule", "envoye")))
    if donnees.client_id is not None:
        requete = requete.where(Sms.client_id == donnees.client_id)
    sms = db.scalars(requete.order_by(Sms.le.desc(), Sms.id.desc()).limit(1)).first()
    if not sms:
        raise HTTPException(409, detail="Aucun SMS n'est encore parti : lancez d'abord la tournée.")
    r = moteur.recevoir(db, sms.telephone, donnees.texte)
    if not r or r.commerce_id != commerce.id:  # ce numéro a reçu un SMS plus récent d'un autre commerce
        raise HTTPException(409, detail="Ce client a reçu un SMS plus récent d'un autre commerce.")
    return {"id": r.id, "sorte": r.sorte, "a_traiter": a_traiter(commerce, db)}


@entrant.api_route("/api/sms/entrant", methods=["GET", "POST"])
async def sms_entrant(request: Request, db: Session = Depends(get_db)) -> dict:
    """L'adresse où le fournisseur de SMS dépose les réponses (à brancher sur OVH).
    Fermée tant que SMS_CLE_ENTRANT n'est pas réglée."""
    if not SMS_CLE_ENTRANT or request.query_params.get("cle") != SMS_CLE_ENTRANT:
        raise HTTPException(404)
    champs = dict(request.query_params)
    if request.method == "POST":
        try:
            champs.update(await request.json())
        except Exception:
            champs.update(dict(await request.form()))
    telephone = champs.get("senderid") or champs.get("sender") or champs.get("from") or ""
    texte = champs.get("message") or champs.get("text") or ""
    r = moteur.recevoir(db, str(telephone), str(texte))
    return {"ok": r is not None}
