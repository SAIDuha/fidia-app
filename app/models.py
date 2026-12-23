"""Tables de la base de données."""
import hashlib
import secrets
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String, UniqueConstraint, event, select
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


def nouveau_code_public() -> str:
    """Code court et impossible à deviner, utilisé dans le lien du QR code (ex. /c/k3Xp9QvA2m)."""
    return secrets.token_urlsafe(8)[:10]


class Commerce(Base):
    """Un commerçant client de Fidia (un compte = un commerce)."""

    __tablename__ = "commerces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    nom: Mapped[str] = mapped_column(String(120))
    metier: Mapped[str] = mapped_column(String(40))
    ville: Mapped[str] = mapped_column(String(120), default="")
    lien_avis_google: Mapped[str] = mapped_column(String(500), default="")
    # Formule choisie sur le site vitrine (mensuel, lancement, annuel), vide si aucune.
    # Le paiement viendra plus tard (phase 4) : pour l'instant on la retient.
    formule: Mapped[str] = mapped_column(String(20), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    # Lien public du QR code : /c/<code_public>
    code_public: Mapped[str | None] = mapped_column(String(16), unique=True, index=True, default=nouveau_code_public)

    # Réglages de l'affiche QR
    affiche_couleur: Mapped[str] = mapped_column(String(10), default="ink")
    affiche_phrase: Mapped[str] = mapped_column(String(20), default="creneau")
    affiche_phrase_perso: Mapped[str] = mapped_column(String(80), default="")
    affiche_recompense: Mapped[str] = mapped_column(String(20), default="")
    affiche_recompense_perso: Mapped[str] = mapped_column(String(40), default="")
    # Modèle d'affiche : « classique » (QR + récompense) ou « telephone » (téléphone, motif du métier).
    affiche_modele: Mapped[str] = mapped_column(String(12), default="classique")
    # Logo du commerçant (facultatif), gardé en base pour survivre aux redémarrages de Render.
    logo_donnees: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, default=None)
    logo_type: Mapped[str] = mapped_column(String(40), default="")

    # Page que voit le client après le scan : nombre de tampons de la carte (5, 8 ou 10)
    # et prestations proposées (ids séparés par des virgules ; vide = toutes).
    carte_tampons: Mapped[int] = mapped_column(Integer, default=10)
    # SMS : heure à partir de laquelle la tournée du jour peut envoyer (heure de Paris).
    sms_heure: Mapped[int] = mapped_column(Integer, default=10)
    page_prestations: Mapped[str] = mapped_column(String(2000), default="")
    # Jours fermés chaque semaine (0 = lundi … 5 = samedi), séparés par des virgules. Ex. « 0 » : fermé le lundi.
    jours_fermes: Mapped[str] = mapped_column(String(20), default="")
    # Avis Google : proposer aux clients de laisser un avis (seulement si le lien est rempli).
    avis_actif: Mapped[bool] = mapped_column(Boolean, default=True)
    # Agenda Fidia (facultatif) : horaires d'ouverture, combien de clients en même temps.
    agenda_actif: Mapped[bool] = mapped_column(Boolean, default=False)
    heure_ouverture: Mapped[int] = mapped_column(Integer, default=9)
    heure_fermeture: Mapped[int] = mapped_column(Integer, default=19)
    # Sa pause, en minutes depuis minuit (12 h 30 = 750). Vide : pas de pause, Fidia peut tout proposer.
    pause_debut: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    pause_fin: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    places: Mapped[int] = mapped_column(Integer, default=1)
    # Anti-triche : nombre de jours minimum entre deux tampons pris en scannant l'affiche (0 = pas de délai).
    delai_tampons_jours: Mapped[int] = mapped_column(Integer, default=3)
    # E-mail prouvé par le code à 6 chiffres. Les comptes d'avant le code sont considérés comme confirmés.
    email_confirme: Mapped[bool] = mapped_column(Boolean, default=True)
    # E-mails automatiques : le bilan du lundi (désactivable) et ce qui a déjà été envoyé, pour ne rien envoyer deux fois.
    bilan_mail: Mapped[bool] = mapped_column(Boolean, default=True)
    bilan_semaine_fait: Mapped[str] = mapped_column(String(10), default="")
    reponses_mail_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    alerte_sms_mois: Mapped[str] = mapped_column(String(7), default="")
    relance_affiche_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)

    prestations: Mapped[list["Prestation"]] = relationship(
        back_populates="commerce",
        cascade="all, delete-orphan",
        order_by="Prestation.id",
    )
    fermetures: Mapped[list["Fermeture"]] = relationship(
        cascade="all, delete-orphan",
        order_by="Fermeture.debut",
    )


