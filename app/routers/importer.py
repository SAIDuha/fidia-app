"""Ajouter des clientes d'un coup : un fichier (Excel ou CSV) ou une liste tapée à la main.

Le parcours, côté écran :
1. le commerçant dépose un fichier (/lire) ou tape ses clientes à la main ;
2. il vérifie les colonnes trouvées par Fidia ; /analyser compte les prêtes, les doublons et les numéros faux ;
3. il certifie que ce sont ses clientes et les ajoute (/ajouter) ;
4. il peut leur envoyer un seul message d'accueil, avec le lien vers leur carte de fidélité (/accueil).

On garde le prénom, le nom (facultatif), le portable et, si le commerçant les a, la date de la dernière visite
et la prestation : Fidia sait alors quand relancer. Sans accord SMS certifié par le commerçant, un client
ajouté reste dans « Sans SMS » jusqu'à ce qu'il l'accepte sur sa carte.
"""
import csv
import io
import re
import unicodedata
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import URL_PUBLIQUE
from ..db import get_db
from ..models import Client, Commerce, ImportClientes, Visite, maintenant
from ..security import commerce_connecte
from .client import normaliser_mobile

router = APIRouter(prefix="/api/import", tags=["Import de clientes"])

TAILLE_MAX = 2 * 1024 * 1024   # 2 Mo : un carnet de plusieurs milliers de clientes tient largement
LIGNES_MAX = 5000


# ---------- Lire le fichier ----------

def sans_accents(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


def en_texte(valeur) -> str:
    """Une case du tableau en texte. Excel range les numéros en nombres : 612345678.0 redevient 612345678."""
    if valeur is None:
        return ""
    if isinstance(valeur, float) and valeur.is_integer():
        valeur = int(valeur)
    if isinstance(valeur, datetime):
        return valeur.strftime("%d/%m/%Y")
    if isinstance(valeur, date):
        return valeur.strftime("%d/%m/%Y")
    return " ".join(str(valeur).split())


def lire_csv(contenu: bytes) -> list[list[str]]:
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            texte = contenu.decode(encodage)
            break
        except UnicodeDecodeError:
            continue
    # Excel français sépare par « ; », Google Sheets par « , ».
    premiere = texte.split("\n", 1)[0]
    separateur = max((";", ",", "\t"), key=premiere.count)
    return [[en_texte(c) for c in ligne] for ligne in csv.reader(io.StringIO(texte), delimiter=separateur)]


def lire_xlsx(contenu: bytes) -> list[list[str]]:
    from openpyxl import load_workbook

    try:
        classeur = load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(422, detail="Ce fichier Excel ne s'ouvre pas. Enregistrez-le à nouveau en .xlsx ou en .csv.")
    feuille = classeur.worksheets[0]
    lignes = []
    for ligne in feuille.iter_rows(values_only=True):
        lignes.append([en_texte(c) for c in ligne])
        if len(lignes) > LIGNES_MAX + 1:
            break
    classeur.close()
    return lignes


MOIS_ECRITS = {"janv": 1, "fev": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "aout": 8, "sept": 9, "oct": 10, "nov": 11, "dec": 12}


def date_importee(valeur: str) -> date | None:
    """La date d'une case : 12/03/2025, 12.3.25, 2025-03-12, 12 mars 2025, mars 2025, 03/2025, ou un nombre Excel (45728).
    None si ce n'est pas une date passée plausible."""
    texte = sans_accents(" ".join((valeur or "").split()))
    jour = mois = an = None
    if m := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", texte):
        an, mois, jour = map(int, m.groups())
    elif m := re.match(r"(\d{1,2})[/.\- ](\d{1,2})[/.\- ](\d{4}|\d{2})(?!\d)", texte):
        jour, mois, an = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{1,2})[/.\-](\d{4})", texte):
        jour, mois, an = 1, int(m.group(1)), int(m.group(2))
    elif m := re.search(r"(?:(\d{1,2})(?:er)? )?([a-z]{3,9})\.? (\d{4})", texte):
        mois = next((n for debut, n in MOIS_ECRITS.items() if m.group(2).startswith(debut)), None)
        jour, an = int(m.group(1) or 1), int(m.group(3))
    elif re.fullmatch(r"[34]\d{4}", texte):
        d = date(1899, 12, 30) + timedelta(days=int(texte))
        jour, mois, an = d.day, d.month, d.year
    if not mois or not jour or an is None:
        return None
    try:
        d = date(an + 2000 if an < 100 else an, mois, jour)
    except ValueError:
        return None
    from ..sms import heure_paris
    return d if date(2000, 1, 1) <= d <= heure_paris(maintenant()).date() else None


