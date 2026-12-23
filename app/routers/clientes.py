"""L'onglet Clientes : qui revient quand, la fiche de chaque cliente, et la vérification des codes de récompense."""
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from ..carte import a_une_recompense, nombre_tampons, nouveau_code_recompense, tampons_sur_carte
from ..menage import supprimer_client
from ..triche import tampons_de_la_carte
from ..db import get_db
from ..rdv import marquer_venu
from ..models import Client, Commerce, ImportClientes, RendezVous, Reponse, Sms, Visite, maintenant
from ..rythme import VISITES_MINIMUM, delai_relance, rythme_appris
from ..security import commerce_connecte
from .client import PARIS, deja_venu_aujourd_hui, nombre_visites

router = APIRouter(prefix="/api", tags=["Clientes"])


def telephone_lisible(numero: str) -> str:
    """+33612345678 donne 06 12 34 56 78."""
    if numero.startswith("+33") and len(numero) == 12:
        local = "0" + numero[3:]
        return " ".join(local[i:i + 2] for i in range(0, 10, 2))
    return numero


def en_paris(moment: datetime) -> datetime:
    if moment.tzinfo is None:  # SQLite rend des dates sans fuseau : elles sont en UTC
        from datetime import timezone
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(PARIS)


def date_courte(jour: date) -> str:
    return f"{jour.day} {MOIS[jour.month - 1]}"


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
COLONNES = ("aujourdhui", "semaine", "plus_tard", "sans")
HISTORIQUE_PAR_PAGE = 4


def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


def aujourd_hui_paris() -> date:
    return datetime.now(PARIS).date()


def trop_ancien(jour: date) -> bool:
    """Plus de 3 ans sans nouvelles : on ne lui écrit plus (la même limite que sur la page Confidentialité)."""
    return jour < en_paris(maintenant()).date() - timedelta(days=3 * 365)