class Prestation(Base):
    """Une prestation du commerce, avec son prix et son rythme habituel de retour."""

    __tablename__ = "prestations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    nom: Mapped[str] = mapped_column(String(120))
    prix_centimes: Mapped[int] = mapped_column(Integer, default=0)
    # Nombre de jours après lesquels un client revient d'habitude (ex. 21 pour un remplissage).
    # 0 : pas de SMS pour cette prestation (dépose, réparation…).
    rythme_jours: Mapped[int] = mapped_column(Integer)
    # Catégorie, comme sur la carte des tarifs : « Remplissages », « Soins »…
    categorie: Mapped[str] = mapped_column(String(60), default="")
    # Combien de temps elle dure, en minutes (agenda, heures proposées). Vide : la durée habituelle du métier.
    duree: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)

    commerce: Mapped[Commerce] = relationship(back_populates="prestations")


class DemandeMetier(Base):
    """Un visiteur dont le métier n'est pas dans la liste : on le recontacte pour lui préparer un espace."""

    __tablename__ = "demandes_metier"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    description: Mapped[str] = mapped_column(String(500))
    contact: Mapped[str] = mapped_column(String(255))
    # Le moment où la personne préfère être appelée : matin, apres-midi ou soir.
    moment: Mapped[str] = mapped_column(String(20), default="")
    traitee: Mapped[bool] = mapped_column(default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


def nouveau_jeton_client() -> str:
    return secrets.token_urlsafe(24)


class ImportClientes(Base):
    """Un ajout de clientes par le commerçant : un fichier importé, ou une liste tapée à la main.

    Garde la preuve que le commerçant a certifié que ce sont ses clientes (RGPD), et la demande
    du message d'accueil, qui ne part qu'une seule fois.
    """

    __tablename__ = "imports_clientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    # « fichier » ou « main »
    origine: Mapped[str] = mapped_column(String(10), default="fichier")
    nom_fichier: Mapped[str] = mapped_column(String(200), default="")
    nombre: Mapped[int] = mapped_column(Integer, default=0)
    # Le commerçant a coché « Ce sont mes clientes » à ce moment-là.
    certifie_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    # Il a aussi certifié qu'ils ont accepté de recevoir ses SMS (jamais coché d'avance).
    accord_certifie: Mapped[bool] = mapped_column(Boolean, default=False)
    # Le commerçant a demandé le message d'accueil (une seule fois par import).
    accueil_demande_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class Client(Base):
    """Un client du commerce : venu en scannant l'affiche, importé d'un fichier ou ajouté à la main."""

    __tablename__ = "clients"
    __table_args__ = (UniqueConstraint("commerce_id", "telephone", name="un_numero_par_commerce"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    prenom: Mapped[str] = mapped_column(String(40))
    # Nom de famille, facultatif : sert à distinguer deux Sarah dans la liste (jamais dans les SMS).
    nom: Mapped[str] = mapped_column(String(40), default="")
    # Comment la cliente est arrivée sur Fidia : « affiche », « import » ou « main ».
    origine: Mapped[str] = mapped_column(String(10), default="affiche")
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("imports_clientes.id", ondelete="SET NULL"), nullable=True, default=None
    )
    # Message d'accueil après un import : demandé le…, puis réellement envoyé le… (une seule fois).
    accueil_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    accueil_envoye_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    # Premier jour où le client a ouvert sa carte depuis le lien du message d'accueil.
    carte_ouverte_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    avis_clique_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    # Numéro au format international : +33612345678.
    telephone: Mapped[str] = mapped_column(String(20))
    # Accord pour recevoir les SMS du commerce (jamais coché d'avance), et sa date.
    accord_sms: Mapped[bool] = mapped_column(Boolean, default=False)
    accord_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    # Client importé : sa dernière visite d'avant Fidia, et sa prestation. Elle sert à le relancer au bon moment,
    # sans compter comme un passage (ni tampon, ni chiffre d'affaires). Une vraie visite la remplace.
    avant_le: Mapped[date | None] = mapped_column(Date, nullable=True, default=None)
    avant_prestation_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    avant_prestation_nom: Mapped[str] = mapped_column(String(120), default="")
    # Le client a répondu STOP : plus aucun SMS.
    stop: Mapped[bool] = mapped_column(Boolean, default=False)
    # Garde la trace du téléphone du client (cookie) pour le reconnaître au scan suivant.
    jeton: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=nouveau_jeton_client)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    visites: Mapped[list["Visite"]] = relationship(
        back_populates="client", cascade="all, delete-orphan", order_by="Visite.le"
    )


def empreinte_numero(telephone: str) -> str:
    return hashlib.sha256(("fidia-stop:" + telephone).encode()).hexdigest()


class NumeroStop(Base):
    """Un client supprimé qui ne voulait plus de SMS. On ne garde que l'empreinte de son numéro, jamais le numéro :
    si le commerçant le rajoute, ses SMS restent coupés."""

    __tablename__ = "numeros_stop"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    empreinte: Mapped[str] = mapped_column(String(64), index=True)


@event.listens_for(Client, "before_insert")
def _respecter_un_ancien_stop(_mapper, connexion, client: Client) -> None:
    """À la création d'un client, d'où qu'il vienne. S'il vient de cocher la case lui-même, son accord compte."""
    if client.stop or (client.accord_sms and client.origine in (None, "affiche")):  # un accord certifié par le commerçant ne suffit pas
        return
    if connexion.execute(select(NumeroStop.id).where(
            NumeroStop.commerce_id == client.commerce_id,
            NumeroStop.empreinte == empreinte_numero(client.telephone)).limit(1)).first():
        client.stop = True


class Visite(Base):
    """Un passage du client, enregistré par le scan de l'affiche."""

    __tablename__ = "visites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    # La prestation choisie (vide pour « Autre ») ; son nom est gardé même si elle est supprimée ensuite.
    prestation_id: Mapped[int | None] = mapped_column(
        ForeignKey("prestations.id", ondelete="SET NULL"), nullable=True, default=None
    )
    prestation_nom: Mapped[str] = mapped_column(String(120), default="")
    # Rempli quand cette visite complète la carte : le client le montre au comptoir.
    code_recompense: Mapped[str] = mapped_column(String(8), default="")
    # Quand le commerçant a validé ce code au comptoir (vide tant qu'il n'a pas servi).
    code_utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)

    client: Mapped[Client] = relationship(back_populates="visites")


