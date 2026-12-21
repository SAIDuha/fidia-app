// Fidia — inscription étape par étape : une question à la fois, sans défilement.
(function () {
  // « En créant votre compte, vous acceptez… » avec les liens vers les pages légales.
  function noteLegale() {
    var p = document.createElement('p');
    p.className = 'etape-aide note-legale';
    p.append('En créant votre compte, vous acceptez les ');
    var cgu = document.createElement('a');
    cgu.href = '/cgu'; cgu.target = '_blank'; cgu.className = 'lien-legal'; cgu.textContent = "conditions d'utilisation";
    var conf = document.createElement('a');
    conf.href = '/confidentialite'; conf.target = '_blank'; conf.className = 'lien-legal'; conf.textContent = 'la confidentialité';
    p.append(cgu, ' et ', conf, '.');
    return p;
  }

  var zone = document.getElementById('etape');
  var metiers = [];
  var donnees = { metier: '', nom: '', ville: '', email: '', mot_de_passe: '' };
  // Formule choisie sur le site vitrine (?formule=mensuel|lancement|annuel) : on la retient.
  var formule = new URLSearchParams(location.search).get('formule');
  if (['mensuel', 'lancement', 'annuel'].indexOf(formule) !== -1) donnees.formule = formule;
  // E-mail tapé sur la page d'accueil (?email=…) : déjà rempli à l'étape e-mail.
  var emailAccueil = (new URLSearchParams(location.search).get('email') || '').trim();
  if (emailAccueil) donnees.email = emailAccueil;

  var ETAPES = [
    { cle: 'metier', question: ['Vous travaillez dans', 'quel métier ?'] },
    { cle: 'nom', question: ['Comment s’appelle', 'votre commerce ?'], exemple: 'Ex. Lina Ongles', auto: 'organization' },
    { cle: 'ville', question: ['Dans quelle', 'ville ?'], exemple: 'Ex. Strasbourg', auto: 'address-level2' },
    { cle: 'email', question: ['Votre', 'e-mail ?'], exemple: 'lina@exemple.fr', type: 'email', auto: 'email' },
    { cle: 'mot_de_passe', question: ['Choisissez un', 'mot de passe.'], exemple: '8 caractères minimum', type: 'password', auto: 'new-password', aide: 'Au moins 8 caractères.' }
  ];

  var EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  // ---------- Petits outils pour construire la page sans HTML brut ----------

  function el(balise, classe, texte) {
    var e = document.createElement(balise);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    return e;
  }

  function question(debut, fin) {
    var h = el('h1', 'etape-question display');
    h.append(debut + ' ');
    h.appendChild(el('em', '', fin));
    return h;
  }

  function progression(index) {
    var p = el('div', 'progression');
    p.setAttribute('aria-hidden', 'true');
    for (var i = 0; i < ETAPES.length; i++) {
      p.appendChild(el('i', i <= index ? 'faite' : ''));
    }
    return p;
  }

  function bouton(texte, classe, type) {
    var b = el('button', 'bouton ' + (classe || ''), texte);
    b.type = type || 'button';
    return b;
  }

  function afficher(boite) {
    zone.textContent = '';
    // Hors « sur mesure » : la question à gauche, les réponses à droite (une seule colonne sur téléphone).
    if (!document.body.classList.contains('sur-mesure') && boite.classList.contains('etape-boite')) {
      var tete = el('div', 'etape-tete');
      var corps = el('div', 'etape-corps');
      Array.prototype.slice.call(boite.children).forEach(function (enfant) {
        var enTete = /\b(progression|etape-num|etape-question|etape-texte)\b/.test(enfant.className);
        (enTete ? tete : corps).appendChild(enfant);
      });
      boite.append(tete, corps);
    }
    zone.appendChild(boite);
    var premier = boite.querySelector('input, textarea, .tuile.choisie, .tuile');
    if (premier) premier.focus({ preventScroll: true });
  }

  // ---------- Les étapes ----------

  function etape(index) {
    var e = ETAPES[index];
    var boite = el('form', 'etape-boite');
    boite.noValidate = true;
    boite.appendChild(progression(index));
    boite.appendChild(el('p', 'etape-num', 'Étape ' + (index + 1) + ' sur ' + ETAPES.length));
    boite.appendChild(question(e.question[0], e.question[1]));

    if (e.cle === 'metier') {
      var tuiles = el('div', 'tuiles');
      metiers.forEach(function (m) {
        var t = el('button', 'tuile' + (donnees.metier === m.code ? ' choisie' : ''), m.libelle);
        t.type = 'button';
        t.addEventListener('click', function () {
          donnees.metier = m.code;
          tuiles.querySelectorAll('.tuile').forEach(function (x) { x.classList.remove('choisie'); });
          t.classList.add('choisie');
          setTimeout(function () { etape(index + 1); }, 220);
        });
        tuiles.appendChild(t);
      });
      var autre = el('button', 'tuile autre', 'Mon métier n’est pas dans la liste');
      autre.type = 'button';
      autre.addEventListener('click', metierAbsent);
      tuiles.appendChild(autre);
      boite.appendChild(tuiles);
      return afficher(boite);
    }

    var champ = el('input', 'champ-grand');
    champ.type = e.type || 'text';
    champ.placeholder = e.exemple;
    champ.autocomplete = e.auto || 'off';
    champ.setAttribute('aria-label', e.question.join(' '));
    if (e.type !== 'password') champ.value = donnees[e.cle];
    boite.appendChild(champ);
    if (e.aide) boite.appendChild(el('span', 'etape-aide', e.aide));
    var erreur = el('p', 'etape-erreur');
    erreur.setAttribute('role', 'alert');
    boite.appendChild(erreur);

    var derniere = index === ETAPES.length - 1;
    if (derniere) boite.appendChild(noteLegale());
    var boutons = el('div', 'etape-boutons');
    var retour = bouton('Retour', 'clair');
    retour.addEventListener('click', function () { etape(index - 1); });
    var suivant = bouton(derniere ? 'Créer mon compte' : 'Continuer', derniere ? 'coral' : '', 'submit');
    boutons.append(retour, suivant);
    boite.appendChild(boutons);

    var dejaPropose = '';
    boite.addEventListener('submit', async function (ev) {
      ev.preventDefault();
      var valeur = e.type === 'password' ? champ.value : champ.value.trim();
      erreur.textContent = '';
      if (!valeur && e.cle !== 'ville') return (erreur.textContent = 'Ce champ est nécessaire.');
      if (e.cle === 'email' && !EMAIL.test(valeur)) return (erreur.textContent = 'Cette adresse ne ressemble pas à un e-mail.');
      if (e.cle === 'mot_de_passe' && valeur.length < 8) return (erreur.textContent = 'Le mot de passe doit faire au moins 8 caractères.');
      if (e.cle === 'email') {
        valeur = valeur.toLowerCase();
        // Faute de frappe, adresse jetable, domaine sans boîte mail : on le dit tout de suite.
        suivant.disabled = true;
        try {
          var v = await Fidia.api('/api/auth/verifier-email', { method: 'POST', body: { email: valeur } });
          suivant.disabled = false;
          if (v.erreur) return (erreur.textContent = v.erreur);
          if (v.suggestion && dejaPropose !== valeur) {
            dejaPropose = valeur;
            return proposer(v.suggestion);
          }
        } catch (err) {
          suivant.disabled = false;  // pas de réseau : le code de confirmation fera la vérification
        }
      }
      donnees[e.cle] = valeur;
      if (!derniere) return etape(index + 1);

      suivant.disabled = true;
      retour.disabled = true;
      try {
        var r = await Fidia.api('/api/auth/inscription', { method: 'POST', body: donnees });
        etapeCode(r.email);
      } catch (err) {
        suivant.disabled = false;
        retour.disabled = false;
        if (err.statut === 409) {
          erreur.textContent = err.message + ' Connectez-vous, ou revenez en arrière pour changer d’e-mail.';
        } else {
          erreur.textContent = err.message;
        }
      }
    });

    // « Vous vouliez dire sarah@gmail.com ? » : il garde le dernier mot (une adresse pro reste possible).
    function proposer(correction) {
      erreur.textContent = '';
      var bloc = el('div', 'etape-suggestion');
      var phrase = el('span');
      phrase.append('Vous vouliez dire ');
      phrase.appendChild(el('b', '', correction));
      phrase.append(' ?');
      bloc.appendChild(phrase);
      var choix = el('span', 'etape-suggestion-choix');
      var oui = bouton('Oui, corriger', 'petit');
      var non = bouton('Non, c\u2019est bon', 'petit clair');
      oui.addEventListener('click', function () {
        champ.value = correction;
        dejaPropose = correction;
        boite.requestSubmit();
      });
      non.addEventListener('click', function () { boite.requestSubmit(); });
      choix.append(oui, non);
      bloc.appendChild(choix);
      erreur.appendChild(bloc);
      oui.focus({ preventScroll: true });
    }
    champ.addEventListener('input', function () { if (erreur.querySelector('.etape-suggestion')) erreur.textContent = ''; });

    afficher(boite);
  }

  // ---------- Le code reçu par e-mail : sans lui, pas d'espace ----------

  function etapeCode(email) {
    var boite = el('form', 'etape-boite');
    boite.noValidate = true;
    boite.appendChild(progression(ETAPES.length - 1));
    boite.appendChild(el('p', 'etape-num', 'Dernière étape'));
    boite.appendChild(question('Recopiez le code', 'reçu par e-mail.'));
    var info = el('p', 'etape-texte');
    info.append('Envoyé à ');
    info.appendChild(el('b', '', email));
    info.append('. Il marche 15 minutes. Pensez à regarder dans les spams.');
    boite.appendChild(info);
    var champ = el('input', 'champ-grand champ-code');
    champ.type = 'text';
    champ.inputMode = 'numeric';
    champ.autocomplete = 'one-time-code';
    champ.maxLength = 7;
    champ.placeholder = '000000';
    champ.setAttribute('aria-label', 'Code à 6 chiffres');
    boite.appendChild(champ);
    var erreur = el('p', 'etape-erreur');
    erreur.setAttribute('role', 'alert');
    boite.appendChild(erreur);
    var renvoi = el('button', 'lien-renvoi', '');
    renvoi.type = 'button';
    boite.appendChild(renvoi);
    var boutons = el('div', 'etape-boutons');
    var changer = bouton('Changer d\u2019e-mail', 'clair');
    changer.addEventListener('click', function () { etape(3); });
    var valider = bouton('Valider', 'coral', 'submit');
    boutons.append(changer, valider);
    boite.appendChild(boutons);

    var minuterie = null;
    function compteARebours(secondes) {
      clearInterval(minuterie);
      renvoi.disabled = true;
      var reste = secondes;
      renvoi.textContent = 'Renvoyer le code dans ' + reste + ' s';
      minuterie = setInterval(function () {
        reste -= 1;
        if (reste <= 0) {
          clearInterval(minuterie);
          renvoi.disabled = false;
          renvoi.textContent = 'Je n\u2019ai rien reçu : renvoyer le code';
        } else {
          renvoi.textContent = 'Renvoyer le code dans ' + reste + ' s';
        }
      }, 1000);
    }
    compteARebours(60);
    renvoi.addEventListener('click', async function () {
      erreur.textContent = '';
      try {
        var r = await Fidia.api('/api/auth/renvoyer-code', { method: 'POST', body: { email: email } });
        info.lastChild.textContent = '. Nouveau code envoyé : il remplace l\u2019ancien.';
        champ.value = '';
        champ.focus({ preventScroll: true });
        compteARebours(r.attente || 60);
      } catch (err) {
        erreur.textContent = err.message;
      }
    });

    champ.addEventListener('input', function () {
      champ.value = champ.value.replace(/\D/g, '').slice(0, 6);
      erreur.textContent = '';
      if (champ.value.length === 6) boite.requestSubmit();
    });

    var envoi = false;
    boite.addEventListener('submit', async function (ev) {
      ev.preventDefault();
      if (envoi) return;
      var code = champ.value.replace(/\D/g, '');
      if (code.length !== 6) return (erreur.textContent = 'Le code fait 6 chiffres.');
      envoi = true;
      valider.disabled = true;
      try {
        var commerce = await Fidia.api('/api/auth/confirmer', { method: 'POST', body: { email: email, code: code } });
        clearInterval(minuterie);
        bienvenue(commerce);
      } catch (err) {
        envoi = false;
        valider.disabled = false;
        erreur.textContent = err.message;
        champ.select();
      }
    });

    afficher(boite);
  }

  function bienvenue(commerce) {
    var boite = el('div', 'etape-boite');
    var p = progression(ETAPES.length);
    boite.appendChild(p);
    boite.appendChild(el('p', 'etape-num', 'Terminé'));
    boite.appendChild(question('Bienvenue,', commerce.nom + '.'));
    boite.appendChild(el('p', 'etape-texte', 'Vos prestations habituelles sont déjà préparées. Il ne reste qu’à vérifier les prix.'));
    var aller = el('a', 'bouton coral large', 'Ouvrir mon espace');
    aller.href = '/espace.html?bienvenue=1';
    boite.appendChild(aller);
    afficher(boite);
    aller.focus({ preventScroll: true });
  }

  // ---------- Métier absent de la liste : « On le crée pour vous » ----------

  var MOMENTS = [
    { code: 'matin', libelle: 'Le matin' },
    { code: 'apres-midi', libelle: 'L\u2019après-midi' },
    { code: 'soir', libelle: 'Le soir' }
  ];

  var SUIVI = [
    ['Vous nous décrivez votre métier', 'Maintenant'],
    ['On vous appelle', 'Pour comprendre vos clients et leur rythme'],
    ['On prépare vos messages', 'Prestations, rythmes et SMS adaptés'],
    ['Votre espace est prêt', 'Avec votre affiche QR personnalisée']
  ];

  // « fleuriste » -> « fleuristes », « coiffeur » -> « coiffeurs », « taxi » -> « taxis »
  function auPluriel(texte) {
    var t = texte.trim().toLowerCase();
    if (!t) return '';
    return /[sxz]$/.test(t) ? t : t + 's';
  }

  function logoSvg() {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#logo');
    svg.appendChild(use);
    return svg;
  }

  function quitterSurMesure() {
    document.body.classList.remove('sur-mesure');
    document.querySelector('meta[name="theme-color"]').content = '#F6F4EF';
  }

  function metierAbsent() {
    document.body.classList.add('sur-mesure');
    document.querySelector('meta[name="theme-color"]').content = '#14161A';

    var page = el('div', 'sm');

    // --- À gauche : le formulaire ---
    var form = el('form');
    form.noValidate = true;
    var titre = el('h1', 'sm-titre display');
    titre.append('Pas dans la liste ? ');
    titre.appendChild(el('em', '', 'On le crée pour vous.'));
    form.appendChild(titre);

    var metier = el('input', 'sm-metier');
    metier.type = 'text';
    metier.placeholder = 'Votre métier';
    metier.maxLength = 120;
    metier.autocomplete = 'off';
    metier.setAttribute('aria-label', 'Votre métier');
    form.appendChild(metier);

    var labelContact = el('label', 'sm-label', 'Pour vous joindre');
    labelContact.htmlFor = 'sm-contact';
    var contact = el('input', 'sm-champ');
    contact.id = 'sm-contact';
    contact.type = 'text';
    contact.placeholder = 'Votre téléphone ou votre e-mail';
    contact.autocomplete = 'tel';
    form.append(labelContact, contact);

    form.appendChild(el('span', 'sm-label', 'Plutôt joignable'));
    var moments = el('div', 'sm-moments');
    moments.setAttribute('role', 'group');
    moments.setAttribute('aria-label', 'Plutôt joignable');
    var momentChoisi = 'matin';
    MOMENTS.forEach(function (m) {
      var b = el('button', 'sm-moment', m.libelle);
      b.type = 'button';
      b.setAttribute('aria-pressed', m.code === momentChoisi ? 'true' : 'false');
      b.addEventListener('click', function () {
        momentChoisi = m.code;
        moments.querySelectorAll('.sm-moment').forEach(function (x) { x.setAttribute('aria-pressed', 'false'); });
        b.setAttribute('aria-pressed', 'true');
      });
      moments.appendChild(b);
    });
    form.appendChild(moments);

    var erreur = el('p', 'etape-erreur');
    erreur.setAttribute('role', 'alert');
    form.appendChild(erreur);

    form.appendChild(noteLegale());

    var boutons = el('div', 'sm-boutons');
    var retour = bouton('Retour', 'contour-sombre');
    retour.addEventListener('click', function () { quitterSurMesure(); etape(0); });
    var envoyer = bouton('Créer mon espace', 'coral', 'submit');
    boutons.append(retour, envoyer);
    form.appendChild(boutons);

    // --- À droite : la carte qui se remplit ---
    var carte = el('aside', 'sm-carte');
    carte.setAttribute('aria-label', 'Votre espace en préparation');
    carte.appendChild(el('div', 'sm-k', 'Espace en préparation'));
    var nomCarte = el('h2', 'display');
    nomCarte.append('Fidia pour les ');
    var metierCarte = el('span', '', '…');
    nomCarte.appendChild(metierCarte);
    carte.appendChild(nomCarte);
    carte.appendChild(el('p', 'sm-sous', 'Un espace configuré à la main pour votre métier.'));

    var suivi = el('ol', 'sm-suivi');
    var etapesSuivi = SUIVI.map(function (s, i) {
      var li = el('li', i === 0 ? 'fait en-cours' : '');
      li.appendChild(el('i'));
      var texte = el('div');
      texte.appendChild(el('b', '', s[0]));
      texte.appendChild(el('span', '', s[1]));
      li.appendChild(texte);
      suivi.appendChild(li);
      return li;
    });
    carte.appendChild(suivi);

    var mot = el('div', 'sm-mot');
    mot.appendChild(el('p', '', 'Toute l\u2019équipe a hâte de découvrir votre métier. On vous appelle personnellement pour lancer votre espace.'));
    var signature = el('div', 'sm-signature');
    signature.appendChild(logoSvg());
    var sigTexte = el('div');
    var wm = el('span', 'wordmark');
    wm.append('fid');
    wm.appendChild(el('span', 'ia', 'ia'));
    sigTexte.append(wm, el('small', '', 'L\u2019équipe'));
    signature.appendChild(sigTexte);
    mot.appendChild(signature);
    carte.appendChild(mot);

    metier.addEventListener('input', function () {
      metierCarte.textContent = auPluriel(metier.value) || '…';
    });

    form.addEventListener('submit', async function (ev) {
      ev.preventDefault();
      erreur.textContent = '';
      var texte = metier.value.trim();
      var joindre = contact.value.trim();
      if (texte.length < 2) return (erreur.textContent = 'Indiquez votre métier.');
      var chiffres = joindre.replace(/\D/g, '');
      if (!EMAIL.test(joindre) && chiffres.length < 10) {
        return (erreur.textContent = 'Indiquez un e-mail ou un numéro de téléphone valable.');
      }
      envoyer.disabled = true;
      try {
        await Fidia.api('/api/demandes-metier', {
          method: 'POST',
          body: { description: texte, contact: joindre, moment: momentChoisi }
        });
        // L'étape « On vous appelle » s'allume.
        etapesSuivi[0].classList.remove('en-cours');
        etapesSuivi[1].classList.add('fait', 'en-cours');
        metier.readOnly = true;
        contact.readOnly = true;
        moments.querySelectorAll('.sm-moment').forEach(function (b) { b.disabled = true; });
        var libelle = MOMENTS.filter(function (m) { return m.code === momentChoisi; })[0].libelle.toLowerCase();
        boutons.textContent = '';
        var ok = el('p', 'sm-envoye', 'C\u2019est envoyé. On vous appelle ' + libelle + '.');
        var accueil = el('a', 'bouton contour-sombre petit', 'Retour à l\u2019accueil');
        accueil.href = '/';
        boutons.append(ok, accueil);
        accueil.addEventListener('click', quitterSurMesure);
      } catch (err) {
        envoyer.disabled = false;
        erreur.textContent = err.message;
      }
    });

    page.append(form, carte);
    zone.textContent = '';
    zone.appendChild(page);
    metier.focus({ preventScroll: true });
  }

  // ---------- Démarrage ----------

  Fidia.api('/api/metiers')
    .then(function (liste) {
      // « Autre » est remplacé par la tuile « Mon métier n'est pas dans la liste ».
      metiers = liste.filter(function (m) { return m.code !== 'autre'; });
      etape(0);
    })
    .catch(function (err) {
      zone.textContent = err.message;
    });
})();
