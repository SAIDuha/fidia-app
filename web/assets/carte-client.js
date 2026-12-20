// Fidia — la page que voit le client après le scan : sa carte de fidélité et sa visite.
// Le même dessin sert à la vraie page (/c/<code>) et à l'aperçu du studio, dans l'espace commerçant.
(function () {
  // Texte de la case SMS, avec le lien « Vos données » vers la page confidentialité.
  function texteAccord(c) {
    var span = document.createElement('span');
    span.append("J'accepte de recevoir les SMS de " + c.nom + ' pour revenir au bon moment. STOP à tout moment. ');
    var lien = document.createElement('a');
    lien.href = '/confidentialite';
    lien.target = '_blank';
    lien.className = 'lien-legal';
    lien.textContent = 'Vos données';
    lien.addEventListener('click', function (ev) { ev.stopPropagation(); });
    span.appendChild(lien);
    return span;
  }

  var LOGO_FIDIA =
    '<svg viewBox="0 0 64 64" aria-hidden="true">' +
    '<path d="M18 8 H46 A14 14 0 0 1 60 22 V34 A14 14 0 0 1 46 48 H26 L14 58 L16 47 A14 14 0 0 1 4 34 V22 A14 14 0 0 1 18 8 Z" fill="#2DD4BF"/>' +
    '<path d="M37.5 18.5 A11 11 0 1 0 43 28" fill="none" stroke="#14161A" stroke-width="4.5" stroke-linecap="round"/>' +
    '<path d="M43 20.5 L47.5 29 L38.5 29 Z" fill="#14161A"/>' +
    '<path d="M32 38 C21 31 19 25 23.5 21 C27 18 30.5 19.5 32 22.5 C33.5 19.5 37 18 40.5 21 C45 25 43 31 32 38 Z" fill="#14161A" transform="translate(32 28) scale(0.36) translate(-32 -28)"/>' +
    '</svg>';

  function el(tag, classe, texte) {
    var e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texte !== undefined && texte !== null) e.textContent = texte;
    return e;
  }

  function marqueFidia(classe) {
    var m = el('span', classe);
    m.innerHTML = LOGO_FIDIA; // dessin fixe, aucun texte venant de l'extérieur
    var mot = el('b');
    mot.append('fid', el('span', '', 'ia'));
    m.appendChild(mot);
    return m;
  }

  function initiales(nom) {
    return (nom || '').split(/\s+/).map(function (m) { return m.charAt(0); }).join('').slice(0, 2).toUpperCase() || 'F';
  }

  // Les ronds de la carte : pleins jusqu'à « tampons », le dernier porte la récompense.
  function rangeeTampons(total, pleins, nouveau, cadeau, mot) {
    var r = el('div', 'cl-tampons');
    r.style.gridTemplateColumns = 'repeat(' + total + ', minmax(0, 1fr))';
    for (var i = 1; i <= total; i++) {
      var t = el('i', i <= pleins ? 'plein' : '');
      // Chaque case garde son numéro : une case tamponnée devient un petit coup de tampon à l'encre.
      if (i === total && cadeau) { t.classList.add('cadeau'); t.textContent = mot || 'cadeau'; }
      else t.textContent = String(i);
      if (nouveau && i === pleins) t.classList.add('nouveau');
      r.appendChild(t);
    }
    return r;
  }

  // options :
  //   commerce : { nom, metier, ville, couleur, titre, tampons, prestations:[{id,nom}] }
  //   logo     : adresse de l'image du commerçant, ou ''
  //   etat     : 'nouveau' | 'reconnu' | 'fait' | 'lien' (ouvert depuis le message d'accueil : pas de tampon)
  //   client   : { prenom, tampons, derniere_prestation_id, deja_aujourdhui } (reconnu / fait)
  //   resultat : réponse de l'enregistrement (fait)
  //   apercu   : vrai dans le studio : champs inactifs, zones cliquables
  //   quandValide(donnees, bouton, erreur), quandOublie()
  function dessiner(racine, o) {
    var c = o.commerce;
    racine.textContent = '';
    racine.className = 'cl t-' + (c.couleur || 'ink') + (o.apercu ? ' apercu' : '');

    // En-tête : logo et nom du commerce
    var ent = el('div', 'cl-ent');
    var pastille;
    if (o.logo) {
      pastille = el('span', 'cl-logo img');
      var img = el('img');
      img.src = o.logo;
      img.alt = '';
      pastille.appendChild(img);
    } else {
      pastille = el('span', 'cl-logo', initiales(c.nom));
    }
    var ident = el('div');
    ident.append(el('b', '', c.nom), el('small', '', [c.metier, c.ville].filter(Boolean).join(' · ')));
    ent.append(pastille, ident);
    racine.appendChild(ent);

    var etat = o.etat;
    if (etat === 'fait') { dessinerTampon(racine, o); return; }

    // La carte de fidélité
    var client = o.client || {};
    var pleins = client.tampons || 0;
    var carte = el('div', 'cl-carte');
    var k = el('div', 'k');
    k.append(el('span', '', 'Carte de fidélité'), marqueFidia('cl-fidia'));
    var titre = el('div', 'cl-titre', c.titre);
    titre.dataset.zone = 'titre';
    var rangee = rangeeTampons(c.tampons, pleins, false, c.recompense !== false, c.recompense_case);
    rangee.dataset.zone = 'tampons';
    carte.append(k, titre, rangee);
    racine.appendChild(carte);

    // Le volet du bas
    var volet = el('div', 'cl-volet');
    racine.appendChild(volet);

    if (etat === 'lien') { voletLien(volet, o); return; }

    var formulaire = el('form', 'cl-form');
    formulaire.noValidate = true;
    volet.appendChild(formulaire);

    var champPrenom, champTel, case_;
    if (etat === 'reconnu') {
      formulaire.appendChild(el('h2', '', 'Bon retour, ' + client.prenom + '.'));
      formulaire.appendChild(el('p', 'cl-sous', "Pour quelle prestation aujourd'hui ?"));
    } else {
      formulaire.appendChild(el('h2', '', 'Ajoutez votre premier tampon'));
      champPrenom = champ(formulaire, 'Prénom', 'Sarah', 'given-name', 'text');
      champTel = champ(formulaire, 'Téléphone portable', '06 12 34 56 78', 'tel', 'tel');
      formulaire.appendChild(el('span', 'cl-lab', "Aujourd'hui"));
    }

    // Les prestations du jour, en pastilles ; « Autre » toujours là.
    var choisie = etat === 'reconnu' ? (client.derniere_prestation_id || null) : undefined;
    var liste = c.prestations.slice();
    if (choisie && !liste.some(function (p) { return p.id === choisie; })) choisie = undefined;
    var pastilles = el('div', 'cl-chips');
    pastilles.dataset.zone = 'prestations';
    pastilles.setAttribute('role', 'group');
    pastilles.setAttribute('aria-label', "Prestation d'aujourd'hui");
    liste.concat([{ id: null, nom: 'Autre' }]).forEach(function (p) {
      var b = el('button', '', p.nom);
      b.type = 'button';
      b.setAttribute('aria-pressed', p.id === choisie ? 'true' : 'false');
      b.addEventListener('click', function () {
        if (o.apercu) return;
        choisie = p.id;
        pastilles.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      });
      pastilles.appendChild(b);
    });
    formulaire.appendChild(pastilles);

    if (etat !== 'reconnu') {
      var accord = el('label', 'cl-accord');
      case_ = el('input');
      case_.type = 'checkbox';
      accord.append(case_, texteAccord(c));
      formulaire.appendChild(accord);
    }

    var erreur = el('p', 'cl-erreur');
    erreur.setAttribute('role', 'alert');
    var bouton = el('button', 'cl-btn', 'Tamponner ma carte');
    bouton.type = 'submit';
    formulaire.append(erreur, bouton);

    if (etat === 'reconnu') {
      var pasMoi = el('button', 'cl-pasmoi', "Ce n'est pas moi");
      pasMoi.type = 'button';
      pasMoi.addEventListener('click', function () { if (!o.apercu && o.quandOublie) o.quandOublie(); });
      formulaire.appendChild(pasMoi);
    }
    volet.appendChild(marqueFidia('cl-pied'));

    if (o.apercu) {
      formulaire.querySelectorAll('input').forEach(function (i) { i.tabIndex = -1; i.readOnly = true; });
      bouton.tabIndex = -1;
      formulaire.addEventListener('submit', function (e) { e.preventDefault(); });
      return;
    }

    formulaire.addEventListener('submit', function (e) {
      e.preventDefault();
      erreur.textContent = '';
      var donnees = { prestation_id: choisie };
      if (etat !== 'reconnu') {
        donnees.prenom = champPrenom.value.trim();
        donnees.telephone = champTel.value.trim();
        donnees.accord_sms = case_.checked;
        if (!donnees.prenom) { erreur.textContent = 'Indiquez votre prénom.'; champPrenom.focus(); return; }
        if (!donnees.telephone) { erreur.textContent = 'Indiquez votre numéro de portable.'; champTel.focus(); return; }
      }
      if (choisie === undefined) { erreur.textContent = "Choisissez ce que vous avez fait aujourd'hui."; return; }
      o.quandValide(donnees, bouton, erreur);
    });
  }

  // Ouvert depuis le lien du message d'accueil, chez elle : sa carte et l'accord SMS, jamais de tampon.
  function voletLien(volet, o) {
    var c = o.commerce;
    var client = o.client || {};
    var bloc = el('div', 'cl-form');
    bloc.appendChild(el('h2', '', 'Bonjour ' + client.prenom + '.'));
    bloc.appendChild(el('p', 'cl-sous', client.tampons
      ? 'Votre carte chez ' + c.nom + '. Le prochain tampon, c\'est à votre prochaine visite : scannez l\'affiche au comptoir.'
      : 'Votre carte chez ' + c.nom + ' est prête. Votre premier tampon, c\'est à votre prochaine visite : scannez l\'affiche au comptoir.'));
    var erreur = el('p', 'cl-erreur');
    erreur.setAttribute('role', 'alert');
    if (client.accord_sms) {
      bloc.appendChild(el('p', 'cl-ok', c.nom + ' vous écrira par SMS quand ce sera le bon moment pour revenir. STOP à tout moment.'));
    } else {
      var accord = el('label', 'cl-accord');
      var case_ = el('input');
      case_.type = 'checkbox';
      accord.append(case_, texteAccord(c));
      var bouton = el('button', 'cl-btn', 'Valider');
      bouton.type = 'button';
      bouton.addEventListener('click', function () {
        erreur.textContent = '';
        if (!case_.checked) { erreur.textContent = 'Cochez la case pour recevoir les SMS.'; return; }
        if (o.quandAccepte) o.quandAccepte(bouton, erreur);
      });
      bloc.append(accord, erreur, bouton);
    }
    var pasMoi = el('button', 'cl-pasmoi', "Ce n'est pas moi");
    pasMoi.type = 'button';
    pasMoi.addEventListener('click', function () { if (o.quandOublie) o.quandOublie(); });
    bloc.appendChild(pasMoi);
    volet.append(bloc, marqueFidia('cl-pied'));
  }

  var MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  function dateCourte(iso) {
    var d = iso ? new Date(iso) : new Date();
    return d.getDate() + ' ' + MOIS[d.getMonth()];
  }

  // Avis Google, sous le tampon : proposé à partir de la 2e visite, tant que le client ne l'a pas ouvert.
  // Les 5 étoiles mènent toutes à la page Google du commerce : c'est là que le client choisit sa note.
  function blocAvis(c, r, o) {
    var m = location.pathname.match(/^\/c\/([^/]+)/);
    if (!r.proposer_avis || o.apercu || !m || (r.carte_pleine && c.recompense !== false)) return null;
    var lien = '/c/' + m[1] + '/avis';
    var bloc = el('div', 'cl-avis');
    var titre = el('p', 'cl-avis-titre');
    var logo = el('img');
    logo.src = '/assets/img/google.png';
    logo.alt = 'Google';
    titre.append('Notez ' + c.nom + ' sur ', logo);
    var etoiles = el('div', 'cl-etoiles');
    for (var i = 1; i <= 5; i++) {
      var a = el('a');
      a.href = lien;
      a.target = '_blank';
      a.rel = 'noopener';
      a.setAttribute('aria-label', i + ' étoile' + (i > 1 ? 's' : '') + ' : ouvrir Google');
      a.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5l2.9 6.2 6.6.7-5 4.5 1.4 6.6L12 17.2 6.1 20.5l1.4-6.6-5-4.5 6.6-.7z"/></svg>';
      a.addEventListener('click', function () {
        setTimeout(function () { bloc.classList.add('fait'); bloc.querySelector('small').textContent = 'Merci, ça aide beaucoup !'; }, 300);
      });
      etoiles.appendChild(a);
    }
    bloc.append(titre, etoiles, el('small', '', 'Une étoile ouvre Google, où vous choisissez votre note.'));
    return bloc;
  }

  // Après la visite : un coup de tampon à l'encre sur l'écran, comme sur une carte papier.
  function dessinerTampon(racine, o) {
    var c = o.commerce;
    var r = o.resultat;
    var avecRecompense = c.recompense !== false;
    var pleine = r.carte_pleine && avecRecompense;

    var zone = el('div', 'cl-encre');
    var sceau = el('div', 'cl-sceau' + (r.nouvelle_visite ? ' frappe' : ''));
    sceau.setAttribute('aria-hidden', 'true');
    sceau.append(
      el('small', '', pleine ? 'Gagné' : (r.nouvelle_visite ? 'Tamponné' : 'Déjà tamponné')),
      el('b', '', r.tampons + '/' + c.tampons),
      el('span', '', c.nom)
    );
    zone.appendChild(sceau);

    var phrase = el('p', 'cl-encre-titre');
    var reste = c.tampons - r.tampons;
    if (pleine) {
      phrase.appendChild(el('em', '', c.recompense_gagnee || 'Votre récompense est offerte.'));
    } else if (avecRecompense && reste > 0) {
      phrase.append('Encore ', el('em', '', reste + ' visite' + (reste > 1 ? 's' : '')), el('br'), 'avant ' + c.recompense_courte + '.');
    } else {
      phrase.append(el('em', '', r.tampons + ' visite' + (r.tampons > 1 ? 's' : '')), ' chez ' + c.nom + '.');
    }
    zone.appendChild(phrase);

    var detail = el('p', 'cl-encre-date');
    if (pleine && r.code_recompense) {
      detail.append('Montrez cet écran au comptoir', el('br'));
      detail.appendChild(el('span', 'cl-code', r.code_recompense));
    } else {
      detail.textContent = dateCourte(r.derniere_visite_le) + (r.derniere_prestation_nom ? ' · ' + r.derniere_prestation_nom : '') +
        (r.nouvelle_visite ? '' : ' · déjà enregistrée aujourd\'hui');
    }
    zone.appendChild(detail);
    var avis = blocAvis(c, r, o);
    if (avis) zone.appendChild(avis);
    racine.appendChild(zone);

    var rangee = rangeeTampons(c.tampons, r.tampons, r.nouvelle_visite, avecRecompense, c.recompense_case);
    rangee.classList.add('cl-tampons-bas');
    racine.appendChild(rangee);
    racine.appendChild(marqueFidia('cl-pied cl-pied-sombre'));
  }

  function champ(parent, libelle, exemple, auto, type) {
    var lab = el('label', 'cl-champ');
    var i = el('input');
    i.type = type;
    i.placeholder = exemple;
    i.autocomplete = auto;
    if (type === 'tel') i.inputMode = 'tel';
    i.maxLength = type === 'tel' ? 30 : 40;
    lab.append(el('span', 'cl-lab', libelle), i);
    parent.appendChild(lab);
    return i;
  }

  // Dans l'aperçu, le téléphone a une taille fixe : on règle la taille du texte pour que tout tienne.
  function ajuster(racine) {
    var taille = racine.clientHeight / 46;
    racine.style.fontSize = taille + 'px';
    var garde = 40;
    while (racine.scrollHeight > racine.clientHeight + 1 && garde-- > 0) {
      taille -= 0.25;
      racine.style.fontSize = taille + 'px';
    }
  }

  // Sur le vrai téléphone : tout tient dans l'écran, en réduisant un peu le texte si besoin (pas sous 13 px).
  function ajusterEcran(racine) {
    // Les animations (tampon qui s'agrandit) faussent la mesure : on les coupe le temps de mesurer.
    racine.classList.add('mesure');
    racine.style.height = window.innerHeight + 'px';
    var taille = 16;
    racine.style.fontSize = taille + 'px';
    while (racine.scrollHeight > racine.clientHeight + 1 && taille > 13) {
      taille -= 0.5;
      racine.style.fontSize = taille + 'px';
    }
    // Si ça ne tient toujours pas (très petit écran), on laisse la page défiler plutôt que de couper.
    if (racine.scrollHeight > racine.clientHeight + 1) racine.style.height = '';
    racine.classList.remove('mesure');
  }

  window.FidiaCarte = { dessiner: dessiner, ajuster: ajuster, ajusterEcran: ajusterEcran };
})();