def ressemble_a_un_numero(valeur: str) -> bool:
    return numero_importe(valeur) is not None


def numero_importe(valeur: str) -> str | None:
    """Comme au scan, avec en plus ce qu'Excel fait aux numéros : 612345678 (zéro perdu), 33612345678."""
    chiffres = re.sub(r"[\s.\-()/]", "", valeur or "")
    if re.fullmatch(r"[67]\d{8}", chiffres):
        chiffres = "0" + chiffres
    elif re.fullmatch(r"33[67]\d{8}", chiffres):
        chiffres = "+" + chiffres
    return normaliser_mobile(chiffres)


def tableau(nom_fichier: str, contenu: bytes) -> tuple[list[str], list[list[str]]]:
    """Les titres des colonnes et les lignes, sans les lignes vides."""
    extension = nom_fichier.lower().rsplit(".", 1)[-1] if "." in nom_fichier else ""
    if extension == "xls":
        raise HTTPException(422, detail="Les anciens fichiers Excel (.xls) ne se lisent pas. Enregistrez-le en .xlsx ou en .csv.")
    if extension == "xlsx":
        brut = lire_xlsx(contenu)
    elif extension in ("csv", "txt"):
        brut = lire_csv(contenu)
    else:
        raise HTTPException(422, detail="Déposez un fichier Excel (.xlsx) ou CSV.")

    brut = [l for l in brut if any(c for c in l)]
    if not brut:
        raise HTTPException(422, detail="Ce fichier est vide.")
    largeur = max(len(l) for l in brut)
    brut = [l + [""] * (largeur - len(l)) for l in brut]

    # La première ligne est-elle une ligne de titres ? Oui si elle ne contient aucun numéro de portable.
    if any(ressemble_a_un_numero(c) for c in brut[0]):
        titres = [f"Colonne {i + 1}" for i in range(largeur)]
        lignes = brut
    else:
        titres = [c or f"Colonne {i + 1}" for i, c in enumerate(brut[0])]
        lignes = brut[1:]

    # On retire les colonnes entièrement vides (sans titres, les autres sont renumérotées).
    sans_titres = titres[0] == "Colonne 1" and all(t == f"Colonne {i + 1}" for i, t in enumerate(titres))
    garder = [i for i in range(largeur) if any(l[i] for l in lignes)]
    titres = [f"Colonne {n + 1}" for n in range(len(garder))] if sans_titres else [titres[i] for i in garder]
    lignes = [[l[i] for i in garder] for l in lignes]
    if len(lignes) > LIGNES_MAX:
        raise HTTPException(422, detail=f"Ce fichier a plus de {LIGNES_MAX} lignes. Coupez-le en plusieurs fichiers.")
    if not lignes:
        raise HTTPException(422, detail="Ce fichier n'a pas de clients, seulement des titres.")
    return titres, lignes


MOTS_TELEPHONE = ("tel", "portable", "mobile", "phone", "gsm", "numero", "num")
MOTS_VISITE = ("visite", "passage", "venu", "rdv", "rendez", "seance", "date")
PAS_VISITE = ("naiss", "anniv", "creat", "crea", "inscri", "ajout", "birth", "prochain")
MOTS_PRESTATION = ("prestation", "soin", "service", "acte", "type")
MOTS_PRENOM = ("prenom", "first")
MOTS_NOM = ("nom", "last", "famille", "surname")


