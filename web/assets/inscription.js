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

  // ---------- Métier absent de la liste : « Pas de panique, on le crée rien que pour vous » ----------
  // Même construction que la page de connexion : bande orange, grand titre, carte avec le logo 3D.

  var MOMENTS = [
    { code: 'matin', libelle: 'Le matin' },
    { code: 'apres-midi', libelle: 'L\u2019après-midi' },
    { code: 'soir', libelle: 'Le soir' }
  ];

  function logoSvg() {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#logo');
    svg.appendChild(use);
    return svg;
  }

  function champCx(libelle, attributs) {
    var bloc = el('label', 'cx-champ');
    bloc.appendChild(el('small', '', libelle));
    var input = el('input');
    Object.keys(attributs).forEach(function (cle) { input[cle] = attributs[cle]; });
    bloc.appendChild(input);
    return { bloc: bloc, input: input };
  }

  function titreCx(grand, petit) {
    var t = el('p', 'cx-titre sm-titre2');
    t.setAttribute('aria-hidden', 'true');
    t.append(grand);
    t.appendChild(el('span', '', petit));
    return t;
  }

  var pageSurMesure = null;

  function quitterSurMesure() {
    document.body.classList.remove('sur-mesure');
    document.querySelector('meta[name="theme-color"]').content = '#F6F4EF';
    if (pageSurMesure) { pageSurMesure.remove(); pageSurMesure = null; }
  }

  function metierAbsent() {
    document.body.classList.add('sur-mesure');
    document.querySelector('meta[name="theme-color"]').content = '#E5482B';

    var page = el('div', 'cx sm-cx');
    page.appendChild(el('div', 'cx-bande'));
    var logo = el('a', 'cx-logo');
    logo.href = '/';
    logo.setAttribute('aria-label', 'Fidia, retour à l\u2019accueil');
    logo.appendChild(logoSvg());
    var wm = el('span', 'wordmark');
    wm.append('fid');
    wm.appendChild(el('span', 'ia', 'ia'));
    logo.appendChild(wm);
    page.appendChild(logo);
    var titre = titreCx('Pas dans la liste\u00a0?', 'Pas de panique, on le crée rien que pour vous.');
    page.appendChild(titre);

    var carte = el('main', 'cx-carte');
    var image = el('picture', 'cx-3d');
    var source = el('source');
    source.type = 'image/webp';
    source.srcset = '/assets/img/logo-3d-300.webp 300w, /assets/img/logo-3d-560.webp 560w';
    source.sizes = '(max-width: 700px) 150px, 260px';
    var img = el('img');
    img.src = '/assets/img/logo-3d-300.png';
    img.alt = '';
    img.width = 300;
    img.height = 338;
    image.append(source, img);
    carte.appendChild(image);

    var form = el('form');
    form.noValidate = true;
    form.appendChild(el('h1', 'cx-h', 'Parlez-nous de vous'));
    form.appendChild(el('p', 'cx-sous', 'On vous appelle pour préparer votre espace.'));
    var metier = champCx('Votre métier', { type: 'text', maxLength: 120, autocomplete: 'off', placeholder: 'Ex. Fleuriste, kiné, cordonnier…' });
    var contact = champCx('Pour vous joindre', { type: 'text', autocomplete: 'email', placeholder: 'Votre téléphone ou votre e-mail' });
    if (donnees.email) contact.input.value = donnees.email;
    form.append(metier.bloc, contact.bloc);

    form.appendChild(el('span', 'cx-etiquette', 'Plutôt joignable'));
    var moments = el('div', 'cx-moments');
    moments.setAttribute('role', 'group');
    moments.setAttribute('aria-label', 'Plutôt joignable');
    var momentChoisi = 'matin';
    MOMENTS.forEach(function (m) {
      var b = el('button', 'cx-moment', m.libelle);
      b.type = 'button';
      b.setAttribute('aria-pressed', m.code === momentChoisi ? 'true' : 'false');
      b.addEventListener('click', function () {
        momentChoisi = m.code;
        moments.querySelectorAll('.cx-moment').forEach(function (x) { x.setAttribute('aria-pressed', 'false'); });
        b.setAttribute('aria-pressed', 'true');
      });
      moments.appendChild(b);
    });
    form.appendChild(moments);

    var erreur = el('p', 'cx-msg');
    erreur.setAttribute('role', 'alert');
    form.appendChild(erreur);
    var legal = noteLegale();
    legal.className = 'cx-legal';
    form.appendChild(legal);

    var boutons = el('div', 'cx-boutons');
    var retour = el('button', 'cx-btn cx-btn-clair', 'Retour');
    retour.type = 'button';
    retour.addEventListener('click', function () { quitterSurMesure(); etape(0); });
    var envoyer = el('button', 'cx-btn cx-btn-coral', 'Créer mon espace');
    envoyer.type = 'submit';
    boutons.append(retour, envoyer);
    form.appendChild(boutons);
    carte.appendChild(form);

    form.addEventListener('submit', async function (ev) {
      ev.preventDefault();
      erreur.textContent = '';
      var texte = metier.input.value.trim();
      var joindre = contact.input.value.trim();
      if (texte.length < 2) { erreur.textContent = 'Indiquez votre métier.'; return metier.input.focus(); }
      var chiffres = joindre.replace(/\D/g, '');
      if (!EMAIL.test(joindre) && chiffres.length < 10) {
        erreur.textContent = 'Indiquez un e-mail ou un numéro de téléphone valable.';
        return contact.input.focus();
      }
      envoyer.disabled = true;
      envoyer.textContent = 'Envoi…';
      try {
        var r = await Fidia.api('/api/demandes-metier', {
          method: 'POST',
          body: { description: texte, contact: joindre, moment: momentChoisi }
        });
        var libelle = MOMENTS.filter(function (m) { return m.code === momentChoisi; })[0].libelle;
        demandeEnvoyee(page, titre, form, texte, joindre, libelle, r && r.email);
      } catch (err) {
        envoyer.disabled = false;
        envoyer.textContent = 'Créer mon espace';
        erreur.textContent = err.message;
      }
    });

    page.appendChild(carte);
    var pied = el('footer', 'pied-legal cx-pied');
    [['/mentions-legales', 'Mentions légales'], ['/cgu', 'Conditions d\u2019utilisation'], ['/confidentialite', 'Confidentialité']].forEach(function (l) {
      var a = el('a', '', l[1]);
      a.href = l[0];
      pied.appendChild(a);
    });
    page.appendChild(pied);
    document.body.appendChild(page);
    pageSurMesure = page;
    metier.input.focus({ preventScroll: true });
  }

  // La demande est partie : « C'est noté. On vous appelle sous 48 h. »
  function demandeEnvoyee(page, titre, form, metier, contact, moment, parEmail) {
    var nouveau = titreCx('C\u2019est noté.', 'On vous appelle sous 48\u00a0h.');
    titre.replaceWith(nouveau);
    form.textContent = '';
    form.onsubmit = function (ev) { ev.preventDefault(); };
    form.appendChild(el('h1', 'cx-h', 'Demande envoyée'));
    var sous = el('p', 'cx-sous');
    if (parEmail) {
      sous.append('Un e-mail de confirmation vient de partir à ');
      sous.appendChild(el('b', '', contact));
      sous.append('.');
    } else {
      sous.append('On vous appelle au ');
      sous.appendChild(el('b', '', contact));
      sous.append(' sous 48\u00a0h.');
    }
    form.appendChild(sous);
    var recap = el('div', 'cx-recap');
    [['Métier', metier], ['Contact', contact], ['On vous appelle', moment]].forEach(function (l) {
      var ligne = el('div');
      ligne.append(el('small', '', l[0]), el('b', '', l[1]));
      recap.appendChild(ligne);
    });
    form.appendChild(recap);
    var accueil = el('a', 'cx-btn', 'Retour à l\u2019accueil');
    accueil.href = '/';
    form.appendChild(accueil);
    accueil.focus({ preventScroll: true });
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
