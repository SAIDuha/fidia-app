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

  // Les petits dessins du métier, comme sur l'affiche (ciseaux pour un barbier, pattes pour un toiletteur…).
  var DESSINS = {
    ciseaux: '<circle cx="8" cy="10" r="6"/><circle cx="8" cy="30" r="6"/><path d="M13 13 38 28M13 27 38 12"/>',
    peigne: '<path d="M2 8h36v8H2zM6 16v14M12 16v14M18 16v14M24 16v14M30 16v14M36 16v14"/>',
    rasoir: '<path d="M4 30 22 12M22 12h14v8H24z"/>',
    moustache: '<path d="M4 22c6-8 14-4 16 0 2-4 10-8 16 0-6 6-14 4-16-1-2 5-10 7-16 1z"/>',
    vernis: '<path d="M14 4h12v10H14zM10 14h20v22H10z"/><path d="M14 22h12"/>',
    lime: '<path d="M8 36 34 6a3 3 0 0 1 4 4L12 40a3 3 0 0 1-4-4z"/>',
    etoile: '<path d="M20 4c1 10 6 15 16 16-10 1-15 6-16 16-1-10-6-15-16-16 10-1 15-6 16-16z"/>',
    goutte: '<path d="M20 4c8 11 12 17 12 23a12 12 0 0 1-24 0c0-6 4-12 12-23z"/>',
    pinceau: '<path d="M30 4 16 22M16 22c-6-2-10 4-10 12 8 0 14-4 12-10z"/>',
    pot: '<path d="M8 12h24v6H8zM10 18h20v16a2 2 0 0 1-2 2H12a2 2 0 0 1-2-2z"/>',
    fleur: '<circle cx="20" cy="20" r="4"/><circle cx="20" cy="9" r="6"/><circle cx="31" cy="20" r="6"/><circle cx="20" cy="31" r="6"/><circle cx="9" cy="20" r="6"/>',
    patte: '<path d="M20 22c6 0 11 5 11 10 0 4-4 5-11 5S9 36 9 32c0-5 5-10 11-10z"/><circle cx="8" cy="17" r="3.5"/><circle cx="15" cy="9" r="3.5"/><circle cx="25" cy="9" r="3.5"/><circle cx="32" cy="17" r="3.5"/>',
    os: '<path d="M10 14a5 5 0 1 1 6-6l8 8a5 5 0 1 1 6 6 5 5 0 1 1-6 6l-8-8a5 5 0 1 1-6-6z"/>',
    brosse: '<path d="M4 10h22v10H4zM8 20v8M13 20v8M18 20v8M23 20v8M26 15h10"/>',
    coeur: '<path d="M20 34S5 25 5 15a7.5 7.5 0 0 1 15-2 7.5 7.5 0 0 1 15 2c0 10-15 19-15 19z"/>',
    cle: '<path d="M26 4a8 8 0 0 0-7 11L5 29a3 3 0 0 0 5 5l14-14a8 8 0 0 0 11-7l-5 3-5-5 3-5z"/>',
    roue: '<circle cx="20" cy="20" r="15"/><circle cx="20" cy="20" r="5"/><path d="M20 5v10M20 25v10M5 20h10M25 20h10"/>',
    ecrou: '<path d="M12 6h16l8 14-8 14H12L4 20z"/><circle cx="20" cy="20" r="5"/>',
    voiture: '<path d="M4 26v-6l5-8h20l6 8v6zM4 26h32"/><circle cx="11" cy="28" r="4"/><circle cx="29" cy="28" r="4"/>',
    haltere: '<path d="M4 14v12M9 10v20M31 10v20M36 14v12M9 20h22"/>',
    chrono: '<circle cx="20" cy="23" r="13"/><path d="M20 23v-7M16 4h8M20 4v6"/>',
    bouteille: '<path d="M16 4h8v6l4 5v21H12V15l4-5z"/><path d="M12 22h16"/>',
    eclair: '<path d="M22 4 8 24h10l-2 12 14-20H20z"/>',
    ancre: '<circle cx="20" cy="8" r="4"/><path d="M20 12v24M12 18h16M6 26c2 7 8 10 14 10s12-3 14-10"/>',
    rose: '<path d="M20 30c-8 0-12-6-12-12 4 0 6 2 7 4 0-6 2-10 5-12 3 2 5 6 5 12 1-2 3-4 7-4 0 6-4 12-12 12zM20 30v8"/>',
    encre: '<path d="M12 14h16v20H12zM15 6h10v8H15z"/><path d="M16 24h8"/>',
    lunettes: '<circle cx="10" cy="24" r="7"/><circle cx="30" cy="24" r="7"/><path d="M17 23c2-2 4-2 6 0M3 22 6 12M37 22 34 12"/>',
    oeil: '<path d="M3 20c5-8 11-12 17-12s12 4 17 12c-5 8-11 12-17 12S8 28 3 20z"/><circle cx="20" cy="20" r="5"/>',
    etui: '<path d="M4 14h32v14a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z"/><path d="M4 20h32"/>',
    rond: '<circle cx="20" cy="20" r="12"/>',
    vague: '<path d="M2 22c6-8 12-8 18 0s12 8 18 0"/>',
    triangle: '<path d="M20 6 34 32H6z"/>'
  };
  var METIERS = {
    barbier: ['ciseaux', 'peigne', 'rasoir', 'moustache'],
    coiffure: ['ciseaux', 'peigne', 'goutte', 'etoile'],
    onglerie: ['vernis', 'lime', 'etoile', 'goutte'],
    institut: ['pinceau', 'pot', 'fleur', 'goutte'],
    maquillage: ['pinceau', 'pot', 'fleur', 'etoile'],
    toiletteur: ['patte', 'os', 'brosse', 'coeur'],
    garage: ['cle', 'roue', 'ecrou', 'voiture'],
    sport: ['haltere', 'chrono', 'bouteille', 'eclair'],
    tatoueur: ['ancre', 'rose', 'encre', 'etoile'],
    opticien: ['lunettes', 'oeil', 'etui', 'rond'],
    autre: ['rond', 'etoile', 'vague', 'triangle']
  };
  var PLACES = [[8, 10, -15], [100, 6, 10], [52, 58, 25], [134, 74, -20], [10, 112, 5], [92, 128, -8]];

  function motif(metier, trait) {
    var noms = METIERS[metier] || METIERS.autre;
    var g = PLACES.map(function (p, i) {
      return '<g transform="translate(' + p[0] + ' ' + p[1] + ') rotate(' + p[2] + ' 20 20)">' + DESSINS[noms[i % noms.length]] + '</g>';
    }).join('');
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="180" viewBox="0 0 180 180" fill="none" stroke="' + trait +
      '" stroke-opacity=".22" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' + g + '</svg>';
    return 'url("data:image/svg+xml,' + encodeURIComponent(svg) + '")';
  }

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
    var etat = o.etat;
    racine.textContent = '';
    racine.className = 'cl cl-v2 t-' + (c.couleur || 'ink') + (etat === 'fait' ? ' cl-fait' : '') + (o.apercu ? ' apercu' : '');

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



    // La bande du haut, comme l'affiche : couleur choisie, petits dessins du métier, « Bienvenue chez … »
    var client = o.client || {};
    var haut = el('div', 'cl-haut');
    haut.style.backgroundImage = motif(c.metier_code, c.couleur === 'cream' ? '#14161A' : '#FFFFFF');
    ent.appendChild(marqueFidia('cl-fpill'));
    haut.appendChild(ent);
    var salut = el('p', 'cl-salut');
    var debut = 'Bienvenue chez', grand = c.nom;
    if (etat === 'reconnu') { debut = 'Bon retour,'; grand = client.prenom; }
    else if (etat === 'lien') { debut = 'Votre carte chez'; }
    var gros = el('b', '', grand + '.');
    if (etat === 'fait') {
      var r0 = o.resultat || {};
      grand = r0.prenom || client.prenom || c.nom;
      debut = (r0.carte_pleine && c.recompense !== false) ? 'Bravo,' : (r0.nouvelle_visite === false ? 'Déjà tamponné,' : 'C\u2019est tamponné,');
      gros.textContent = grand + '.';
    }
    if ((grand || '').length > 11) gros.classList.add('long');
    if ((grand || '').length > 18) gros.classList.add('tres-long');
    salut.append(el('em', '', debut), gros);
    haut.appendChild(salut);
    racine.appendChild(haut);
    if (etat === 'fait') { dessinerTampon(racine, o); return; }

    // La carte de fidélité
    var pleins = client.tampons || 0;
    var carte = el('div', 'cl-carte');
    var tete = el('div', 'cl-carte-h');
    var titre = el('div', 'cl-titre', c.titre);
    titre.dataset.zone = 'titre';
    tete.append(titre, el('span', 'cl-compte', pleins + ' / ' + c.tampons));
    var rangee = rangeeTampons(c.tampons, pleins, false, c.recompense !== false, c.recompense_case);
    rangee.dataset.zone = 'tampons';
    // Deux rangées quand il y a beaucoup de tampons : des ronds bien visibles.
    var colonnes = c.tampons > 6 ? Math.ceil(c.tampons / 2) : c.tampons;
    rangee.style.gridTemplateColumns = 'repeat(' + colonnes + ', minmax(0, 1fr))';
    carte.append(tete, el('p', 'cl-carte-sous', 'Votre carte de fidélité, sans papier.'), rangee);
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
      formulaire.appendChild(el('h2', '', "Qu'avez-vous fait aujourd'hui ?"));
    } else {
      formulaire.appendChild(el('h2', '', 'Ajoutez votre premier tampon'));
      var duo = el('div', 'cl-duo');
      formulaire.appendChild(duo);
      champPrenom = champ(duo, 'Prénom', 'Sarah', 'given-name', 'text');
      champTel = champ(duo, 'Portable', '06 12 34 56 78', 'tel', 'tel');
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

  // Après la visite : la carte avec le nouveau tampon, et un coup de tampon à l'encre posé sur son coin.
  function dessinerTampon(racine, o) {
    var c = o.commerce;
    var r = o.resultat;
    var avecRecompense = c.recompense !== false;
    var pleine = r.carte_pleine && avecRecompense;

    var carte = el('div', 'cl-carte');
    var sceau = el('div', 'cl-sceau' + (r.nouvelle_visite ? ' frappe' : ''));
    sceau.setAttribute('aria-hidden', 'true');
    sceau.append(
      el('small', '', pleine ? 'Gagné' : (r.nouvelle_visite ? 'Tamponné' : 'Déjà fait')),
      el('b', '', r.tampons + '/' + c.tampons),
      el('span', '', c.nom)
    );
    var tete = el('div', 'cl-carte-h');
    tete.append(el('div', 'cl-titre', c.titre), el('span', 'cl-compte', r.tampons + ' / ' + c.tampons));
    var rangee = rangeeTampons(c.tampons, r.tampons, r.nouvelle_visite, avecRecompense, c.recompense_case);
    var colonnes = c.tampons > 6 ? Math.ceil(c.tampons / 2) : c.tampons;
    rangee.style.gridTemplateColumns = 'repeat(' + colonnes + ', minmax(0, 1fr))';
    carte.append(sceau, tete, el('p', 'cl-carte-sous', 'Votre carte de fidélité, sans papier.'), rangee);
    racine.appendChild(carte);

    var bas = el('div', 'cl-apres');
    var phrase = el('p', 'cl-encre-titre');
    var reste = c.tampons - r.tampons;
    if (pleine) {
      phrase.appendChild(el('em', '', c.recompense_gagnee || 'Votre récompense est offerte.'));
    } else if (avecRecompense && reste > 0) {
      phrase.append('Encore ', el('em', '', reste + ' visite' + (reste > 1 ? 's' : '')), el('br'), 'avant ' + c.recompense_courte + '.');
    } else {
      phrase.append(el('em', '', r.tampons + ' visite' + (r.tampons > 1 ? 's' : '')), ' chez ' + c.nom + '.');
    }
    bas.appendChild(phrase);

    var detail = el('p', 'cl-encre-date');
    if (pleine && r.code_recompense) {
      detail.append('Montrez cet écran au comptoir', el('br'));
      detail.appendChild(el('span', 'cl-code', r.code_recompense));
    } else {
      detail.textContent = dateCourte(r.derniere_visite_le) + (r.derniere_prestation_nom ? ' · ' + r.derniere_prestation_nom : '') +
        (r.nouvelle_visite ? '' : ' · déjà enregistrée aujourd\'hui');
    }
    bas.appendChild(detail);
    var avis = blocAvis(c, r, o);
    if (avis) bas.appendChild(avis);
    bas.appendChild(marqueFidia('cl-pied'));
    racine.appendChild(bas);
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

  // Sur le vrai téléphone : tout tient dans l'écran, en réduisant un peu le texte si besoin (pas sous 14 px).
  function ajusterEcran(racine) {
    // Les animations (tampon qui s'agrandit) faussent la mesure : on les coupe le temps de mesurer.
    racine.classList.add('mesure');
    racine.style.height = window.innerHeight + 'px';
    var taille = 16;
    racine.style.fontSize = taille + 'px';
    while (racine.scrollHeight > racine.clientHeight + 1 && taille > 14) {
      taille -= 0.5;
      racine.style.fontSize = taille + 'px';
    }
    // Si ça ne tient toujours pas (très petit écran), on laisse la page défiler plutôt que de couper.
    if (racine.scrollHeight > racine.clientHeight + 1) racine.style.height = '';
    racine.classList.remove('mesure');
  }

  window.FidiaCarte = { motif: motif, dessiner: dessiner, ajuster: ajuster, ajusterEcran: ajusterEcran };
})();
