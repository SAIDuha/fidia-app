"""Point d'entrée du serveur Fidia.

En local : uvicorn app.main:app --reload
"""
import asyncio
import contextvars
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError, OperationalError

from . import legal, veille
from .anti_essais import depasse
from .config import BASE_DIR, COOKIE_SECURE, SECRET_KEY_FIXEE, SMS_MODE, SMS_REPONSES_SECONDES, SMS_TOURNEE_MINUTES, URL_PUBLIQUE
from .db import Base, SessionLocal, ajouter_colonnes_manquantes, engine, fermer_api_publique, seul_a_tourner
from .routers import affiche, agenda, auth, client, clientes, commerce, demandes, fermetures, importer, reponses, reserver, sms

logger = logging.getLogger("fidia")

journal = logging.getLogger("fidia.sms")


REPONSES_VUES: dict = {}  # réponses OVH déjà lues (voir ovh.relever_reponses)


def reponses_une_fois() -> None:
    """Entre deux tournées : juste les réponses des clients, et l'e-mail au commerçant s'il y en a."""
    from .mails import tournee_mails
    from .ovh import relever_reponses
    with seul_a_tourner() as seul:
        if not seul:
            return
        with SessionLocal() as db:
            recues = relever_reponses(db, vues=REPONSES_VUES)
            veille.ovh_repond()
            if recues:
                journal.info("OVH : %s réponse(s)", recues)
                tournee_mails(db)


def _etape(nom: str, faire) -> None:
    """Chaque étape de la tournée a sa propre session : si l'une échoue, les suivantes se font quand même."""
    try:
        with SessionLocal() as db:
            faire(db)
    except Exception as exc:
        journal.exception("Tournée, étape « %s » impossible", nom)
        if nom == "reponses":
            veille.ovh_muet(exc)
        else:
            veille.prevenir("etape:" + nom, f"une tâche automatique a échoué ({nom})", f"Raison : {type(exc).__name__}.",
                            "Fidia réessaie dans 10 minutes. Si ce mail revient, montrez-le à Claude.")


def tournee_une_fois() -> None:
    from .mails import tournee_mails
    from .menage import oublier_anciens, supprimer_non_confirmes
    from .sauvegarde import chaque_nuit
    from .sms import tournee

    def reponses(db):
        from .ovh import relever_reponses, relire_liste_noire
        recues, stops = relever_reponses(db, vues=REPONSES_VUES), relire_liste_noire(db)
        veille.ovh_repond()
        if recues or stops:
            journal.info("OVH : %s réponse(s), %s STOP", recues, stops)

    def envois(db):
        bilan = tournee(db)
        if bilan["envoyes"] or bilan["quota"] or bilan["echecs"] or bilan["plantes"]:
            journal.info("Tournée des SMS : %s", bilan)
        veille.bilan_tournee(bilan)

    def courriels(db):
        mails = tournee_mails(db)
        if any(mails.values()):
            journal.info("E-mails automatiques : %s", mails)

    def menage(db):
        supprimer_non_confirmes(db)
        oublies = oublier_anciens(db)
        if oublies:
            journal.info("Ménage : %s client(s) sans passage depuis 3 ans supprimé(s)", oublies)

    with seul_a_tourner() as seul:
        if seul:
            if SMS_MODE == "ovh":
                # D'abord les réponses et les STOP : on ne relance pas quelqu'un qui vient de dire STOP.
                _etape("reponses", reponses)
            _etape("envois", envois)
            _etape("e-mails", courriels)
            # La sauvegarde avant le ménage : ce qui est effacé cette nuit est encore dans celle d'hier.
            _etape("sauvegarde", lambda db: chaque_nuit())
            _etape("menage", menage)
            if SMS_MODE == "ovh":
                _etape("credits", lambda db: veille.regarder_credits())
    veille.tournee_passee()


