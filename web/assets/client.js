// Fidia — la vraie page du client (/c/<code>) : charge la carte, enregistre la visite.
(function () {
  var page = document.getElementById('page');
  var code = location.pathname.split('/').filter(Boolean)[1] || '';
  // Le lien du message d'accueil porte « ?j=… » : la cliente est reconnue sans rien taper.
  var jeton = new URLSearchParams(location.search).get('j') || '';
  var donnees = null;

  function afficher(etat, extra) {
    var c = donnees.commerce;
    document.title = 'Ma carte · ' + c.nom;
    FidiaCarte.dessiner(page, {
      commerce: c,
      logo: c.logo ? '/c/' + encodeURIComponent(code) + '/logo' : '',
      etat: etat,
      client: donnees.client,
      resultat: extra,
      quandValide: valider,
      quandOublie: oublier,
      quandAccepte: accepter
    });
    FidiaCarte.ajusterEcran(page);
  }
  window.addEventListener('resize', function () { if (donnees) FidiaCarte.ajusterEcran(page); });

  async function charger() {
    try {
      donnees = await Fidia.api('/api/c/' + encodeURIComponent(code) + (jeton ? '?j=' + encodeURIComponent(jeton) : ''));
      // Le jeton ne reste pas dans la barre d'adresse (capture d'écran, lien partagé…).
      if (jeton) history.replaceState(null, '', location.pathname);
      if (donnees.depuis_lien) afficher('lien');
      else afficher(donnees.client ? 'reconnu' : 'nouveau');
    } catch (err) {
      page.textContent = '';
      var p = document.createElement('p');
      p.className = 'cl-attente';
      p.textContent = err.statut === 404 ? "Ce QR code n'est plus valable." : err.message;
      page.appendChild(p);
    }
  }

  async function valider(corps, bouton, erreur) {
    bouton.disabled = true;
    bouton.textContent = 'Un instant…';
    try {
      var resultat = await Fidia.api('/api/c/' + encodeURIComponent(code) + '/visite', { method: 'POST', body: corps });
      donnees.client = resultat;
      afficher('fait', resultat);
    } catch (err) {
      erreur.textContent = err.message;
      bouton.disabled = false;
      bouton.textContent = 'Tamponner ma carte';
    }
  }

  async function accepter(bouton, erreur) {
    bouton.disabled = true;
    try {
      donnees.client = await Fidia.api('/api/c/' + encodeURIComponent(code) + '/accord', { method: 'POST', body: { accord_sms: true } });
      afficher('lien');
    } catch (err) {
      erreur.textContent = err.message;
      bouton.disabled = false;
    }
  }

  async function oublier() {
    try { await Fidia.api('/api/c/' + encodeURIComponent(code) + '/oublier', { method: 'POST' }); } catch (e) { /* sans gravité */ }
    donnees.client = null;
    afficher('nouveau');
  }

  charger();
})();
