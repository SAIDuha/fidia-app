"""Lancer la tournée des SMS à la main : python -m app.tournee

Le serveur la lance déjà tout seul toutes les quelques minutes ; ceci sert pour tester,
ou pour un hébergeur qui préfère une tâche planifiée (cron).
"""
from .db import SessionLocal
from .sms import tournee

if __name__ == "__main__":
    with SessionLocal() as db:
        print(tournee(db))