async def tournee_reguliere() -> None:
    """Toutes les quelques minutes, la tournée des SMS (elle ne fait rien hors des heures d'envoi).
    Entre deux tournées, on lit les réponses des clients toutes les 30 secondes. L'un après l'autre, jamais en
    même temps : une réponse ne peut pas être rangée deux fois."""
    from .sms import prochain_passage
    while True:
        try:
            await asyncio.to_thread(tournee_une_fois)
        except Exception:  # une erreur ne doit jamais arrêter le serveur
            journal.exception("La tournée des SMS a échoué")
        # Calé sur l'horloge (15 h 20, 15 h 30…) : l'écran peut annoncer l'heure exacte du départ.
        prochaine = time.monotonic() + (prochain_passage() - datetime.now(timezone.utc)).total_seconds()
        while (reste := prochaine - time.monotonic()) > 0:
            await asyncio.sleep(min(reste, SMS_REPONSES_SECONDES))
            if SMS_MODE == "ovh" and time.monotonic() < prochaine:
                try:
                    await asyncio.to_thread(reponses_une_fois)
                except Exception as exc:  # OVH ne répond pas : on réessaie dans 30 secondes
                    journal.warning("Lecture des réponses OVH impossible : %s", exc)
                    await asyncio.to_thread(veille.ovh_muet, exc)


@asynccontextmanager
async def cycle_de_vie(_app):
    tache = asyncio.create_task(tournee_reguliere()) if SMS_TOURNEE_MINUTES > 0 else None
    yield
    if tache:
        tache.cancel()


# En ligne, la liste technique des adresses de l'API n'est pas publique.
app = FastAPI(title="Fidia", version="0.1.0", docs_url=None if COOKIE_SECURE else "/api/docs",
              openapi_url=None if COOKIE_SECURE else "/openapi.json", redoc_url=None, lifespan=cycle_de_vie)
# Les fichiers partent compressés : espace.js et style.css pèsent 4 à 5 fois moins.
app.add_middleware(GZipMiddleware, minimum_size=1000)

# V1 : les tables sont créées au démarrage. Plus tard, on passera à des migrations (Alembic).
Base.metadata.create_all(bind=engine)
ajouter_colonnes_manquantes()
try:
    fermer_api_publique()
except Exception:  # jamais une raison de ne pas démarrer
    logger.exception("Fermeture de l'API publique de la base impossible")

if not SECRET_KEY_FIXEE:
    logger.warning("SECRET_KEY n'est pas fixée : les sessions seront perdues à chaque redémarrage.")

# Libellés français des champs, pour des messages d'erreur lisibles.
_CHAMPS = {
    "email": "L'e-mail",
    "mot_de_passe": "Le mot de passe",
    "nom": "Le nom",
    "metier": "Le métier",
    "ville": "La ville",
    "lien_avis_google": "Le lien Google",
    "prix_centimes": "Le prix",
    "rythme_jours": "Le rythme",
    "description": "La description",
    "contact": "Le contact",
    "moment": "Le moment",
    "couleur": "La couleur",
    "phrase": "La phrase",
    "phrase_perso": "Votre phrase",
    "recompense": "La récompense",
    "recompense_perso": "Votre récompense",
    "image": "Le logo",
    "categorie": "La catégorie",
    "formule": "La formule",
    "prenom": "Le prénom",
    "telephone": "Le téléphone",
    "tampons": "Le nombre de tampons",
    "clientes": "La liste des clients",
    "origine": "L'origine",
}


def _message_francais(erreur: dict) -> str:
    champ = str(erreur.get("loc", ["", ""])[-1])
    nom = _CHAMPS.get(champ, "Ce champ")
    type_erreur = erreur.get("type", "")
    contexte = erreur.get("ctx") or {}
    if type_erreur == "value_error":
        return str(contexte.get("error", "Valeur invalide."))
    if type_erreur == "missing":
        return f"{nom} est obligatoire."
    if type_erreur == "string_too_short":
        minimum = contexte.get("min_length", 1)
        if minimum <= 1:
            return f"{nom} est obligatoire."
        return f"{nom} doit faire au moins {minimum} caractères."
    if type_erreur == "string_too_long":
        return f"{nom} est trop long."
    if type_erreur in {"greater_than_equal", "less_than_equal", "int_parsing", "int_type"}:
        return f"{nom} n'est pas valable."
    return f"{nom} n'est pas valable."


@app.exception_handler(RequestValidationError)
async def erreurs_en_francais(_: Request, exc: RequestValidationError) -> JSONResponse:
    erreurs = exc.errors()
    message = _message_francais(erreurs[0]) if erreurs else "Données invalides."
    return JSONResponse(status_code=422, content={"detail": message})


