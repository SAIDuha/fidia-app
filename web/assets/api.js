// Fidia — petit outil commun pour parler au serveur.
(function () {
  async function api(chemin, options) {
    options = options || {};
    var init = {
      method: options.method || 'GET',
      credentials: 'same-origin',
      headers: {}
    };
    if (options.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(options.body);
    }
    // Un fichier envoyé tel quel (import de clientes).
    if (options.brut !== undefined) {
      init.headers['Content-Type'] = 'application/octet-stream';
      init.body = options.brut;
    }
    var reponse;
    try {
      reponse = await fetch(chemin, init);
    } catch (e) {
      throw new Error('Pas de connexion au serveur. Vérifiez votre internet.');
    }
    if (reponse.status === 204) return null;
    var donnees = null;
    try { donnees = await reponse.json(); } catch (e) { /* réponse vide */ }
    if (!reponse.ok) {
      var message = (donnees && typeof donnees.detail === 'string') ? donnees.detail : 'Une erreur est survenue.';
      var erreur = new Error(message);
      erreur.statut = reponse.status;
      throw erreur;
    }
    return donnees;
  }

  function afficherErreur(element, message) {
    element.textContent = message;
    element.classList.add('visible');
  }

  function cacherErreur(element) {
    element.textContent = '';
    element.classList.remove('visible');
  }

  var minuteurToast = null;
  function toast(message) {
    var el = document.querySelector('.toast');
    if (!el) {
      el = document.createElement('div');
      el.className = 'toast';
      el.setAttribute('role', 'status');
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add('visible');
    clearTimeout(minuteurToast);
    minuteurToast = setTimeout(function () { el.classList.remove('visible'); }, 2200);
  }

  window.Fidia = { api: api, afficherErreur: afficherErreur, cacherErreur: cacherErreur, toast: toast };
})();
