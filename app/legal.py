"""Les pages légales : mentions légales, conditions d'utilisation, confidentialité.

Une seule page, trois onglets. À gauche les rubriques, à droite le texte de la rubrique choisie :
tout tient dans l'écran. Le texte est écrit simplement, pour être compris par tout le monde.
"""
from __future__ import annotations

from html import escape

from . import config

MISE_A_JOUR = "22 décembre 2026"
# Sur téléphone, des noms courts pour que les 3 onglets tiennent sur une ligne.
COURTS = {"mentions-legales": "Mentions", "cgu": "Conditions", "confidentialite": "Confidentialité"}


def _editeur() -> str:
    lignes = [escape(config.EDITEUR_NOM)]
    if config.EDITEUR_ADRESSE:
        lignes.append(escape(config.EDITEUR_ADRESSE))
    if config.EDITEUR_TELEPHONE:
        lignes.append("Téléphone : " + escape(config.EDITEUR_TELEPHONE))
    lignes.append(f'E-mail : <a href="mailto:{escape(config.CONTACT_EMAIL)}">{escape(config.CONTACT_EMAIL)}</a>')
    return "<br>".join(lignes)


def pages() -> dict[str, tuple[str, list[tuple[str, str]]]]:
    mail = f'<a href="mailto:{escape(config.CONTACT_EMAIL)}">{escape(config.CONTACT_EMAIL)}</a>'
    quota = config.SMS_QUOTA_MOIS
    return {
        "mentions-legales": ("Mentions légales", [
            ("Qui publie Fidia", f"<p>{_editeur()}</p><p>Directeur de la publication : {escape(config.EDITEUR_NOM)}.</p>"),
            ("Hébergement", "<p>Le site est hébergé par <b>Render Services, Inc.</b>, "
             "525 Brannan Street, Suite 300, San Francisco, CA 94107, États-Unis (render.com), "
             "sur des serveurs situés à Francfort, en Allemagne.</p>"
             "<p>Les données sont hébergées par <b>Supabase Pte. Ltd.</b>, "
             "65 Chulia Street #38-02/03, OCBC Centre, Singapour 049513 (supabase.com), "
             "sur des serveurs situés à Francfort, en Allemagne.</p>"
             "<p>Le nom de domaine, l'envoi des SMS et des e-mails sont assurés par <b>OVH SAS</b>, "
             "2 rue Kellermann, 59100 Roubaix, France (ovhcloud.com).</p>"),
            ("Propriété", "<p>Le nom Fidia, le logo, les textes et le code du site appartiennent à leur éditeur. "
             "Les logos et noms des commerces restent la propriété de chaque commerce.</p>"),
            ("Nous écrire", f"<p>Pour toute question : {mail}. On répond en général sous 48 heures.</p>"),
        ]),
        "cgu": ("Conditions d'utilisation", [
            ("Le service", "<p>Fidia aide les commerces sur rendez-vous à faire revenir leurs clients : "
             "QR code en boutique, carte de fidélité, SMS de relance au bon moment.</p>"
             "<p>Ces conditions s'appliquent au commerce qui crée un compte. "
             "En créant son compte, il les accepte.</p>"),
            ("Le compte", "<p>Le commerce donne des informations exactes et garde son mot de passe secret. "
             "Il est responsable de ce qui se fait avec son compte.</p>"),
            ("Prix", "<p>Pendant la période de test, Fidia est gratuit. Avant tout paiement, le prix est annoncé "
             "clairement et le commerce doit l'accepter. Rien n'est prélevé sans son accord.</p>"),
            ("Les SMS", f"<p>Chaque compte peut envoyer jusqu'à <b>{quota} SMS par mois</b>. "
             "Les SMS partent du lundi au samedi, jamais le dimanche ni les jours fériés.</p>"
             "<p>Chaque SMS permet de se désinscrire en répondant STOP. "
             "Un client qui répond STOP ne reçoit plus rien.</p>"),
            ("Engagements du commerce", "<p>Le commerce n'ajoute que de vrais clients de son commerce. "
             "Quand il importe une liste, il s'engage à ce que ces personnes soient ses clients "
             "et puissent être contactées.</p>"
             "<p>Il n'utilise pas Fidia pour envoyer de la publicité à des inconnus, "
             "ni pour envoyer des messages trompeurs ou illégaux.</p>"),
            ("Disponibilité", "<p>On fait de notre mieux pour que Fidia marche tout le temps, "
             "mais des coupures restent possibles (maintenance, panne d'un prestataire). "
             "Fidia ne peut pas garantir un nombre de clients revenus.</p>"),
            ("Arrêter", f"<p>Le commerce peut arrêter quand il veut en écrivant à {mail}. "
             "Son compte et les données de ses clients sont alors supprimés sous 30 jours.</p>"
             "<p>Fidia peut fermer un compte qui ne respecte pas ces conditions.</p>"),
            ("Loi applicable", "<p>Ces conditions sont soumises au droit français. En cas de désaccord, "
             "on cherche d'abord une solution à l'amiable.</p>"),
        ]),
        "confidentialite": ("Confidentialité", [
            ("En bref", "<p>Fidia garde le moins de données possible, ne les vend jamais, "
             "et ne les utilise que pour faire marcher le service.</p>"
             "<p>Pas de publicité, pas de pistage, pas de cookies de mesure d'audience.</p>"),
            ("Vous êtes client d'un commerce", "<p>Quand vous scannez le QR code, le commerce garde votre "
             "<b>prénom</b>, votre <b>téléphone</b>, vos <b>passages</b> et les prestations choisies, "
             "pour tenir votre carte de fidélité.</p>"
             "<p>Les SMS de relance ne partent que si vous avez coché la case pour les accepter. "
             "Répondez STOP pour ne plus en recevoir.</p>"
             "<p>Le commerce est responsable de ces données ; Fidia les traite pour son compte.</p>"),
            ("Vous êtes un commerce", "<p>Fidia garde l'e-mail, le nom et la ville du commerce, "
             "ses prestations et son logo. Le mot de passe est chiffré : personne ne peut le lire, "
             "même pas nous.</p>"),
            ("Combien de temps", "<p>Les données d'un client sont gardées tant qu'il revient, "
             "et au plus <b>3 ans</b> après son dernier passage.</p>"
             "<p>Quand un commerce arrête Fidia, tout est supprimé sous 30 jours.</p>"),
            ("Qui y a accès", "<p>Seul le commerce voit ses clients. Trois prestataires aident Fidia : "
             "<b>Render</b> (le site, à Francfort), <b>Supabase</b> (les données, à Francfort) "
             "et <b>OVH</b> (l'envoi des SMS et des e-mails, en France). "
             "Ils ne peuvent pas utiliser les données pour eux-mêmes.</p>"),
            ("Cookies", "<p>Fidia n'utilise que les cookies nécessaires : rester connecté à son espace, "
             "et reconnaître votre téléphone sur la carte de fidélité. "
             "Aucun cookie de publicité ou de statistiques.</p>"),
            ("Vos droits", f"<p>Vous pouvez demander à voir, corriger ou supprimer vos données, "
             f"ou refuser les SMS. Écrivez à {mail}, ou au commerce directement.</p>"
             "<p>Si vous n'êtes pas satisfait de notre réponse, vous pouvez faire une réclamation "
             "auprès de l'autorité de protection des données.</p>"),
        ]),
    }


