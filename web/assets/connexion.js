// Fidia — connexion : une carte avec e-mail et mot de passe.
// Autres écrans dans la même carte : mot de passe oublié, code de confirmation, nouveau mot de passe.
(function () {
  var form = document.getElementById('cx-form');
  var params = new URLSearchParams(location.search);
  // Arrivée par le lien de l'e-mail « nouveau mot de passe » : ?nouveau=<jeton>
  var jeton = params.get('nouveau') || '';
  if (jeton) history.replaceState(null, '', location.pathname);
  var email = '';
  var EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  // ---------- Petits outils (le texte est toujours inséré comme texte, jamais comme HTML) ----------

  function el(balise, classe, texte) {
    var e = document.createElement(balise);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    return e;
  }

  function champ(libelle, attributs) {
    var bloc = el('label', 'cx-champ');
    bloc.appendChild(el('small', '', libelle));
    var input = el('input');
    Object.keys(attributs).forEach(function (cle) { input[cle] = attributs[cle]; });
    bloc.appendChild(input);
    if (attributs.type === 'password') {
      var voir = el('button', 'cx-voir', 'Afficher');
      voir.type = 'button';
      voir.setAttribute('aria-label', 'Afficher le mot de passe');
      voir.addEventListener('click', function (ev) {
        ev.preventDefault();
        var cache = input.type === 'password';
        input.type = cache ? 'text' : 'password';
        voir.textContent = cache ? 'Masquer' : 'Afficher';
        input.focus();
      });
      bloc.appendChild(voir);
    }
    return { bloc: bloc, input: input };
  }

  function lien(texte, action) {
    var b = el('button', 'cx-lien', texte);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  }

  // Vide la carte et pose le titre, la petite phrase et la zone de message.
  function carte(titre, sous) {
    form.textContent = '';
    form.onsubmit = null;
    form.appendChild(el('h1', 'cx-h', titre));
    var p = el('p', 'cx-sous', sous);
    form.appendChild(p);
    return p;
  }

  function zoneMessage() {
    var m = el('p', 'cx-msg');
    m.setAttribute('role', 'alert');
    return m;
  }

  function bouton(texte) {
    var b = el('button', 'cx-btn', texte);
    b.type = 'submit';
    return b;
  }

  function attente(b, oui, texte) {
    b.disabled = oui;
    if (texte) b.textContent = texte;
  }

  function ouvrirEspace() { location.replace('/espace.html'); }

  // ---------- Connexion ----------

  function vueConnexion(info) {
    carte('Connexion', 'Content de vous revoir.');
    var e = champ('E-mail', { type: 'email', name: 'username', autocomplete: 'username', inputMode: 'email', value: email, required: true });
    var m = champ('Mot de passe', { type: 'password', name: 'password', autocomplete: 'current-password', required: true });
    var ligne = el('div', 'cx-ligne');
    ligne.appendChild(lien('Mot de passe oublié ?', function () { email = e.input.value.trim(); vueOubli(); }));
    var msg = zoneMessage();
    if (info) { msg.textContent = info; msg.classList.add('ok'); }
    var b = bouton('Me connecter');
    var pas = el('p', 'cx-pas', 'Pas encore de compte ? ');
    var creer = el('a', '', 'Créer mon espace');
    creer.href = '/inscription.html';
    pas.appendChild(creer);
    form.append(e.bloc, m.bloc, ligne, msg, b, pas);
    (email ? m.input : e.input).focus({ preventScroll: true });

    form.onsubmit = async function (ev) {
      ev.preventDefault();
      msg.textContent = '';
      msg.className = 'cx-msg';
      var adresse = e.input.value.trim().toLowerCase();
      if (!EMAIL.test(adresse)) { msg.textContent = 'Cette adresse ne ressemble pas à un e-mail.'; return e.input.focus(); }
      if (!m.input.value) { msg.textContent = 'Tapez votre mot de passe.'; return m.input.focus(); }
      email = adresse;
      attente(b, true, 'Connexion…');
      try {
        await Fidia.api('/api/auth/connexion', { method: 'POST', body: { email: email, mot_de_passe: m.input.value } });
        ouvrirEspace();
      } catch (err) {
        attente(b, false, 'Me connecter');
        // Bon mot de passe, mais l'e-mail n'est pas encore confirmé : un code vient de partir.
        if (err.statut === 403) return vueCode(err.message);
        msg.textContent = err.statut === 401 ? 'E-mail ou mot de passe incorrect.' : err.message;
        m.input.value = '';
        m.input.focus();
      }
    };
  }

  // ---------- Mot de passe oublié : un lien par e-mail, valable 1 heure ----------

  function vueOubli() {
    var sous = carte('Mot de passe oublié', 'On vous envoie un lien pour en choisir un nouveau.');
    var e = champ('E-mail', { type: 'email', name: 'username', autocomplete: 'username', inputMode: 'email', value: email, required: true });
    var msg = zoneMessage();
    var b = bouton('Envoyer le lien');
    var retour = el('p', 'cx-pas');
    retour.appendChild(lien('Retour à la connexion', function () { vueConnexion(); }));
    form.append(e.bloc, msg, b, retour);
    e.input.focus({ preventScroll: true });

    form.onsubmit = async function (ev) {
      ev.preventDefault();
      msg.textContent = '';
      var adresse = e.input.value.trim().toLowerCase();
      if (!EMAIL.test(adresse)) { msg.textContent = 'Cette adresse ne ressemble pas à un e-mail.'; return e.input.focus(); }
      email = adresse;
      attente(b, true, 'Envoi…');
      try {
        await Fidia.api('/api/auth/oubli', { method: 'POST', body: { email: email } });
        sous.textContent = 'Si un compte existe avec ' + email + ', un e-mail vient de partir. Le lien marche 1 heure. Pensez à regarder dans les spams.';
        e.bloc.remove();
        b.remove();
      } catch (err) {
        attente(b, false, 'Envoyer le lien');
        msg.textContent = err.message;
      }
    };
  }

  // ---------- Code de confirmation (compte pas encore confirmé) ----------

  function vueCode(texte) {
    carte('Confirmez votre e-mail', texte || ('Un code vous a été envoyé à ' + email + '.'));
    var c = champ('Code à 6 chiffres', { type: 'text', inputMode: 'numeric', autocomplete: 'one-time-code', maxLength: 7, placeholder: '000000' });
    c.input.classList.add('cx-code');
    var ligne = el('div', 'cx-ligne');
    var renvoi = lien('Renvoyer le code', async function () {
      msg.textContent = '';
      msg.className = 'cx-msg';
      renvoi.disabled = true;
      try {
        await Fidia.api('/api/auth/renvoyer-code', { method: 'POST', body: { email: email } });
        msg.textContent = 'Nouveau code envoyé : il remplace l\u2019ancien.';
        msg.classList.add('ok');
      } catch (err) {
        msg.textContent = err.message;
      }
      setTimeout(function () { renvoi.disabled = false; }, 60000);
    });
    ligne.appendChild(renvoi);
    var msg = zoneMessage();
    var b = bouton('Valider');
    var retour = el('p', 'cx-pas');
    retour.appendChild(lien('Retour à la connexion', function () { vueConnexion(); }));
    form.append(c.bloc, ligne, msg, b, retour);
    c.input.focus({ preventScroll: true });

    c.input.addEventListener('input', function () {
      c.input.value = c.input.value.replace(/\D/g, '').slice(0, 6);
      msg.textContent = '';
      if (c.input.value.length === 6) form.requestSubmit();
    });

    var envoi = false;
    form.onsubmit = async function (ev) {
      ev.preventDefault();
      if (envoi) return;
      var code = c.input.value.replace(/\D/g, '');
      if (code.length !== 6) { msg.textContent = 'Le code fait 6 chiffres.'; return c.input.focus(); }
      envoi = true;
      attente(b, true, 'Vérification…');
      try {
        await Fidia.api('/api/auth/confirmer', { method: 'POST', body: { email: email, code: code } });
        ouvrirEspace();
      } catch (err) {
        envoi = false;
        attente(b, false, 'Valider');
        msg.textContent = err.message;
        c.input.select();
      }
    };
  }

  // ---------- Nouveau mot de passe (arrivée par le lien de l'e-mail) ----------

  function vueNouveau() {
    carte('Nouveau mot de passe', 'Choisissez-le : 8 caractères au moins.');
    var a = champ('Nouveau mot de passe', { type: 'password', autocomplete: 'new-password', required: true });
    var b2 = champ('Le même, encore une fois', { type: 'password', autocomplete: 'new-password', required: true });
    var msg = zoneMessage();
    var b = bouton('Enregistrer');
    form.append(a.bloc, b2.bloc, msg, b);
    a.input.focus({ preventScroll: true });

    form.onsubmit = async function (ev) {
      ev.preventDefault();
      msg.textContent = '';
      if (a.input.value.length < 8) { msg.textContent = 'Il faut au moins 8 caractères.'; return a.input.focus(); }
      if (a.input.value !== b2.input.value) { msg.textContent = 'Les deux mots de passe ne sont pas pareils.'; b2.input.value = ''; return b2.input.focus(); }
      attente(b, true, 'Enregistrement…');
      try {
        await Fidia.api('/api/auth/nouveau-mot-de-passe', { method: 'POST', body: { jeton: jeton, mot_de_passe: a.input.value } });
        ouvrirEspace();
      } catch (err) {
        // Lien expiré ou déjà utilisé : on propose d'en recevoir un autre.
        jeton = '';
        vueOubli();
        var m = form.querySelector('.cx-msg');
        if (m) m.textContent = err.message;
      }
    };
  }

  // ---------- Démarrage ----------

  if (jeton) return vueNouveau();

  vueConnexion();
  // Arrivée par « Ce n'est pas moi » (e-mail « mot de passe changé ») : directement « mot de passe oublié ».
  if (params.has('oubli')) vueOubli();

  // Déjà connecté ? On file directement dans l'espace.
  Fidia.api('/api/moi').then(ouvrirEspace).catch(function () {});
})();
