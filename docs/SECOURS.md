# En cas de problème

## Un mail « Alerte Fidia »
Il dit ce qui se passe et quoi faire. Une même alerte ne revient pas avant plusieurs heures.

## Le site ne répond plus
1. Ouvrir https://fidiapro.fr/api/etat : `base: false` veut dire que Supabase ne répond pas, `tournee: false` que les SMS sont arrêtés.
2. Render, service `fidia-fra`, onglet Logs. Après une mise en ligne ratée : Deploys, puis Rollback sur la version d'avant.

## Remettre une sauvegarde
Chaque nuit après 3 h, contact@fidiapro.fr reçoit `fidia-AAAA-MM-JJ.sauvegarde`. Le fichier s'ouvre seulement avec SAUVEGARDE_CLE.
1. Créer une base Postgres NEUVE et vide.
2. Dans `.env` : son adresse dans DATABASE_URL, et SAUVEGARDE_CLE.
3. `python -m app.sauvegarde fidia-2026-12-24.sauvegarde` (refuse d'écrire si la base contient déjà des commerces).
4. Mettre la nouvelle adresse dans Render.

Changer SAUVEGARDE_CLE : garder l'ancienne, les vieux fichiers en ont besoin. Supprimer les sauvegardes de plus de 30 jours :
elles contiennent des clients qui ont pu demander à être effacés.
