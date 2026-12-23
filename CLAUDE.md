# Fidia

SaaS pour petits commerces sur rendez-vous en France (https://fidiapro.fr). Au bon moment, Fidia écrit au client avec des heures libres ; le client choisit et l'agenda se remplit tout seul. Cible : les commerçants sans aucun outil (cahier, téléphone). Première cliente visée : une dermopigmentiste.

Lire `docs/PLAN.md` avant de commencer une tâche. Le mettre à jour quand une tâche est finie.

## Parler avec Saïd
- En français, simple et court, une étape à la fois. Dire ce qu'on va faire avant un gros travail.
- Nouvel écran ou nouvelle présentation : montrer une maquette ordi et téléphone, attendre son accord, puis coder.
- Dire clairement ce qui n'est pas testé ou pas fini.

## Technique
- FastAPI, SQLAlchemy 2, Pydantic 2 dans `app/`. HTML, CSS et JavaScript sans framework dans `web/`. Pas de Node.js dans le projet.
- SQLite en test, Postgres (Supabase) en ligne. Une nouvelle colonne doit être facultative ou avoir une valeur par défaut : elle est ajoutée au démarrage.
- Installer : `pip install -r requirements.txt pytest httpx`. Tester : `python3 -m pytest -q`. Tout doit passer avant de dire que c'est fini, et chaque correction a son test.
- Lancer en local : `DATABASE_URL=sqlite:////tmp/essai.db SMS_MODE=simulation SMS_TOURNEE_MINUTES=0 COOKIE_SECURE=false python3 -m uvicorn app.main:app`
- Repères : `app/sms.py` (tournée), `app/creneaux.py` (heures libres, A/B/C/D), `app/routers/reserver.py` (page du lien), `app/routers/agenda.py`, `app/routers/importer.py`, `app/ovh.py`, `web/assets/espace.js` (espace du commerçant).

## Interdit
- Ne jamais fusionner dans `main` sans l'accord de Saïd : `main` part en ligne tout seul (Render).
- Ne jamais envoyer de vrai SMS ni toucher à la base en ligne. Toujours `SMS_MODE=simulation`.
- Ne jamais écrire de clé, de mot de passe ou de `.env` dans le code, une demande de fusion ou un message.
- Ne jamais relancer un client sans accord SMS, ni après un STOP.
- Dermopigmentation (métier `maquillage`) : ne jamais écrire la prestation dans un SMS.
- Pas de faux avis ni de faux résultats présentés comme vrais.

## Design
- Encre foncée, vert `#0F766E` / `#2DD4BF`, corail `#E5482B` / `#FF7A5C`, crème `#F6F4EF`.
- Sobre et naturel : pas de reflets, lueurs ou décorations. Ni emoji ni flèche dans l'interface. Peu d'informations à la fois.
- Sur ordinateur, tout tient dans l'écran sans défiler (référence : 1536 x 695). Téléphone de référence : 390 x 760.
- Avant de livrer un écran : le regarder en vrai sur les deux tailles et vérifier que rien n'est coupé ni ne déborde.

## À savoir sur les SMS (OVH)
- Numéro court à 5 chiffres : lien interdit, réponses reçues pendant 48 h seulement, même STOP.
- Avec un nom validé (`OVH_EXPEDITEUR=FIDIA`), la relance contient le lien `/r/<code>` au lieu de A, B, C, D.

## Règles de fiabilité (décembre 2026)
- Tester sur SQLite ET sur Postgres : `FIDIA_TEST_PG=postgresql://…/fidia_test python -m pytest -q` (base locale vidée à chaque fois, jamais la vraie).
- Un SMS est réservé dans la base (« encours », clé unique) AVANT d'être envoyé. Ne jamais envoyer d'abord et noter ensuite.
- Toute écriture dans l'agenda passe par `une_a_la_fois(db, commerce_id)`.
- Toute nouvelle tâche automatique est une étape (`_etape`) de la tournée dans app/main.py.
- Toute nouvelle route privée est essayée par un autre commerce dans tests/test_solidite.py.
- Versions exactes dans requirements.txt.