@app.exception_handler(IntegrityError)
async def deja_enregistre(_: Request, exc: IntegrityError) -> JSONResponse:
    """Deux clics (ou deux appareils) ont enregistré la même chose au même moment : la base n'en garde qu'un."""
    logger.warning("Doublon refusé par la base : %s", type(exc.orig).__name__)
    return JSONResponse(status_code=409, content={"detail": "C'est déjà enregistré. Rechargez la page."})


@app.exception_handler(OperationalError)
async def base_occupee(request: Request, exc: OperationalError) -> JSONResponse:
    logger.error("Base injoignable ou occupée sur %s : %s", request.url.path, type(exc.orig).__name__)
    await asyncio.to_thread(veille.page_en_erreur, request.method, chemin_modele(request), exc)
    return JSONResponse(status_code=503, content={"detail": "Fidia est très occupé. Réessayez dans quelques secondes."})


@app.exception_handler(Exception)
async def imprevu(request: Request, exc: Exception) -> JSONResponse:
    await asyncio.to_thread(veille.page_en_erreur, request.method, chemin_modele(request), exc)
    return JSONResponse(status_code=500, content={"detail": "Quelque chose s'est mal passé. L'équipe Fidia est prévenue."})


def chemin_modele(request: Request) -> str:
    """« /api/r/{code} » et pas le vrai code : il ne doit pas partir dans un e-mail."""
    return getattr(request.scope.get("route"), "path", "") or "page inconnue"


@app.api_route("/api/etat", methods=["GET", "HEAD"], include_in_schema=False)
def etat() -> JSONResponse:
    """Pour la surveillance extérieure : 200 si tout va bien, 503 sinon."""
    bon, detail = veille.etat()
    return JSONResponse(status_code=200 if bon else 503, content=detail, headers={"Cache-Control": "no-store"})


@app.get("/api/sante", tags=["Système"])
def sante() -> dict[str, str]:
    return {"statut": "ok"}


@app.get("/api/diagnostic", tags=["Système"])
def diagnostic() -> dict:
    """Chronomètre séparément le code seul et un simple aller-retour vers la base.

    Si « code_seul_ms » est gros : c'est le code. Si « aller_retour_base_ms » est gros : c'est la distance
    entre le serveur et la base. Ne renvoie que des durées, aucune donnée.
    """
    import os
    import statistics

    if depasse("diagnostic", 20, 60):
        raise HTTPException(429, detail="Trop de mesures. Réessayez dans une minute.")

    from sqlalchemy import text as sql

    depart = time.perf_counter()
    total = 0
    for i in range(200_000):
        total += i % 7
    code_seul = (time.perf_counter() - depart) * 1000

    with engine.connect() as cx:
        depart = time.perf_counter()
        cx.execute(sql("SELECT 1"))  # la première sert à ouvrir la connexion
        premiere = (time.perf_counter() - depart) * 1000
        allers_retours = []
        for _ in range(5):
            depart = time.perf_counter()
            cx.execute(sql("SELECT 1"))
            allers_retours.append((time.perf_counter() - depart) * 1000)
    mediane = statistics.median(allers_retours)
    if mediane > 20:
        verdict = (f"Chaque aller-retour vers la base prend {mediane:.0f} ms : le serveur et la base sont loin "
                   f"l'un de l'autre. Le code seul prend {code_seul:.0f} ms.")
    elif code_seul > 50:
        verdict = f"La base répond vite ({mediane:.1f} ms), mais le code seul est lent ({code_seul:.0f} ms)."
    else:
        verdict = f"Tout va bien : la base répond en {mediane:.1f} ms et le code seul prend {code_seul:.0f} ms."
    return {
        "verdict": verdict,
        "code_seul_ms": round(code_seul, 1),
        "aller_retour_base_ms": [round(x, 1) for x in allers_retours],
        "premiere_requete_ms": round(premiere, 1),
        "region_serveur": os.getenv("RENDER_REGION") or "inconnue",
        "base": "sqlite" if engine.dialect.name == "sqlite" else engine.url.host,
    }


app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(demandes.router)
app.include_router(affiche.router)
app.include_router(client.router)
app.include_router(clientes.router)
app.include_router(importer.router)
app.include_router(sms.router)
app.include_router(fermetures.router)
app.include_router(agenda.router)
app.include_router(reponses.router)
app.include_router(reponses.entrant)
app.include_router(reserver.router)

# L'interface du commerçant (pages HTML, CSS, JS). Toujours en dernier.