def deviner(titres: list[str], lignes: list[list[str]], prestations=()) -> dict:
    """Où sont le prénom, le nom et le téléphone : d'abord d'après les titres, sinon d'après le contenu."""
    propres = [sans_accents(t) for t in titres]

    def par_titre(mots, sauf=()):
        for i, t in enumerate(propres):
            if i not in sauf and any(re.search(r"\b" + m, t) for m in mots):
                return i
        return None

    echantillon = lignes[:200]

    def part_de_numeros(i):
        remplies = [l[i] for l in echantillon if l[i]]
        return sum(ressemble_a_un_numero(v) for v in remplies) / len(remplies) if remplies else 0

    telephone = max(range(len(titres)), key=part_de_numeros)
    if part_de_numeros(telephone) < 0.3:
        telephone = par_titre(MOTS_TELEPHONE)
    prenom = par_titre(MOTS_PRENOM, sauf=(telephone,))
    nom = par_titre(MOTS_NOM, sauf=(telephone, prenom))
    if prenom is None:
        # Pas de colonne « prénom » : la colonne « nom » (ou la première colonne de texte) sert de prénom.
        if nom is not None:
            prenom, nom = nom, None
        else:
            textes = [i for i in range(len(titres)) if i != telephone and part_de_numeros(i) < 0.1]
            prenom = textes[0] if textes else None
    pris = {prenom, nom, telephone}

    def part(i, test):
        remplies = [l[i] for l in echantillon if l[i]]
        return sum(bool(test(v)) for v in remplies) / len(remplies) if remplies else 0

    # La dernière visite : une colonne de dates, jamais la date de naissance ni de création de la fiche.
    dates = [i for i, t in enumerate(propres) if i not in pris and part(i, date_importee) >= 0.5
             and not any(m in t for m in PAS_VISITE)
             and (any(m in t for m in MOTS_VISITE) or re.fullmatch(r"colonne \d+", t))]
    visite = next((i for i in dates if "derni" in propres[i]), dates[0] if dates else None)
    # La prestation : une colonne qui porte ce nom, ou qui contient les prestations du commerce.
    prestation = next((i for i in range(len(titres)) if i not in pris | {visite}
                       and part(i, lambda v: trouver_prestation(v, prestations)) >= 0.5), None)
    if prestation is None:
        prestation = par_titre(MOTS_PRESTATION, sauf=tuple(pris | {visite}))
    return {"prenom": prenom, "nom": nom, "telephone": telephone, "visite": visite, "prestation": prestation}


def trouver_prestation(texte: str, prestations):
    """« coupe femme + brushing » : la prestation du commerce qui ressemble le plus."""
    cherche = sans_accents(" ".join((texte or "").split()))
    if len(cherche) < 3:
        return None
    noms = sorted(((sans_accents(p.nom), p) for p in prestations), key=lambda x: -len(x[0]))
    return next((p for n, p in noms if n == cherche), None) or \
        next((p for n, p in noms if n in cherche), None) or next((p for n, p in reversed(noms) if cherche in n), None)


@router.post("/lire")
async def lire(
    request: Request,
    nom: str = Query(..., max_length=200),
    commerce: Commerce = Depends(commerce_connecte),
) -> dict:
    """Le fichier arrive tel quel dans le corps de la requête ; son nom est dans l'adresse."""
    contenu = await request.body()
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(413, detail="Ce fichier est trop lourd (2 Mo au plus).")
    if not contenu:
        raise HTTPException(422, detail="Ce fichier est vide.")
    titres, lignes = tableau(nom, contenu)
    return {"fichier": nom, "colonnes": titres, "lignes": lignes, "devine": deviner(titres, lignes, commerce.prestations)}


# ---------- Trier : prêtes, déjà là, à laisser de côté ----------

class ClienteEntree(BaseModel):
    prenom: str = Field(default="", max_length=200)
    nom: str = Field(default="", max_length=200)
    telephone: str = Field(default="", max_length=60)
    visite: str = Field(default="", max_length=200)      # date de sa dernière visite
    prestation: str = Field(default="", max_length=200)  # ce qu'il avait fait
    prestation_id: int | None = None                     # ou la même pour tous, choisie sur l'écran


def propre(texte: str, longueur: int = 40) -> str:
    texte = " ".join((texte or "").split())[:longueur]
    # « SARAH » devient « Sarah » ; « sarah » aussi.
    if texte.isupper() or texte.islower():
        texte = texte.title()
    return texte


