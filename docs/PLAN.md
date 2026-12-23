# Plan pour finaliser Fidia

On finit une étape avant la suivante. Fini veut dire : tests réussis, vérifié sur ordinateur et téléphone, accord de Saïd.

## Déjà fait
Comptoir, clients, tampons, affiche QR, avis Google, e-mails, agenda (pause, durées, « pas venu »), relance avec 3 heures libres (A, B, C, D), page de réservation, import des anciens clients avec leur dernière visite, délai de relance libre par prestation, métier Dermopigmentation.

## Étape 1 : technique solide
- [x] Sauvegarde chiffrée de la base chaque nuit, par e-mail ; restauration testée (SQLite et Postgres). Voir docs/SECOURS.md
- [x] Alerte par e-mail : SMS refusés, OVH muet, crédits bas, page en erreur, sauvegarde ratée ; /api/etat pour une surveillance extérieure
- [x] Jamais deux fois le même SMS, même avec deux serveurs en même temps (mise en ligne) ou un arrêt en plein envoi
- [x] Un commerce en erreur n'arrête plus la tournée des autres ; deux personnes ne prennent plus la même heure
- [x] Couper les SMS d'un client : sa fiche, Modifier, « Ne plus lui envoyer de SMS »
- [x] Sécurité : cloisonnement entre commerces testé, changer le mot de passe déconnecte partout, API de Supabase fermée, limites, versions verrouillées
- [ ] SAUVEGARDE_CLE ajoutée dans Render et premier mail de sauvegarde reçu (Saïd)
- [ ] UptimeRobot branché sur https://fidiapro.fr/api/etat (Saïd)
- [ ] Test complet avec de vrais SMS (Saïd)

## Étape 2 : fonctions qui manquent
- [ ] Retouche : deux relances pour une même prestation (6 semaines, puis 1 an)
- [ ] Noter un rendez-vous en 5 secondes sur téléphone
- [ ] Autre chose que la carte à 10 tampons pour les métiers à visites rares
- [ ] Premier démarrage guidé : horaires, pause, prestations, anciens clients
- [ ] Réservation en ligne avec un lien pour Instagram et Google
- [ ] Équipes (une colonne par employé) et dimanches ouverts

## Étape 3 : design, un écran à la fois (3 maquettes, Saïd choisit)
- [ ] Messages
- [ ] Agenda
- [ ] Mon commerce et Prestations
- [ ] Fidia installé sur l'écran d'accueil du téléphone

## Étape 4 : de quoi vendre
- [ ] Paiement de l'abonnement et factures
- [ ] Écran d'administration : commerçants, SMS, problèmes

## Étape 5 : avant le premier vrai commerçant (Saïd)
- [ ] Changer toutes les clés et tous les mots de passe
- [ ] Effacer les comptes de test, acheter les crédits SMS
- [ ] Pages légales : vrai nom, vraie adresse, relecture par un professionnel
- [ ] Supprimer l'ancien service Render et l'ancien projet Supabase, une fois la sauvegarde vérifiée
- [ ] Entreprise créée, puis nom d'expéditeur « FIDIA » demandé à OVH

Décidé : pas de SMS de rappel la veille.