class Sms(Base):
    """Un SMS envoyé (ou simulé, ou bloqué) par Fidia pour un commerce : le journal des envois."""

    __tablename__ = "sms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("clients.id", ondelete="SET NULL"), nullable=True)
    # « relance » (Répondez OUI) ou « accueil » (après un import, avec le lien vers la carte)
    sorte: Mapped[str] = mapped_column(String(12))
    texte: Mapped[str] = mapped_column(String(640))
    # « court » (numéro à 5 chiffres, on peut répondre) ou « nom » (nom du commerce, avec lien possible)
    expediteur: Mapped[str] = mapped_column(String(8))
    telephone: Mapped[str] = mapped_column(String(20))
    # Combien de SMS ce message compte (un message long en compte plusieurs).
    morceaux: Mapped[int] = mapped_column(Integer, default=1)
    # « simule », « envoye », « echec » ou « quota » (pas envoyé : plus de SMS ce mois-ci)
    statut: Mapped[str] = mapped_column(String(10))
    erreur: Mapped[str] = mapped_column(String(300), default="")
    # La prestation qui a déclenché la relance (vide pour un message d'accueil).
    prestation: Mapped[str] = mapped_column(String(120), default="")
    # Empêche d'envoyer deux fois la même chose (ex. « relance:12:2026-12-03 »).
    cle: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True, default=None)
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)