def trier(commerce: Commerce, db: Session, clientes: list[ClienteEntree]) -> dict:
    connus = set(db.scalars(select(Client.telephone).where(Client.commerce_id == commerce.id)))
    pretes, deja, invalides = [], [], []
    vus: set[str] = set()
    # Pour chaque ligne, dans l'ordre : ce qui lui arrive, et pourquoi (affiché ligne par ligne).
    etats: list[dict] = []
    for c in clientes:
        prenom = propre(c.prenom)
        numero = numero_importe(c.telephone)
        if not prenom or numero is None:
            invalides.append({"prenom": prenom, "telephone": c.telephone,
                              "raison": "sans prénom" if not prenom else "pas un portable"})
            etats.append({"etat": "cote", "raison": "sans prénom" if not prenom else raison_numero(c.telephone)})
        elif numero in connus:
            deja.append({"prenom": prenom, "telephone": numero})
            etats.append({"etat": "deja", "raison": "déjà chez vous"})
        elif numero in vus:
            deja.append({"prenom": prenom, "telephone": numero})
            etats.append({"etat": "deja", "raison": "en double dans le fichier"})
        else:
            vus.add(numero)
            faite = next((p for p in commerce.prestations if p.id == c.prestation_id), None) \
                or trouver_prestation(c.prestation, commerce.prestations)
            pretes.append({"prenom": prenom, "nom": propre(c.nom), "telephone": numero,
                           "avant_le": date_importee(c.visite), "faite": faite})
            etats.append({"etat": "pret", "raison": ""})
    return {"pretes": pretes, "deja": deja, "invalides": invalides, "etats": etats}


def raison_numero(brut: str) -> str:
    """Pourquoi ce numéro n'est pas gardé, en mots simples."""
    chiffres = re.sub(r"\D", "", brut or "")
    if not chiffres:
        return "sans numéro"
    if chiffres.startswith("33"):
        chiffres = "0" + chiffres[2:]
    if re.fullmatch(r"0[1-59]\d{8}", chiffres):
        return "numéro fixe"
    if len(chiffres) < 10:
        return "numéro incomplet"
    return "pas un portable français"


class Analyse(BaseModel):
    clientes: list[ClienteEntree] = Field(max_length=LIGNES_MAX)