def lignes(commerce: Commerce, db: Session, client_id: int | None = None) -> list[dict]:
    """Toutes les clientes du commerce, en une seule requête : dernière visite, nombre de visites, prochain SMS.

    Pensé pour des milliers de clientes : on ne charge pas l'historique, seulement la dernière visite.
    """
    resume = (
        select(Visite.client_id, func.max(Visite.le).label("derniere"), func.count(Visite.id).label("nb"))
        .where(Visite.commerce_id == commerce.id)
        .group_by(Visite.client_id)
        .subquery()
    )
    requete = (
        select(Client, resume.c.nb, Visite)
        .where(Client.commerce_id == commerce.id)
        .outerjoin(resume, resume.c.client_id == Client.id)
        .outerjoin(Visite, and_(Visite.client_id == Client.id, Visite.le == resume.c.derniere))
        .order_by(Client.id, Visite.id.desc())  # sans ordre, Postgres peut les mélanger d'un chargement à l'autre
    )
    if client_id is not None:
        requete = requete.where(Client.id == client_id)
    rythmes = {p.id: p.rythme_jours for p in commerce.prestations}
    n_carte = nombre_tampons(commerce)
    # Les jours de visite de chaque client, pour apprendre son rythme.
    jours_visite: dict[int, list[date]] = {}
    requete_jours = select(Visite.client_id, Visite.le).where(Visite.commerce_id == commerce.id)
    if client_id is not None:
        requete_jours = requete_jours.where(Visite.client_id == client_id)
    for cid, le in db.execute(requete_jours):
        jours_visite.setdefault(cid, []).append(en_paris(le).date())
    # Les prochains rendez-vous (agenda Fidia) : un client qui a rendez-vous n'est pas relancé.
    prochains_rdv: dict[int, datetime] = {}
    requete_rdv = select(RendezVous.client_id, RendezVous.debut).where(
        RendezVous.commerce_id == commerce.id, RendezVous.venu_le.is_(None), RendezVous.absent_le.is_(None),
        RendezVous.debut >= maintenant() - timedelta(hours=12)).order_by(RendezVous.debut.desc())
    if client_id is not None:
        requete_rdv = requete_rdv.where(RendezVous.client_id == client_id)
    for cid, debut in db.execute(requete_rdv):
        prochains_rdv[cid] = debut  # trié du plus loin au plus proche : on garde le plus proche
    vus: set[int] = set()
    resultat = []
    for client, nb, derniere in db.execute(requete):
        if client.id in vus:
            continue
        vus.add(client.id)
        nb = nb or 0
        prochain, raison = None, ""
        # Client importé, pas encore revenu : on part de sa dernière visite d'avant Fidia.
        reprise = derniere is None and client.avant_le is not None
        rythme_prestation = rythmes.get(derniere.prestation_id or -1, 0) if derniere is not None else \
            rythmes.get(client.avant_prestation_id or -1, 0) if reprise else 0
        rythme_client = rythme_appris(jours_visite.get(client.id, []), rythme_prestation)
        rdv = prochains_rdv.get(client.id)
        if client.stop:
            raison = "A répondu STOP"
        elif rdv is not None:
            raison = "Rendez-vous le " + date_courte(en_paris(rdv).date())
        elif not client.accord_sms:
            raison = "Pas d'accord SMS" if client.origine == "affiche" else "Pas encore d'accord SMS"
        elif reprise and trop_ancien(client.avant_le):
            raison = "Vu il y a plus de 3 ans"
        elif reprise:
            if rythme_prestation:
                prochain = client.avant_le + timedelta(days=rythme_prestation)
            else:
                raison = "Prestation sans relance" if client.avant_prestation_id else "Prestation inconnue"
        elif derniere is None:
            raison = "Aucune visite"
        else:
            delai = delai_relance(rythme_client, rythme_prestation)
            if delai:
                prochain = en_paris(derniere.le).date() + timedelta(days=delai)
            else:
                raison = "Prestation sans relance"
        resultat.append({
            "id": client.id,
            "prenom": client.prenom,
            "nom": client.nom or "",
            "origine": client.origine or "affiche",
            "telephone": telephone_lisible(client.telephone),
            "_tel": client.telephone,
            "visites": nb,
            "tampons": tampons_sur_carte(nb, n_carte),
            "tampons_total": n_carte,
            "derniere_visite": en_paris(derniere.le).date().isoformat() if derniere else client.avant_le.isoformat() if reprise else None,
            "derniere_prestation": (derniere.prestation_nom or "Autre") if derniere else (client.avant_prestation_nom or "") if reprise else "",
            "prochain_sms": prochain.isoformat() if prochain else None,
            # Son rythme : appris (3 jours de visite ou plus) ou, en attendant, celui de la prestation.
            "rythme": rythme_client,
            "rythme_prestation": rythme_prestation,
            "rendez_vous": en_paris(rdv).strftime("%Y-%m-%dT%H:%M") if rdv is not None else None,
            "visites_pour_apprendre": max(0, VISITES_MINIMUM - len(set(jours_visite.get(client.id, [])))),
            "sans_sms": raison,
            "stop": client.stop,
            "accord": bool(client.accord_sms and not client.stop),
            "_import_id": client.import_id,
            "_reprise": reprise,
            "_accueil_le": client.accueil_le,
        })
    return resultat


def lignes_ecran(commerce: Commerce, db: Session, client_id: int | None = None) -> list[dict]:
    """Les lignes, avec ce qui va vraiment se passer : un client déjà relancé pour cette visite ne l'est plus,
    et les anciens clients importés portent leur vrai jour de départ (5 par jour au plus)."""
    from .. import sms as moteur
    resultat = lignes(commerce, db, client_id)
    attente = [l for l in resultat if l["accord"] and l["prochain_sms"]]
    if not attente:
        return resultat
    requete = select(Sms.cle, Sms.le).where(Sms.commerce_id == commerce.id, Sms.cle.is_not(None))
    if client_id is not None:
        requete = requete.where(Sms.client_id == client_id)
    parties = {cle: le for cle, le in db.execute(requete)}
    reprises = []
    for l in attente:
        le = parties.get(moteur.cle_relance(l))
        if le is not None:
            l["prochain_sms"], l["sans_sms"] = None, "Relancé le " + date_courte(en_paris(le).date())
        elif l["_reprise"]:
            reprises.append(l)
    if reprises:
        moment = maintenant()
        toutes = reprises
        if client_id is not None:  # son jour dépend des autres
            deja = set(db.scalars(select(Sms.cle).where(Sms.commerce_id == commerce.id, Sms.cle.like("reprise:%"))))
            toutes = [l for l in lignes(commerce, db) if l["_reprise"] and l["accord"] and l["prochain_sms"]
                      and moteur.cle_relance(l) not in deja]
        departs = moteur.etaler(toutes, commerce, db, moment)
        for l in reprises:
            if l["id"] in departs:
                l["prochain_sms"] = departs[l["id"]].isoformat()
    return resultat


