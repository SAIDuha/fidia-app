// Fidia — connexion sous forme de conversation : e-mail, puis mot de passe.
(function () {
  var fil = document.getElementById('fil');
  var form = document.getElementById('saisie');
  var champ = document.getElementById('reponse');
  var label = document.getElementById('reponse-label');
  var identifiant = document.getElementById('identifiant');
  var bouton = form.querySelector('button');
  var boutonOublie = document.getElementById('oublie');
  var boutonChanger = document.getElementById('changer');
  var reduit = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // On ne garde que les derniers messages à l'écran : la page ne défile jamais.
  function maxMessages() { return window.innerHeight < 700 || window.innerWidth < 600 ? 3 : 4; }

  function ranger() {
    var presents = Array.prototype.filter.call(fil.children, function (el) { return !el.classList.contains('part'); });
    var enTrop = presents.length - maxMessages();
    for (var i = 0; i < enTrop; i++) {
      (function (el) {
        el.classList.add('part');
        setTimeout(function () { el.remove(); }, reduit ? 0 : 260);
      })(presents[i]);
    }
  }

  var etape = 'email';
  var email = '';
  var nouveau = '';
  // Arrivée par le lien de l'e-mail « nouveau mot de passe » : ?nouveau=<jeton>
  var jeton = new URLSearchParams(location.search).get('nouveau') || '';
  if (jeton) history.replaceState(null, '', location.pathname);
  var occupe = false;

  function attendre(ms) {
    return new Promise(function (resoudre) { setTimeout(resoudre, reduit ? 0 : ms); });
  }

  function avatar() {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'avatar');
    svg.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#logo');
    svg.appendChild(use);
    return svg;
  }

  // Ajoute un message. Le texte est toujours inséré comme texte, jamais comme HTML.
  function message(texte, deMoi, classe) {
    var ligne = document.createElement('div');
    ligne.className = 'msg' + (deMoi ? ' moi' : '') + (classe ? ' ' + classe : '');
    if (!deMoi) ligne.appendChild(avatar());
    var bulle = document.createElement('div');
    bulle.className = 'bulle';
    bulle.textContent = texte;
    if (!deMoi) {
      var nomLecteur = document.createElement('span');
      nomLecteur.className = 'visually-hidden';
      nomLecteur.textContent = 'Fidia : ';
      bulle.prepend(nomLecteur);
    }
    ligne.appendChild(bulle);
    fil.appendChild(ligne);
    ranger();
    return ligne;
  }

  async function fidiaDit(texte, delai, classe) {
    var ligne = document.createElement('div');
    ligne.className = 'msg';
    ligne.setAttribute('aria-hidden', 'true');
    ligne.appendChild(avatar());
    var points = document.createElement('div');
    points.className = 'ecrit';
    points.innerHTML = '<i></i><i></i><i></i>';
    ligne.appendChild(points);
    fil.appendChild(ligne);
    ranger();
    await attendre(delai || 650);
    ligne.remove();
    return message(texte, false, classe);
  }

  function preparerChamp(type) {
    champ.value = '';
    if (type === 'mot_de_passe') {
      champ.type = 'password';
      champ.inputMode = 'text';
      champ.autocomplete = 'current-password';
      champ.placeholder = 'Votre mot de passe';
      label.textContent = 'Votre mot de passe';
    } else if (type === 'code') {
      champ.type = 'text';
      champ.inputMode = 'numeric';
      champ.autocomplete = 'one-time-code';
      champ.placeholder = 'Code à 6 chiffres';
      label.textContent = 'Code reçu par e-mail';
    } else if (type === 'nouveau1' || type === 'nouveau2') {
      champ.type = 'password';
      champ.inputMode = 'text';
      champ.autocomplete = 'new-password';
      champ.placeholder = type === 'nouveau1' ? 'Nouveau mot de passe' : 'Le même, encore une fois';
      label.textContent = champ.placeholder;
    } else {
      champ.type = 'email';
      champ.inputMode = 'email';
      champ.autocomplete = 'username';
      champ.placeholder = 'Votre e-mail';
      label.textContent = 'Votre e-mail';
    }
    champ.focus();
  }

  function bloquer(oui) {
    occupe = oui;
    champ.disabled = oui;
    bouton.disabled = oui;
  }

  form.addEventListener('submit', async function (e) {
    e.preventDefault();
    if (occupe) return;
    var valeur = champ.value.trim();
    if (!valeur) return champ.focus();

    if (etape === 'oubli') {
      message(valeur, true);
      bloquer(true);
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(valeur)) {
        await fidiaDit('Cette adresse ne ressemble pas à un e-mail. Vous pouvez la retaper ?', 600, 'erreur-msg');
        bloquer(false);
        return preparerChamp('email');
      }
      email = valeur.toLowerCase();
      return envoyerLien();
    }

    if (etape === 'code') {
      var code = valeur.replace(/\D/g, '');
      message(code || valeur, true);
      bloquer(true);
      if (code.length !== 6) {
        await fidiaDit('Le code fait 6 chiffres. Vous pouvez le retaper ?', 500, 'erreur-msg');
        bloquer(false);
        return preparerChamp('code');
      }
      try {
        var confirme = await Fidia.api('/api/auth/confirmer', { method: 'POST', body: { email: email, code: code } });
        await fidiaDit('C\u2019est confirmé, ' + confirme.nom + '. J\u2019ouvre votre espace.', 600);
        await attendre(700);
        location.replace('/espace.html');
      } catch (err) {
        await fidiaDit(err.message, 600, 'erreur-msg');
        bloquer(false);
        preparerChamp('code');
      }
      return;
    }

    if (etape === 'nouveau1') {
      message('••••••••', true);
      bloquer(true);
      if (champ.value.length < 8) {
        await fidiaDit('Il faut au moins 8 caractères. On recommence ?', 600, 'erreur-msg');
        bloquer(false);
        return preparerChamp('nouveau1');
      }
      nouveau = champ.value;
      await fidiaDit('Retapez-le, pour être sûr.', 500);
      etape = 'nouveau2';
      bloquer(false);
      return preparerChamp('nouveau2');
    }

    if (etape === 'nouveau2') {
      message('••••••••', true);
      bloquer(true);
      if (champ.value !== nouveau) {
        nouveau = '';
        await fidiaDit('Les deux ne sont pas pareils. Choisissez-le à nouveau.', 600, 'erreur-msg');
        etape = 'nouveau1';
        bloquer(false);
        return preparerChamp('nouveau1');
      }
      try {
        var c = await Fidia.api('/api/auth/nouveau-mot-de-passe', { method: 'POST', body: { jeton: jeton, mot_de_passe: nouveau } });
        nouveau = '';
        await fidiaDit('C\u2019est fait, ' + c.nom + '. J\u2019ouvre votre espace.', 600);
        await attendre(700);
        location.replace('/espace.html');
      } catch (err) {
        nouveau = '';
        await fidiaDit(err.message, 600, 'erreur-msg');
        await fidiaDit('Quel est votre e-mail ?', 500);
        etape = 'email';
        bloquer(false);
        preparerChamp('email');
      }
      return;
    }

    if (etape === 'email') {
      message(valeur, true);
      bloquer(true);
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(valeur)) {
        await fidiaDit('Cette adresse ne ressemble pas à un e-mail. Vous pouvez la retaper ?', 600, 'erreur-msg');
        bloquer(false);
        return preparerChamp('email');
      }
      email = valeur.toLowerCase();
      identifiant.value = email;
      await fidiaDit('Parfait. Et votre mot de passe ?');
      etape = 'mot_de_passe';
      boutonChanger.hidden = false;
      bloquer(false);
      return preparerChamp('mot_de_passe');
    }

    // Étape mot de passe : on n'affiche jamais le vrai mot de passe dans la conversation.
    message('••••••••', true);
    bloquer(true);
    champ.placeholder = 'Connexion…';
    var motDePasse = champ.value;
    champ.value = '';
    try {
      var commerce = await Fidia.api('/api/auth/connexion', {
        method: 'POST',
        body: { email: email, mot_de_passe: motDePasse }
      });
      await fidiaDit('C’est bon, ' + commerce.nom + '. J’ouvre votre espace.', 600);
      await attendre(700);
      location.replace('/espace.html');
    } catch (err) {
      if (err.statut === 403) {
        // Bon mot de passe, mais l'e-mail n'est pas encore confirmé : on demande le code.
        await fidiaDit(err.message, 600);
        await fidiaDit('Recopiez-le ici. Pensez à regarder dans les spams.', 500);
        etape = 'code';
        boutonChanger.hidden = true;
        bloquer(false);
        return preparerChamp('code');
      }
      var texte = err.statut === 401
        ? 'Ce mot de passe ne correspond pas à ' + email + '. On réessaie ?'
        : err.message;
      await fidiaDit(texte, 600, 'erreur-msg');
      bloquer(false);
      preparerChamp('mot_de_passe');
    }
  });

  // Mot de passe oublié : Fidia envoie un lien par e-mail, valable 1 heure.
  async function envoyerLien() {
    try {
      await Fidia.api('/api/auth/oubli', { method: 'POST', body: { email: email } });
      await fidiaDit('C\u2019est parti. Si un compte existe avec ' + email + ', vous allez recevoir un e-mail avec un lien, valable 1 heure. Pensez à regarder dans les spams.', 700);
    } catch (err) {
      await fidiaDit(err.message, 600, 'erreur-msg');
    }
    etape = email ? 'mot_de_passe' : 'email';
    boutonOublie.disabled = false;
    bloquer(false);
    preparerChamp(etape);
  }

  boutonOublie.addEventListener('click', async function () {
    if (occupe) return;
    bloquer(true);
    boutonOublie.disabled = true;
    message('Mot de passe oublié', true);
    if (!email) {
      await fidiaDit('Pas de souci. Quel est votre e-mail ? Je vous envoie un lien pour en choisir un nouveau.', 650);
      etape = 'oubli';
      boutonOublie.disabled = false;
      bloquer(false);
      return preparerChamp('email');
    }
    await fidiaDit('Pas de souci. Je vous envoie un lien à ' + email + '.', 500);
    bloquer(true);
    return envoyerLien();
  });

  boutonChanger.addEventListener('click', async function () {
    if (occupe) return;
    bloquer(true);
    message('Changer d\u2019e-mail', true);
    await fidiaDit('D\u2019accord. Quel est votre e-mail ?', 500);
    etape = 'email';
    email = '';
    boutonChanger.hidden = true;
    bloquer(false);
    preparerChamp('email');
  });

  if (jeton) {
    boutonOublie.hidden = true;
    (async function () {
      bloquer(true);
      await attendre(250);
      await fidiaDit('Choisissez votre nouveau mot de passe. 8 caractères au moins.', 600);
      etape = 'nouveau1';
      bloquer(false);
      preparerChamp('nouveau1');
    })();
    return;
  }

  // Déjà connecté ? On file directement dans l'espace. Sinon, Fidia ouvre la conversation.
  Fidia.api('/api/moi')
    .then(function () { location.replace('/espace.html'); })
    .catch(async function () {
      bloquer(true);
      await attendre(250);
      await fidiaDit('Contente de vous revoir. Quel est votre e-mail ?', 600);
      bloquer(false);
      preparerChamp('email');
      // Arrivée par « Ce n'est pas moi » (e-mail « mot de passe changé ») : on lance tout de suite le nouveau mot de passe.
      if (new URLSearchParams(location.search).has('oubli')) boutonOublie.click();
    });
})();
