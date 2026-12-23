"""Réglages de Fidia, lus dans les variables d'environnement (fichier .env en local)."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _charger_env() -> None:
    """Lit le fichier .env à la racine du projet, s'il existe (sans dépendance externe)."""
    fichier = BASE_DIR / ".env"
    if not fichier.exists():
        return
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, valeur = ligne.split("=", 1)
        valeur = valeur.strip().strip('"').strip("'")
        if valeur:  # une ligne vide dans .env garde la valeur par défaut
            os.environ.setdefault(cle.strip(), valeur)


_charger_env()

# Base de données : SQLite en local si rien n'est précisé, PostgreSQL sur Render.
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'fidia.db'}"
# Render fournit parfois une adresse "postgres://", que SQLAlchemy n'accepte plus.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# Clé qui signe les sessions. En production, elle DOIT être fixée dans les variables d'environnement.
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(48)
SECRET_KEY_FIXEE = bool(os.getenv("SECRET_KEY"))

# Cookie de session : "secure" (HTTPS seulement) en production.
COOKIE_SECURE = (os.getenv("COOKIE_SECURE") or "false").lower() == "true"
SESSION_JOURS = int(os.getenv("SESSION_JOURS") or "30")

# Adresse publique du site, utilisée dans le QR code des affiches (ex. https://app.fidia.fr).
# Vide en local : on prend l'adresse de la requête (http://127.0.0.1:8000).
URL_PUBLIQUE = (os.getenv("URL_PUBLIQUE") or "").rstrip("/")

# Envoi des SMS : « simulation » (rien ne part, tout est noté dans le journal) ou « ovh ».
SMS_MODE = (os.getenv("SMS_MODE") or "simulation").lower()
# SMS par mois et par commerce, tant que les formules ne fixent pas le leur.
SMS_QUOTA_MOIS = int(os.getenv("SMS_QUOTA_MOIS") or "300")
# La tournée des SMS tourne toute seule dans le serveur, toutes les N minutes (0 = jamais).
SMS_TOURNEE_MINUTES = int(os.getenv("SMS_TOURNEE_MINUTES") or "10")
# Les réponses des clients sont lues chez OVH bien plus souvent, toutes les N secondes.
SMS_REPONSES_SECONDES = max(15, int(os.getenv("SMS_REPONSES_SECONDES") or "30"))
# Clé secrète que le fournisseur de SMS ajoute à l'adresse des réponses reçues (?cle=…). Vide : adresse fermée.
SMS_CLE_ENTRANT = os.getenv("SMS_CLE_ENTRANT") or ""

# OVH (SMS_MODE=ovh). Les clés se créent sur https://eu.api.ovh.com/createToken/ (voir le README).
OVH_ENDPOINT = os.getenv("OVH_ENDPOINT") or "ovh-eu"
OVH_APPLICATION_KEY = os.getenv("OVH_APPLICATION_KEY") or ""
OVH_APPLICATION_SECRET = os.getenv("OVH_APPLICATION_SECRET") or ""
OVH_CONSUMER_KEY = os.getenv("OVH_CONSUMER_KEY") or ""
OVH_SMS_COMPTE = os.getenv("OVH_SMS_COMPTE") or ""        # ex. sms-ab12345-1 ; vide = le premier compte trouvé
OVH_EXPEDITEUR = os.getenv("OVH_EXPEDITEUR") or ""        # nom d'expéditeur validé chez OVH (ex. FIDIA), pour les SMS avec lien

# E-mails (mot de passe oublié). Avec l'adresse OVH contact@fidiapro.fr : SMTP_HOTE=ssl0.ovh.net, SMTP_PORT=465.
# Sans SMTP_HOTE, l'e-mail n'est pas envoyé : il est écrit dans la console du serveur (pratique en local).
SMTP_HOTE = os.getenv("SMTP_HOTE") or ""
SMTP_PORT = int(os.getenv("SMTP_PORT") or "465")
SMTP_UTILISATEUR = os.getenv("SMTP_UTILISATEUR") or ""
SMTP_MOT_DE_PASSE = os.getenv("SMTP_MOT_DE_PASSE") or ""
SMTP_EXPEDITEUR = os.getenv("SMTP_EXPEDITEUR") or SMTP_UTILISATEUR or "Fidia <contact@fidiapro.fr>"

# La sauvegarde de chaque nuit, envoyée à CONTACT_EMAIL dans un fichier chiffré avec cette phrase (16 caractères au moins).
SAUVEGARDE_CLE = (os.getenv("SAUVEGARDE_CLE") or "").strip()

# Pages légales : qui publie Fidia. Avant le vrai lancement, la loi demande un nom, une adresse et un téléphone.
EDITEUR_NOM = os.getenv("EDITEUR_NOM") or "L'équipe Fidia"
EDITEUR_ADRESSE = os.getenv("EDITEUR_ADRESSE") or ""
EDITEUR_TELEPHONE = os.getenv("EDITEUR_TELEPHONE") or ""
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL") or "contact@fidiapro.fr"

# Anti-triche sur la page client : tampon seulement aux heures d'ouverture, et un délai entre deux tampons.
# Désactivé dans la plupart des tests (ils tamponnent à n'importe quelle heure).
CONTROLE_TAMPONS = (os.getenv("CONTROLE_TAMPONS") or "true").lower() != "false"

# Inscription : vérifier que le domaine de l'e-mail sait recevoir des mails (DNS). Coupé dans les tests.
VERIFIER_DNS_EMAIL = (os.getenv("VERIFIER_DNS_EMAIL") or "true").lower() not in ("0", "false", "non", "no")