def colonne_de(ligne: dict, aujourd_hui: date) -> str:
    if not ligne["prochain_sms"]:
        return "sans"
    ecart = (date.fromisoformat(ligne["prochain_sms"]) - aujourd_hui).days
    if ecart <= 0:
        return "aujourdhui"
    if ecart <= 7:
        return "semaine"
    return "plus_tard"


def trier(colonne: str, liste: list[dict]) -> list[dict]:
    if colonne == "sans":
        return sorted(liste, key=lambda l: l["derniere_visite"] or "", reverse=True)
    return sorted(liste, key=lambda l: (l["prochain_sms"], l["prenom"]))


def publique(ligne: dict) -> dict:
    return {k: v for k, v in ligne.items() if not k.startswith("_")}


def libelle_mois(cle: str, aujourd_hui: date) -> str:
    annee, mois = (int(x) for x in cle.split("-"))
    nom = MOIS[mois - 1].capitalize()
    return nom if annee == aujourd_hui.year else f"{nom} {annee}"


@router.get("/clients/vue")
def vue(commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Ce qu'il faut pour dessiner l'écran : le nombre de clientes par colonne et par mois."""
    aujourd_hui = aujourd_hui_paris()
    toutes = lignes_ecran(commerce, db)
    comptes = Counter(colonne_de(l, aujourd_hui) for l in toutes)
    mois = Counter(l["prochain_sms"][:7] for l in toutes if colonne_de(l, aujourd_hui) == "plus_tard")
    return {
        "aujourdhui": aujourd_hui.isoformat(),
        "total": len(toutes),
        "colonnes": {c: comptes.get(c, 0) for c in COLONNES},
        "mois": [{"cle": m, "libelle": libelle_mois(m, aujourd_hui), "nombre": n} for m, n in sorted(mois.items())],
        "origines": {o: sum(1 for l in toutes if l["origine"] == o) for o in ("affiche", "import", "main")},
    }


@router.get("/clients/liste")
def liste(
    colonne: str = Query(..., pattern="^(aujourdhui|semaine|plus_tard|sans)$"),
    page: int = Query(0, ge=0),
    par: int = Query(9, ge=1, le=200),
    mois: str = Query("", pattern=r"^(\d{4}-\d{2}\+?)?$"),
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> dict:
    """Une page d'une colonne. « mois » = 2027-01 (ce mois) ou 2027-05+ (à partir de ce mois)."""
    aujourd_hui = aujourd_hui_paris()
    choix = [l for l in lignes_ecran(commerce, db) if colonne_de(l, aujourd_hui) == colonne]
    if mois:
        depuis = mois.endswith("+")
        cle = mois.rstrip("+")
        choix = [l for l in choix if (l["prochain_sms"][:7] >= cle if depuis else l["prochain_sms"][:7] == cle)]
    choix = trier(colonne, choix)
    return {
        "total": len(choix),
        "page": page,
        "pages": max(1, -(-len(choix) // par)),
        "clients": [publique(l) for l in choix[page * par:(page + 1) * par]],
    }


@router.get("/clients/recherche")
def recherche(
    q: str = Query("", max_length=60),
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> dict:
    """Par prénom (sans tenir compte des accents) ou par numéro (même tapé avec des espaces)."""
    texte = sans_accents(q.strip())
    chiffres = re.sub(r"\D", "", q)
    if len(texte) < 2:
        return {"total": 0, "clients": []}
    aujourd_hui = aujourd_hui_paris()
    trouves = []
    for l in lignes_ecran(commerce, db):
        par_nom = texte in sans_accents(l["prenom"] + " " + l["nom"])
        par_numero = len(chiffres) >= 2 and (
            chiffres in l["telephone"].replace(" ", "") or chiffres in l["_tel"]
        )
        if par_nom or par_numero:
            trouves.append(l)
    # Les prénoms qui commencent par la recherche d'abord, puis les plus récentes.
    trouves.sort(key=lambda l: l["derniere_visite"] or "", reverse=True)
    trouves.sort(key=lambda l: not sans_accents(l["prenom"]).startswith(texte))
    return {
        "total": len(trouves),
        "clients": [dict(publique(l), colonne=colonne_de(l, aujourd_hui)) for l in trouves[:30]],
    }


ETATS_FILTRE = ("revenus", "accord", "pas_encore")


def etat_importe(ligne: dict) -> str:
    """Pour un client importé : revenu au comptoir, SMS acceptés, ou pas encore."""
    if ligne["visites"]:
        return "revenus"
    if ligne["accord"]:
        return "accord"
    return "pas_encore"


@router.get("/clients/filtre")
def filtre(
    origine: str = Query("", pattern="^(|affiche|import|main)$"),
    import_id: int | None = Query(None),
    etat: str = Query("", pattern="^(|revenus|accord|pas_encore)$"),
    q: str = Query("", max_length=60),
    page: int = Query(0, ge=0),
    par: int = Query(8, ge=1, le=200),
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> dict:
    """Les clients d'une origine (importés, à la main, par l'affiche) ou d'un ajout précis, page par page."""
    aujourd_hui = aujourd_hui_paris()
    choix = lignes_ecran(commerce, db)
    if origine:
        choix = [l for l in choix if l["origine"] == origine]
    if import_id is not None:
        choix = [l for l in choix if l["_import_id"] == import_id]
    comptes = {e: sum(1 for l in choix if etat_importe(l) == e) for e in ETATS_FILTRE}
    if etat:
        choix = [l for l in choix if etat_importe(l) == etat]
    texte = sans_accents(q.strip())
    chiffres = re.sub(r"\D", "", q)
    if texte:
        choix = [l for l in choix if texte in sans_accents(l["prenom"] + " " + l["nom"])
                 or (len(chiffres) >= 2 and (chiffres in l["telephone"].replace(" ", "") or chiffres in l["_tel"]))]
    choix.sort(key=lambda l: (l["prenom"].lower(), l["nom"].lower()))
    return {
        "total": len(choix),
        "page": page,
        "pages": max(1, -(-len(choix) // par)),
        "comptes": comptes,
        "clients": [dict(publique(l), colonne=colonne_de(l, aujourd_hui), etat=etat_importe(l))
                    for l in choix[page * par:(page + 1) * par]],
    }


def client_a_moi(client_id: int, commerce: Commerce, db: Session) -> Client:
    client = db.get(Client, client_id)
    if client is None or client.commerce_id != commerce.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Client introuvable.")
    return client


def fiche(client: Client, commerce: Commerce, db: Session, page: int = 0) -> dict:
    ligne = lignes_ecran(commerce, db, client.id)[0]
    visites = db.scalars(select(Visite).where(Visite.client_id == client.id).order_by(Visite.le.desc())).all()
    # La prestation habituelle : la plus fréquente ; à égalité, la plus récente.
    habituelle = Counter(v.prestation_nom or "Autre" for v in visites).most_common(1)
    pages = max(1, -(-len(visites) // HISTORIQUE_PAR_PAGE))
    page = min(page, pages - 1)
    tranche = visites[page * HISTORIQUE_PAR_PAGE:(page + 1) * HISTORIQUE_PAR_PAGE]
    lot = db.get(ImportClientes, client.import_id) if client.import_id else None
    reponse = db.scalars(select(Reponse).where(Reponse.client_id == client.id)
                         .order_by(Reponse.recue_le.desc(), Reponse.id.desc()).limit(1)).first()
    return dict(
        publique(ligne),
        cliente_depuis=en_paris(client.cree_le).date().isoformat(),
        arrivee={
            "origine": client.origine or "affiche",
            "le": en_paris(client.cree_le).date().isoformat(),
            "fichier": lot.nom_fichier if lot else "",
            # Pour une cliente importée : le jour de son premier scan, s'il a eu lieu.
            "premiere_visite": en_paris(visites[-1].le).date().isoformat() if visites else None,
            "accueil_le": en_paris(client.accueil_le).date().isoformat() if client.accueil_le else None,
            "accueil_envoye": client.accueil_envoye_le is not None,
        },
        accord_sms=client.accord_sms and not client.stop,
        # Sa dernière réponse à un SMS, s'il en a envoyé une.
        reponse={"texte": reponse.texte, "sorte": reponse.sorte, "le": en_paris(reponse.recue_le).date().isoformat()}
        if reponse else None,
        habituelle=habituelle[0][0] if habituelle else "",
        cartes_gagnees=sum(1 for v in visites if v.code_recompense),
        historique={
            "page": page,
            "pages": pages,
            "visites": [
                {
                    "le": en_paris(v.le).date().isoformat(),
                    "prestation": v.prestation_nom or "Autre",
                    "code": v.code_recompense,
                    "code_utilise": v.code_utilise_le is not None,
                }
                for v in tranche
            ],
        },
    )


@router.get("/clients/{client_id}")
def lire_fiche(
    client_id: int,
    page: int = Query(0, ge=0),
    commerce: Commerce = Depends(commerce_connecte),
    db: Session = Depends(get_db),
) -> dict:
    return fiche(client_a_moi(client_id, commerce, db), commerce, db, page)


class ClienteModif(BaseModel):
    prenom: str = Field(min_length=1, max_length=40)
    nom: str | None = Field(default=None, max_length=40)
    couper_sms: bool = False

    @field_validator("prenom")
    @classmethod
    def prenom_propre(cls, valeur: str) -> str:
        valeur = " ".join(valeur.split())
        if not valeur:
            raise ValueError("Indiquez un prénom.")
        return valeur


@router.put("/clients/{client_id}")
def modifier(
    client_id: int, donnees: ClienteModif,
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    """Le commerçant corrige le prénom, ou coupe les SMS (il ne peut pas donner l'accord à la place de la cliente)."""
    client = client_a_moi(client_id, commerce, db)
    client.prenom = donnees.prenom
    if donnees.nom is not None:
        client.nom = " ".join(donnees.nom.split())
    if donnees.couper_sms:
        client.stop = True
    db.commit()
    return fiche(client, commerce, db)


@router.delete("/clients/{client_id}")
def supprimer(client_id: int, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Supprime un client et ses données, pour toujours (droit à l'effacement)."""
    supprimer_client(client_a_moi(client_id, commerce, db), db)
    return {"supprime": True}


class VisiteManuelle(BaseModel):
    prestation_id: int | None = None


@router.post("/clients/{client_id}/visites")
def ajouter_visite(
    client_id: int, donnees: VisiteManuelle,
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    """Tamponner à la main une cliente qui n'a pas son téléphone. Un tampon par jour, comme au scan."""
    client = client_a_moi(client_id, commerce, db)
    prestation = None
    if donnees.prestation_id is not None:
        prestation = next((p for p in commerce.prestations if p.id == donnees.prestation_id), None)
        if prestation is None:
            raise HTTPException(422, detail="Cette prestation n'existe pas.")
    if deja_venu_aujourd_hui(client, db):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Déjà un tampon aujourd'hui pour ce client.")
    n = nombre_tampons(commerce)
    visite = Visite(
        client_id=client.id, commerce_id=commerce.id,
        prestation_id=prestation.id if prestation else None,
        prestation_nom=prestation.nom if prestation else "Autre",
    )
    if a_une_recompense(commerce) and tampons_sur_carte(nombre_visites(client, db) + 1, n) == n:
        visite.code_recompense = nouveau_code_recompense()
    db.add(visite)
    marquer_venu(client, db)
    db.commit()
    return fiche(client, commerce, db)


@router.get("/codes/{code}")
def verifier_code(code: str, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    code = code.strip().upper()
    visite = db.scalar(
        select(Visite).where(Visite.commerce_id == commerce.id, Visite.code_recompense == code).limit(1)
    ) if len(code) == 4 else None
    if visite is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ce code n'existe pas chez vous.")
    return {
        "code": code,
        "prenom": visite.client.prenom,
        "gagne_le": en_paris(visite.le).date().isoformat(),
        "utilise_le": en_paris(visite.code_utilise_le).date().isoformat() if visite.code_utilise_le else None,
        # Les tampons de cette carte, avec ce qui paraît louche (rapprochés, hors horaires).
        "tampons": tampons_de_la_carte(commerce, visite, nombre_tampons(commerce), db),
    }


@router.post("/codes/{code}/utiliser")
def utiliser_code(code: str, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    code = code.strip().upper()
    visite = db.scalar(select(Visite).where(Visite.commerce_id == commerce.id, Visite.code_recompense == code).limit(1))
    if visite is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Ce code n'existe pas chez vous.")
    if visite.code_utilise_le is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Ce code a déjà été utilisé.")
    visite.code_utilise_le = maintenant()
    db.commit()
    return {"code": code, "prenom": visite.client.prenom, "utilise_le": en_paris(visite.code_utilise_le).date().isoformat()}
