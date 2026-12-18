# Fidia · l'appli

Le serveur (FastAPI) et l'espace commerçant de Fidia.

**Étape 1 (cette version)** : création de compte, connexion, profil du commerce, prestations rangées par catégorie avec leur prix et leur rythme de retour (0 = pas de SMS), affiche avec QR code.

## Lancer Fidia sur ton PC (Windows)

Ouvre un terminal dans le dossier `fidia-app`, puis :

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Ouvre ensuite http://localhost:8000 dans ton navigateur.

- Les fois suivantes, seules les 2 dernières commandes sont nécessaires (`activate` puis `uvicorn`).
- Si `python` ne marche pas, remplace-le par `py`.
- En local, la base de données est un simple fichier `fidia.db`, créé tout seul. Pour repartir de zéro, arrête le serveur et supprime ce fichier.
- La documentation de l'API, où tu peux tester chaque route : http://localhost:8000/api/docs

## Organisation

```
app/
  main.py          démarrage du serveur, erreurs en français
  config.py        réglages (lus dans .env)
  db.py            connexion à la base de données
  models.py        tables : commerces, prestations
  schemas.py       vérification des données reçues
  security.py      mots de passe et sessions
  metiers.py       métiers et prestations proposées par défaut
  affiche.py       phrases d'accroche et récompenses de l'affiche
  routers/
    auth.py        inscription, connexion, déconnexion
    commerce.py    profil du commerce, prestations, résultats du comptoir
    affiche.py     affiche QR : réglages, logo, QR code
    demandes.py    métiers absents de la liste
web/
  index.html       connexion
  inscription.html création de compte, une question à la fois
  espace.html      espace du commerçant : Comptoir, Clientes, Prestations, Mon affiche, Mon commerce
  assets/          style.css, api.js, espace.js
```

## Routes de l'API

| Méthode | Route | Rôle |
|---|---|---|
| POST | /api/auth/inscription | Crée le compte et ouvre la session |
| POST | /api/auth/connexion | Ouvre la session |
| POST | /api/auth/deconnexion | Ferme la session |
| GET | /api/metiers | Liste des métiers |
| GET / PUT | /api/moi | Lire / modifier le commerce connecté |
| GET | /api/comptoir | Résultats du mois (à zéro jusqu'à l'étape 2) |
| POST | /api/prestations | Ajouter une prestation |
| PUT / DELETE | /api/prestations/{id} | Modifier / supprimer une prestation |
| GET / PUT | /api/affiche | Réglages de l'affiche QR (couleur, phrase, récompense) |
| PUT / GET / DELETE | /api/affiche/logo | Logo du commerçant (1 Mo max) |
| GET | /api/affiche/qr.svg | QR code du commerce (correction H, logo Fidia au centre) |
| GET | /c/{code} | Page ouverte au scan du QR (provisoire, étape 2) |
| POST | /api/demandes-metier | Un visiteur dont le métier n'est pas dans la liste demande à être recontacté |

## Notes

- Les demandes « Mon métier n'est pas dans la liste » sont enregistrées dans la table `demandes_metier` et s'affichent aussi dans le terminal du serveur.

- Mots de passe : hachés en PBKDF2-SHA256, jamais stockés en clair.
- Session : cookie `HttpOnly` signé, valable 30 jours.
- Les tables sont créées au démarrage, et les nouvelles colonnes sont ajoutées automatiquement aux tables existantes : plus besoin de supprimer `fidia.db` après une mise à jour. Plus tard, on passera à de vraies migrations (Alembic).
- Le QR code pointe vers l'adresse du serveur. En local, c'est http://localhost:8000, qu'un téléphone ne peut pas ouvrir : il marchera une fois l'appli en ligne.
- « Télécharger en PDF » ouvre l'impression du navigateur, réglée en A5 avec seulement l'affiche : choisir « Enregistrer au format PDF ».

## Prochaine étape

Étape 2 : le QR code du commerce, la page que la cliente voit en le scannant, et la carte de tampons.

## Tests automatiques

```
pip install -r requirements-dev.txt
pytest
```

Les tests créent leur propre base temporaire : ton `fidia.db` n'est jamais touché. Ils vérifient l'inscription, la connexion (et le blocage après 5 erreurs), les prestations, le QR code, la page de scan et la mise à jour automatique d'une ancienne base.