# Les pages légales (texte rempli avec EDITEUR_NOM, EDITEUR_ADRESSE… du fichier .env).
@app.get("/mentions-legales", include_in_schema=False, response_class=HTMLResponse)
@app.get("/cgu", include_in_schema=False, response_class=HTMLResponse)
@app.get("/confidentialite", include_in_schema=False, response_class=HTMLResponse)
def page_legale(request: Request) -> HTMLResponse:
    return HTMLResponse(legal.page_html(request.url.path.strip("/")))


# QR code d'exemple pour le site vitrine : il mène simplement à l'accueil.
@app.get("/qr-exemple.svg", include_in_schema=False)
def qr_exemple(request: Request) -> Response:
    import io
    import segno
    lien = (URL_PUBLIQUE or str(request.base_url).rstrip("/")) + "/"
    tampon = io.BytesIO()
    segno.make_qr(lien, error="m").save(tampon, kind="svg", scale=10, border=0, dark="#14161A", xmldecl=False, omitsize=True)
    return Response(content=tampon.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


# La page de connexion (l'accueil « / » est le site vitrine).
@app.get("/connexion", include_in_schema=False)
def page_connexion() -> FileResponse:
    return FileResponse(BASE_DIR / "web" / "connexion.html")


# Adresses sans « .html », utilisées par le site vitrine (ex. /inscription?formule=annuel).
@app.get("/inscription", include_in_schema=False)
@app.get("/espace", include_in_schema=False)
def adresse_propre(request: Request) -> RedirectResponse:
    page = {"/inscription": "/inscription.html", "/espace": "/espace.html"}[request.url.path]
    requete = request.url.query
    return RedirectResponse(page + ("?" + requete if requete else ""), status_code=307)


# ----- Mesure : temps de chaque requête et nombre de requêtes SQL -----
# Les requêtes lentes (plus de 300 ms) sont écrites dans les logs de Render, avec le nombre
# de requêtes SQL : c'est ce qui permet de trouver ce qui ralentit l'appli.
_mesure: contextvars.ContextVar[dict | None] = contextvars.ContextVar("mesure", default=None)


@event.listens_for(engine, "before_cursor_execute")
def _compter_sql(*_args, **_kwargs) -> None:
    compteur = _mesure.get()
    if compteur is not None:
        compteur["sql"] += 1


@app.middleware("http")
async def mesurer(request: Request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    compteur = {"sql": 0}
    jeton = _mesure.set(compteur)
    depart = time.perf_counter()
    try:
        reponse = await call_next(request)
    finally:
        _mesure.reset(jeton)
    ms = round((time.perf_counter() - depart) * 1000)
    reponse.headers["Server-Timing"] = f'app;dur={ms};desc="{compteur["sql"]} SQL"'
    if ms > 300:
        logger.warning("LENT %s %s : %d ms, %d requêtes SQL", request.method, request.url.path, ms, compteur["sql"])
    return reponse


CORPS_MAX = 3 * 1024 * 1024  # le plus gros envoi normal est un fichier de clients de 2 Mo
_PROTECTIONS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": "frame-ancestors 'self'; base-uri 'self'; object-src 'none'; form-action 'self'",
}
if COOKIE_SECURE:
    _PROTECTIONS["Strict-Transport-Security"] = "max-age=31536000"


@app.middleware("http")
async def protections(request: Request, call_next):
    """Refuse les envois énormes avant de les lire, et donne au navigateur les consignes de sécurité habituelles."""
    taille = request.headers.get("content-length", "")
    if taille.isdigit() and int(taille) > CORPS_MAX:
        reponse = JSONResponse(status_code=413, content={"detail": "Cet envoi est trop lourd."})
    else:
        reponse = await call_next(request)
    for nom, valeur in _PROTECTIONS.items():
        reponse.headers.setdefault(nom, valeur)
    return reponse


@app.middleware("http")
async def toujours_la_derniere_version(request: Request, call_next):
    """Le navigateur revérifie les pages, scripts et styles à chaque visite : après une mise à jour,
    personne ne reste avec l'ancien JavaScript ou l'ancien CSS en cache."""
    reponse = await call_next(request)
    if not request.url.path.startswith("/api/") and "cache-control" not in reponse.headers:
        reponse.headers["Cache-Control"] = "no-cache"
    return reponse


app.mount("/", StaticFiles(directory=BASE_DIR / "web", html=True), name="web")