def page_html(cle: str) -> str:
    toutes = pages()
    titre, rubriques = toutes[cle]
    onglets = "".join(
        f'<a class="lg-onglet{" actif" if c == cle else ""}" href="/{c}"'
        f'{" aria-current=\"page\"" if c == cle else ""}><span class="lg-long">{escape(t)}</span><span class="lg-court">{escape(COURTS[c])}</span></a>'
        for c, (t, _) in toutes.items()
    )
    liste = "".join(
        f'<li><button type="button" class="lg-rub{" actif" if i == 0 else ""}" data-i="{i}">{escape(nom)}</button></li>'
        for i, (nom, _) in enumerate(rubriques)
    )
    textes = "".join(
        f'<section class="lg-texte" data-i="{i}"{"" if i == 0 else " hidden"}><h2>{escape(nom)}</h2>{corps}</section>'
        for i, (nom, corps) in enumerate(rubriques)
    )
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(titre)} · Fidia</title>
  <meta name="theme-color" content="#F6F4EF">
  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/assets/style.css">
</head>
<body class="clair-page">
  <div class="page-claire lg">
    <header class="conv-haut">
      <a class="marque" href="/" aria-label="Fidia">
        <svg aria-hidden="true" viewBox="0 0 64 64"><path d="M18 8 H46 A14 14 0 0 1 60 22 V34 A14 14 0 0 1 46 48 H26 L14 58 L16 47 A14 14 0 0 1 4 34 V22 A14 14 0 0 1 18 8 Z" fill="#0F766E"/><path d="M37.5 18.5 A11 11 0 1 0 43 28" fill="none" stroke="#FFFFFF" stroke-width="4.5" stroke-linecap="round"/><path d="M43 20.5 L47.5 29 L38.5 29 Z" fill="#FFFFFF"/></svg>
        <span class="wordmark">fid<span class="ia">ia</span></span>
      </a>
      <nav class="lg-onglets" aria-label="Pages légales">{onglets}</nav>
    </header>
    <main class="lg-corps">
      <div class="lg-gauche">
        <h1>{escape(titre)}</h1>
        <ol class="lg-liste">{liste}</ol>
        <p class="lg-maj">Mise à jour le {MISE_A_JOUR}</p>
      </div>
      <div class="lg-droite">{textes}</div>
    </main>
  </div>
  <script src="/assets/legal.js"></script>
</body>
</html>"""