`tests/test_scenarios.py` est le grand test : des histoires complètes (une cliente fidèle jusqu'à sa carte pleine, un téléphone prêté, l'accord SMS et le STOP, les colonnes selon les dates, 1 500 clientes page par page, tous les fichiers qu'on peut recevoir à l'import, une cliente importée qui ouvre son lien puis vient au comptoir, les cloisons entre commerces). Pour le lancer seul : `python -m pytest tests/test_scenarios.py -v`.
## Vérifications à faire à la main après une mise à jour

1. `uvicorn app.main:app --reload` démarre sans erreur.
2. Connexion avec ton compte : l'espace s'ouvre.
3. Prestations : tes anciennes prestations sont dans « Mes prestations » ; changer un prix, puis recharger la page : le prix est gardé.
4. Mon affiche : le QR s'affiche ; « Télécharger en PDF » sort une seule page A5.
5. Se tromper 5 fois de mot de passe : la 6e tentative affiche « Trop d'essais ».
6. Ouvrir http://127.0.0.1:8000/inscription?formule=annuel : on arrive sur l'inscription.

## Mise en ligne : à ne pas oublier

- `URL_PUBLIQUE` (ex. `https://app.fidia.fr`) doit être fixée **avant d'imprimer la moindre affiche** : c'est l'adresse écrite dans le QR code.
- `SECRET_KEY` fixée, `COOKIE_SECURE=true`.
- Le blocage des essais de connexion est gardé en mémoire : il suffit tant qu'il n'y a qu'un seul serveur.

## Page client (scan de l'affiche)

| Route | Rôle |
| --- | --- |
| `GET /c/{code}` | La page que le client ouvre en scannant le QR (`web/c.html`) |
| `GET /api/c/{code}` | Le commerce, sa carte, et le client s'il est reconnu (cookie) |
| `POST /api/c/{code}/visite` | Enregistre la visite : prénom + portable la 1re fois, puis un clic |
| `POST /api/c/{code}/oublier` | « Ce n'est pas moi » |
| `GET /c/{code}/logo` | Logo du commerce, public |

Règles : un seul tampon par jour et par client ; portables français seulement (06/07) ; la case d'accord SMS n'est jamais cochée d'avance ; 20 nouveaux clients par heure au maximum depuis une même adresse IP.

