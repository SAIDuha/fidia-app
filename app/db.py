"""Connexion à la base de données (SQLAlchemy 2)."""
from collections.abc import Iterator

from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATABASE_URL

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False}, pool_pre_ping=True)
else:
    # Supabase gratuit : 15 connexions en tout. À chaque mise en ligne, l'ancien et le nouveau serveur tournent
    # ensemble une minute : chacun n'en prend donc que 7 au plus.
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=4, max_overflow=3, pool_timeout=15,
                           pool_recycle=1800, connect_args={"connect_timeout": 10, "keepalives": 1, "keepalives_idle": 30})

    @event.listens_for(engine, "connect")
    def _garde_fous(connexion, _):
        """Une requête bloquée est abandonnée, au lieu de bloquer tout le site."""
        avant, connexion.autocommit = connexion.autocommit, True
        with connexion.cursor() as c:
            c.execute("SET statement_timeout = '30s'")
            c.execute("SET lock_timeout = '10s'")
            c.execute("SET idle_in_transaction_session_timeout = '3min'")
        connexion.autocommit = avant

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """Donne une session de base de données à une route, puis la ferme."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ajouter_colonnes_manquantes() -> None:
    """Petite migration automatique : ajoute aux tables existantes les colonnes nouvelles.

    Évite de supprimer fidia.db à chaque nouvelle version. Ne supprime ni ne modifie jamais
    une colonne existante. (Plus tard, on passera à de vraies migrations avec Alembic.)
    """
    inspecteur = inspect(engine)
    with engine.begin() as cx:
        for table in Base.metadata.sorted_tables:
            if not inspecteur.has_table(table.name):
                continue
            existantes = {c["name"] for c in inspecteur.get_columns(table.name)}
            for colonne in table.columns:
                if colonne.name in existantes:
                    continue
                type_sql = colonne.type.compile(dialect=engine.dialect)
                defaut = ""
                valeur = getattr(colonne.default, "arg", None)
                if isinstance(valeur, bool):
                    defaut = " DEFAULT " + ("TRUE" if valeur else "FALSE")
                elif isinstance(valeur, (int, float)):
                    defaut = f" DEFAULT {valeur}"
                elif isinstance(valeur, str):
                    defaut = " DEFAULT '" + valeur.replace("'", "''") + "'"
                cx.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{colonne.name}" {type_sql}{defaut}'))


_VERROU_TOURNEE = 716_001


@contextmanager
def seul_a_tourner() -> Iterator[bool]:
    """Vrai si ce serveur est le seul à faire la tournée. Pendant une mise en ligne, deux serveurs tournent en même temps :
    sans ce verrou, une réponse de client pourrait être traitée deux fois. Rendu tout seul si le serveur s'arrête."""
    if engine.dialect.name != "postgresql":
        yield True
        return
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as cx:
        obtenu = bool(cx.scalar(text("SELECT pg_try_advisory_lock(:n)"), {"n": _VERROU_TOURNEE}))
        try:
            yield obtenu
        finally:
            if obtenu:
                try:
                    cx.execute(text("SELECT pg_advisory_unlock(:n)"), {"n": _VERROU_TOURNEE})
                except Exception:  # connexion coupée : Postgres a déjà rendu le verrou
                    cx.invalidate()


def une_a_la_fois(db: Session, commerce_id: int) -> None:
    """Une seule modification de l'agenda à la fois par commerce, jusqu'au prochain commit : deux personnes ne peuvent
    pas prendre la même heure à la même seconde."""
    from .models import Commerce
    from sqlalchemy import select
    db.execute(select(Commerce.id).where(Commerce.id == commerce_id).with_for_update())


def fermer_api_publique() -> int:
    """Supabase peut servir chaque table à qui a sa clé « publique ». Fidia ne s'en sert pas : on ferme cette porte
    (row level security, sans aucune autorisation). Fidia, propriétaire des tables, n'est pas concernée."""
    if engine.dialect.name != "postgresql":
        return 0
    with engine.begin() as cx:
        ouvertes = list(cx.scalars(text(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace JOIN pg_roles r ON r.oid = c.relowner "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' AND NOT c.relrowsecurity AND r.rolname = current_user")))
        for table in ouvertes:
            if table in Base.metadata.tables:
                cx.execute(text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))
    return len(ouvertes)