class Reponse(Base):
    """Un SMS reçu d'un client, en réponse à une relance (« OUI », « STOP », ou autre chose)."""

    __tablename__ = "reponses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int | None] = mapped_column(
        ForeignKey("clients.id", ondelete="SET NULL"), nullable=True, default=None, index=True
    )
    # Le SMS auquel le client répond (le dernier qu'on lui a envoyé).
    sms_id: Mapped[int | None] = mapped_column(ForeignKey("sms.id", ondelete="SET NULL"), nullable=True, default=None)
    telephone: Mapped[str] = mapped_column(String(20))
    texte: Mapped[str] = mapped_column(String(640))
    sorte: Mapped[str] = mapped_column(String(10))  # "oui" | "stop" | "autre"
    issue: Mapped[str] = mapped_column(String(200), default="")   # ce que Fidia a fait tout seul (voir creneaux.py)
    suite: Mapped[str] = mapped_column(String(640), default="")   # le SMS que Fidia a renvoyé
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    mail_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)  # signalée par e-mail
    ident_ovh: Mapped[str | None] = mapped_column(String(40), nullable=True, default=None)  # son numéro chez OVH
    recue_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)


class JetonMotDePasse(Base):
    """Un lien « nouveau mot de passe » envoyé par e-mail : valable 1 heure, une seule fois.
    On ne garde que l'empreinte du jeton, jamais le jeton lui-même."""

    __tablename__ = "jetons_mot_de_passe"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    empreinte: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class Fermeture(Base):
    """Des jours de fermeture (vacances, formation…) : aucun SMS ne part, ils attendent la réouverture."""

    __tablename__ = "fermetures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    debut: Mapped[date] = mapped_column(Date)
    fin: Mapped[date] = mapped_column(Date)
    motif: Mapped[str] = mapped_column(String(80), default="")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)


class RendezVous(Base):
    """Un rendez-vous noté dans l'agenda Fidia. Tant qu'il est à venir, le client n'est pas relancé.
    « Venu » ajoute sa visite (et son tampon) comme s'il avait scanné l'affiche."""

    __tablename__ = "rendez_vous"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    prestation_id: Mapped[int | None] = mapped_column(ForeignKey("prestations.id", ondelete="SET NULL"), nullable=True)
    prestation_nom: Mapped[str] = mapped_column(String(120), default="")
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duree: Mapped[int] = mapped_column(Integer, default=60)  # minutes
    venu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    absent_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    par_sms: Mapped[bool] = mapped_column(Boolean, default=False)  # pris tout seul, en répondant à une relance
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)

    client: Mapped["Client"] = relationship()


class Proposition(Base):
    """Les heures proposées à un client dans un SMS (A, B, C). Voir creneaux.py."""

    __tablename__ = "propositions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), index=True)
    sms_id: Mapped[int | None] = mapped_column(ForeignKey("sms.id", ondelete="SET NULL"), nullable=True, index=True)
    # L'adresse de la page où il choisit son heure : fidiapro.fr/r/<code>
    code: Mapped[str | None] = mapped_column(String(16), index=True, nullable=True, default=None)
    creneaux: Mapped[str] = mapped_column(String(120))  # heure de Paris : « 2026-12-24T10:00,2026-12-26T16:00 »
    duree: Mapped[int] = mapped_column(Integer, default=60)
    prestation_nom: Mapped[str] = mapped_column(String(120), default="")
    tour: Mapped[int] = mapped_column(Integer, default=1)        # 2 : il a déjà répondu « autre » une fois
    etat: Mapped[str] = mapped_column(String(10), default="ouverte")  # « ouverte », « prise » ou « fermee »
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant, index=True)

    def heures(self) -> list[datetime]:
        return [datetime.fromisoformat(x) for x in self.creneaux.split(",") if x]


class Repere(Base):
    """Ce que le serveur a fait en dernier (« sauvegarde », « alerte:credits »…), pour s'en souvenir après un redémarrage."""

    __tablename__ = "reperes"

    nom: Mapped[str] = mapped_column(String(60), primary_key=True)
    le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
    valeur: Mapped[str] = mapped_column(String(300), default="")


class CodeEmail(Base):
    """Le code à 6 chiffres envoyé par e-mail à l'inscription. On ne garde que son empreinte."""

    __tablename__ = "codes_email"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commerce_id: Mapped[int] = mapped_column(ForeignKey("commerces.id", ondelete="CASCADE"), index=True)
    empreinte: Mapped[str] = mapped_column(String(64))
    essais: Mapped[int] = mapped_column(Integer, default=0)
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    utilise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=maintenant)