Le commerçant règle la page dans **Mon affiche › La page client** : récompense (la même que sur l'affiche), nombre de tampons (5, 8 ou 10), prestations proposées. Le logo Fidia est toujours affiché (carte et bas de page).

Pour tester sur ton téléphone en local : lance `uvicorn app.main:app --reload --host 0.0.0.0`, mets `URL_PUBLIQUE=http://<IP-de-ton-PC>:8000` dans `.env`, et scanne le QR depuis le même Wi-Fi.

## Onglet Clientes

| Route | Rôle |
| --- | --- |
| `GET /api/clients/vue` | Les nombres : total, par colonne (aujourd'hui, cette semaine, plus tard, sans SMS) et par mois |
| `GET /api/clients/liste?colonne=&page=&par=&mois=` | Une page d'une colonne (le serveur n'envoie que ce qui s'affiche) |
| `GET /api/clients/recherche?q=` | Recherche par prénom (sans accents) ou numéro, 30 résultats au plus |
| `GET /api/clients/{id}?page=` | La fiche : carte en cours, cartes gagnées, habitude, historique par pages de 4 |
| `PUT /api/clients/{id}` | Corriger le prénom ou le nom, couper les SMS |
| `POST /api/clients/{id}/visites` | Ajouter une visite à la main (un tampon par jour) |
| `GET /api/codes/{code}` | Vérifie un code de récompense montré au comptoir |
| `POST /api/codes/{code}/utiliser` | Marque le code comme utilisé (une seule fois) |

L'écran range les clientes en 4 colonnes : Aujourd'hui (à relancer), Cette semaine, Plus tard, Sans SMS (pas d'accord, STOP ou prestation sans relance). L'envoi réel des SMS arrive à l'étape 1.8.

## Ajouter des clientes (import d'un fichier ou à la main)

Bouton « Ajouter des clientes » dans l'onglet Clientes. Quatre étapes : déposer un fichier (ou taper à la main), vérifier les colonnes, message d'accueil, terminé. On ne garde que le prénom, le nom (facultatif) et le portable.

| Route | Rôle |
| --- | --- |
| `POST /api/import/lire?nom=` | Le fichier arrive tel quel (.xlsx ou .csv, 2 Mo, 5 000 lignes au plus) ; rend les colonnes, les lignes et où Fidia a trouvé prénom, nom et téléphone |
| `POST /api/import/analyser` | Compte les prêtes, celles déjà chez vous et celles laissées de côté (sans prénom ou sans portable) |
| `POST /api/import/ajouter` | Ajoute les clientes ; refusé si « Ce sont mes clientes » n'est pas coché. Garde la preuve (table `imports_clientes`) |
| `POST /api/import/{id}/accueil` | Prépare le message d'accueil, une seule fois par ajout et par cliente (envoi réel à l'étape 1.8) |
| `GET /api/c/{code}?j=…` | Le lien du message d'accueil : ouvre la carte de la cliente, déjà reconnue, **sans tampon** |
| `POST /api/c/{code}/accord` | La cliente accepte les SMS depuis ce lien |

Chaque cliente garde son origine : `affiche`, `import` ou `main`. Une cliente importée qui scanne ensuite l'affiche est retrouvée par son numéro (pas de doublon) : sa visite devient son premier tampon.

Excel range parfois les numéros en nombres et perd le 0 : 612345678 est relu comme 06 12 34 56 78. Les anciens fichiers .xls ne sont pas lus : les enregistrer en .xlsx ou .csv.

## Les SMS (tournée automatique)

Toutes les 10 minutes, le serveur regarde s'il y a des SMS à faire partir. Rien ne part le dimanche, ni avant l'heure choisie par le commerçant (10 h par défaut), ni après 20 h.

- **Relance** : le jour prévu (selon le rythme de la prestation), un SMS « Répondez OUI ». Une seule relance par visite. Jamais sans accord, jamais après un STOP.
- **Message d'accueil** : quand le commerçant l'a demandé après un import, une seule fois par client, avec le lien vers sa carte.
- **Quota** : 300 SMS par mois par défaut (`SMS_QUOTA_MOIS`). Au-delà, rien ne part ; les SMS bloqués repartent dès qu'il y a de nouveau des SMS.

Pour l'instant `SMS_MODE=simulation` : **aucun SMS ne part vraiment**, tout est noté dans le journal (table `sms`). L'envoi par OVH sera branché quand le compte existera.

| Route | Rôle |
|---|---|
| `GET /api/sms` | Mode, quota, SMS du mois, ce qui part aujourd'hui, journal |
| `GET /api/sms/semaine?debut=AAAA-MM-JJ` | Les SMS d'une semaine (lundi à samedi) : partis les jours passés, prévus les jours à venir. De l'inscription jusqu'à un an plus tard |
| `PUT /api/sms/reglages` | Heure d'envoi (8 h à 19 h) |
| `POST /api/sms/tournee` | En simulation seulement : lancer la tournée tout de suite |

Lancer la tournée à la main : `python -m app.tournee`. Tests : `python -m pytest tests/test_sms.py -v`.

Onglet **Messages** : une colonne par jour, du lundi au samedi. On agrandit un jour en cliquant sur son titre. « Précédente », « Suivante » ou la liste des semaines pour aller à n'importe quelle semaine, de l'inscription à un an plus tard. Dans le futur, Fidia ne montre que la prochaine relance de chaque client (si le client revient avant, elle se décale).

## Les réponses des clients

Le client répond au SMS de relance (numéro court). Fidia range sa réponse :

- **OUI** (« oui », « Oui !! », « ok oui », « d'accord »…) : dans **À traiter**, en haut. La gérante l'appelle, puis clique sur « C'est fait ».
- **STOP** : plus aucun SMS pour ce client, tout seul. Rien à faire.
- **Autre chose** (« je peux samedi ? ») : dans **À traiter**, sous les OUI.

La réponse va au commerce qui a écrit en dernier à ce numéro. « Traités » et « STOP » montrent les 30 derniers jours ; la recherche remonte tout l'historique. La dernière réponse apparaît aussi sur la fiche du client.

| Route | Rôle |
|---|---|
| `GET /api/reponses?q=` | À traiter, Traités, STOP (et la recherche) |
| `GET /api/reponses/compte` | Le nombre à traiter (pastille de l'onglet Messages) |
| `POST /api/reponses/{id}/traitee` | « C'est fait » ou « Remettre à traiter » |
| `POST /api/reponses/simuler` | Mode test : faire comme si un client répondait |
| `/api/sms/entrant?cle=…` | Pour OVH (plus tard) : fermée tant que `SMS_CLE_ENTRANT` est vide |

## Le Comptoir (tableau de bord)

La première page. Un clic sur un bloc l'agrandit (Échap ou « Réduire » pour revenir).

- **Ramené** : la somme des prix des prestations des clients revenus grâce à Fidia, avec la courbe jour par jour comparée à la période d'avant.
- **La règle** : un client compte quand il repasse (scan de l'affiche) dans les 30 jours après un SMS de relance. Un SMS compte au plus un retour.
- **À traiter**, **taux de retour**, **parcours** (relancés, oui, revenus), **ce qui rapporte**, **aujourd'hui**, **les 7 prochains jours**, **SMS du mois**.

`GET /api/comptoir?periode=semaine|mois|annee`.

## Brancher OVH (les vrais SMS)

1. Commander un pack de crédits SMS sur ovhcloud.com (cela crée un compte SMS `sms-xx12345-1`).
2. Créer les clés sur https://eu.api.ovh.com/createToken/ avec les droits `GET`, `POST`, `PUT`, `DELETE` sur `/sms/*`.
3. (Pour les messages d'accueil) Créer un expéditeur, par ex. `FIDIA`, dans l'espace client OVH > SMS > Expéditeurs, et attendre sa validation.
4. Dans `.env` : `SMS_MODE=ovh` et les lignes `OVH_...` (voir `.env.example`).
5. `pip install -r requirements.txt`, puis `python -m app.essai_ovh 06XXXXXXXX` : affiche les crédits et envoie un SMS de test.

En mode OVH : la relance part d'un numéro court (on peut y répondre, pas de lien possible), le message d'accueil part du nom d'expéditeur. OVH ajoute lui-même « STOP au 36xxx ». À chaque tournée, Fidia relève les réponses et la liste des STOP chez OVH.

**Attention** : en mode OVH, de vrais SMS partent vers les vrais numéros de la base. En local, teste avec une base qui ne contient que ton propre numéro.

## Mot de passe oublié

Sur la page de connexion, « Mot de passe oublié » : Fidia envoie un lien par e-mail (valable 1 heure, une seule fois, 3 demandes par heure au plus). Le lien rouvre la page de connexion, qui demande le nouveau mot de passe deux fois, puis connecte.

Sans `SMTP_HOTE` dans `.env`, l'e-mail n'est pas envoyé : il s'affiche dans la console du serveur (le lien est dedans). Pour l'envoyer vraiment avec l'adresse OVH : `SMTP_HOTE=ssl0.ovh.net`, `SMTP_PORT=465`, l'adresse et son mot de passe.

## Jours fériés

Aucun SMS les dimanches et les jours fériés (Jour de l'an, lundi de Pâques, 1er et 8 mai, Ascension, lundi de Pentecôte, 14 juillet, 15 août, Toussaint, 11 novembre, Noël). Une relance prévue un jour férié part le jour suivant possible.

## Pages légales

`/mentions-legales`, `/cgu` et `/confidentialite`. Liens en bas de la page de connexion, à la création de compte et sur la case SMS de la carte client. Le nom de l'éditeur, l'adresse et le téléphone se règlent dans `.env` (`EDITEUR_NOM`, `EDITEUR_ADRESSE`, `EDITEUR_TELEPHONE`, `CONTACT_EMAIL`), sans toucher au code.

## Site vitrine

Le site vitrine est dans l'appli : `/` (fichier `web/index.html`, images et styles dans `web/assets/css|img|js`). La connexion est sur `/connexion`, l'inscription sur `/inscription`. Une seule adresse pour tout : https://fidiapro.fr.
