"""Connexion à la base de données (SQLAlchemy 2)."""
from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATABASE_URL

_options = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_options, pool_pre_ping=True)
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