@router.post("/analyser")
def analyser(donnees: Analyse, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    tri = trier(commerce, db, donnees.clientes)
    return {
        "pretes": len(tri["pretes"]),
        "deja": len(tri["deja"]),
        "invalides": len(tri["invalides"]),
        "exemples_invalides": tri["invalides"][:5],
        "etats": tri["etats"],
        "datees": sum(1 for c in tri["pretes"] if c["avant_le"]),
        "a_relancer": sum(1 for c in tri["pretes"] if c["avant_le"] and c["faite"] and c["faite"].rythme_jours),
    }


# ---------- Ajouter ----------

class Ajout(BaseModel):
    origine: str = Field(pattern="^(fichier|main)$")
    fichier: str = Field(default="", max_length=200)
    certifie: bool = False
    accord: bool = False  # « Ils ont accepté de recevoir mes SMS » : certifié par le commerçant
    clientes: list[ClienteEntree] = Field(max_length=LIGNES_MAX)


def lien_carte(commerce: Commerce, client: Client, base: str) -> str:
    """Le lien du message d'accueil : il ouvre sa carte, déjà reconnue, sans donner de tampon."""
    return f"{URL_PUBLIQUE or base}/c/{commerce.code_public}?j={client.jeton}"


def texte_accueil(prenom: str, commerce: Commerce, lien: str) -> str:
    """L'aperçu du message d'accueil : exactement ce que le moteur SMS enverra."""
    from .. import sms as moteur
    texte = moteur.texte_accueil(commerce.nom, prenom, None if moteur.accueil_sans_lien() else lien)
    return moteur.avec_place_stop(texte).strip()


def relancable(c: Client, commerce: Commerce) -> bool:
    from .clientes import trop_ancien
    p = next((p for p in commerce.prestations if p.id == c.avant_prestation_id), None)
    return bool(c.avant_le and p and p.rythme_jours and not c.stop and not trop_ancien(c.avant_le))


@router.post("/ajouter")
def ajouter(
    donnees: Ajout, request: Request,
    commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    if not donnees.certifie:
        raise HTTPException(422, detail="Cochez « Ce sont mes clients » pour continuer.")
    tri = trier(commerce, db, donnees.clientes)
    if not tri["pretes"]:
        raise HTTPException(422, detail="Aucun nouveau client à ajouter.")

    lot = ImportClientes(
        commerce_id=commerce.id, origine=donnees.origine,
        nom_fichier=donnees.fichier if donnees.origine == "fichier" else "",
        nombre=len(tri["pretes"]), accord_certifie=donnees.accord,
    )
    db.add(lot)
    db.flush()
    origine = "import" if donnees.origine == "fichier" else "main"
    nouvelles = []
    for c in tri["pretes"]:
        client = Client(
            commerce_id=commerce.id, prenom=c["prenom"], nom=c["nom"], telephone=c["telephone"],
            origine=origine, import_id=lot.id, avant_le=c["avant_le"],
            avant_prestation_id=c["faite"].id if c["faite"] else None,
            avant_prestation_nom=c["faite"].nom if c["faite"] else "",
            accord_sms=donnees.accord, accord_le=maintenant() if donnees.accord else None,
        )
        db.add(client)
        nouvelles.append(client)
    db.commit()

    premiere = nouvelles[0]
    base = str(request.base_url).rstrip("/")
    return {
        "id": lot.id,
        "ajoutees": len(nouvelles),
        "accord": donnees.accord,
        "a_relancer": sum(1 for c in nouvelles if relancable(c, commerce)) if donnees.accord else 0,
        "deja": len(tri["deja"]),
        "invalides": len(tri["invalides"]),
        "accueil": {
            "nombre": len(nouvelles),
            "exemple": texte_accueil(premiere.prenom, commerce, lien_carte(commerce, premiere, base)),
        },
    }


@router.post("/{import_id}/accueil")
def demander_accueil(
    import_id: int, commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db),
) -> dict:
    """Prépare le message d'accueil pour les clientes de cet ajout. Il ne part qu'une fois par cliente.

    L'envoi réel se fera avec les autres SMS (étape 1.8) : en attendant, il reste « en attente ».
    """
    lot = db.get(ImportClientes, import_id)
    if lot is None or lot.commerce_id != commerce.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Cet ajout n'existe pas.")
    if lot.accueil_demande_le is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Le message d'accueil a déjà été demandé.")
    lot.accueil_demande_le = maintenant()
    clientes = db.scalars(select(Client).where(
        Client.import_id == lot.id, Client.accueil_le.is_(None), Client.stop.is_(False),
    )).all()
    for c in clientes:
        c.accueil_le = lot.accueil_demande_le
    db.commit()
    return {"preparees": len(clientes), "envoi": "en_attente"}


# ---------- Mes ajouts : chaque import, et ce qu'il a rapporté ----------

def date_paris(moment: datetime | None) -> str | None:
    if moment is None:
        return None
    from .clientes import en_paris
    return en_paris(moment).date().isoformat()


@router.get("/ajouts")
def mes_ajouts(commerce: Commerce = Depends(commerce_connecte), db: Session = Depends(get_db)) -> dict:
    """Chaque fichier importé ou liste tapée à la main, du plus récent au plus ancien, avec son résultat :
    combien ont ouvert leur carte, accepté les SMS, et sont revenus au comptoir."""
    lots = db.scalars(select(ImportClientes).where(ImportClientes.commerce_id == commerce.id)
                      .order_by(ImportClientes.cree_le.desc(), ImportClientes.id.desc())).all()
    visites_par_client = dict(db.execute(
        select(Visite.client_id, func.count(Visite.id)).where(Visite.commerce_id == commerce.id).group_by(Visite.client_id)
    ).all())
    resultat = []
    for lot in lots:
        clients = db.scalars(select(Client).where(Client.import_id == lot.id)).all()
        resultat.append({
            "id": lot.id,
            "origine": lot.origine,
            "fichier": lot.nom_fichier,
            "le": date_paris(lot.cree_le),
            "accueil_le": date_paris(lot.accueil_demande_le),
            "nombre": len(clients),
            "cartes_ouvertes": sum(1 for c in clients if c.carte_ouverte_le is not None),
            "accord": sum(1 for c in clients if c.accord_sms and not c.stop),
            "revenus": sum(1 for c in clients if visites_par_client.get(c.id, 0) > 0),
        })
    return {"ajouts": resultat}
