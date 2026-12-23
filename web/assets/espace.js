// Fidia — espace commerçant : Comptoir, Clientes, Prestations, Mon affiche, Mon commerce.
(function () {
  var commerce = null;

  // ---------- Petits outils ----------

  function el(balise, classe, texte) {
    var e = document.createElement(balise);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    return e;
  }

  function sortirSiDeconnecte(err) {
    if (err && err.statut === 401) { location.replace('/connexion'); return true; }
    return false;
  }

  // ---------- Rythmes et prix ----------

  var UNITES = [
    { code: 'jours', jours: 1, max: 30, un: 'jour', plusieurs: 'jours' },
    { code: 'semaines', jours: 7, max: 12, un: 'semaine', plusieurs: 'semaines' },
    { code: 'mois', jours: 30, max: 24, un: 'mois', plusieurs: 'mois' },
    { code: 'ans', jours: 365, max: 5, un: 'an', plusieurs: 'ans' }
  ];
  function unite(code) { return UNITES.filter(function (u) { return u.code === code; })[0]; }

  // 21 jours -> { nombre: 3, unite: 'semaines' }
  function versRythme(jours) {
    if (jours % 365 === 0) return { nombre: jours / 365, unite: 'ans' };
    if (jours % 30 === 0) return { nombre: jours / 30, unite: 'mois' };
    if (jours % 7 === 0) return { nombre: jours / 7, unite: 'semaines' };
    return { nombre: jours, unite: 'jours' };
  }

  function texteDuree(jours) {
    var r = versRythme(jours);
    var u = unite(r.unite);
    return r.nombre + ' ' + (r.nombre > 1 ? u.plusieurs : u.un);
  }

  function versCentimes(texte) {
    var propre = String(texte).replace(/\s|€/g, '').replace(',', '.');
    if (propre === '') return 0;
    if (!/^\d+(\.\d{1,2})?$/.test(propre)) return null;
    return Math.round(parseFloat(propre) * 100);
  }

  function versEuros(centimes) {
    var euros = centimes / 100;
    return Number.isInteger(euros) ? String(euros) : euros.toFixed(2).replace('.', ',');
  }

  // ---------- Clientes : qui revient quand ----------
  // Quatre colonnes (aujourd'hui, cette semaine, plus tard, sans SMS), qu'on peut agrandir.
  // Le serveur n'envoie que ce qui s'affiche : l'écran reste rapide avec des milliers de clientes.

  var cs = document.getElementById('cs');
  var colonnesClientes = document.getElementById('cs-colonnes');
  var popCliente = document.getElementById('cs-pop');
  var vueClientes = null;          // nombres par colonne et par mois
  var aujourdhui = null;
  var moisOuvert = null;           // dans « Plus tard » : '2027-01' ou '2027-05+'
  var pagesColonnes = {};
  var MOIS_COURTS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  var JOURS_COURTS = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];

  var COLONNES = [
    { cle: 'aujourdhui', titre: "Aujourd'hui", sous: 'À relancer maintenant', sombre: true },
    { cle: 'semaine', titre: 'Cette semaine', sous: 'Leur SMS arrive bientôt' },
    { cle: 'plus_tard', titre: 'Plus tard', sous: 'Par mois' },
    { cle: 'sans', titre: 'Sans SMS', sous: 'À relancer de vive voix au comptoir' }
  ];

  function dateDe(iso) { var p = iso.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function ecartJours(iso) { return Math.round((dateDe(iso) - dateDe(aujourdhui)) / 86400000); }
  function dateCourteFr(iso) { var d = dateDe(iso); var an = d.getFullYear();
    return d.getDate() + ' ' + MOIS_COURTS[d.getMonth()] + (Math.abs(Date.now() - d) > 300 * 86400000 && an !== new Date().getFullYear() ? ' ' + an : ''); }  // l'année seulement si elle est loin
  function finPhrase(texte) { return /\.$/.test(texte) ? texte : texte + '.'; }
  function nombreFr(n) { return n.toLocaleString('fr-FR'); }
  function ilYa(iso) {
    var n = -ecartJours(iso);
    if (n <= 0) return "aujourd'hui";
    if (n === 1) return 'hier';
    return 'il y a ' + n + ' j';
  }
  function quandSms(c) {
    if (!c.prochain_sms) {
      if (c.stop) return 'STOP';
      if (c.sans_sms === "Pas encore d'accord SMS") return 'pas encore';
      return c.sans_sms === "Pas d'accord SMS" ? "pas d'accord" : 'sans relance';
    }
    var n = ecartJours(c.prochain_sms);
    if (n < 0) return 'en retard de ' + (-n) + ' j';
    if (n === 0) return "aujourd'hui";
    if (n === 1) return 'demain';
    if (n < 7) return JOURS_COURTS[dateDe(c.prochain_sms).getDay()] + ' ' + dateDe(c.prochain_sms).getDate();
    return dateCourteFr(c.prochain_sms);
  }

  // Devant le prénom : un anneau qui se remplit avec les tampons de la carte en cours.
  function pastille(c, classe) {
    var SVG = 'http://www.w3.org/2000/svg';
    var boite = el('span', 'cs-av' + (classe ? ' ' + classe : ''));
    var svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('viewBox', '0 0 36 36');
    svg.setAttribute('aria-hidden', 'true');
    var rayon = 15;
    var tour = 2 * Math.PI * rayon;
    var part = c.tampons_total ? Math.min(1, c.tampons / c.tampons_total) : 0;
    [['fond', tour], ['plein', tour * part]].forEach(function (x) {
      if (x[0] === 'plein' && !part) return; // carte vide : pas de point au départ
      var rond = document.createElementNS(SVG, 'circle');
      rond.setAttribute('cx', '18');
      rond.setAttribute('cy', '18');
      rond.setAttribute('r', String(rayon));
      rond.setAttribute('class', x[0]);
      if (x[0] === 'plein') {
        rond.setAttribute('stroke-dasharray', x[1].toFixed(2) + ' ' + tour.toFixed(2));
        rond.setAttribute('transform', 'rotate(-90 18 18)');
      }
      svg.appendChild(rond);
    });
    boite.appendChild(svg);
    if (classe) boite.appendChild(el('span', 'nb', String(c.tampons)));
    boite.title = c.tampons + ' tampon' + (c.tampons > 1 ? 's' : '') + ' sur ' + c.tampons_total;
    return boite;
  }


  async function chargerClientes() {
    try {
      vueClientes = await Fidia.api('/api/clients/vue');
      aujourdhui = vueClientes.aujourdhui;
      if (imp) return; // l'ajout de clientes est ouvert : on ne touche pas à l'écran
      if (vueAjouts) { dessinerAjouts(); return; }
      majTotal();
      if (filtre) lancerFiltre();
      else if (rechercheActive()) lancerRecherche();
      else dessinerColonnes();
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
    }
  }

  // La ligne sous le titre : le total, et (s'il y a des importés) chaque origine, cliquable.
  var filtre = null;      // null, 'affiche', 'import' ou 'main' : on ne montre que ces clients
  var vueAjouts = false;  // « Mes ajouts » est ouvert
  function majTotal() {
    var zone = document.getElementById('cs-total');
    zone.textContent = '';
    var t = vueClientes.total;
    if (!t) return;
    var o = vueClientes.origines || {};
    zone.classList.remove('cs-filtres');
    if (!o.import && !o.main) {
      var c = vueClientes.colonnes;
      zone.textContent = nombreFr(c.aujourdhui) + " à relancer aujourd'hui · " + nombreFr(c.semaine) + ' cette semaine';
      return;
    }
    zone.classList.add('cs-filtres');
    var morceaux = [[null, nombreFr(t) + ' client' + (t > 1 ? 's' : '')], ['affiche', nombreFr(o.affiche || 0) + " par l'affiche"]];
    if (o.import) morceaux.push(['import', nombreFr(o.import) + (o.import > 1 ? ' importés' : ' importé')]);
    if (o.main) morceaux.push(['main', nombreFr(o.main) + ' ajouté' + (o.main > 1 ? 's' : '') + ' à la main']);
    morceaux.forEach(function (m, i) {
      if (i) zone.append(' · ');
      var b = el('button', m[0] === filtre ? 'on' : '', m[1]);
      b.type = 'button';
      b.addEventListener('click', function () { choisirFiltre(m[0]); });
      zone.appendChild(b);
    });
    zone.append(' · ');
    var ajouts = el('button', 'lien', 'Mes ajouts');
    ajouts.type = 'button';
    ajouts.addEventListener('click', ouvrirAjouts);
    zone.appendChild(ajouts);
  }

  function rechercheActive() { return document.getElementById('cs-q').value.trim().length >= 2; }

  // ----- Les onglets (Aujourd'hui, Cette semaine, Plus tard, Sans SMS) et la liste
  // Ordinateur : une grande liste, autant de lignes que l'écran en montre, page par page.
  // Téléphone : 4 tuiles avec les chiffres ; on en touche une pour voir ses clients, 20 par 20.
  var ongletClients = 'aujourdhui';
  var listeTel = false; // téléphone : la liste d'un onglet est ouverte
  var HAUTEUR_LIGNE = 54;
  var PHRASES = {
    aujourdhui: "Fidia leur envoie le SMS aujourd'hui. Rien à faire.",
    semaine: "Leur SMS part dans les 7 prochains jours, s'ils ne sont pas revenus avant.",
    plus_tard: "Leur SMS partira plus tard, au bon moment pour chacun.",
    sans: 'Pas de SMS pour eux : à relancer de vive voix quand ils passent.'
  };
  function estTel() { return window.matchMedia('(max-width: 700px)').matches; }

  function majTitre() {
    var h1 = document.getElementById('cs-h1');
    h1.textContent = '';
    var t = vueClientes ? vueClientes.total : 0;
    var b = el('b');
    if (t) b.append(nombreFr(t) + ' ', el('span', '', t > 1 ? 'fidèles.' : 'fidèle.'));
    else b.append('arrivent ', el('span', '', 'bientôt.'));
    h1.append(el('em', '', 'Vos clients,'), ' ', b);
  }

  function montrerOutils(oui) {
    document.querySelectorAll('#cs .cs-outils:not(#cs-imp-outils)').forEach(function (x) { x.hidden = !oui; });
  }

  function dessinerOnglets(actif) {
    var zone = document.getElementById('cs-onglets');
    zone.textContent = '';
    COLONNES.forEach(function (def) {
      var b = el('button', def.cle === actif ? 'on' : '');
      b.type = 'button';
      b.setAttribute('aria-pressed', def.cle === actif ? 'true' : 'false');
      b.append(def.titre, el('b', '', nombreFr(vueClientes ? vueClientes.colonnes[def.cle] : 0)));
      b.addEventListener('click', function () { choisirOnglet(def.cle); });
      zone.appendChild(b);
    });
  }

  function choisirOnglet(cle) {
    ongletClients = cle;
    pagesColonnes[cle] = 0;
    moisOuvert = null;
    if (filtre || rechercheActive() || vueAjouts) {
      if (vueAjouts) fermerAjouts(true);
      filtre = null;
      champRecherche.value = '';
      champRecherche.placeholder = 'Prénom ou numéro';
      document.getElementById('cs-effacer').hidden = true;
    }
    listeTel = estTel();
    dessinerColonnes();
    if (listeTel) window.scrollTo(0, 0);
  }

  function dessinerColonnes() {
    fermerFiche();
    majTitre();
    majTotal();
    var vide = vueClientes.total === 0;
    document.getElementById('cs-vide').hidden = !vide;
    document.getElementById('cs-recherche').hidden = true;
    colonnesClientes.hidden = vide;
    colonnesClientes.textContent = '';
    dessinerOnglets(ongletClients);
    var tuiles = estTel() && !listeTel;
    cs.classList.toggle('tel-tuiles', tuiles);
    cs.classList.toggle('tel-liste', estTel() && listeTel);
    if (!vide) {
      if (tuiles) dessinerTuiles();
      else dessinerListeClients();
    }
    caleBandeClients();
  }

  // Téléphone : les 4 chiffres, puis les derniers passés aujourd'hui.
  function dessinerTuiles() {
    var grille = el('div', 'cs-tuiles-tel');
    var SOUS = { aujourdhui: "SMS aujourd'hui", semaine: 'SMS dans 1 à 7 jours', plus_tard: 'les mois suivants', sans: 'à relancer de vive voix' };
    COLONNES.forEach(function (def) {
      var b = el('button', 'cs-tt' + (def.cle === 'aujourdhui' ? ' chaud' : ''));
      b.type = 'button';
      b.append(el('b', '', nombreFr(vueClientes.colonnes[def.cle])), el('span', '', def.titre), el('small', '', SOUS[def.cle]));
      b.addEventListener('click', function () { choisirOnglet(def.cle); });
      grille.appendChild(b);
    });
    colonnesClientes.appendChild(grille);
    var ajouter = el('button', 'cs-ajout-tel', 'Ajouter des clients');
    ajouter.type = 'button';
    ajouter.addEventListener('click', ouvrirImport);
    colonnesClientes.appendChild(ajouter);
    var jour = TDB.cache && TDB.cache[TDB.periode] && TDB.cache[TDB.periode].jour;
    var passes = jour ? jour.evenements.filter(function (e) { return e.sorte === 'passage' || e.sorte === 'retour'; }).slice(0, 3) : [];
    if (passes.length) {
      var bloc = el('div', 'cs-passes');
      bloc.appendChild(el('p', 'k', "Passés aujourd'hui"));
      passes.forEach(function (e) {
        var l = el('div', 'cs-passe');
        var txt = el('span', 'txt');
        txt.append(el('b', '', e.prenom), el('small', '', e.texte.replace(/^.*· /, '')));
        l.append(el('span', 'cs-ini', e.prenom.charAt(0).toUpperCase()), txt, el('span', 'cs-etiq vert', e.heure.replace(':', ' h ')));
        bloc.appendChild(l);
      });
      colonnesClientes.appendChild(bloc);
    }
  }

  function petitsTampons(c) {
    var span = el('span', 'cs-points');
    var n = Math.min(c.tampons_total || 10, 12);
    var rang = el('span', 'p');
    for (var i = 0; i < n; i++) rang.appendChild(el('i', i < c.tampons ? 'on' : ''));
    span.append(rang, el('small', '', c.tampons + '/' + c.tampons_total));
    return span;
  }

  function dessinerListeClients() {
    var def = COLONNES.filter(function (d) { return d.cle === ongletClients; })[0];
    var tel = estTel();
    if (tel) {
      var tete = el('div', 'cs-l-tete');
      var retour = el('button', 'cs-l-retour', 'Retour');
      retour.type = 'button';
      retour.addEventListener('click', function () { listeTel = false; dessinerColonnes(); window.scrollTo(0, 0); });
      var t = el('div');
      t.append(el('b', '', def.titre + ' · ' + nombreFr(vueClientes.colonnes[def.cle])), el('small', '', PHRASES[def.cle]));
      tete.append(retour, t);
      colonnesClientes.appendChild(tete);
    }
    if (def.cle === 'plus_tard' && vueClientes.mois.length) {
      var puces = el('div', 'cs-mois-puces');
      [{ cle: null, libelle: 'Tous', nombre: vueClientes.colonnes.plus_tard }].concat(moisAffiches()).forEach(function (m) {
        var b = el('button', (moisOuvert || null) === m.cle ? 'on' : '');
        b.type = 'button';
        b.append(m.libelle, el('b', '', nombreFr(m.nombre)));
        b.addEventListener('click', function () { moisOuvert = m.cle; pagesColonnes.plus_tard = 0; dessinerColonnes(); });
        puces.appendChild(b);
      });
      colonnesClientes.appendChild(puces);
    }
    if (!tel) {
      var entete = el('div', 'cs-ligne cs-entete');
      ['Client', 'Dernière visite', 'Prestation', 'Carte', def.cle === 'sans' ? 'SMS' : 'Relance'].forEach(function (x) { entete.appendChild(el('span', '', x)); });
      colonnesClientes.appendChild(entete);
    }
    var lignes = el('div', 'cs-lignes');
    var pied = el('div', 'cs-pied cs-l-pied');
    colonnesClientes.append(lignes, pied);
    var place = Math.floor(lignes.clientHeight / HAUTEUR_LIGNE);
    var par = tel ? 20 : Math.max(3, place);
    if (!tel && place < 3) lignes.style.minHeight = (3 * HAUTEUR_LIGNE) + 'px'; // petit écran : la page défile plutôt que couper
    chargerPage(def, lignes, pied, par, pagesColonnes[def.cle] || 0, tel);
  }

  async function chargerPage(def, lignes, pied, par, page, ajouter) {
    var adresse = '/api/clients/liste?colonne=' + def.cle + '&page=' + page + '&par=' + par +
      (def.cle === 'plus_tard' && moisOuvert ? '&mois=' + encodeURIComponent(moisOuvert) : '');
    try {
      var r = await Fidia.api(adresse);
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
      return;
    }
    if (!lignes.isConnected) return; // l'écran a changé pendant le chargement
    if (!ajouter || page === 0) lignes.textContent = '';
    pied.textContent = '';
    if (!r.clients.length && page === 0) {
      lignes.appendChild(el('p', 'cs-rien', def.cle === 'aujourdhui' ? "Personne à relancer aujourd'hui." : "Personne pour l'instant."));
      return;
    }
    r.clients.forEach(function (c) {
      var b = el('button', 'cs-ligne');
      b.type = 'button';
      var nom = el('span', 'cs-l-nom');
      var txt = el('span', 'txt');
      txt.append(el('b', '', nomCourt(c)), el('small', 'cs-l-mob', (c.derniere_prestation || 'Pas encore de visite') + (c.derniere_visite ? ' · ' + dateCourteFr(c.derniere_visite) : '')));
      nom.append(pastille(c, 'moyen'), txt);
      var etat = quandSms(c);
      var classe = /retard/.test(etat) || etat === "aujourd'hui" ? ' rouge' : etat === 'STOP' ? ' gris' : '';
      var tag = el('span', 'cs-etiq' + classe, estTel() ? etat.replace('en retard de ', '') : etat);
      var etatCell = el('span', 'cs-l-etat');
      etatCell.appendChild(tag);
      b.append(nom, el('span', 'cs-l-c', c.derniere_visite ? dateCourteFr(c.derniere_visite) : '—'),
        el('span', 'cs-l-c', c.derniere_prestation || '—'), petitsTampons(c), etatCell);
      b.addEventListener('click', function (e) { e.stopPropagation(); ouvrirFiche(c.id, b); });
      lignes.appendChild(b);
    });
    if (ajouter) {
      if (page < r.pages - 1) {
        var plus = el('button', 'cs-plus', 'Voir les ' + Math.min(par, r.total - (page + 1) * par) + ' suivants');
        plus.type = 'button';
        plus.addEventListener('click', function () { pagesColonnes[def.cle] = page + 1; chargerPage(def, lignes, pied, par, page + 1, true); });
        pied.appendChild(plus);
      }
      return;
    }
    pied.appendChild(el('span', 'cs-l-phrase', PHRASES[def.cle]));
    if (r.pages > 1) {
      var nav = el('span', 'cs-l-nav');
      var prec = el('button', '', 'Précédents');
      var suiv = el('button', '', 'Suivants');
      prec.type = suiv.type = 'button';
      prec.disabled = page === 0;
      suiv.disabled = page >= r.pages - 1;
      prec.addEventListener('click', function () { pagesColonnes[def.cle] = page - 1; chargerPage(def, lignes, pied, par, page - 1, false); });
      suiv.addEventListener('click', function () { pagesColonnes[def.cle] = page + 1; chargerPage(def, lignes, pied, par, page + 1, false); });
      nav.append(prec, el('span', '', (page + 1) + ' / ' + r.pages), suiv);
      pied.appendChild(nav);
    }
  }

  // « Plus tard » : les mois (les derniers regroupés dans « Ensuite »).
  function moisAffiches() {
    var m = vueClientes.mois.slice();
    var max = 6;
    if (m.length > max) {
      var reste = m.slice(max - 1);
      m = m.slice(0, max - 1);
      m.push({ cle: reste[0].cle + '+', libelle: 'Ensuite', nombre: reste.reduce(function (t, x) { return t + x.nombre; }, 0) });
    }
    return m;
  }

  // La bande orange descend jusqu'au milieu de la liste (ou des tuiles sur téléphone).
  function caleBandeClients() {
    var o = document.querySelector('.cp-orange');
    if (!o || document.getElementById('vue-clientes').hidden) return;
    requestAnimationFrame(function () {
      var cible = estTel() ? (cs.querySelector('.cs-tuiles-tel') || (colonnesClientes.hidden ? null : colonnesClientes)) : document.getElementById('cs-liste');
      if (estTel() && (!cible || !cible.offsetParent)) {
        // téléphone, recherche ou fiche : la bande s'arrête sous la barre de recherche
        var barre = cs.querySelector('.cs-outils-barre');
        cible = barre && barre.offsetParent ? barre : cs.querySelector('.cs-titre-bloc');
        var rb = cible.getBoundingClientRect();
        o.style.height = Math.round(rb.bottom + 34 + window.scrollY) + 'px';
        return;
      }
      if (!cible || !cible.offsetParent) cible = cs.querySelector('.cs-haut');
      var r = cible.getBoundingClientRect();
      var bas = (cible.classList.contains('cs-haut') ? r.bottom + 30 : r.top + (estTel() ? 90 : 70)) + window.scrollY;
      o.style.height = Math.round(bas) + 'px';
    });
  }

  // ----- La fiche d'une cliente (petite à côté d'un prénom, grande dans la recherche)
  // « Sarah B. » dans les colonnes, pour distinguer deux Sarah sans prendre de place.
  function nomCourt(c) { return c.prenom + (c.nom ? ' ' + c.nom.charAt(0).toUpperCase() + '.' : ''); }

  function etiquetteOrigine(origine) {
    var t = { affiche: 'Affiche', import: 'Importé', main: 'À la main' }[origine] || 'Affiche';
    return el('span', 'cs-orig o-' + (origine || 'affiche'), t);
  }

  function texteArrivee(c) {
    var a = c.arrivee || {};
    if (c.origine === 'import' || c.origine === 'main') {
      var t = (c.origine === 'import' ? 'importé le ' : 'ajouté à la main le ') + dateCourteFr(a.le);
      if (a.premiere_visite) t += ", premier scan de l'affiche le " + dateCourteFr(a.premiere_visite);
      return t;
    }
    return 'client depuis le ' + dateCourteFr(c.cliente_depuis);
  }

  function tuile(libelle, valeur, classe) {
    var t = el('div', 'cs-tuile');
    t.append(el('small', '', libelle), el('b', classe || '', valeur));
    return t;
  }

  // Le cadran du rythme : un tour = le temps entre sa dernière visite et le SMS.
  // Le noir avance chaque jour ; au point orange, s'il n'est pas revenu, Fidia lui écrit.
  function cadranRythme(c, retard) {
    var bloc = el('div', 'cs-rythme');
    var texte = el('div', 'cs-rythme-txt');
    if (!c.derniere_visite) {
      texte.append(el('b', '', 'Son rythme'), el('p', '', "Pas encore de visite. Fidia apprend le rythme d'un client à partir de 3 visites."));
      bloc.classList.add('vide');
      bloc.appendChild(texte);
      return bloc;
    }
    var depuis = Math.max(0, -ecartJours(c.derniere_visite));
    var total = c.prochain_sms ? Math.max(1, Math.round((dateDe(c.prochain_sms) - dateDe(c.derniere_visite)) / 86400000)) : 0;
    var SVG = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(SVG, 'svg');
    svg.setAttribute('viewBox', '0 0 120 120');
    svg.setAttribute('aria-hidden', 'true');
    var R = 50, TOUR = 2 * Math.PI * R;
    function cercle(couleur, part) {
      var k = document.createElementNS(SVG, 'circle');
      k.setAttribute('cx', '60'); k.setAttribute('cy', '60'); k.setAttribute('r', String(R));
      k.setAttribute('fill', 'none'); k.setAttribute('stroke', couleur); k.setAttribute('stroke-width', '10');
      if (part !== undefined) {
        k.setAttribute('stroke-linecap', 'round');
        k.setAttribute('stroke-dasharray', String(TOUR));
        k.setAttribute('stroke-dashoffset', String(TOUR * (1 - part)));
        k.setAttribute('transform', 'rotate(-90 60 60)');
      }
      return k;
    }
    svg.appendChild(cercle('#E6E2D8'));
    if (total) {
      var part = Math.min(1, depuis / total);
      if (part > 0) svg.appendChild(cercle(retard ? '#E5482B' : '#14161A', part));
      var point = document.createElementNS(SVG, 'circle');
      point.setAttribute('cx', '60'); point.setAttribute('cy', '10'); point.setAttribute('r', '7');
      point.setAttribute('fill', '#E5482B'); point.setAttribute('stroke', '#FFFFFF'); point.setAttribute('stroke-width', '3');
      svg.appendChild(point);
    }
    var cadran = el('div', 'cs-cadran');
    var centre = el('div', 'cs-cadran-c');
    centre.append(el('b', '', String(depuis)), el('span', '', depuis > 1 ? 'jours' : 'jour'));
    cadran.append(svg, centre);

    var titre, detail;
    if (c.rythme) {
      titre = 'Revient tous les ' + c.rythme + ' jours';
      detail = 'Appris sur ses visites. ';
    } else {
      titre = 'On apprend son rythme';
      detail = 'Encore ' + c.visites_pour_apprendre + ' visite' + (c.visites_pour_apprendre > 1 ? 's' : '') + ' pour le connaître. ';
    }
    if (c.prochain_sms) {
      detail += retard ? 'Le SMS est en retard de ' + (-ecartJours(c.prochain_sms)) + ' j.'
        : 'SMS le ' + dateCourteFr(c.prochain_sms) + " s'il n'est pas revenu" + (c.rythme ? '.' : ', selon la prestation.');
    } else {
      detail += finPhrase(c.sans_sms || 'Pas de SMS prévu');
    }
    texte.append(el('b', '', titre), el('p', '', detail));
    bloc.append(cadran, texte);
    return bloc;
  }

  function dessinerFiche(conteneur, c, grande, quandChange) {
    conteneur.textContent = '';
    var haut = el('div', 'cs-f-haut');
    var nom = el('div', 'cs-f-nom');
    var nomComplet = el('b', '', c.prenom);
    if (c.nom) nomComplet.append(' ', el('span', 'cs-nomfam', c.nom));
    var ligne = el('small');
    var repondu = '';
    if (c.reponse) {
      var mot = c.reponse.texte.length > 24 ? c.reponse.texte.slice(0, 22) + '…' : c.reponse.texte;
      repondu = ' · a répondu « ' + mot + ' » le ' + dateCourteFr(c.reponse.le);
    }
    ligne.append(etiquetteOrigine(c.origine), c.telephone + ' · ' + texteArrivee(c) + repondu);
    nom.append(nomComplet, ligne);
    var actions = el('div', 'cs-f-actions');
    var modifier = el('button', 'cs-mini', 'Modifier');
    var tamponner = el('button', 'cs-mini', 'Ajouter une visite');
    modifier.type = tamponner.type = 'button';
    actions.append(modifier, tamponner);
    haut.append(pastille(c, 'grand'), nom, actions);
    conteneur.appendChild(haut);

    var zoneAction = el('div', 'cs-f-action');
    zoneAction.hidden = true;
    conteneur.appendChild(zoneAction);
    modifier.addEventListener('click', function () { formulaireModifier(zoneAction, c, quandChange); });
    tamponner.addEventListener('click', function () { formulaireVisite(zoneAction, c, quandChange); });

    var carte = el('div', 'cs-carte');
    var k = el('div', 'k');
    k.append(el('span', '', 'Carte en cours'), el('span', '', c.tampons + '/' + c.tampons_total));
    var rangee = el('div', 'cs-tamp');
    rangee.style.gridTemplateColumns = 'repeat(' + c.tampons_total + ', minmax(0, 1fr))';
    for (var i = 1; i <= c.tampons_total; i++) rangee.appendChild(el('i', i <= c.tampons ? 'plein' : '', String(i)));
    carte.append(k, rangee);

    var retard = c.prochain_sms && ecartJours(c.prochain_sms) < 0;
    var tuiles = el('div', 'cs-tuiles');
    tuiles.append(
      tuile('Visites', String(c.visites)),
      tuile(estTel() ? 'Gagnées' : 'Cartes gagnées', String(c.cartes_gagnees), c.cartes_gagnees ? 'vert' : ''),
      tuile('SMS', c.accord_sms ? 'Acceptés' : c.stop ? 'STOP' : c.origine !== 'affiche' ? 'Pas encore' : "Pas d'accord", c.accord_sms ? 'vert' : '')
    );
    tuiles.appendChild(cadranRythme(c, retard));

    var historique = el('div', 'cs-hist');
    var tete = el('div', 'cs-hist-tete');
    tete.append(el('b', '', 'Historique'), el('span', '', c.visites + ' visite' + (c.visites > 1 ? 's' : '')));
    historique.appendChild(tete);
    c.historique.visites.forEach(function (v) {
      if (v.code) {
        var gagne = el('div', 'gagne');
        gagne.append(el('span', '', 'Carte complétée · code ' + v.code + (v.code_utilise ? ' (utilisé)' : '')), el('span', '', ilYa(v.le)));
        historique.appendChild(gagne);
      }
      var l = el('div');
      l.append(el('span', '', v.prestation), el('span', '', ilYa(v.le)));
      historique.appendChild(l);
    });
    // Tout en bas de l'historique : comment elle est arrivée, si ce n'est pas par l'affiche.
    if (c.origine !== 'affiche' && c.historique.page >= c.historique.pages - 1) {
      var a = c.arrivee;
      var arr = el('div', 'arrivee');
      var quoi = el('span', '', c.origine === 'import' ? 'Importé par vous' : 'Ajouté à la main');
      if (a.accueil_le) quoi.appendChild(el('small', '', (a.accueil_envoye ? "Message d'accueil envoyé" : "Message d'accueil demandé") + ' le ' + dateCourteFr(a.accueil_le)));
      arr.append(quoi, el('span', '', ilYa(a.le)));
      historique.appendChild(arr);
      if (!c.visites) historique.appendChild(el('p', 'cs-hist-vide', "Pas encore de visite depuis. Au premier scan de l'affiche, la visite s'ajoute ici et la carte commence."));
    }
    if (c.historique.pages > 1) {
      var nav = el('div', 'cs-pied');
      var recentes = el('button', '', 'Plus récentes');
      var anciennes = el('button', '', 'Plus anciennes');
      recentes.type = anciennes.type = 'button';
      recentes.disabled = c.historique.page === 0;
      anciennes.disabled = c.historique.page >= c.historique.pages - 1;
      var aller = function (p) {
        return async function (e) {
          e.stopPropagation();
          try { dessinerFiche(conteneur, await Fidia.api('/api/clients/' + c.id + '?page=' + p), grande, quandChange); }
          catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
        };
      };
      recentes.addEventListener('click', aller(c.historique.page - 1));
      anciennes.addEventListener('click', aller(c.historique.page + 1));
      nav.append(recentes, el('span', '', (c.historique.page + 1) + ' / ' + c.historique.pages), anciennes);
      historique.appendChild(nav);
    }

    if (grande) {
      // Grande fiche : la carte et les chiffres à gauche, le SMS qu'elle recevra et l'historique à droite.
      var g = el('div', 'cs-f-col');
      var d = el('div', 'cs-f-col');
      g.append(carte, tuiles);
      d.append(apercuSms(c));
      d.appendChild(historique);
      var corps = el('div', 'cs-f-corps');
      corps.append(g, d);
      conteneur.appendChild(corps);
    } else {
      conteneur.append(carte, tuiles, historique);
    }
  }

  // Le prochain SMS tel que la cliente le verra sur son téléphone : notre logo, le nom du commerce, la bulle.
  function apercuSms(c) {
    var tel = el('div', 'cs-tel');
    var haut = el('div', 'cs-tel-haut');
    var rond = el('span', 'cs-tel-rond');
    var SVG = 'http://www.w3.org/2000/svg';
    var logo = document.createElementNS(SVG, 'svg');
    logo.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(SVG, 'use');
    use.setAttribute('href', '#logo');
    logo.appendChild(use);
    rond.appendChild(logo);
    haut.append(rond, el('span', 'cs-tel-nom', commerce.nom));
    var fil = el('div', 'cs-tel-fil');
    if (c.prochain_sms) {
      var n = ecartJours(c.prochain_sms);
      var d = dateDe(n <= 0 ? aujourdhui : c.prochain_sms);
      var jour = n <= 0 ? "aujourd'hui" : JOURS_COURTS[d.getDay()] + ' ' + d.getDate() + ' ' + MOIS_COURTS[d.getMonth()];
      var heure = el('div', 'cs-tel-heure', 'SMS · ');
      heure.appendChild(el('b', '', jour));
      var duree = texteDuree(Math.max(1, Math.round((dateDe(c.prochain_sms) - dateDe(c.derniere_visite)) / 86400000)));
      fil.append(heure, el('div', 'cs-bulle', commerce.agenda_actif ? 'Bonjour ' + c.prenom + ', on vous garde une place ?' + (commerce.relance_lien ? ' Choisissez votre heure : (le lien)' : '\nA, B, C = 3 heures libres de votre agenda\nD = autre') : 'Bonjour ' + c.prenom + ', cela fait ' + duree + ' depuis votre ' +
        (commerce.metier === 'maquillage' ? 'dernière visite' : (c.derniere_prestation || 'visite').toLowerCase()) + '. Un créneau cette semaine ? Répondez OUI.'));
    } else {
      tel.classList.add('aucun');
      fil.append(el('div', 'cs-tel-heure', 'Pas de SMS prévu'),
        el('p', 'cs-tel-vide', finPhrase(c.sans_sms || 'Aucun SMS') + ' Pensez à lui proposer un rendez-vous au comptoir.'));
    }
    tel.append(haut, fil);
    return tel;
  }

  function formulaireModifier(zone, c, quandChange) {
    zone.textContent = '';
    zone.hidden = false;
    var champ = el('input', 'cs-champ');
    champ.value = c.prenom;
    champ.maxLength = 40;
    champ.setAttribute('aria-label', 'Prénom');
    var champNom = el('input', 'cs-champ');
    champNom.value = c.nom || '';
    champNom.maxLength = 40;
    champNom.placeholder = 'Nom (facultatif)';
    champNom.setAttribute('aria-label', 'Nom');
    var coupe = el('label', 'cs-coche');
    var caseSms = el('input');
    caseSms.type = 'checkbox';
    coupe.append(caseSms, el('span', '', 'Ne plus lui envoyer de SMS'));
    var ok = el('button', 'pilule sombre', 'Enregistrer');
    var non = el('button', 'cs-mini', 'Annuler');
    ok.type = non.type = 'button';
    var suppr = el('button', 'cs-suppr', 'Supprimer ce client');
    suppr.type = 'button';
    zone.append(champ, champNom, c.accord_sms ? coupe : el('span'), ok, non, suppr);
    // Deux clics : le premier demande confirmation, le second supprime.
    var sur = false;
    suppr.addEventListener('click', async function (e) {
      e.stopPropagation();
      if (!sur) {
        sur = true;
        suppr.classList.add('sur');
        suppr.textContent = 'Supprimer ' + c.prenom + ' et ses visites pour toujours ?';
        setTimeout(function () { sur = false; suppr.classList.remove('sur'); suppr.textContent = 'Supprimer ce client'; }, 5000);
        return;
      }
      suppr.disabled = true;
      try {
        await Fidia.api('/api/clients/' + c.id, { method: 'DELETE' });
        Fidia.toast(c.prenom + ' ne fait plus partie de vos clients.');
        choisieRecherche = null;
        quandChange();
      } catch (err) { suppr.disabled = false; if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
    });
    champ.focus();
    non.addEventListener('click', function (e) { e.stopPropagation(); zone.hidden = true; });
    ok.addEventListener('click', async function (e) {
      e.stopPropagation();
      try {
        var fiche = await Fidia.api('/api/clients/' + c.id, { method: 'PUT', body: { prenom: champ.value, nom: champNom.value, couper_sms: caseSms.checked } });
        Fidia.toast('Fiche enregistrée');
        quandChange(fiche);
      } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
    });
  }

  function formulaireVisite(zone, c, quandChange) {
    zone.textContent = '';
    zone.hidden = false;
    zone.appendChild(el('span', 'cs-k', "Tampon d'aujourd'hui pour :"));
    commerce.prestations.concat([{ id: null, nom: 'Autre' }]).forEach(function (p) {
      var b = el('button', 'cs-mini', p.nom);
      b.type = 'button';
      b.addEventListener('click', async function (e) {
        e.stopPropagation();
        try {
          var fiche = await Fidia.api('/api/clients/' + c.id + '/visites', { method: 'POST', body: { prestation_id: p.id } });
          Fidia.toast('Visite ajoutée');
          quandChange(fiche);
        } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
      });
      zone.appendChild(b);
    });
  }

  async function ouvrirFiche(id, ancre) {
    try {
      var c = await Fidia.api('/api/clients/' + id);
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
      return;
    }
    dessinerFiche(popCliente, c, false, function () { fermerFiche(); chargerClientes(); });
    var fermer = el('button', 'cs-pop-fermer', 'Fermer');
    fermer.type = 'button';
    fermer.addEventListener('click', function (e) { e.stopPropagation(); fermerFiche(); });
    popCliente.prepend(fermer);
    popCliente.hidden = false;
    if (estTel()) { popCliente.style.maxHeight = ''; popCliente.style.top = ''; popCliente.scrollTop = 0; return; }
    var zone = cs.getBoundingClientRect();
    var r = ancre.getBoundingClientRect();
    var gauche = r.right - zone.left + 12;
    if (r.width > zone.width * .5) gauche = zone.width - popCliente.offsetWidth - 40; // une ligne de la liste : la fiche à droite
    else if (gauche + popCliente.offsetWidth > zone.width) gauche = r.left - zone.left - popCliente.offsetWidth - 12;
    popCliente.style.left = Math.max(0, gauche) + 'px';
    var visibleHaut = Math.max(0, -zone.top) + 8;
    var visibleBas = Math.min(zone.height, window.innerHeight - zone.top) - 8;
    popCliente.style.maxHeight = Math.max(240, visibleBas - visibleHaut) + 'px';
    popCliente.style.top = Math.max(visibleHaut, Math.min(r.top - zone.top - 100, visibleBas - popCliente.offsetHeight)) + 'px';
  }
  function fermerFiche() { popCliente.hidden = true; }
  document.addEventListener('click', function (e) {
    if (!popCliente.hidden && e.composedPath().indexOf(popCliente) === -1) fermerFiche();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { fermerFiche(); document.getElementById('cs-verdict').hidden = true; } });
  var largeurClients = window.innerWidth;
  window.addEventListener('resize', function () {
    if (document.getElementById('vue-clientes').hidden || !vueClientes) return;
    if (!imp && !filtre && !vueAjouts && !rechercheActive()) {
      if (estTel() !== (largeurClients <= 700)) listeTel = false;
      dessinerColonnes();
    } else caleBandeClients();
    largeurClients = window.innerWidth;
  });
  document.getElementById('cs-vers-affiche').addEventListener('click', function () { ouvrir('affiche'); });

  // ----- La recherche : les résultats à gauche, la fiche de la cliente choisie à droite
  var champRecherche = document.getElementById('cs-q');
  var minuteurRecherche = null;
  var resultats = [];
  var totalTrouvees = 0;
  var choisieRecherche = null;
  var pageResultats = 0;

  champRecherche.addEventListener('input', function () {
    document.getElementById('cs-effacer').hidden = !champRecherche.value;
    clearTimeout(minuteurRecherche);
    minuteurRecherche = setTimeout(function () {
      if (filtre) { choisieRecherche = null; pageFiltre = 0; lancerFiltre(); }
      else if (rechercheActive()) { choisieRecherche = null; pageResultats = 0; lancerRecherche(); }
      else if (vueClientes) dessinerColonnes();
    }, 250);
  });
  document.getElementById('cs-effacer').addEventListener('click', function () {
    champRecherche.value = '';
    this.hidden = true;
    if (filtre) { pageFiltre = 0; lancerFiltre(); }
    else if (vueClientes) dessinerColonnes();
    champRecherche.focus();
  });

  async function lancerRecherche() {
    var q = champRecherche.value.trim();
    try {
      var r = await Fidia.api('/api/clients/recherche?q=' + encodeURIComponent(q));
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
      return;
    }
    if (champRecherche.value.trim() !== q) return; // une autre recherche a été tapée entre-temps
    resultats = r.clients;
    totalTrouvees = r.total;
    fermerFiche();
    colonnesClientes.hidden = true;
    document.getElementById('cs-vide').hidden = true;
    document.getElementById('cs-recherche').hidden = false;
    dessinerOnglets(null);
    cs.classList.remove('tel-tuiles', 'tel-liste');
    caleBandeClients();
    if (!choisieRecherche && resultats.length) choisieRecherche = resultats[0].id;
    dessinerTrouvees(q);
    afficherGrandeFiche();
  }

  function surligner(prenom, q) {
    var b = el('b');
    var i = prenom.toLowerCase().indexOf(q.toLowerCase());
    if (i === -1) { b.textContent = prenom; return b; }
    b.append(prenom.slice(0, i), el('mark', '', prenom.slice(i, i + q.length)), prenom.slice(i + q.length));
    return b;
  }

  function dessinerTrouvees(q) {
    var zone = document.getElementById('cs-resultats');
    zone.textContent = '';
    var tete = el('h2');
    var compte = resultats.length < totalTrouvees ? 'les ' + resultats.length + ' plus récentes sur ' + nombreFr(totalTrouvees)
      : resultats.length + (resultats.length > 1 ? ' clients' : ' client');
    tete.append('« ' + q + ' »', el('span', '', compte));
    zone.appendChild(tete);
    if (!resultats.length) {
      zone.appendChild(el('p', 'cs-rien', 'Aucun client ne correspond. Essayez une autre orthographe ou le numéro.'));
      return;
    }
    var liste = el('div', 'cs-res-liste');
    zone.appendChild(liste);
    var placeRes = Math.floor((liste.clientHeight + 10 - 40) / 76); // 40 : la barre des pages
    var parPage = Math.max(3, placeRes);
    if (placeRes < 3) liste.style.minHeight = (3 * 76) + 'px';
    var pages = Math.ceil(resultats.length / parPage);
    pageResultats = Math.min(pageResultats, pages - 1);
    resultats.slice(pageResultats * parPage, (pageResultats + 1) * parPage).forEach(function (c) {
      var b = el('button', 'cs-res' + (c.id === choisieRecherche ? ' on' : ''));
      b.type = 'button';
      var txt = el('span', 'txt');
      var leNom = surligner(c.prenom, q);
      if (c.nom) leNom.append(' ', el('span', 'cs-nomfam', c.nom));
      txt.append(leNom, el('small', '', c.telephone + (c.origine === 'import' ? ' · importé' : c.origine === 'main' ? ' · ajouté à la main' : '')));
      b.append(pastille(c, 'moyen'), txt, el('span', 'etat' + (c.colonne === 'aujourdhui' ? ' alerte' : ''), quandSms(c)));
      b.addEventListener('click', function () { choisieRecherche = c.id; dessinerTrouvees(q); afficherGrandeFiche(); });
      liste.appendChild(b);
    });
    if (pages > 1) {
      var pied = el('div', 'cs-pied');
      var prec = el('button', '', 'Précédents');
      var suiv = el('button', '', 'Suivants');
      prec.type = suiv.type = 'button';
      prec.disabled = pageResultats === 0;
      suiv.disabled = pageResultats >= pages - 1;
      prec.addEventListener('click', function () { pageResultats--; dessinerTrouvees(q); });
      suiv.addEventListener('click', function () { pageResultats++; dessinerTrouvees(q); });
      pied.append(prec, el('span', '', (pageResultats + 1) + ' / ' + pages), suiv);
      zone.appendChild(pied);
    }
  }

  async function afficherGrandeFiche() {
    var zone = document.getElementById('cs-grande-fiche');
    if (!choisieRecherche) { zone.textContent = ''; return; }
    try {
      var c = await Fidia.api('/api/clients/' + choisieRecherche);
      dessinerFiche(zone, c, true, function () { chargerClientes(); });
    } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
  }

  // ----- Seulement les importés (ou ceux ajoutés à la main, ou venus par l'affiche)
  var pageFiltre = 0;
  var NOMS_FILTRE = { affiche: "Par l'affiche", import: 'Importés', main: 'Ajoutés à la main' };
  var CHERCHER_DANS = { affiche: "Chercher (par l'affiche)", import: 'Chercher (importés)', main: 'Chercher (à la main)' };

  function statutImporte(c) {
    if (c.visites) return 'passé le ' + dateCourteFr(c.derniere_visite);
    return c.accord ? 'SMS acceptés' : 'pas encore';
  }

  function choisirFiltre(x) {
    filtre = x || null;
    pageFiltre = 0;
    choisieRecherche = null;
    champRecherche.value = '';
    document.getElementById('cs-effacer').hidden = true;
    champRecherche.placeholder = filtre ? CHERCHER_DANS[filtre] : 'Rechercher un prénom ou un numéro';
    majTotal();
    if (filtre) lancerFiltre(); else dessinerColonnes();
  }

  async function lancerFiltre() {
    fermerFiche();
    colonnesClientes.hidden = true;
    document.getElementById('cs-vide').hidden = true;
    document.getElementById('cs-recherche').hidden = false;
    dessinerOnglets(null);
    cs.classList.remove('tel-tuiles', 'tel-liste');
    caleBandeClients();
    var zone = document.getElementById('cs-resultats');
    var placeFiltre = Math.floor((zone.clientHeight - 84) / 76);
    var par = Math.max(3, placeFiltre);
    zone.style.minHeight = placeFiltre < 3 ? (84 + 3 * 76) + 'px' : '';
    var q = champRecherche.value.trim();
    try {
      var r = await Fidia.api('/api/clients/filtre?origine=' + filtre + '&page=' + pageFiltre + '&par=' + par + '&q=' + encodeURIComponent(q));
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
      return;
    }
    zone.textContent = '';
    var tete = el('h2');
    tete.append(NOMS_FILTRE[filtre], el('span', '', nombreFr(r.total)));
    zone.appendChild(tete);
    if (!r.clients.length) {
      zone.appendChild(el('p', 'cs-rien', q ? 'Aucun client ne correspond.' : 'Personne pour l\'instant.'));
      document.getElementById('cs-grande-fiche').textContent = '';
      return;
    }
    var liste = el('div', 'cs-res-liste');
    zone.appendChild(liste);
    if (!choisieRecherche || !r.clients.some(function (c) { return c.id === choisieRecherche; })) choisieRecherche = r.clients[0].id;
    r.clients.forEach(function (c) {
      var b = el('button', 'cs-res' + (c.id === choisieRecherche ? ' on' : ''));
      b.type = 'button';
      var txt = el('span', 'txt');
      var leNom = el('b', '', c.prenom);
      if (c.nom) leNom.append(' ', el('span', 'cs-nomfam', c.nom));
      txt.append(leNom, el('small', '', c.telephone));
      b.append(pastille(c, 'moyen'), txt, el('span', 'etat', filtre === 'affiche' ? quandSms(c) : statutImporte(c)));
      b.addEventListener('click', function () {
        choisieRecherche = c.id;
        liste.querySelectorAll('.cs-res').forEach(function (x) { x.classList.toggle('on', x === b); });
        afficherGrandeFiche();
      });
      liste.appendChild(b);
    });
    if (r.pages > 1) {
      var pied = el('div', 'cs-pied');
      var prec = el('button', '', 'Précédents');
      var suiv = el('button', '', 'Suivants');
      prec.type = suiv.type = 'button';
      prec.disabled = pageFiltre === 0;
      suiv.disabled = pageFiltre >= r.pages - 1;
      prec.addEventListener('click', function () { pageFiltre--; choisieRecherche = null; lancerFiltre(); });
      suiv.addEventListener('click', function () { pageFiltre++; choisieRecherche = null; lancerFiltre(); });
      pied.append(prec, el('span', '', (pageFiltre + 1) + ' / ' + r.pages), suiv);
      zone.appendChild(pied);
    }
    afficherGrandeFiche();
  }

  // ----- Mes ajouts : chaque fichier importé ou liste tapée à la main, et ce qu'il a rapporté
  var ajoutChoisi = null;
  var etatAjout = '';
  var pageAjout = 0;

  function ouvrirAjouts() {
    vueAjouts = true;
    filtre = null;
    champRecherche.value = '';
    champRecherche.placeholder = 'Prénom ou numéro';
    document.getElementById('cs-effacer').hidden = true;
    ajoutChoisi = null;
    fermerFiche();
    var h1 = document.getElementById('cs-h1');
    h1.textContent = '';
    var bMes = el('b');
    bMes.append('Mes ', el('span', '', 'ajouts.'));
    h1.append(el('em', '', 'Vos clients,'), ' ', bMes);
    dessinerOnglets(null);
    var total = document.getElementById('cs-total');
    total.classList.remove('cs-filtres');
    total.textContent = 'Chaque fichier importé, et chaque liste tapée à la main.';
    montrerOutils(false);
    outilsImport.textContent = '';
    var retour = el('button', 'pilule', 'Revenir aux clients');
    var ajouter = el('button', 'pilule', 'Ajouter des clients');
    retour.type = ajouter.type = 'button';
    retour.addEventListener('click', function () { fermerAjouts(); });
    ajouter.addEventListener('click', function () { fermerAjouts(true); ouvrirImport(); });
    outilsImport.append(retour, ajouter);
    outilsImport.hidden = false;
    dessinerAjouts();
  }

  function fermerAjouts(sansRecharger) {
    vueAjouts = false;
    outilsImport.hidden = true;
    outilsImport.textContent = '';
    montrerOutils(true);
    majTitre();
    if (!sansRecharger) chargerClientes();
  }

  async function dessinerAjouts() {
    colonnesClientes.hidden = true;
    document.getElementById('cs-vide').hidden = true;
    document.getElementById('cs-recherche').hidden = false;
    cs.classList.remove('tel-tuiles', 'tel-liste');
    caleBandeClients();
    try {
      var r = await Fidia.api('/api/import/ajouts');
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
      return;
    }
    var zone = document.getElementById('cs-resultats');
    var droite = document.getElementById('cs-grande-fiche');
    zone.textContent = '';
    droite.textContent = '';
    var tete = el('h2');
    tete.append(r.ajouts.length + (r.ajouts.length > 1 ? ' ajouts' : ' ajout'), el('span'));
    zone.appendChild(tete);
    if (!r.ajouts.length) { zone.appendChild(el('p', 'cs-rien', "Vous n'avez encore rien ajouté.")); return; }
    var liste = el('div', 'cs-res-liste');
    zone.appendChild(liste);
    if (!ajoutChoisi || !r.ajouts.some(function (a) { return a.id === ajoutChoisi.id; })) ajoutChoisi = r.ajouts[0];
    r.ajouts.forEach(function (a) {
      var b = el('button', 'cs-res' + (a.id === ajoutChoisi.id ? ' on' : ''));
      b.type = 'button';
      var txt = el('span', 'txt');
      txt.append(el('b', '', a.origine === 'main' ? 'À la main' : a.fichier), el('small', '', dateCourteFr(a.le) + ' · ' + nombreFr(a.nombre) + (a.nombre > 1 ? ' clients' : ' client')));
      b.append(txt, el('span', 'etat', a.accueil_le ? "message d'accueil" : 'sans message'));
      b.addEventListener('click', function () {
        ajoutChoisi = a;
        etatAjout = '';
        pageAjout = 0;
        liste.querySelectorAll('.cs-res').forEach(function (x) { x.classList.toggle('on', x === b); });
        dessinerAjout();
      });
      liste.appendChild(b);
    });
    dessinerAjout();
  }

  async function dessinerAjout() {
    var a = ajoutChoisi;
    var droite = document.getElementById('cs-grande-fiche');
    droite.textContent = '';
    var haut = el('div', 'cs-f-haut');
    var nom = el('div', 'cs-f-nom');
    nom.append(el('b', '', a.origine === 'main' ? 'Ajoutés à la main' : a.fichier),
      el('small', '', 'ajouté le ' + dateCourteFr(a.le) + (a.accueil_le ? " · message d'accueil le " + dateCourteFr(a.accueil_le) : " · pas de message d'accueil")));
    haut.appendChild(nom);
    var tuiles = el('div', 'cs-tuiles imp-4');
    tuiles.append(tuile(a.origine === 'main' ? 'Ajoutés' : 'Importés', nombreFr(a.nombre)), tuile('Ont ouvert leur carte', nombreFr(a.cartes_ouvertes)),
      tuile('SMS acceptés', nombreFr(a.accord)), tuile('Revenus au comptoir', nombreFr(a.revenus)));
    var onglets = el('div', 'imp-onglets');
    var puces = el('div', 'cs-puces imp-3col');
    var pied = el('div', 'cs-pied');
    droite.append(haut, tuiles, onglets, puces, pied);

    // Place des puces, sans les onglets et la barre de pages qui arrivent juste après.
    var placeAjouts = Math.floor((puces.clientHeight - 34 + 8) / 52);
    var lignesVisibles = Math.max(2, placeAjouts);
    if (placeAjouts < 2) puces.style.minHeight = (2 * 52 + 26) + 'px'; // petit écran : on fait de la place, la page défile
    var par = lignesVisibles * 3;
    try {
      var r = await Fidia.api('/api/clients/filtre?import_id=' + a.id + '&etat=' + etatAjout + '&page=' + pageAjout + '&par=' + par);
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.toast(err.message);
      return;
    }
    var tous = r.comptes.revenus + r.comptes.accord + r.comptes.pas_encore;
    [['', 'Tous', tous], ['revenus', 'Revenus', r.comptes.revenus], ['accord', 'SMS acceptés', r.comptes.accord], ['pas_encore', 'Pas encore', r.comptes.pas_encore]].forEach(function (o) {
      var b = el('button', o[0] === etatAjout ? 'on' : '', o[1] + ' ' + nombreFr(o[2]));
      b.type = 'button';
      b.addEventListener('click', function () { etatAjout = o[0]; pageAjout = 0; dessinerAjout(); });
      onglets.appendChild(b);
    });
    if (!r.clients.length) puces.appendChild(el('p', 'cs-rien', 'Personne ici pour l\'instant.'));
    r.clients.forEach(function (c) {
      var b = el('button', 'cs-puce');
      b.type = 'button';
      b.append(pastille(c), el('b', '', nomCourt(c)), el('small', '', statutImporte(c)));
      b.addEventListener('click', function (e) { e.stopPropagation(); ouvrirFiche(c.id, b); });
      puces.appendChild(b);
    });
    if (r.pages > 1) {
      var prec = el('button', '', 'Précédents');
      var suiv = el('button', '', 'Suivants');
      prec.type = suiv.type = 'button';
      prec.disabled = pageAjout === 0;
      suiv.disabled = pageAjout >= r.pages - 1;
      prec.addEventListener('click', function () { pageAjout--; dessinerAjout(); });
      suiv.addEventListener('click', function () { pageAjout++; dessinerAjout(); });
      pied.append(prec, el('span', '', (pageAjout + 1) + ' / ' + r.pages), suiv);
    }
  }

  // ---------- Ajouter des clientes : un fichier, ou à la main ----------
  // Quatre étapes dans l'onglet Clientes, à la place des colonnes : déposer, vérifier, message d'accueil, terminé.
  // On ne garde que le prénom, le nom (facultatif) et le portable.

  var zoneImport = document.getElementById('cs-import');
  var outilsImport = document.getElementById('cs-imp-outils');
  var imp = null; // { fichier, colonnes, lignes, choix, analyse, main:[], resultat }

  function portableLocal(brut) {
    var c = String(brut || '').replace(/[\s.\-()\/]/g, '');
    if (/^\+33/.test(c)) c = '0' + c.slice(3);
    else if (/^0033/.test(c)) c = '0' + c.slice(4);
    else if (/^[67]\d{8}$/.test(c)) c = '0' + c;
    return /^0[67]\d{8}$/.test(c) ? c.replace(/(\d{2})(?=\d)/g, '$1 ') : null;
  }

  // Cache les lignes qui dépassent du cadre (sans les couper en deux), et recommence
  // chaque fois que le cadre change de taille : polices chargées, fenêtre agrandie…
  function montrerCeQuiTient(boite) {
    function ajuster() {
      var cadre = boite.getBoundingClientRect();
      if (!cadre.height) return; // pas encore dessinée : on attend le prochain changement de taille
      Array.prototype.forEach.call(boite.children, function (enfant) {
        enfant.style.visibility = '';
        enfant.style.visibility = enfant.getBoundingClientRect().bottom > cadre.bottom + 1 ? 'hidden' : '';
      });
    }
    ajuster();
    requestAnimationFrame(ajuster);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(ajuster);
    if (!boite._observe && window.ResizeObserver) {
      boite._observe = new ResizeObserver(ajuster);
      boite._observe.observe(boite);
    }
  }

  function enteteImport(titre, sous, droite) {
    var h1 = document.getElementById('cs-h1');
    h1.textContent = '';
    var bImp = el('b');
    bImp.appendChild(el('span', '', titre[1]));
    h1.append(el('em', '', titre[0].trim()), ' ', bImp);
    document.getElementById('cs-total').className = 'cs-total';
    document.getElementById('cs-total').textContent = sous;
    caleBandeClients();
    outilsImport.textContent = '';
    if (droite) outilsImport.appendChild(droite);
  }

  function ouvrirImport() {
    fermerFiche();
    vueAjouts = false;
    filtre = null;
    imp = { main: [] };
    cs.classList.add('en-import');
    montrerOutils(false);
    if (estTel()) window.scrollTo(0, 0); // on arrive en haut de l'écran d'ajout
    outilsImport.hidden = false;
    ['cs-colonnes', 'cs-recherche', 'cs-vide', 'cs-verdict'].forEach(function (id) { document.getElementById(id).hidden = true; });
    zoneImport.hidden = false;
    etapeDeposer();
  }

  function fermerImport() {
    imp = null;
    cs.classList.remove('en-import');
    champRecherche.placeholder = 'Prénom ou numéro';
    zoneImport.hidden = true;
    zoneImport.textContent = '';
    outilsImport.hidden = true;
    montrerOutils(true);
    majTitre();
    champRecherche.value = '';
    document.getElementById('cs-effacer').hidden = true;
    chargerClientes();
  }

  document.getElementById('cs-ajouter').addEventListener('click', ouvrirImport);
  document.getElementById('cs-vide-ajouter').addEventListener('click', ouvrirImport);

  function boutonAnnuler() {
    var b = el('button', 'pilule', 'Annuler');
    b.type = 'button';
    b.addEventListener('click', fermerImport);
    return b;
  }

  function caseCertifie(quandChange) {
    // Deux cases, jamais cochées d'avance : ce sont ses clients, et (s'il l'a vraiment) leur accord pour les SMS.
    var bloc = el('div', 'imp-coches');
    function ligne(texte, petit) {
      var lab = el('label', 'imp-coche');
      var c = el('input');
      c.type = 'checkbox';
      var txt = el('span', '', texte);
      if (petit) txt.appendChild(el('small', '', petit));
      lab.append(c, txt);
      bloc.appendChild(lab);
      return c;
    }
    var c = ligne('Ce sont mes clients : ils sont déjà venus dans mon commerce.');
    var a = ligne('Ils ont accepté de recevoir mes SMS.', 'Cochez seulement si c\u2019est vrai : Fidia pourra alors les relancer. Sinon, ils accepteront depuis leur carte.');
    a.checked = !!imp.accord;
    a.addEventListener('change', function () { imp.accord = a.checked; });
    c.addEventListener('change', quandChange);
    return { label: bloc, input: c };
  }

  // ----- 1. Déposer un fichier, ou taper à la main
  function etapeDeposer() {
    enteteImport(['Ajouter ', 'mes clients.'], 'Avec un fichier, ou à la main. Seuls le prénom et le portable sont obligatoires.', boutonAnnuler());
    zoneImport.textContent = '';
    var grille = el('div', 'imp-depot');

    var zone = el('label', 'imp-zone');
    var entree = el('input');
    entree.type = 'file';
    entree.accept = '.xlsx,.csv,.txt';
    entree.hidden = true;
    var choisir = el('span', 'pilule sombre', 'Choisir un fichier');
    var formats = el('span', 'imp-formats');
    ['XLSX', 'CSV'].forEach(function (f) { formats.appendChild(el('i', '', f)); });
    var erreurFichier = el('p', 'imp-erreur');
    erreurFichier.setAttribute('role', 'alert');
    zone.append(entree, el('b', '', 'Déposez votre fichier ici'),
      el('span', 'imp-aide', "Un tableau avec le prénom, le nom si vous l'avez, et le portable. Fidia trouve les colonnes tout seul."),
      formats, choisir,
      el('span', 'imp-petit', "Excel, Google Sheets, ou l'export de Planity, Treatwell, Kiute."),
      erreurFichier);
    entree.addEventListener('change', function () { if (entree.files[0]) lireFichier(entree.files[0], zone, erreurFichier); });
    zone.addEventListener('dragover', function (e) { e.preventDefault(); zone.classList.add('survol'); });
    zone.addEventListener('dragleave', function () { zone.classList.remove('survol'); });
    zone.addEventListener('drop', function (e) {
      e.preventDefault();
      zone.classList.remove('survol');
      if (e.dataTransfer.files[0]) lireFichier(e.dataTransfer.files[0], zone, erreurFichier);
    });

    grille.append(zone, carteAlaMain());
    zoneImport.appendChild(grille);
  }

  async function lireFichier(fichier, zone, erreur) {
    erreur.textContent = '';
    if (fichier.size > 2 * 1024 * 1024) { erreur.textContent = 'Ce fichier est trop lourd (2 Mo au plus).'; return; }
    zone.classList.add('lecture');
    try {
      var r = await Fidia.api('/api/import/lire?nom=' + encodeURIComponent(fichier.name), { method: 'POST', brut: await fichier.arrayBuffer() });
      imp.fichier = r.fichier;
      imp.colonnes = r.colonnes;
      imp.lignes = r.lignes;
      imp.choix = r.devine;
      etapeVerifier();
    } catch (err) {
      if (!sortirSiDeconnecte(err)) erreur.textContent = err.message;
    } finally {
      zone.classList.remove('lecture');
    }
  }

  function carteAlaMain() {
    var carte = el('div', 'imp-main');
    var tete = el('h2', '', 'Ou à la main');
    var compte = el('span');
    tete.appendChild(compte);
    var form = el('form', 'imp-form');
    form.noValidate = true;
    var prenom = el('input'); prenom.placeholder = 'Prénom'; prenom.maxLength = 40; prenom.autocomplete = 'off';
    var nom = el('input'); nom.placeholder = 'Nom (facultatif)'; nom.maxLength = 40; nom.autocomplete = 'off';
    var tel = el('input'); tel.placeholder = '06 12 34 56 78'; tel.maxLength = 20; tel.inputMode = 'tel'; tel.autocomplete = 'off';
    var ajouter = el('button', 'pilule sombre', 'Ajouter');
    ajouter.type = 'submit';
    // Sa dernière visite et ce qu'il a fait : facultatifs, mais c'est ce qui permet de le relancer au bon moment.
    var visite = el('input'); visite.type = 'date'; visite.max = isoDe(new Date());
    var champVisite = el('label', 'imp-champ', 'Dernière visite'); champVisite.appendChild(visite);
    var presta = choix('prestation', [['', 'Aucune']].concat(commerce.prestations.map(function (p) { return [p.id, p.nom]; })), '');
    presta.className = '';
    var champPresta = el('label', 'imp-champ', 'Prestation'); champPresta.appendChild(presta);
    form.append(prenom, nom, tel, champVisite, champPresta, ajouter);
    var aide = el('p', 'imp-petit', 'Avec la date et la prestation, Fidia sait quand le relancer.');
    var erreur = el('p', 'imp-erreur');
    erreur.setAttribute('role', 'alert');
    var liste = el('div', 'imp-ajoutees');
    var bas = el('div', 'imp-main-bas');
    var cert = caseCertifie(majBas);
    var valider = el('button', 'pilule sombre');
    valider.type = 'button';
    bas.append(cert.label, valider);
    carte.append(tete, form, aide, erreur, liste, bas);

    function majBas() {
      var n = imp.main.length;
      compte.textContent = n ? n + (n > 1 ? ' ajoutés' : ' ajouté') : '';
      bas.hidden = n === 0;
      aide.hidden = n > 0;
      valider.textContent = 'Ajouter ' + n + (n > 1 ? ' clients' : ' client');
      valider.disabled = !cert.input.checked;
    }
    function dessinerListe() {
      liste.textContent = '';
      imp.main.slice().reverse().forEach(function (c) {
        var l = el('div', 'imp-aj');
        var b = el('b', '', c.prenom);
        var retirer = el('button', '', 'Retirer');
        retirer.type = 'button';
        retirer.addEventListener('click', function () { imp.main.splice(imp.main.indexOf(c), 1); dessinerListe(); });
        l.append(b, el('span', 'imp-nom', c.nom), el('small', '', c.telephone + (c.visite ? ' · ' + dateCourteFr(c.visite) : '')), retirer);
        liste.appendChild(l);
      });
      // Les plus anciennes restent dans la liste, mais on n'affiche que ce qui tient.
      montrerCeQuiTient(liste);
      majBas();
    }
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      erreur.textContent = '';
      var p = prenom.value.trim();
      var numero = portableLocal(tel.value);
      if (!p) { erreur.textContent = 'Indiquez le prénom.'; prenom.focus(); return; }
      if (!numero) { erreur.textContent = "Ce numéro n'est pas un portable français (06 ou 07)."; tel.focus(); return; }
      if (imp.main.some(function (c) { return c.telephone === numero; })) { erreur.textContent = 'Ce numéro est déjà dans votre liste.'; tel.focus(); return; }
      if (visite.value && visite.value > visite.max) { erreur.textContent = 'Cette date n\u2019est pas encore passée.'; visite.focus(); return; }
      imp.main.push({ prenom: p, nom: nom.value.trim(), telephone: numero, visite: visite.value, prestation_id: presta.value ? Number(presta.value) : null });
      prenom.value = nom.value = tel.value = visite.value = '';  // la prestation reste : souvent la même
      prenom.focus();
      dessinerListe();
    });
    valider.addEventListener('click', function () {
      ajouterClientes('main', '', imp.main, valider, erreur);
    });
    majBas();
    return carte;
  }

  // ----- 2. Vérifier les colonnes trouvées dans le fichier
  function lignesChoisies() {
    var ch = imp.choix;
    return imp.lignes.map(function (l) {
      return {
        prenom: ch.prenom === null ? '' : l[ch.prenom],
        nom: ch.nom === null ? '' : l[ch.nom],
        telephone: ch.telephone === null ? '' : l[ch.telephone],
        visite: ch.visite === null ? '' : l[ch.visite],
        prestation: typeof ch.prestation === 'number' ? l[ch.prestation] : '',
        prestation_id: typeof ch.prestation === 'string' ? Number(ch.prestation.slice(1)) : null
      };
    });
  }

  function etapeVerifier() {
    var infoFichier = el('div', 'imp-fichier');
    var changer = el('button', 'pilule', 'Changer de fichier');
    changer.type = 'button';
    changer.addEventListener('click', etapeDeposer);
    var voir = el('button', 'pilule', 'Voir les ' + nombreFr(imp.lignes.length) + (imp.lignes.length > 1 ? ' lignes' : ' ligne'));
    voir.type = 'button';
    voir.addEventListener('click', function () { if (imp.analyse) etapeLignes(); });
    infoFichier.append(el('b', '', imp.fichier), voir, changer, boutonAnnuler());
    enteteImport(['Fidia a trouvé ', 'vos colonnes.'], 'Vérifiez où il a trouvé chaque information. Avec la date et la prestation, il sait quand les relancer.', infoFichier);
    zoneImport.textContent = '';

    var cartes = el('div', 'imp-cols');
    var ignorees = el('p', 'imp-ignorees');
    var comptes = el('div', 'imp-comptes');
    var bas = el('div', 'imp-bas');
    var cert = caseCertifie(majBouton);
    var bouton = el('button', 'pilule sombre', 'Ajouter');
    bouton.type = 'button';
    var erreur = el('p', 'imp-erreur');
    erreur.setAttribute('role', 'alert');
    var droite = el('div', 'imp-bas-droite');
    droite.append(erreur, bouton);
    bas.append(cert.label, droite);
    zoneImport.append(cartes, ignorees, comptes, bas);

    [['prenom', 'Prénom', 'obligatoire'], ['nom', 'Nom', 'facultatif'], ['telephone', 'Téléphone', 'obligatoire'],
      ['visite', 'Dernière visite', 'facultatif'], ['prestation', 'Prestation', 'facultatif']].forEach(function (d) {
      var carte = el('div', 'imp-col');
      var t = el('div', 'imp-col-titre');
      t.append(d[1], el('span', '', d[2]));
      var menu = el('select');
      menu.setAttribute('aria-label', d[1] + ' : colonne du fichier');
      imp.colonnes.forEach(function (nomCol, i) {
        var o = el('option', '', '« ' + nomCol + ' »');
        o.value = String(i);
        menu.appendChild(o);
      });
      var aucune = el('option', '', 'Aucune colonne');
      aucune.value = '';
      menu.appendChild(aucune);
      if (d[0] === 'prestation' && commerce.prestations.length) {  // pas dans le fichier : la même pour tous
        var groupe = el('optgroup');
        groupe.label = 'La même pour tous';
        commerce.prestations.forEach(function (p) {
          var op = el('option', '', p.nom);
          op.value = 'p' + p.id;
          groupe.appendChild(op);
        });
        menu.appendChild(groupe);
      }
      menu.value = imp.choix[d[0]] === null ? '' : String(imp.choix[d[0]]);
      var valeurs = el('ul');
      carte.append(t, el('small', 'imp-col-sous', 'pris dans la colonne'), menu, valeurs);
      cartes.appendChild(carte);
      function remplir() {
        valeurs.textContent = '';
        var i = imp.choix[d[0]];
        var fixe = typeof i === 'string' ? menu.options[menu.selectedIndex].textContent : null;
        imp.lignes.slice(0, 30).forEach(function (l) {
          var v = fixe || (i === null ? '' : l[i]);
          valeurs.appendChild(v ? el('li', '', v) : el('li', 'imp-vide', 'vide'));
        });
        montrerCeQuiTient(valeurs);
      }
      menu.addEventListener('change', function () {
        imp.choix[d[0]] = menu.value === '' ? null : menu.value.charAt(0) === 'p' ? menu.value : Number(menu.value);
        remplir();
        majIgnorees();
        analyser();
      });
      remplir();
    });

    function majIgnorees() {
      var utilisees = [imp.choix.prenom, imp.choix.nom, imp.choix.telephone, imp.choix.visite, imp.choix.prestation];
      var reste = imp.colonnes.filter(function (_, i) { return utilisees.indexOf(i) === -1; });
      ignorees.textContent = '';
      if (reste.length) {
        ignorees.append("Le reste de votre fichier n'est pas utilisé : ");
        reste.forEach(function (r, i) { if (i) ignorees.append(', '); ignorees.appendChild(el('b', '', '« ' + r + ' »')); });
        ignorees.append('.');
      }
    }

    function compte(classe, n, texte) {
      var c = el('div', 'imp-compte ' + classe);
      c.append(el('b', '', nombreFr(n)), el('span', '', texte));
      return c;
    }

    var numeroAnalyse = 0;
    async function analyser() {
      var moi = ++numeroAnalyse;
      bouton.disabled = true;
      try {
        var r = await Fidia.api('/api/import/analyser', { method: 'POST', body: { clientes: lignesChoisies() } });
        if (moi !== numeroAnalyse) return;
        imp.analyse = r;
        comptes.textContent = '';
        comptes.append(
          compte('vert', r.pretes, 'prêts à ajouter' + (r.a_relancer ? ', dont ' + nombreFr(r.a_relancer) + ' que Fidia saura relancer' : '')),
          compte('', r.deja, 'déjà chez vous, gardés tels quels'),
          compte('rouge', r.invalides, 'sans prénom ou sans portable, laissés de côté')
        );
        majBouton();
      } catch (err) {
        if (!sortirSiDeconnecte(err)) erreur.textContent = err.message;
      }
    }

    function majBouton() {
      var n = imp.analyse ? imp.analyse.pretes : 0;
      bouton.textContent = 'Ajouter ' + nombreFr(n) + (n > 1 ? ' clients' : ' client');
      bouton.disabled = !cert.input.checked || !n || imp.choix.prenom === null || imp.choix.telephone === null;
    }

    bouton.addEventListener('click', function () {
      ajouterClientes('fichier', imp.fichier, lignesChoisies(), bouton, erreur);
    });
    majIgnorees();
    analyser();
  }

  // ----- Le fichier ligne par ligne : ajoutés, déjà chez vous, laissés de côté (en colonnes, qu'on peut agrandir)
  function etapeLignes() {
    var retour = el('button', 'pilule', 'Revenir aux colonnes');
    retour.type = 'button';
    retour.addEventListener('click', etapeVerifier);
    var outils = el('div', 'imp-fichier');
    outils.append(retour, boutonAnnuler());
    enteteImport(['Votre fichier, ', 'ligne par ligne.'], nombreFr(imp.lignes.length) + ' lignes dans ' + imp.fichier, outils);
    zoneImport.textContent = '';

    // Numéro de ligne dans le fichier : +1 pour la ligne de titres, s'il y en a une.
    var avecTitres = !/^Colonne 1$/.test(imp.colonnes[0] || '');
    var lignes = lignesChoisies();
    var etats = imp.analyse.etats || [];
    var groupes = { pret: [], deja: [], cote: [] };
    lignes.forEach(function (l, i) {
      var e = etats[i] || { etat: 'cote', raison: '' };
      var numero = i + 1 + (avecTitres ? 1 : 0);
      var nomAffiche = (l.prenom || 'Sans prénom') + (l.nom ? ' ' + l.nom.charAt(0).toUpperCase() + '.' : '');
      var petit = l.telephone || 'sans numéro';
      if (e.etat === 'deja') petit += ' · ' + e.raison;
      if (e.etat === 'cote') petit = (l.telephone ? l.telephone + ' · ' : '') + e.raison + ' · ligne ' + numero;
      groupes[e.etat].push({ nom: nomAffiche, petit: petit });
    });
    var defs = [
      { cle: 'pret', titre: 'Ajoutés', sous: 'Ils arriveront dans Clients', sombre: true },
      { cle: 'deja', titre: 'Déjà chez vous', sous: 'Même numéro : leur fiche ne change pas' },
      { cle: 'cote', titre: 'Laissés de côté', sous: 'Corrigez-les dans votre fichier si besoin' }
    ];
    var grille = el('div', 'cs-colonnes imp-lignes');
    zoneImport.appendChild(grille);
    var pages = { pret: 0, deja: 0, cote: 0 };
    var agrandie = null;

    function dessiner() {
      grille.textContent = '';
      grille.style.gridTemplateColumns = defs.map(function (d) {
        if (agrandie === null) return d.cle === 'pret' ? 'minmax(0, 2fr)' : 'minmax(0, 1fr)';
        return d.cle === agrandie ? 'minmax(0, 1fr)' : '64px';
      }).join(' ');
      defs.forEach(function (d) {
        var items = groupes[d.cle];
        if (agrandie !== null && agrandie !== d.cle) {
          var bande = el('button', 'cs-col cs-bande' + (d.sombre ? ' sombre' : ''));
          bande.type = 'button';
          bande.append(el('span', 'nb', nombreFr(items.length)), el('span', 'vertical', d.titre));
          bande.addEventListener('click', function () { agrandie = d.cle; dessiner(); });
          grille.appendChild(bande);
          return;
        }
        var col = el('section', 'cs-col' + (d.sombre ? ' sombre' : '') + (agrandie ? ' grande' : ''));
        var h = el('h2');
        var titre = el('button', 'cs-titre');
        titre.type = 'button';
        titre.append(d.titre, el('em', '', agrandie ? 'Réduire' : 'Agrandir'));
        titre.addEventListener('click', function () { agrandie = agrandie ? null : d.cle; dessiner(); });
        h.append(titre, el('span', '', nombreFr(items.length)));
        var nbCols = agrandie ? 4 : d.cle === 'pret' ? 2 : 1;
        var puces = el('div', 'cs-puces' + (nbCols > 1 ? ' imp-grille' : ''));
        puces.style.gridTemplateColumns = 'repeat(' + nbCols + ', minmax(0, 1fr))';
        var pied = el('div', 'cs-pied');
        col.append(h, el('p', 'cs-sous', d.sous), puces, pied);
        grille.appendChild(col);
        if (!items.length) { puces.appendChild(el('p', 'cs-rien', 'Personne.')); return; }
        var par = Math.max(1, Math.floor((puces.clientHeight - 36 + 8) / 52)) * nbCols;
        var nbPages = Math.ceil(items.length / par);
        pages[d.cle] = Math.min(pages[d.cle], nbPages - 1);
        items.slice(pages[d.cle] * par, (pages[d.cle] + 1) * par).forEach(function (it) {
          var b = el('div', 'cs-puce');
          var txt = el('span', 'txt');
          txt.append(el('b', '', it.nom), el('small', '', it.petit));
          b.append(pastille({ prenom: it.nom, tampons: 0, tampons_total: 10 }), txt);
          puces.appendChild(b);
        });
        if (nbPages > 1) {
          var prec = el('button', '', 'Précédents');
          var suiv = el('button', '', 'Suivants');
          prec.type = suiv.type = 'button';
          prec.disabled = pages[d.cle] === 0;
          suiv.disabled = pages[d.cle] >= nbPages - 1;
          prec.addEventListener('click', function () { pages[d.cle]--; dessiner(); });
          suiv.addEventListener('click', function () { pages[d.cle]++; dessiner(); });
          pied.append(prec, el('span', '', (pages[d.cle] + 1) + ' / ' + nbPages), suiv);
        }
      });
    }

    var bas = el('div', 'imp-bas');
    var bouton = el('button', 'pilule sombre', 'Ajouter ' + nombreFr(groupes.pret.length) + (groupes.pret.length > 1 ? ' clients' : ' client'));
    bouton.type = 'button';
    bouton.disabled = true;
    var cert = caseCertifie(function () { bouton.disabled = !cert.input.checked || !groupes.pret.length; });
    var erreur = el('p', 'imp-erreur');
    erreur.setAttribute('role', 'alert');
    var droite = el('div', 'imp-bas-droite');
    droite.append(erreur, bouton);
    bas.append(cert.label, droite);
    zoneImport.appendChild(bas);
    bouton.addEventListener('click', function () { ajouterClientes('fichier', imp.fichier, lignes, bouton, erreur); });
    dessiner();
    window.addEventListener('resize', function quandTaille() {
      if (!imp || !grille.isConnected) { window.removeEventListener('resize', quandTaille); return; }
      dessiner();
    });
  }

  async function ajouterClientes(origine, fichier, clientes, bouton, erreur) {
    bouton.disabled = true;
    erreur.textContent = '';
    try {
      imp.resultat = await Fidia.api('/api/import/ajouter', {
        method: 'POST', body: { origine: origine, fichier: fichier, certifie: true, accord: !!imp.accord, clientes: clientes }
      });
      etapeAccueil();
    } catch (err) {
      if (!sortirSiDeconnecte(err)) erreur.textContent = err.message;
      bouton.disabled = false;
    }
  }

  // ----- 3. Le message d'accueil, envoyé une seule fois
  function etapeAccueil() {
    var r = imp.resultat;
    var n = r.accueil.nombre;
    enteteImport(['Un petit mot ', 'pour eux ?'],
      nombreFr(r.ajoutees) + (r.ajoutees > 1 ? ' clients ajoutés. ' : ' client ajouté. ') + "Vous pouvez leur envoyer un seul message d'accueil.", null);
    zoneImport.textContent = '';
    var grille = el('div', 'imp-accueil');

    var gauche = el('div', 'imp-msg');
    var regles = el('ul', 'imp-regles');
    ['Une seule fois par client, jamais de deuxième envoi.', 'Envoyé en journée, du lundi au samedi.', 'Votre nom en expéditeur et STOP dans le message.']
      .forEach(function (t) { regles.appendChild(el('li', '', t)); });
    var quota = el('div', 'imp-quota');
    quota.append('Ce message utilisera ', el('b', '', nombreFr(n) + ' SMS'), ', un par client.');
    var erreur = el('p', 'imp-erreur');
    erreur.setAttribute('role', 'alert');
    var actions = el('div', 'imp-actions');
    var envoyer = el('button', 'pilule sombre', 'Envoyer à ' + nombreFr(n) + (n > 1 ? ' clients' : ' client'));
    var plusTard = el('button', 'pilule', 'Pas maintenant');
    envoyer.type = plusTard.type = 'button';
    actions.append(envoyer, plusTard);
    gauche.append(el('h2', '', 'Chacun reçoit ce message une seule fois.'),
      el('p', '', 'Le lien ouvre leur carte de fidélité chez vous. S\'ils acceptent les SMS, Fidia les relancera ensuite au bon moment.'),
      regles, quota, erreur, actions);

    var droite = el('div', 'imp-tel-col');
    var tel = el('div', 'cs-tel');
    var haut = el('div', 'cs-tel-haut');
    var rond = el('span', 'cs-tel-rond');
    var SVG = 'http://www.w3.org/2000/svg';
    var logo = document.createElementNS(SVG, 'svg');
    logo.setAttribute('aria-hidden', 'true');
    var use = document.createElementNS(SVG, 'use');
    use.setAttribute('href', '#logo');
    logo.appendChild(use);
    rond.appendChild(logo);
    haut.append(rond, el('span', 'cs-tel-nom', commerce.nom));
    var fil = el('div', 'cs-tel-fil');
    var heure = el('div', 'cs-tel-heure', 'SMS · ');
    heure.appendChild(el('b', '', "aujourd'hui"));
    fil.append(heure, el('div', 'cs-bulle', r.accueil.exemple));
    tel.append(haut, fil);
    droite.append(tel, el('p', 'imp-petit', 'Le prénom et le lien changent pour chaque client.'));

    grille.append(gauche, droite);
    zoneImport.appendChild(grille);

    envoyer.addEventListener('click', async function () {
      envoyer.disabled = plusTard.disabled = true;
      try {
        var a = await Fidia.api('/api/import/' + r.id + '/accueil', { method: 'POST' });
        etapeFin(a.preparees);
      } catch (err) {
        if (!sortirSiDeconnecte(err)) erreur.textContent = err.message;
        envoyer.disabled = plusTard.disabled = false;
      }
    });
    plusTard.addEventListener('click', function () { etapeFin(0); });
  }

  // ----- 4. Terminé
  function etapeFin(accueil) {
    var r = imp.resultat;
    enteteImport(["C'est ", 'fait.'], 'Vos clients sont dans Fidia.', null);
    zoneImport.textContent = '';
    var grille = el('div', 'imp-fin');
    var gauche = el('div', 'imp-fin-g');
    var voir = el('button', 'pilule sombre', 'Voir mes clients');
    var encore = el('button', 'pilule', "Ajouter d'autres clients");
    voir.type = encore.type = 'button';
    voir.addEventListener('click', fermerImport);
    encore.addEventListener('click', function () { imp = { main: [] }; etapeDeposer(); });
    var act = el('div', 'imp-actions');
    act.append(voir, encore);
    gauche.append(el('b', 'imp-grand', nombreFr(r.ajoutees)),
      el('h2', '', r.ajoutees > 1 ? 'clients ajoutés à Fidia.' : 'client ajouté à Fidia.'),
      el('p', '', r.a_relancer ? 'Fidia saura relancer ' + nombreFr(r.a_relancer) + ' d\u2019entre eux au bon moment. Ceux dont la date est déjà passée partent petit à petit, 5 par jour au plus.' :
        r.accord ? 'Leur accord SMS est noté. Fidia les relancera après leur prochaine visite.' : "Ils sont dans la colonne Sans SMS. Dès qu'un client accepte les SMS sur sa carte, il en sort et Fidia le relance au bon moment, tout seul."),
      act);

    var droite = el('div', 'imp-fin-d');
    function etape(ok, n, titre, texte) {
      var e = el('div', 'imp-etape' + (ok ? ' ok' : ''));
      var t = el('div');
      t.append(el('b', '', titre), el('span', '', texte));
      e.append(el('span', 'n', String(n)), t);
      droite.appendChild(e);
    }
    var detail = [nombreFr(r.ajoutees) + ' ajouté' + (r.ajoutees > 1 ? 's' : '')];
    if (r.deja) detail.push(nombreFr(r.deja) + ' déjà chez vous');
    if (r.invalides) detail.push(nombreFr(r.invalides) + ' laissé' + (r.invalides > 1 ? 's' : '') + ' de côté');
    etape(true, 1, 'Votre liste est dans Fidia', detail.join(', ') + '.');
    if (accueil) etape(true, 2, "Le message d'accueil est prêt", "Il part tout seul, à vos heures d'envoi, une seule fois par client.");
    else etape(false, 2, "Pas de message d'accueil", 'Ils découvriront leur carte en scannant votre affiche au comptoir.');
    if (r.accord) etape(true, 3, 'Ils acceptent les SMS', 'Vous avez certifié leur accord. Ils peuvent toujours répondre STOP.');
    else etape(false, 3, 'Ils acceptent les SMS', 'Depuis le lien du message, ou en scannant votre affiche.');
    grille.append(gauche, droite);
    zoneImport.appendChild(grille);
  }

  // Code de récompense montré par une cliente au comptoir
  var verdict = document.getElementById('cs-verdict');
  // Toucher ailleurs ferme le verdict (sur téléphone, il recouvre l'écran)
  document.addEventListener('click', function (e) {
    if (verdict.hidden) return;
    var chemin = e.composedPath();
    if (chemin.indexOf(verdict) === -1 && chemin.indexOf(document.getElementById('cs-code')) === -1) verdict.hidden = true;
  });
  document.getElementById('cs-code').addEventListener('submit', async function (e) {
    e.preventDefault();
    var champ = document.getElementById('cs-code-champ');
    var code = champ.value.trim().toUpperCase();
    verdict.textContent = '';
    verdict.className = 'cs-verdict';
    verdict.hidden = false;
    if (code.length !== 4) { verdict.classList.add('ko'); verdict.textContent = 'Un code fait 4 caractères.'; return; }
    try {
      var r = await Fidia.api('/api/codes/' + encodeURIComponent(code));
      if (r.utilise_le) {
        verdict.classList.add('ko');
        verdict.append(el('b', '', 'Déjà utilisé'), finPhrase(' le ' + dateCourteFr(r.utilise_le) + ' par ' + r.prenom));
        return;
      }
      verdict.classList.add('ok');
      verdict.append(el('b', '', 'Code valable'), finPhrase(r.prenom + ', carte complétée le ' + dateCourteFr(r.gagne_le)));
      // Anti-triche : les tampons de la carte, ceux qui paraissent louches en orange.
      var louches = (r.tampons || []).filter(function (t) { return t.rapproche || t.hors_horaires; });
      if (r.tampons && r.tampons.length) {
        var liste = el('div', 'cs-tampons' + (louches.length ? ' louche' : ''));
        liste.appendChild(el('span', 'cs-tampons-k', louches.length
          ? (louches.length + ' tampon' + (louches.length > 1 ? 's' : '') + ' à vérifier')
          : 'Tampons de la carte'));
        r.tampons.forEach(function (t) {
          var p = el('span', 'cs-tampon' + (t.rapproche || t.hors_horaires ? ' louche' : ''), dateCourteFr(t.le) + ' ' + t.heure.replace(/^0/, '').replace(':', ' h '));
          if (t.rapproche) p.title = 'Pris peu de temps après le tampon d\u2019avant';
          else if (t.hors_horaires) p.title = 'En dehors de vos horaires';
          liste.appendChild(p);
        });
        verdict.appendChild(liste);
      }
      var valider = el('button', 'pilule coral', 'Offrir la récompense');
      valider.type = 'button';
      valider.addEventListener('click', async function () {
        try {
          await Fidia.api('/api/codes/' + encodeURIComponent(code) + '/utiliser', { method: 'POST' });
          verdict.textContent = '';
          verdict.append(el('b', '', 'C\'est fait.'), ' La récompense de ' + r.prenom + ' est marquée comme utilisée.');
          champ.value = '';
        } catch (err) { if (!sortirSiDeconnecte(err)) { verdict.className = 'cs-verdict ko'; verdict.textContent = err.message; } }
      });
      verdict.appendChild(valider);
    } catch (err) {
      if (sortirSiDeconnecte(err)) return;
      verdict.classList.add('ko');
      verdict.textContent = err.message;
    }
  });
  document.getElementById('cs-code-champ').addEventListener('input', function () { verdict.hidden = true; });

  // ---------- Onglets ----------

  var ONGLETS = ['comptoir', 'agenda', 'clientes', 'messages', 'prestations', 'affiche', 'commerce'];
  // Prestations et Mon affiche sont rangées dans Mon commerce : leurs onglets sont cachés,
  // on y va par l'interrupteur Infos | Prestations | Mon affiche | Fermetures.
  var PARTIES_COMMERCE = ['prestations', 'affiche', 'commerce'];

  function ongletVisible(o) { return !document.getElementById('tab-' + o).hidden; }

  function ouvrir(nom, depuisAdresse) {
    if (ONGLETS.indexOf(nom) === -1) nom = 'comptoir';
    if (nom === 'agenda' && !(commerce && commerce.agenda_actif)) nom = 'comptoir';
    var partie = PARTIES_COMMERCE.indexOf(nom) !== -1;
    ONGLETS.forEach(function (o) {
      var actif = o === nom || (partie && o === 'commerce');
      var bouton = document.getElementById('tab-' + o);
      bouton.setAttribute('aria-selected', actif ? 'true' : 'false');
      bouton.tabIndex = actif ? 0 : -1;
      document.getElementById('vue-' + o).hidden = o !== nom;
    });
    var seg = document.getElementById('cm-seg');
    seg.hidden = !partie;
    if (partie) {
      var cle = nom === 'commerce' ? (document.getElementById('cm-fermetures').hidden ? 'infos' : 'fermetures') : nom;
      seg.querySelectorAll('button').forEach(function (b) { b.classList.toggle('on', b.dataset.partie === cle); });
    }
    if (!depuisAdresse) history.replaceState(null, '', nom === 'comptoir' ? '/espace.html' : '/espace.html#' + nom);
    if (nom === 'affiche') chargerAffiche().then(function () { requestAnimationFrame(function () { placerAide(); ajusterAffiche2(); serrerCote(); }); });
    if (nom === 'clientes') chargerClientes();
    if (nom === 'messages') chargerMessages();
    if (nom === 'agenda') chargerAgenda();
    if (nom === 'comptoir' && TDB.r) chargerComptoir();
    document.body.classList.toggle('sur-comptoir', nom === 'comptoir' || nom === 'clientes');
    document.body.classList.toggle('sur-clients', nom === 'clientes');
    if (nom === 'clientes') { listeTel = false; caleBandeClients(); }
  }

  document.querySelectorAll('#cm-seg button').forEach(function (b) {
    b.addEventListener('click', function () {
      var p = b.dataset.partie;
      if (p === 'infos' || p === 'fermetures') { basculerCommerce(p === 'fermetures'); ouvrir('commerce'); }
      else ouvrir(p);
    });
  });

  ONGLETS.forEach(function (o) {
    var bouton = document.getElementById('tab-' + o);
    bouton.addEventListener('click', function () {
      if (o === 'commerce') basculerCommerce(false);
      ouvrir(o);
    });
    bouton.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      var visibles = ONGLETS.filter(ongletVisible);
      var i = visibles.indexOf(o);
      var suivant = visibles[(i + (e.key === 'ArrowRight' ? 1 : visibles.length - 1)) % visibles.length];
      ouvrir(suivant);
      document.getElementById('tab-' + suivant).focus();
    });
  });
  document.querySelectorAll('[data-aller]').forEach(function (b) {
    b.addEventListener('click', function () { ouvrir(b.dataset.aller); });
  });

  // ---------- Agenda ----------
  // La semaine en grille : une colonne par jour (lundi → samedi), les heures d'ouverture en lignes.
  // Couleur = où en est le rendez-vous : blanc à venir, vert venu, orange l'heure est passée sans « Venu ».

  var AG = { lundi: null, d: null, jour: null };  // jour : celui qu'on regarde sur téléphone
  var AG_JOURS = ['Lun.', 'Mar.', 'Mer.', 'Jeu.', 'Ven.', 'Sam.'];

  function hFr(hhmm) {
    var p = hhmm.split(':');
    return Number(p[0]) + ' h' + (p[1] !== '00' ? ' ' + p[1] : '');
  }
  function minutesDe(hhmm) { var p = hhmm.split(':'); return Number(p[0]) * 60 + Number(p[1]); }
  function hhmm(min) { return String(Math.floor(min / 60)).padStart(2, '0') + ':' + String(min % 60).padStart(2, '0'); }
  function dureeFr(min) { var h = Math.floor(min / 60), m = min % 60; return (h ? h + ' h' : '') + (m ? (h ? ' ' : '') + m + (h ? '' : ' min') : ''); }

  // Deux rendez-vous en même temps : côte à côte, jamais l'un derrière l'autre.
  function rangerCote(liste) {
    var groupe = [], finGroupe = -1, sortie = [];
    function clore() {
      var n = groupe.reduce(function (m, x) { return Math.max(m, x.voie + 1); }, 0);
      groupe.forEach(function (x) { x.voies = n; sortie.push(x); });
      groupe = [];
    }
    liste.map(function (r) {
      var deb = minutesDe(r.heure);
      return { r: r, deb: deb, fin: deb + Math.max(r.duree, 30) };  // un rendez-vous court garde la place d'être lu
    }).sort(function (a, b) { return a.deb - b.deb || b.fin - a.fin; }).forEach(function (x) {
      if (x.deb >= finGroupe) { clore(); finGroupe = -1; }
      var prises = groupe.filter(function (y) { return y.fin > x.deb; }).map(function (y) { return y.voie; });
      x.voie = 0;
      while (prises.indexOf(x.voie) !== -1) x.voie++;
      groupe.push(x);
      finGroupe = Math.max(finGroupe, x.fin);
    });
    clore();
    return sortie;
  }

  // Pendant qu'on regarde l'agenda : un client qui scanne l'affiche passe à « venu » tout seul.
  setInterval(function () {
    if (document.hidden || !AG.d || document.getElementById('vue-agenda').hidden || !agPop.hidden) return;
    Fidia.api('/api/agenda?debut=' + AG.lundi).then(function (r) {
      if (agPop.hidden && r.lundi === AG.lundi && JSON.stringify(r) !== JSON.stringify(AG.d)) { AG.d = r; dessinerAgenda(); }
    }).catch(function () {});
  }, 30000);

  async function chargerAgenda(lundi) {
    try {
      var r = await Fidia.api('/api/agenda' + (lundi ? '?debut=' + lundi : (AG.lundi ? '?debut=' + AG.lundi : '')));
      AG.d = r;
      AG.lundi = r.lundi;
      dessinerAgenda();
    } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
  }

  function dessinerAgenda() {
    var d = AG.d;
    var auj = d.aujourdhui;
    var lundiAuj = msPlus(auj, -((dateDe(auj).getDay() + 6) % 7));
    var titre = document.getElementById('ag-titre');
    var cette = d.lundi === lundiAuj;
    titre.innerHTML = 'Vos rendez-vous, <em>' + (cette ? 'cette semaine.' : esc(finPhrase('semaine du ' + dateCourteFr(d.lundi)))) + '</em>';
    var n = d.rendez_vous.length;
    var aVerifier = d.rendez_vous.filter(function (r) { return r.etat === 'a_verifier'; }).length;
    var seuls = d.rendez_vous.filter(function (r) { return r.par_sms; }).length;
    document.getElementById('ag-sous').textContent = (n ? n + ' rendez-vous' : 'Aucun rendez-vous') +
      (seuls ? ' · ' + seuls + ' pris' + ' par SMS' : '') +
      (aVerifier ? ' · ' + aVerifier + ' à vérifier : venu ou pas ?' : '') +
      (d.places > 1 ? ' · ' + d.places + ' clients en même temps' : '');
    document.getElementById('ag-auj').hidden = cette;
    // Horaires changés depuis : un rendez-vous déjà pris en dehors reste visible.
    var ouvre = d.ouverture, ferme = d.fermeture;
    d.rendez_vous.forEach(function (r) {
      ouvre = Math.min(ouvre, Math.floor(minutesDe(r.heure) / 60));
      ferme = Math.min(24, Math.max(ferme, Math.ceil((minutesDe(r.heure) + r.duree) / 60)));
    });
    var debutMin = ouvre * 60, finMin = ferme * 60, total = finMin - debutMin;

    // Téléphone : un jour à la fois.
    if (!AG.jour || !d.jours.some(function (j) { return j.date === AG.jour; })) {
      AG.jour = (d.jours.find(function (j) { return j.aujourdhui; }) || d.jours.find(function (j) { return !j.ferme; }) || d.jours[0]).date;
    }
    var bande = document.getElementById('ag-bande');
    bande.textContent = '';
    d.jours.forEach(function (j, i) {
      var nb = d.rendez_vous.filter(function (r) { return r.jour === j.date; }).length;
      var b = el('button', (j.date === AG.jour ? 'on' : '') + (j.ferme ? ' ferme' : ''));
      b.type = 'button';
      b.setAttribute('aria-pressed', j.date === AG.jour ? 'true' : 'false');
      b.append(el('small', '', AG_JOURS[i]), el('b', '', String(dateDe(j.date).getDate())), el('i', nb ? 'plein' : ''));
      b.setAttribute('aria-label', AG_JOURS[i] + ' ' + dateDe(j.date).getDate() + ', ' + nb + ' rendez-vous');
      b.addEventListener('click', function () { AG.jour = j.date; dessinerAgenda(); });
      bande.appendChild(b);
    });
    var grille = document.getElementById('ag-grille');
    grille.textContent = '';
    grille.style.setProperty('--heures', String(ferme - ouvre));
    var heures = el('div', 'ag-heures');
    heures.appendChild(el('div', 'ag-coin'));
    var corpsH = el('div', 'ag-hcorps');
    for (var h = ouvre; h < ferme; h++) corpsH.appendChild(el('span', '', h + ' h'));
    heures.appendChild(corpsH);
    grille.appendChild(heures);

    d.jours.forEach(function (j, i) {
      var col = el('div', 'ag-col' + (j.aujourdhui ? ' auj' : '') + (j.date === AG.jour ? ' vu' : ''));
      col.appendChild(el('div', 'ag-jour', AG_JOURS[i] + ' ' + dateDe(j.date).getDate()));
      var corps = el('div', 'ag-corps' + (j.ferme ? ' ferme' : ''));
      if (j.ferme) {
        corps.appendChild(el('span', 'ag-ferme', j.ferme === 'Fermé' ? 'Fermé' : j.ferme));
      } else {
        corps.addEventListener('click', function (e) {
          if (e.target !== corps) return;
          var rect = corps.getBoundingClientRect();
          var min = debutMin + Math.floor(((e.clientY - rect.top) / rect.height) * total / 15) * 15;
          formulaireRdv({ jour: j.date, heure: hhmm(Math.min(min, finMin - 15)) });
        });
      }
      if (d.pause && !j.ferme) {  // on peut quand même y noter quelqu'un : le clic passe à travers
        var pause = el('div', 'ag-pause', 'Pause');
        pause.style.top = (100 * (d.pause[0] - debutMin) / total) + '%';
        pause.style.height = (100 * (d.pause[1] - d.pause[0]) / total) + '%';
        corps.appendChild(pause);
      }
      rangerCote(d.rendez_vous.filter(function (r) { return r.jour === j.date; })).forEach(function (x) {
        var r = x.r, large = 100 / x.voies;
        var b = el('button', 'ag-rdv ' + r.etat + (r.duree < 60 ? ' court' : '') + (r.par_sms ? ' par-sms' : ''));
        b.type = 'button';
        b.style.top = (100 * (x.deb - debutMin) / total) + '%';
        b.style.height = 'calc(' + (100 * Math.max(r.duree, 30) / total) + '% - 4px)';
        b.style.left = 'calc(' + (large * x.voie) + '% + 4px)';
        b.style.width = 'calc(' + large + '% - ' + (x.voies > 1 ? 6 : 8) + 'px)';
        b.append(el('b', '', r.client.prenom + (r.client.nom ? ' ' + r.client.nom.charAt(0) + '.' : '')),
          el('span', '', hFr(r.heure) + (r.etat === 'venu' ? ' · venu' : r.etat === 'absent' ? ' · pas venu' : r.etat === 'a_verifier' ? ' · venu ?' :
            r.par_sms ? ' · pris par SMS' : r.prestation ? ' · ' + r.prestation : '')));
        b.title = hFr(r.heure) + ' · ' + dureeFr(r.duree);
        b.addEventListener('click', function (e) { e.stopPropagation(); detailRdv(r); });
        corps.appendChild(b);
      });
      col.appendChild(corps);
      grille.appendChild(col);
    });
  }

  document.getElementById('ag-avant').addEventListener('click', function () {
    chargerAgenda(msPlus(AG.lundi, -7));
  });
  document.getElementById('ag-apres').addEventListener('click', function () {
    chargerAgenda(msPlus(AG.lundi, 7));
  });
  document.getElementById('ag-auj').addEventListener('click', function () { AG.jour = AG.d.aujourdhui; chargerAgenda(AG.d.aujourdhui); });
  document.getElementById('ag-nouveau').addEventListener('click', function () { formulaireRdv({}); });

  var agPop = document.getElementById('ag-pop');
  function fermerAgPop() { agPop.hidden = true; agPop.textContent = ''; }
  agPop.addEventListener('click', function (e) { if (e.target === agPop) fermerAgPop(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !agPop.hidden) fermerAgPop(); });

  function boite(titre) {
    agPop.textContent = '';
    var carte = el('div', 'ag-carte');
    var tete = el('div', 'ag-carte-tete');
    var x = el('button', 'cs-mini', 'Fermer');
    x.type = 'button';
    x.addEventListener('click', fermerAgPop);
    tete.append(el('h3', '', titre), x);
    carte.appendChild(tete);
    agPop.appendChild(carte);
    agPop.hidden = false;
    return carte;
  }

  function choix(nom, options, valeur) {
    var s = el('select', 'input');
    s.name = nom;
    options.forEach(function (o) {
      var opt = el('option', '', o[1]);
      opt.value = String(o[0]);
      if (String(o[0]) === String(valeur)) opt.selected = true;
      s.appendChild(opt);
    });
    return s;
  }
  function champAg(libelle, controle) {
    var l = el('label', 'champ');
    l.append(el('span', '', libelle), controle);
    return l;
  }

  // Nouveau rendez-vous, ou déplacement d'un rendez-vous existant (rdv).
  function formulaireRdv(pre, rdv) {
    var d = AG.d;
    var carte = boite(rdv ? 'Déplacer le rendez-vous de ' + rdv.client.prenom : 'Nouveau rendez-vous');
    var erreur = el('p', 'erreur');
    var choisi = null;

    if (!rdv) {
      // Le client : on cherche par prénom ou numéro, ou on en crée un.
      var zoneClient = el('div', 'ag-client');
      var cherche = el('input', 'input');
      cherche.placeholder = 'Prénom ou numéro du client';
      cherche.autocomplete = 'off';
      var resultats = el('div', 'ag-res');
      var nouveau = el('div', 'ag-nouv');
      nouveau.hidden = true;
      var prenom = el('input', 'input'); prenom.placeholder = 'Prénom'; prenom.maxLength = 40;
      var tel = el('input', 'input'); tel.placeholder = '06 12 34 56 78'; tel.inputMode = 'tel'; tel.maxLength = 30;
      nouveau.append(prenom, tel);
      var minuterie = null;
      cherche.addEventListener('input', function () {
        choisi = null;
        clearTimeout(minuterie);
        var q = cherche.value.trim();
        if (q.length < 2) { resultats.textContent = ''; return; }
        minuterie = setTimeout(async function () {
          try {
            var r = await Fidia.api('/api/clients/recherche?q=' + encodeURIComponent(q));
            resultats.textContent = '';
            r.clients.slice(0, 5).forEach(function (c) {
              var b = el('button', 'ag-res-l');
              b.type = 'button';
              b.append(el('b', '', c.prenom + (c.nom ? ' ' + c.nom : '')), el('span', '', c.telephone));
              b.addEventListener('click', function () {
                choisi = c;
                cherche.value = c.prenom + (c.nom ? ' ' + c.nom : '') + ' · ' + c.telephone;
                resultats.textContent = '';
              });
              resultats.appendChild(b);
            });
            var plus = el('button', 'ag-res-l ag-res-nouv', 'Nouveau client');
            plus.type = 'button';
            plus.addEventListener('click', function () {
              nouveau.hidden = false; cherche.hidden = true; resultats.textContent = '';
              if (/\d/.test(q)) tel.value = q; else prenom.value = q;
              (prenom.value ? tel : prenom).focus();
            });
            resultats.appendChild(plus);
          } catch (err) { if (!sortirSiDeconnecte(err)) erreur.textContent = err.message; }
        }, 200);
      });
      zoneClient.append(el('span', 'ag-lab', 'Client'), cherche, resultats, nouveau);
      carte.appendChild(zoneClient);
      setTimeout(function () { cherche.focus(); }, 30);
    }

    // N'importe quel jour, pas seulement ceux de la semaine affichée.
    var ici = new Date(), minutesIci = ici.getHours() * 60 + ici.getMinutes();
    var ouverts = d.jours.filter(function (j) { return !j.ferme && (j.date > d.aujourdhui || (j.aujourdhui && minutesIci < d.fermeture * 60 - 15)); });
    var vuTel = window.matchMedia('(max-width: 900px)').matches && ouverts.find(function (j) { return j.date === AG.jour; });
    var jourDefaut = (rdv && rdv.jour) || pre.jour || (vuTel || ouverts[0] || { date: msPlus(AG.lundi, 7) }).date;
    var selJour = el('input', 'input');
    selJour.type = 'date'; selJour.required = true; selJour.value = jourDefaut;
    // Aujourd'hui : on propose le prochain quart d'heure, pas une heure déjà passée.
    var heureDefaut = jourDefaut === d.aujourdhui ? Math.max(d.ouverture * 60, Math.min(d.fermeture * 60 - 15, Math.ceil(minutesIci / 15) * 15)) : d.ouverture * 60;
    var heuresOpt = [];
    for (var m = d.ouverture * 60; m < d.fermeture * 60; m += 15) heuresOpt.push([hhmm(m), hFr(hhmm(m))]);
    if (rdv && !heuresOpt.some(function (h) { return h[0] === rdv.heure; })) heuresOpt.unshift([rdv.heure, hFr(rdv.heure)]);
    var durees = [15, 30, 45, 60, 75, 90, 120, 150, 180, 240].map(function (x) { return [x, dureeFr(x)]; });
    if (rdv && !durees.some(function (x) { return x[0] === rdv.duree; })) durees.push([rdv.duree, dureeFr(rdv.duree)]);
    var selHeure = choix('heure', heuresOpt, (rdv && rdv.heure) || pre.heure || hhmm(heureDefaut));
    var selDuree = choix('duree', durees, (rdv && rdv.duree) || 60);
    var selPresta = choix('prestation', [['', 'Aucune']].concat(d.prestations.map(function (p) { return [p.id, p.nom]; })),
      rdv ? (rdv.prestation_id || '') : '');
    // La durée de cette prestation, comme la dernière fois. Fidia s'en sert aussi pour proposer des heures.
    selPresta.addEventListener('change', function () {
      var p = d.prestations.find(function (x) { return String(x.id) === selPresta.value; });
      if (p && p.duree && Array.prototype.some.call(selDuree.options, function (o) { return o.value === String(p.duree); })) selDuree.value = String(p.duree);
    });
    var grille = el('div', 'ag-champs');
    grille.append(champAg('Jour', selJour), champAg('Heure', selHeure), champAg('Durée', selDuree), champAg('Prestation', selPresta));
    carte.append(grille, erreur);

    var ok = el('button', 'bouton teal', rdv ? 'Déplacer' : 'Ajouter le rendez-vous');
    ok.type = 'button';
    ok.addEventListener('click', async function () {
      erreur.textContent = '';
      if (!selJour.value) { erreur.textContent = 'Choisissez un jour.'; return; }
      var corps = { jour: selJour.value, heure: selHeure.value, duree: Number(selDuree.value),
        prestation_id: selPresta.value ? Number(selPresta.value) : null };
      if (!rdv) {
        if (choisi) corps.client_id = choisi.id;
        else if (!nouveau.hidden && prenom.value.trim() && tel.value.trim()) corps.nouveau = { prenom: prenom.value.trim(), telephone: tel.value.trim() };
        else { erreur.textContent = 'Choisissez un client dans la liste, ou « Nouveau client ».'; return; }
      }
      ok.disabled = true;
      try {
        await Fidia.api('/api/agenda' + (rdv ? '/' + rdv.id : ''), { method: rdv ? 'PUT' : 'POST', body: corps });
        fermerAgPop();
        Fidia.toast(rdv ? 'Rendez-vous déplacé' : 'Rendez-vous ajouté');
        AG.jour = corps.jour;
        chargerAgenda(corps.jour);  // on montre la semaine où il est rangé
      } catch (err) {
        ok.disabled = false;
        if (!sortirSiDeconnecte(err)) erreur.textContent = err.message;
      }
    });
    carte.appendChild(ok);
  }

  function detailRdv(r) {
    var carte = boite(r.client.prenom + (r.client.nom ? ' ' + r.client.nom : ''));
    carte.appendChild(el('p', 'ag-tel', r.client.telephone));
    var kv = el('div', 'ag-kv');
    [['Rendez-vous', AG_JOURS[(dateDe(r.jour).getDay() + 6) % 7] + ' ' + dateCourteFr(r.jour) + ' · ' + hFr(r.heure)],
     ['Durée', dureeFr(r.duree)], ['Prestation', r.prestation || '—'],
     ['État', r.etat === 'venu' ? 'Venu' : r.etat === 'absent' ? 'Pas venu' : r.etat === 'a_verifier' ? 'À vérifier' : 'À venir']].forEach(function (x) {
      var c = el('div');
      c.append(el('small', '', x[0]), el('b', '', x[1]));
      kv.appendChild(c);
    });
    carte.appendChild(kv);
    var note = el('p', 'ag-note');
    note.textContent = r.etat === 'venu' ? 'Sa visite et son tampon sont comptés.'
      : r.etat === 'absent' ? 'Pas de visite ni de tampon.'
      : r.etat === 'a_verifier' ? 'L\u2019heure est passée. Est-il venu ? « Venu » compte sa visite et son tampon.'
      : r.par_sms ? 'Pris par SMS, confirmé par Fidia. Si vous le déplacez ou l\u2019annulez, prévenez votre client : Fidia ne le fait pas.'
      : 'Tant que ce rendez-vous est à venir, Fidia ne le relance pas.';
    carte.appendChild(note);
    var erreur = el('p', 'erreur');
    carte.appendChild(erreur);
    var actions = el('div', 'ag-btns');
    if (r.etat !== 'venu') {
      if (r.jour <= AG.d.aujourdhui) {
        var venu = el('button', 'bouton teal', 'Venu');
        venu.type = 'button';
        venu.addEventListener('click', async function () {
          venu.disabled = true;
          try {
            await Fidia.api('/api/agenda/' + r.id + '/venu', { method: 'POST' });
            fermerAgPop(); Fidia.toast('Visite et tampon comptés'); chargerAgenda();
          } catch (err) { venu.disabled = false; if (!sortirSiDeconnecte(err)) erreur.textContent = err.message; }
        });
        actions.appendChild(venu);
      }
      if (r.etat === 'a_verifier') {
        var pasVenu = el('button', 'cs-mini', 'Pas venu');
        pasVenu.type = 'button';
        pasVenu.addEventListener('click', async function () {
          pasVenu.disabled = true;
          try {
            await Fidia.api('/api/agenda/' + r.id + '/absent', { method: 'POST' });
            fermerAgPop(); Fidia.toast('Noté : pas venu'); chargerAgenda();
          } catch (err) { pasVenu.disabled = false; if (!sortirSiDeconnecte(err)) erreur.textContent = err.message; }
        });
        actions.appendChild(pasVenu);
      }
      var deplacer = el('button', 'cs-mini', 'Déplacer');
      deplacer.type = 'button';
      deplacer.addEventListener('click', function () { formulaireRdv({}, r); });
      var annuler = el('button', 'cs-mini', 'Annuler le rendez-vous');
      annuler.type = 'button';
      var sur = false;
      annuler.addEventListener('click', async function () {
        if (!sur) { sur = true; annuler.textContent = 'Confirmer l\u2019annulation'; annuler.classList.add('danger'); return; }
        try {
          await Fidia.api('/api/agenda/' + r.id, { method: 'DELETE' });
          fermerAgPop(); Fidia.toast('Rendez-vous annulé'); chargerAgenda();
        } catch (err) { if (!sortirSiDeconnecte(err)) erreur.textContent = err.message; }
      });
      actions.append(deplacer, annuler);
    }
    carte.appendChild(actions);
  }

  // ---------- Messages : les SMS de la semaine ----------
  // Une colonne par jour, du lundi au samedi. Les jours passés montrent ce qui est parti,
  // aujourd'hui et les jours suivants ce qui est prévu. On agrandit un jour en cliquant sur son titre.

  var MS = { debut: null, vue: null, grand: -1, choisi: null, page: 0, jour: -1, ouvert: false, mode: 'semaine' };
  var MS_PETIT = window.matchMedia('(max-width: 1100px)');
  var MS_JOURS = ['Lun.', 'Mar.', 'Mer.', 'Jeu.', 'Ven.', 'Sam.'];
  var MS_JOURS_LONGS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi'];
  var MS_MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  var MS_MOIS_LONGS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];

  function msDate(iso) { var p = iso.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function msIso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function msPlus(iso, jours) { var d = msDate(iso); d.setDate(d.getDate() + jours); return msIso(d); }
  function msDuAu(iso) {
    var a = msDate(iso), b = msDate(msPlus(iso, 5));
    var annee = b.getFullYear() !== new Date().getFullYear() ? ' ' + b.getFullYear() : '';
    return 'du ' + a.getDate() + (a.getMonth() !== b.getMonth() ? ' ' + MS_MOIS[a.getMonth()] : '') +
      ' au ' + b.getDate() + ' ' + MS_MOIS[b.getMonth()] + annee;
  }

  function chargerMessages(debut) {
    if (debut === undefined && MS.mode === 'reponses') return chargerReponses();
    if (debut !== undefined) { MS.debut = debut; MS.grand = -1; MS.choisi = null; MS.page = 0; MS.jour = -1; MS.ouvert = false; }
    var chemin = '/api/sms/semaine' + (MS.debut ? '?debut=' + MS.debut : '');
    return Fidia.api(chemin).then(function (v) {
      MS.vue = v;
      MS.debut = v.debut;
      dessinerMessages();
    }).catch(function (err) {
      if (sortirSiDeconnecte(err)) return;
      Fidia.toast(err.message);
    });
  }

  function remplirSemaines(v) {
    var select = document.getElementById('ms-semaine');
    select.textContent = '';
    var groupe = null, moisCourant = -1;
    for (var d = v.depuis; d <= v.jusqu_a; d = msPlus(d, 7)) {
      var date = msDate(d);
      if (date.getMonth() !== moisCourant) {
        moisCourant = date.getMonth();
        groupe = el('optgroup');
        groupe.label = MS_MOIS_LONGS[moisCourant] + ' ' + date.getFullYear();
        select.appendChild(groupe);
      }
      var option = el('option', '', d === v.cette_semaine ? 'Cette semaine' : msDuAu(d));
      option.value = d;
      groupe.appendChild(option);
    }
    select.value = v.debut;
  }

  function dessinerMessages() {
    var v = MS.vue;
    var ici = v.debut === v.cette_semaine ? 'cette semaine.' :
      v.debut === msPlus(v.cette_semaine, -7) ? 'semaine dernière.' :
      v.debut === msPlus(v.cette_semaine, 7) ? 'semaine prochaine.' : msDuAu(v.debut) + '.';
    var h1 = document.getElementById('ms-h1');
    h1.textContent = 'Vos SMS, ';
    h1.appendChild(el('em', '', ici));

    var total = document.getElementById('ms-total');
    total.textContent = '';
    var nb = v.jours.reduce(function (n, j) { return n + j.sms.length; }, 0);
    var futur = v.debut > v.cette_semaine;
    var phrase = nb === 0
      ? (futur ? "Rien de prévu : Fidia ne prévoit que la prochaine relance de chaque client."
               : (v.debut < v.cette_semaine ? 'Aucun SMS cette semaine-là.' : 'Aucun SMS cette semaine pour l\'instant.'))
      : (futur ? 'Prévus à ce jour. Si un client revient avant, sa relance se décale.' : '');
    if (v.mode === 'simulation') {
      var test = el('span', 'ms-test');
      test.append(el('i'), phrase ? 'Mode test. ' + phrase : 'Mode test : aucun SMS ne part vraiment pour l\'instant.');
      total.appendChild(test);
    } else {
      total.textContent = phrase;
    }

    document.getElementById('ms-compte').textContent = v.utilises + ' sur ' + v.quota + ' SMS';
    document.getElementById('ms-barre').style.width = Math.min(100, v.utilises / v.quota * 100) + '%';
    var heure = document.getElementById('ms-heure');
    if (!heure.options.length) {
      for (var h = 8; h <= 19; h++) { var o = el('option', '', h + ' h'); o.value = h; heure.appendChild(o); }
    }
    heure.value = v.heure;
    remplirSemaines(v);
    document.getElementById('ms-avant').disabled = v.debut <= v.depuis;
    document.getElementById('ms-apres').disabled = v.debut >= v.jusqu_a;

    if (!MS.choisi) {
      var depart = v.jours.findIndex(function (j) { return j.moment === 'aujourdhui' && j.sms.length; });
      if (depart < 0) depart = v.jours.findIndex(function (j) { return j.sms.length; });
      MS.choisi = depart < 0 ? null : [depart, 0];
    }
    dessinerSemaine();
  }

  function msPuce(x, d, i, grand) {
    var b = el('button', 'cs-puce' + (x.statut === 'quota' || x.statut === 'echec' ? ' q' : ''));
    b.type = 'button';
    if (MS.choisi && MS.choisi[0] === d && MS.choisi[1] === i) b.classList.add('on');
    var txt = el('span', 'txt');
    txt.append(el('b', '', x.prenom), el('small', '', x.statut === 'quota' ? 'Bloqué' : x.statut === 'echec' ? 'Pas parti' :
      { accueil: 'Accueil', confirme: 'Rendez-vous noté', creneaux: 'Autres heures', rappel: 'À rappeler' }[x.sorte] || x.prestation || 'Relance'));
    b.append(txt);
    if (grand) b.appendChild(el('small', 'ms-etat', hFr(x.heure)));
    b.addEventListener('click', function () { MS.choisi = [d, i]; MS.ouvert = MS_PETIT.matches; dessinerSemaine(); });
    return b;
  }

  function dessinerSemaine() {
    var v = MS.vue;
    var grille = document.getElementById('ms-grille');
    grille.textContent = '';
    grille.classList.toggle('petit', MS_PETIT.matches);
    if (MS_PETIT.matches) { dessinerUnJour(grille); return; }
    grille.style.gridTemplateColumns = v.jours.map(function (_, d) {
      return MS.grand < 0 ? 'minmax(0,1fr)' : d === MS.grand ? 'minmax(0,5fr)' : 'minmax(0,.55fr)';
    }).join(' ') + (MS.grand < 0 ? ' minmax(260px,1.45fr)' : ' minmax(280px,1.7fr)');

    v.jours.forEach(function (j, d) {
      var grand = d === MS.grand, petit = MS.grand >= 0 && !grand;
      var col = el('section', 'cs-col ' + (j.moment === 'passe' ? 'passe' : j.moment === 'aujourdhui' ? 'sombre' : 'futur') +
        (grand ? ' grande' : '') + (petit ? ' mini' : ''));
      var date = msDate(j.date);
      var h2 = el('h2');
      var titre = el('button', 'cs-titre', grand ? MS_JOURS_LONGS[d] + ' ' + date.getDate() + ' ' + MS_MOIS_LONGS[date.getMonth()] : MS_JOURS[d] + ' ' + date.getDate());
      titre.type = 'button';
      titre.appendChild(el('em', '', grand ? 'Réduire' : 'Agrandir'));
      titre.addEventListener('click', function (e) {
        e.stopPropagation();
        MS.grand = grand ? -1 : d;
        MS.page = 0;
        dessinerSemaine();
      });
      h2.append(titre, el('span', '', String(j.sms.length)));
      col.appendChild(h2);
      if (petit) {
        col.addEventListener('click', function () { MS.grand = d; MS.page = 0; dessinerSemaine(); });
        grille.appendChild(col);
        return;
      }
      var sous = sousTitreJour(j);
      col.appendChild(el('p', 'cs-sous', j.sms.length ? sous : j.ferie ? j.ferie + ', rien ne part' : 'Rien'));
      var puces = el('div', 'cs-puces' + (grand ? ' ms-3col' : ''));
      j.sms.forEach(function (x, i) { puces.appendChild(msPuce(x, d, i, grand)); });
      col.appendChild(puces);
      col.appendChild(el('p', 'ms-reste'));
      if (grand) col.appendChild(el('div', 'cs-pied'));
      grille.appendChild(col);
    });
    grille.appendChild(msApercu());
    requestAnimationFrame(ajusterSemaine);
  }

  // Petit écran (tablette, téléphone) : un jour à la fois, choisi dans une barre ; le SMS s'ouvre par-dessus.
  function dessinerUnJour(grille) {
    var v = MS.vue;
    grille.style.gridTemplateColumns = '';
    if (MS.jour < 0) {
      MS.jour = v.jours.findIndex(function (j) { return j.moment === 'aujourdhui'; });
      if (MS.jour < 0) MS.jour = Math.max(0, v.jours.findIndex(function (j) { return j.sms.length; }));
    }
    var barre = el('div', 'ms-jours');
    v.jours.forEach(function (j, d) {
      var b = el('button', (d === MS.jour ? 'on' : '') + (j.moment === 'aujourdhui' ? ' auj' : ''));
      b.type = 'button';
      b.setAttribute('aria-pressed', d === MS.jour ? 'true' : 'false');
      b.append(el('span', '', MS_JOURS[d] + ' ' + msDate(j.date).getDate()), el('b', '', String(j.sms.length)));
      b.addEventListener('click', function () { MS.jour = d; dessinerSemaine(); });
      barre.appendChild(b);
    });
    grille.appendChild(barre);

    var d = MS.jour, j = v.jours[d], date = msDate(j.date);
    var col = el('section', 'cs-col ' + (j.moment === 'passe' ? 'passe' : j.moment === 'aujourdhui' ? 'sombre' : 'futur'));
    var h2 = el('h2', '', MS_JOURS_LONGS[d] + ' ' + date.getDate() + ' ' + MS_MOIS_LONGS[date.getMonth()]);
    h2.appendChild(el('span', '', String(j.sms.length)));
    col.appendChild(h2);
    col.appendChild(el('p', 'cs-sous', j.sms.length ? sousTitreJour(j) : j.ferie ? j.ferie + ' : rien ne part les jours fériés.' : 'Aucun SMS ce jour-là.'));
    var puces = el('div', 'cs-puces ms-3col');
    j.sms.forEach(function (x, i) { puces.appendChild(msPuce(x, d, i, true)); });
    col.appendChild(puces);
    grille.appendChild(col);

    if (MS.ouvert && MS.choisi) {
      var fond = el('div', 'ms-feuille');
      var feuille = msApercu();
      var fermer = el('button', 'pilule', 'Fermer');
      fermer.type = 'button';
      var fermerFeuille = function () { MS.ouvert = false; dessinerSemaine(); };
      fermer.addEventListener('click', fermerFeuille);
      fond.addEventListener('click', function (e) { if (e.target === fond) fermerFeuille(); });
      feuille.querySelector('h2').appendChild(fermer);
      fond.appendChild(feuille);
      grille.appendChild(fond);
    }
  }

  function sousTitreJour(j) {
    var suivant = j.sms.filter(function (x) { return x.statut === 'prevu'; })[0];
    var h = suivant ? ' à ' + hFr(suivant.heure) : ' à venir';
    if (j.moment === 'passe') return j.partis + (j.partis > 1 ? ' partis' : ' parti');
    if (j.moment === 'aujourdhui') return j.partis ? j.partis + (j.partis > 1 ? ' partis' : ' parti') + (j.prevus ? ', ' + j.prevus + h : '') : j.prevus + h;
    return j.prevus + (j.prevus > 1 ? ' prévus' : ' prévu');
  }

  // Ne montre que ce qui tient : « et 4 autres » dans une colonne, des pages dans un jour agrandi.
  function ajusterSemaine() {
    if (MS_PETIT.matches) return;
    document.querySelectorAll('#ms-grille .cs-col:not(.mini)').forEach(function (col) {
      var puces = col.querySelector('.cs-puces');
      if (!puces) return;
      var liste = Array.prototype.slice.call(puces.children);
      liste.forEach(function (p) { p.hidden = false; });
      var bas = puces.getBoundingClientRect().bottom;
      var tient = liste.filter(function (p) { return p.getBoundingClientRect().bottom <= bas + 1; }).length;
      var reste = col.querySelector('.ms-reste');
      var pied = col.querySelector('.cs-pied');
      if (!pied) {
        if (tient < liste.length) {
          tient = Math.max(0, tient - 1);  // place pour « et N autres »
          liste.forEach(function (p, i) { p.hidden = i >= tient; });
          reste.textContent = 'et ' + (liste.length - tient) + ' autres';
        } else reste.textContent = '';
        return;
      }
      reste.remove();
      var parPage = Math.max(3, tient);
      var pages = Math.max(1, Math.ceil(liste.length / parPage));
      MS.page = Math.min(MS.page, pages - 1);
      liste.forEach(function (p, i) { p.hidden = i < MS.page * parPage || i >= (MS.page + 1) * parPage; });
      pied.textContent = '';
      if (pages < 2) return;
      var avant = el('button', '', 'Précédents');
      var apres = el('button', '', 'Suivants');
      avant.disabled = MS.page === 0;
      apres.disabled = MS.page >= pages - 1;
      avant.addEventListener('click', function () { MS.page--; ajusterSemaine(); });
      apres.addEventListener('click', function () { MS.page++; ajusterSemaine(); });
      pied.append(avant, el('span', '', (MS.page + 1) + ' / ' + pages), apres);
    });
  }

  function msApercu() {
    var col = el('section', 'cs-col ms-apercu');
    col.appendChild(el('h2', '', 'Le SMS'));
    var x = MS.choisi && MS.vue.jours[MS.choisi[0]] && MS.vue.jours[MS.choisi[0]].sms[MS.choisi[1]];
    var tel = el('div', 'cs-tel');
    var haut = el('div', 'cs-tel-haut');
    var rond = el('span', 'cs-tel-rond');
    rond.innerHTML = '<svg aria-hidden="true"><use href="#logo"/></svg>';
    haut.append(rond, el('span', 'cs-tel-nom', x && /\/[cr]\//.test(x.texte) ? 'FIDIA' : 'Numéro à 5 chiffres'));
    var fil = el('div', 'cs-tel-fil');
    tel.append(haut, fil);
    col.appendChild(tel);
    if (!x) {
      fil.appendChild(el('p', 'cs-tel-vide', 'Cliquez sur un client pour voir son SMS.'));
      return col;
    }
    var date = msDate(MS.vue.jours[MS.choisi[0]].date);
    var quand = el('div', 'cs-tel-heure');
    quand.appendChild(el('b', '', MS_JOURS[MS.choisi[0]] + ' ' + date.getDate() + ' ' + MS_MOIS[date.getMonth()] + ' à ' + hFr(x.heure)));
    fil.append(quand, el('div', 'cs-bulle', x.texte));
    var detail = el('div', 'ms-detail');
    var infos = [['À', x.prenom + ' · ' + x.telephone], ['Taille', x.morceaux + ' SMS'], ['État', x.etat]];
    if (x.statut === 'prevu' && /\nA = /.test(x.texte)) infos.push(['Heures', 'choisies à l\u2019envoi']);
    if (x.statut === 'prevu' && /\/r\//.test(x.texte)) infos.push(['Lien', 'créé à l\u2019envoi']);
    infos.forEach(function (l) {
      var ligne = el('div');
      ligne.append(el('span', '', l[0]), el('b', '', l[1]));
      detail.appendChild(ligne);
    });
    col.appendChild(detail);
    if (x.page && x.client_id) {
      var voir = el('a', 'pilule contour-clair ms-page', 'Voir la page du client');
      voir.href = x.page; voir.target = '_blank'; voir.rel = 'noopener';
      col.appendChild(voir);
    }
    return col;
  }

  document.getElementById('ms-avant').addEventListener('click', function () { chargerMessages(msPlus(MS.debut, -7)); });
  document.getElementById('ms-apres').addEventListener('click', function () { chargerMessages(msPlus(MS.debut, 7)); });
  document.getElementById('ms-semaine').addEventListener('change', function (e) { chargerMessages(e.target.value); });
  document.getElementById('ms-heure').addEventListener('change', function (e) {
    Fidia.api('/api/sms/reglages', { method: 'PUT', body: { heure: +e.target.value } }).then(function () {
      Fidia.toast('Les SMS partiront à partir de ' + e.target.value + ' h.');
      chargerMessages();
    }).catch(function (err) { Fidia.toast(err.message); });
  });
  window.addEventListener('resize', function () {
    if (MS.vue && !document.getElementById('vue-messages').hidden) ajusterSemaine();
  });
  MS_PETIT.addEventListener('change', function () {
    MS.ouvert = false;
    if (MS.vue && !document.getElementById('vue-messages').hidden) dessinerSemaine();
  });

  // ---------- Messages : les réponses des clients ----------
  // « À traiter » (les OUI d'abord, puis les autres messages), « Traités », « STOP ».
  // À droite, la conversation : le SMS envoyé, la réponse, « Appeler » et « C'est fait ».

  var RP = { vue: null, choisi: null, grand: -1, pages: [0, 0, 0], col: 0, ouvert: false, q: '', minuteur: null };
  var RP_COLS = [
    { cle: 'traiter', titre: 'À traiter', sous: "Les OUI d'abord, puis les autres messages", classe: 'sombre' },
    { cle: 'traites', titre: 'Traités', sous: 'Les 30 derniers jours', classe: '' },
    { cle: 'stop', titre: 'STOP', sous: 'Les 30 derniers jours', classe: 'futur' },
  ];

  function majPastille(n) {
    [document.getElementById('tab-messages-n'), document.getElementById('ms-voir-n')].forEach(function (b) {
      b.hidden = !n;
      b.textContent = n ? String(n) : '';
    });
  }

  function chargerPastille() {
    return Fidia.api('/api/reponses/compte').then(function (r) { majPastille(r.a_traiter); }).catch(function () {});
  }

  function basculerMessages(mode) {
    MS.mode = mode;
    var reponses = mode === 'reponses';
    document.getElementById('ms-voir-semaine').classList.toggle('on', !reponses);
    document.getElementById('ms-voir-reponses').classList.toggle('on', reponses);
    document.querySelectorAll('#vue-messages .ms-sem').forEach(function (x) { x.hidden = reponses; });
    document.getElementById('ms-grille').hidden = reponses;
    document.getElementById('rp-cols').hidden = !reponses;
    document.getElementById('rp-cherche').hidden = !reponses;
    if (reponses) chargerReponses(); else chargerMessages(MS.debut || undefined);
  }

  function chargerReponses() {
    return Fidia.api('/api/reponses' + (RP.q ? '?q=' + encodeURIComponent(RP.q) : '')).then(function (v) {
      RP.vue = v;
      majPastille(v.a_traiter);
      var tous = v.traiter.concat(v.traites, v.stop);
      if (!tous.some(function (r) { return r.id === RP.choisi; })) RP.choisi = tous.length ? tous[0].id : null;
      dessinerReponses();
    }).catch(function (err) {
      if (sortirSiDeconnecte(err)) return;
      Fidia.toast(err.message);
    });
  }

  function quandRp(iso) {
    var d = new Date(iso), maintenant = new Date();
    var minutes = Math.round((maintenant - d) / 60000);
    var jour = function (x) { return new Date(x.getFullYear(), x.getMonth(), x.getDate()); };
    var jours = Math.round((jour(maintenant) - jour(d)) / 86400000);
    if (jours === 0 && minutes < 60) return minutes <= 1 ? "à l'instant" : 'il y a ' + minutes + ' min';
    if (jours === 0) return 'il y a ' + Math.round(minutes / 60) + ' h';
    if (jours === 1) return 'hier';
    if (jours < 7) return ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'][d.getDay()];
    return d.getDate() + ' ' + MS_MOIS[d.getMonth()] + (d.getFullYear() !== maintenant.getFullYear() ? ' ' + d.getFullYear() : '');
  }

  function dessinerReponses() {
    var v = RP.vue;
    var h1 = document.getElementById('ms-h1');
    h1.textContent = RP.q ? 'Recherche : ' : 'Ils ont ';
    h1.appendChild(el('em', '', RP.q ? '« ' + RP.q + ' »' : 'répondu.'));
    var total = document.getElementById('ms-total');
    total.textContent = '';
    var rien = !v.traiter.length && !v.traites.length && !v.stop.length;
    var phrase = rien ? (RP.q ? 'Aucune réponse pour cette recherche.' : 'Personne n\'a encore répondu. Les réponses aux SMS arriveront ici.') : '';
    if (v.mode === 'simulation') {
      var test = el('span', 'ms-test');
      test.append(el('i'), 'Mode test : les réponses sont simulées.' + (phrase ? ' ' + phrase : ''));
      total.appendChild(test);
    } else total.textContent = phrase;

    var cont = document.getElementById('rp-cols');
    cont.textContent = '';
    var petit = MS_PETIT.matches;
    cont.classList.toggle('petit', petit);
    if (petit) { dessinerReponsesPetit(cont); return; }
    cont.style.gridTemplateColumns = RP_COLS.map(function (_, i) {
      return RP.grand < 0 ? ['minmax(0,1.2fr)', 'minmax(0,1fr)', 'minmax(0,.8fr)'][i] : i === RP.grand ? 'minmax(0,4fr)' : 'minmax(0,.45fr)';
    }).join(' ') + ' minmax(300px,1.35fr)';
    RP_COLS.forEach(function (c, i) {
      var liste = v[c.cle];
      var grand = i === RP.grand, mini = RP.grand >= 0 && !grand;
      var sec = el('section', 'cs-col ' + c.classe + (grand ? ' grande' : '') + (mini ? ' mini' : ''));
      var h2 = el('h2');
      var titre = el('button', 'cs-titre', c.titre);
      titre.type = 'button';
      titre.appendChild(el('em', '', grand ? 'Réduire' : 'Agrandir'));
      titre.addEventListener('click', function (e) {
        e.stopPropagation();
        RP.grand = grand ? -1 : i;
        dessinerReponses();
      });
      h2.append(titre, el('span', '', String(v.comptes[c.cle])));
      sec.appendChild(h2);
      if (mini) {
        sec.addEventListener('click', function () { RP.grand = i; dessinerReponses(); });
        cont.appendChild(sec);
        return;
      }
      sec.appendChild(el('p', 'cs-sous', RP.q ? (liste.length ? 'Tout l\'historique' : 'Rien') : (liste.length ? c.sous : (c.cle === 'traiter' ? 'Rien à traiter.' : 'Rien'))));
      var zone = el('div', 'rp-liste' + (grand ? ' grille' : ''));
      liste.forEach(function (r) { zone.appendChild(puceReponse(r)); });
      sec.append(zone, el('div', 'cs-pied'));
      cont.appendChild(sec);
      setTimeout(function () { paginerReponses(sec, i); }, grand || RP.grand < 0 ? 280 : 0);
    });
    cont.appendChild(detailReponse());
  }

  function puceReponse(r) {
    var b = el('button', 'rp-puce' + (r.id === RP.choisi ? ' on' : ''));
    b.type = 'button';
    var l1 = el('span', 'l1');
    l1.append(el('b', '', r.prenom), el('time', '', quandRp(r.recue_le)));
    b.append(l1, el('q', '', r.texte));
    b.addEventListener('click', function () {
      RP.choisi = r.id;
      RP.ouvert = MS_PETIT.matches;
      dessinerReponses();
    });
    return b;
  }

  function paginerReponses(sec, i) {
    if (!sec.isConnected) return;
    var zone = sec.querySelector('.rp-liste');
    var liste = Array.prototype.slice.call(zone.children);
    liste.forEach(function (p) { p.hidden = false; });
    var pied0 = sec.querySelector('.cs-pied');
    pied0.classList.add('reserve'); // la barre des pages garde sa place pendant la mesure
    var bas = zone.getBoundingClientRect().bottom;
    var tient = liste.filter(function (p) { return p.getBoundingClientRect().bottom <= bas + 1; }).length;
    var pied = sec.querySelector('.cs-pied');
    pied.textContent = '';
    if (tient >= liste.length) return;
    tient = Math.max(1, tient);
    var pages = Math.ceil(liste.length / tient);
    RP.pages[i] = Math.min(RP.pages[i], pages - 1);
    liste.forEach(function (p, k) { p.hidden = k < RP.pages[i] * tient || k >= (RP.pages[i] + 1) * tient; });
    var avant = el('button', '', 'Précédents'), apres = el('button', '', 'Suivants');
    avant.type = apres.type = 'button';
    avant.disabled = RP.pages[i] === 0;
    apres.disabled = RP.pages[i] >= pages - 1;
    avant.addEventListener('click', function () { RP.pages[i]--; paginerReponses(sec, i); });
    apres.addEventListener('click', function () { RP.pages[i]++; paginerReponses(sec, i); });
    pied.append(avant, el('span', '', (RP.pages[i] + 1) + ' / ' + pages), apres);
  }

  function reponseChoisie() {
    var v = RP.vue;
    return v.traiter.concat(v.traites, v.stop).filter(function (r) { return r.id === RP.choisi; })[0] || null;
  }

  function detailReponse() {
    var r = reponseChoisie();
    var col = el('section', 'cs-col ms-apercu rp-detail');
    var h2 = el('h2', '', r ? r.prenom + ' · ' + r.telephone : 'La conversation');
    if (r) h2.appendChild(el('span', '', quandRp(r.recue_le)));
    col.appendChild(h2);
    var tel = el('div', 'cs-tel');
    var haut = el('div', 'cs-tel-haut');
    var rond = el('span', 'cs-tel-rond');
    rond.innerHTML = '<svg aria-hidden="true"><use href="#logo"/></svg>';
    haut.append(rond, el('span', 'cs-tel-nom', 'Numéro à 5 chiffres'));
    var fil = el('div', 'cs-tel-fil');
    tel.append(haut, fil);
    col.appendChild(tel);
    if (!r) {
      fil.appendChild(el('p', 'cs-tel-vide', 'Cliquez sur une réponse pour voir la conversation.'));
    } else {
      if (r.sms) {
        var d = new Date(r.sms.le);
        var quand = el('div', 'cs-tel-heure');
        quand.appendChild(el('b', '', ['Dim.', 'Lun.', 'Mar.', 'Mer.', 'Jeu.', 'Ven.', 'Sam.'][d.getDay()] + ' ' + d.getDate() + ' ' + MS_MOIS[d.getMonth()] + ' à ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0')));
        fil.append(quand, el('div', 'cs-bulle', r.sms.texte));
      }
      fil.appendChild(el('div', 'cs-bulle moi', r.texte));
      if (r.suite) fil.appendChild(el('div', 'cs-bulle', r.suite));  // ce que Fidia a répondu tout seul
      // Comme sur un téléphone : on voit d'abord la réponse, en bas de la conversation.
      requestAnimationFrame(function () { fil.scrollTop = fil.scrollHeight; });
      if (r.sorte === 'stop') {
        col.appendChild(el('p', 'rp-note', r.prenom + ' ne recevra plus aucun SMS de ' + commerce.nom + ". C'est automatique, rien à faire."));
      } else {
        var actions = el('div', 'rp-actions');
        var appeler = el('a', 'pilule', 'Appeler');
        appeler.href = 'tel:' + r.telephone.replace(/\s/g, '');
        var fait = el('button', 'pilule contour-clair', r.traitee ? 'Remettre à traiter' : "C'est fait");
        fait.type = 'button';
        fait.addEventListener('click', function () {
          fait.disabled = true;
          Fidia.api('/api/reponses/' + r.id + '/traitee', { method: 'POST', body: { traitee: !r.traitee } }).then(function () {
            RP.ouvert = false;
            return chargerReponses();
          }).catch(function (err) { fait.disabled = false; Fidia.toast(err.message); });
        });
        actions.append(appeler, fait);
        col.appendChild(actions);
        col.appendChild(el('p', 'rp-note', r.issue ? r.issue : r.traitee ? 'Déjà traité. Vous pouvez le remettre dans « À traiter ».' :
          r.sms && r.sms.sorte === 'accueil' ? r.prenom + " répond à votre message d'accueil. Répondez-lui si besoin, puis cliquez sur « C'est fait »." :
          r.sorte === 'oui' ? "Fixez le créneau avec " + r.prenom + ", puis cliquez sur « C'est fait »." :
          "Lisez son message, répondez-lui si besoin, puis cliquez sur « C'est fait »."));
      }
    }
    if (RP.vue.mode === 'simulation') {
      var essai = el('div', 'rp-test');
      essai.appendChild(el('span', '', r ? 'Test, comme si ' + r.prenom + ' répondait :' : 'Test, comme si le dernier client à avoir reçu un SMS répondait :'));
      var lettres = r ? /\nA = /.test(r.suite || (r.sms ? r.sms.texte : '')) : commerce.agenda_actif;
      (lettres ? [['A', 'A'], ['D', 'D'], ['STOP', 'STOP'], ['un message', 'Plutôt le soir ?']] :
        [['OUI', 'OUI'], ['STOP', 'STOP'], ['un message', 'Je peux samedi matin ?']]).forEach(function (x) {
        var b = el('button', '', 'Simuler ' + x[0]);
        b.type = 'button';
        b.addEventListener('click', function () {
          Fidia.api('/api/reponses/simuler', { method: 'POST', body: { texte: x[1], client_id: r ? r.client_id : null } }).then(function (rep) {
            RP.choisi = rep.id;
            RP.q = '';
            document.getElementById('rp-cherche').value = '';
            return chargerReponses();
          }).catch(function (err) { Fidia.toast(err.message); });
        });
        essai.appendChild(b);
      });
      col.appendChild(essai);
    }
    return col;
  }

  // Petit écran : une barre pour choisir la liste, la conversation s'ouvre par-dessus.
  function dessinerReponsesPetit(cont) {
    var v = RP.vue;
    cont.style.gridTemplateColumns = '';
    var barre = el('div', 'ms-jours rp-onglets');
    RP_COLS.forEach(function (c, i) {
      var b = el('button', i === RP.col ? 'on' : '');
      b.type = 'button';
      b.append(el('span', '', c.titre), el('b', '', String(v.comptes[c.cle])));
      b.addEventListener('click', function () { RP.col = i; dessinerReponses(); });
      barre.appendChild(b);
    });
    cont.appendChild(barre);
    var c = RP_COLS[RP.col], liste = v[c.cle];
    var sec = el('section', 'cs-col ' + c.classe);
    sec.appendChild(el('p', 'cs-sous', liste.length ? (RP.q ? 'Tout l\'historique' : c.sous) : 'Rien'));
    var zone = el('div', 'rp-liste grille');
    liste.slice(0, 200).forEach(function (r) { zone.appendChild(puceReponse(r)); });
    sec.appendChild(zone);
    cont.appendChild(sec);
    if (RP.vue.mode === 'simulation' && !liste.length && RP.col === 0) {
      cont.appendChild(detailReponse());
    }
    if (RP.ouvert && reponseChoisie()) {
      var fond = el('div', 'ms-feuille');
      var feuille = detailReponse();
      var fermer = el('button', 'pilule', 'Fermer');
      fermer.type = 'button';
      var fermerFeuille = function () { RP.ouvert = false; dessinerReponses(); };
      fermer.addEventListener('click', fermerFeuille);
      fond.addEventListener('click', function (e) { if (e.target === fond) fermerFeuille(); });
      feuille.querySelector('h2').appendChild(fermer);
      fond.appendChild(feuille);
      cont.appendChild(fond);
    }
  }

  document.getElementById('ms-voir-semaine').addEventListener('click', function () { basculerMessages('semaine'); });
  document.getElementById('ms-voir-reponses').addEventListener('click', function () { basculerMessages('reponses'); });
  document.getElementById('rp-cherche').addEventListener('input', function (e) {
    clearTimeout(RP.minuteur);
    RP.minuteur = setTimeout(function () {
      RP.q = e.target.value.trim();
      RP.pages = [0, 0, 0];
      chargerReponses();
    }, 250);
  });
  window.addEventListener('resize', function () {
    if (MS.mode !== 'reponses' || !RP.vue || document.getElementById('vue-messages').hidden) return;
    clearTimeout(RP.redessin);
    RP.redessin = setTimeout(dessinerReponses, 150);
  });
  MS_PETIT.addEventListener('change', function () { RP.ouvert = false; });
  // La pastille de l'onglet Messages : toutes les 20 secondes, et dès qu'on revient sur la page.
  // S'il y a du nouveau et que l'écran des réponses est ouvert, la liste se met à jour toute seule.
  function guetterReponses() {
    if (document.hidden) return;
    // Un SMS prévu vient de partir : l'écran de la semaine le montre tout seul.
    if (MS.vue && MS.mode !== 'reponses' && !document.getElementById('vue-messages').hidden &&
        Date.now() > new Date(MS.vue.passage).getTime() + 10000 &&
        MS.vue.jours.some(function (j) { return j.moment === 'aujourdhui' && j.prevus; })) chargerMessages();
    Fidia.api('/api/reponses/compte').then(function (r) {
      majPastille(r.a_traiter);
      var ouvertes = MS.mode === 'reponses' && !document.getElementById('vue-messages').hidden;
      if (ouvertes && RP.vue && !RP.q && r.a_traiter !== RP.vue.a_traiter) chargerReponses();
    }).catch(function () {});
  }
  setInterval(guetterReponses, 20000);
  document.addEventListener('visibilitychange', guetterReponses);

  // ---------- Comptoir ----------

  // ---------- Comptoir : le tableau de bord ----------
  // Des blocs de tailles différentes ; un clic sur un bloc l'agrandit pour montrer le détail.

  var TDB = { r: null, periode: 'mois', grand: null, pages: {} };

  function esc(t) {
    return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function euros(n) { return nombreFr(n) + '\u00a0€'; }
  function jourFr(iso) { return dateCourteFr(iso).replace(/\.$/, '.'); }
  function pluriel(n, mot) { return n + ' ' + mot + (n > 1 ? 's' : ''); }

  // Les 3 périodes sont chargées une fois et gardées : changer de période est immédiat.
  TDB.cache = {};
  function chargerPeriode(periode) {
    return Fidia.api('/api/comptoir?periode=' + periode).then(function (r) {
      TDB.cache[periode] = r;
      TDB.charge = TDB.charge || {};
      TDB.charge[periode] = Date.now();
      return r;
    });
  }
  // Les deux autres périodes : chargées l'une après l'autre, quand la page est déjà affichée,
  // pour ne pas ralentir le démarrage.
  function prechargerAutres() {
    if (TDB.prechargement) return;
    TDB.prechargement = true;
    var reste = ['semaine', 'mois', 'annee'].filter(function (p) { return !TDB.cache[p]; });
    (function suivante() {
      var p = reste.shift();
      if (!p) { TDB.prechargement = false; return; }
      chargerPeriode(p).catch(function () {}).then(suivante);
    })();
  }
  // En revenant sur le Comptoir : on affiche tout de suite ce qu'on a, puis on rafraîchit la période affichée.
  function chargerComptoir() {
    var voulue = TDB.periode;
    if (TDB.cache[voulue]) dessinerResultats(TDB.cache[voulue]);
    // Chargé il y a moins de 20 secondes : inutile de redemander.
    if (TDB.cache[voulue] && TDB.charge && Date.now() - TDB.charge[voulue] < 20000) return Promise.resolve();
    var autres = ['semaine', 'mois', 'annee'].filter(function (p) { return p !== voulue; });
    return chargerPeriode(voulue).then(function (r) {
      if (TDB.periode === voulue) dessinerResultats(r);
      autres.forEach(function (p) { delete TDB.cache[p]; });
      setTimeout(prechargerAutres, 800);
    }).catch(function (err) {
      if (sortirSiDeconnecte(err)) return;
      Fidia.toast(err.message);
    });
  }
  function placerCurseur(anime) {
    var seg = document.querySelector('#vue-comptoir .cp-seg');
    if (!seg) return;
    var c = seg.querySelector('.cp-curseur');
    if (!c) { c = el('span', 'cp-curseur'); c.setAttribute('aria-hidden', 'true'); seg.prepend(c); }
    var b = seg.querySelector('button.on');
    if (!b || !b.offsetWidth) return;
    if (!anime) c.style.transition = 'none';
    c.style.left = b.offsetLeft + 'px';
    c.style.width = b.offsetWidth + 'px';
    if (!anime) { c.offsetWidth; c.style.transition = ''; }
  }
  // Sur téléphone, la bande orange s'arrête juste sous le sélecteur de période.
  function caleBande() {
    var o = document.querySelector('.cp-orange');
    var seg = document.querySelector('#vue-comptoir .cp-seg');
    if (!o || !seg) return;
    if (window.innerWidth > 700) { o.style.height = ''; return; }
    var bas = seg.getBoundingClientRect().bottom + window.scrollY;
    if (bas > 0) o.style.height = Math.round(bas + 26) + 'px';
  }
  function choisirPeriode(periode) {
    if (periode === TDB.periode) return;
    TDB.periode = periode;
    TDB.grand = null;
    document.querySelectorAll('#vue-comptoir .seg button').forEach(function (x) {
      x.classList.toggle('on', x.dataset.periode === periode);
      x.setAttribute('aria-pressed', x.dataset.periode === periode ? 'true' : 'false');
    });
    placerCurseur(true);
    var t = document.getElementById('cp-titre');
    if (TDB.cache[periode]) {
      t.classList.add('cp-change');
      setTimeout(function () {
        if (TDB.periode === periode) dessinerResultats(TDB.cache[periode]);
        t.classList.remove('cp-change');
        caleBande();
      }, 140);
    } else {
      t.classList.add('cp-change');
      chargerPeriode(periode).then(function (r) {
        if (TDB.periode === periode) dessinerResultats(r);
      }).catch(function (err) { Fidia.toast(err.message); }).then(function () { t.classList.remove('cp-change'); });
    }
  }

  // Le Comptoir : la bande orange (« 420 € ramenés. ») et 3 cartes : à traiter, la semaine, les SMS du mois.
  function dessinerResultats(r) {
    TDB.r = r;
    document.querySelectorAll('#vue-comptoir .seg button').forEach(function (b) { b.classList.toggle('on', b.dataset.periode === r.periode); });
    requestAnimationFrame(function () { placerCurseur(false); caleBande(); });
    majPastille(r.a_traiter.total);

    var vide = !r.demarrage.visites;
    var totalSem = r.semaine.reduce(function (n, x) { return n + x.prenoms.length; }, 0);
    var t = document.getElementById('cp-titre');
    t.textContent = '';
    var h = new Date().getHours();
    t.appendChild(el('em', '', (h < 18 ? 'Bonjour, ' : 'Bonsoir, ') + commerce.nom + '.'));
    var grand = el('b');
    var petit;
    if (r.gain > 0) {
      grand.append(nombreFr(r.gain) + '\u00a0€ ', el('span', '', 'ramenés.'));
      petit = r.titre_periode.charAt(0).toUpperCase() + r.titre_periode.slice(1) + ' · ' + pluriel(r.revenus, 'client') +
        ' revenu' + (r.revenus > 1 ? 's' : '') + ' après un SMS de Fidia' +
        (r.fois_abonnement >= 1 ? ' · ' + nombreFr(Math.floor(r.fois_abonnement)) + ' fois le prix de l\u2019abonnement' : '');
    } else if (vide) {
      grand.append('Posez votre ', el('span', '', 'affiche.'));
      petit = 'Vos clients la scannent au comptoir. Fidia s\u2019occupe du reste.';
    } else {
      grand.append('Fidia ', el('span', '', 'travaille.'));
      petit = totalSem ? pluriel(totalSem, 'SMS').replace('SMSs', 'SMS') + ' prévu' + (totalSem > 1 ? 's' : '') + ' dans les 7 prochains jours. Les premiers retours arrivent.'
        : 'Chaque client qui scanne votre affiche sera relancé au bon moment.';
    }
    if ((grand.textContent || '').length > 16) grand.classList.add('long');
    t.append(grand, el('small', '', petit));

    var cartes = document.getElementById('cp-cartes');
    cartes.textContent = '';

    // 1. À traiter (ou, pour un commerce qui démarre, la prochaine étape)
    var at = r.a_traiter;
    var c1 = el('section', 'cp-carte cp-traiter');
    if (!at.total && vide) {
      var etape = !r.demarrage.prestations
        ? ['Ajoutez vos prestations', 'Avec leur prix et leur rythme : c\u2019est ce qui décide quand Fidia relance.', 'prestations', 'Mes prestations']
        : ['Posez votre affiche', 'Imprimez-la et posez-la au comptoir : vos clients la scannent en payant.', 'affiche', 'Créer mon affiche'];
      c1.append(el('h2', '', 'Prochaine étape'), el('b', 'cp-n cp-n-texte', etape[0]), el('p', '', etape[1]));
      var go = el('button', 'cp-btn', etape[3]);
      go.type = 'button';
      go.addEventListener('click', function () { ouvrir(etape[2]); });
      c1.appendChild(go);
    } else {
      c1.appendChild(el('h2', '', 'À traiter' + (at.total ? ' · ' + at.total : '')));
      if (at.liste.length) {
        var liste = el('div', 'cp-liste');
        at.liste.slice(0, 3).forEach(function (x) {
          var l = el('div');
          l.append(el('b', '', x.prenom), el('span', '', '« ' + x.texte + ' »'));
          liste.appendChild(l);
        });
        c1.appendChild(liste);
      } else {
        c1.appendChild(el('p', 'cp-calme', 'Rien à traiter, tout est à jour. Les réponses de vos clients arriveront ici.'));
      }
      var rep = el('button', 'cp-btn', at.total ? 'Répondre' : 'Voir les messages');
      rep.type = 'button';
      rep.addEventListener('click', function () { ouvrir('messages'); if (at.total) basculerMessages('reponses'); });
      c1.appendChild(rep);
    }

    // 2. Les 7 prochains jours
    var c2 = el('section', 'cp-carte');
    c2.append(el('h2', '', 'Cette semaine'), el('b', 'cp-n', String(totalSem)),
      el('p', '', totalSem ? 'SMS vont partir pour faire revenir vos clients.' : 'Aucun SMS prévu pour l\u2019instant.'));
    var qui = el('button', 'cp-btn clair', 'Voir qui');
    qui.type = 'button';
    qui.addEventListener('click', function () { ouvrir('clientes'); });
    c2.appendChild(qui);

    // 3. Les SMS du mois
    var q = r.sms;
    var c3 = el('section', 'cp-carte');
    var barre = el('div', 'cp-barre');
    var i = el('i');
    i.style.width = Math.min(100, 100 * q.utilises / Math.max(1, q.quota)) + '%';
    barre.appendChild(i);
    c3.append(el('h2', '', 'SMS du mois'), el('b', 'cp-n', nombreFr(q.utilises)), barre,
      el('p', '', 'sur ' + nombreFr(q.quota) + ' · il en reste ' + nombreFr(Math.max(0, q.quota - q.utilises))));
    var duo = el('div', 'cp-duo');
    duo.append(c2, c3);
    cartes.append(c1, duo);
  }

  function tuileHtml(cle, classe, titre, court, long) {
    return '<section class="t ' + classe + '" data-z="' + cle + '" tabindex="0" aria-label="' + esc(titre) + ', cliquer pour agrandir">' +
      '<div class="z-tete"><h2>' + esc(titre) + '</h2><button class="pilule contour-clair" type="button" data-reduire>Réduire</button></div>' +
      court + '<div class="long">' + long + '</div></section>';
  }

  function dessinerTableau() {
    var r = TDB.r;
    var b = document.getElementById('tdb');
    var vide = !r.demarrage.visites;
    var html = '';

    // Le grand bloc : l'argent ramené.
    var delta = r.gain - r.gain_avant;
    var court = '<div class="hero-l"><div><div class="k">Ramené ' + esc(r.titre_periode) + '</div>' +
      '<div class="g">' + nombreFr(r.gain) + '<span> €</span></div>' +
      '<div class="sous">' + (r.revenus ? '<b>' + pluriel(r.revenus, 'client') + '</b> revenu' + (r.revenus > 1 ? 's' : '') + ' après un SMS' +
        (r.fois_abonnement >= 1 ? ' · <b>' + nombreFr(Math.floor(r.fois_abonnement)) + ' fois</b> le prix de l\'abonnement' : '') :
        'Un client compte quand il revient dans les ' + r.jours_pour_compter + ' jours après un SMS de Fidia.') + '</div></div>' +
      (r.gain || r.gain_avant ? '<div class="delta"><b>' + (delta >= 0 ? '+' : '−') + euros(Math.abs(delta)) + '</b> par rapport à ' + esc(r.periode_avant) + '</div>' : '') + '</div>' +
      '<div class="graph" data-courbe="petite"><svg preserveAspectRatio="none"></svg><div class="bulle-g"></div></div>' +
      '<div class="leg"><span><i></i>' + (r.periode === 'annee' ? 'Cette année' : r.periode === 'semaine' ? 'Cette semaine' : 'Ce mois-ci') + '</span><span><i class="p"></i>' + esc(r.periode_avant.charAt(0).toUpperCase() + r.periode_avant.slice(1)) + '</span><span style="margin-left:auto">Survolez la courbe pour voir chaque jour</span></div>';
    var long = '<div class="lg-hero"><div class="graph" data-courbe="grande"><svg preserveAspectRatio="none"></svg><div class="bulle-g"></div></div>' +
      '<div class="lg-ticket"><div class="k">' + (r.retours.length ? pluriel(r.retours.length, 'retour') + ' grâce à Fidia' : 'Aucun retour pour l\'instant') + '</div><div class="lst" data-page="retours">' +
      r.retours.map(function (x) {
        return '<div class="tk"><time>' + esc(jourFr(x.jour)) + '</time><span><b>' + esc(x.prenom) + '</b><small>' + esc(x.prestation) + ' · SMS le ' + esc(jourFr(x.sms_le)) + '</small></span><b>' + euros(x.euros) + '</b></div>';
      }).join('') + '</div><div class="lg-pied" data-pied="retours"></div><div class="tk tot"><span>Total</span><b>' + euros(r.gain) + '</b></div></div></div>';
    html += tuileHtml('hero', 'hero', 'Ramené ' + r.titre_periode, court, long);

    // À traiter (ou, pour un commerce qui démarre, la prochaine étape).
    var at = r.a_traiter;
    if (!at.total && vide) {
      var etape = !r.demarrage.prestations ? ['Ajoutez vos prestations.', 'Avec leur prix et leur rythme : c\'est ce qui décide quand Fidia relance.', 'prestations', 'Mes prestations']
        : ['Posez votre affiche.', 'C\'est elle qui fait tout démarrer : vos clients la scannent au comptoir.', 'affiche', 'Créer mon affiche'];
      html += '<section class="t att" data-z="" data-fixe="1"><div class="k">Prochaine étape</div><div class="n" style="font-size:clamp(24px,4.4vh,32px)">' + esc(etape[0]) + '</div>' +
        '<p style="margin:0;font-size:13px;color:#FFE3DA">' + esc(etape[1]) + '</p><button class="pilule" type="button" data-vers="' + etape[2] + '">' + esc(etape[3]) + '</button></section>';
    } else {
      court = '<div class="k">À traiter</div><div class="n">' + at.total + '<small>' + (at.total ? (at.total > 1 ? 'clients attendent votre appel' : 'client attend votre appel') : 'rien à traiter, tout est à jour') + '</small></div>' +
        '<div class="qui2">' + at.liste.slice(0, 3).map(function (x) { return '<span>' + esc(x.prenom) + '</span>'; }).join('') + (at.total > 3 ? '<span>+' + (at.total - 3) + '</span>' : '') + '</div>' +
        '<button class="pilule" type="button" data-vers="reponses">Voir les réponses</button>';
      long = '<div class="lg-att" data-page="att">' + (at.liste.length ? at.liste.map(function (x) {
        return '<div class="ca"><div class="q2">' + (x.sorte === 'oui' ? 'Veut un créneau' : 'Message') + ' · ' + esc(quandRp(x.recue_le)) + '</div>' +
          '<b class="nm">' + esc(x.prenom) + '</b><div class="tel">' + esc(x.telephone) + '</div>' +
          (x.sms ? '<div class="env">' + esc(x.sms) + '</div>' : '') + '<div class="rep">' + esc(x.texte) + '</div>' +
          '<div class="act"><a class="pilule" href="tel:' + esc(x.telephone.replace(/\s/g, '')) + '">Appeler</a><button class="pilule contour-clair" type="button" data-fait="' + x.id + '">C\'est fait</button></div></div>';
      }).join('') : '<div class="vide2">Personne n\'attend votre appel. Les réponses aux SMS de Fidia arriveront ici.</div>') + '</div><div class="lg-pied" data-pied="att"></div>';
      html += tuileHtml('att', 'att', 'À traiter', court, long);
    }

    // Taux de retour.
    var taux = r.taux == null ? 0 : r.taux;
    var rr = 44, c = 2 * Math.PI * rr, part = r.relances ? r.revenus / r.relances : 0;
    court = '<svg viewBox="0 0 110 110" aria-hidden="true"><circle cx="55" cy="55" r="44" fill="none" stroke="#F1EEE7" stroke-width="12"/>' +
      (part > 0 ? '<circle cx="55" cy="55" r="44" fill="none" stroke="#00917F" stroke-width="12" stroke-linecap="round" stroke-dasharray="' + Math.max(0.1, c * part - (part < 1 ? 6 : 0)).toFixed(1) + ' ' + c.toFixed(1) + '" transform="rotate(-90 55 55)"/>' : '') +
      '<text x="55" y="61" text-anchor="middle" font-weight="700" font-size="20" fill="#14161A">' + r.revenus + '/' + r.relances + '</text></svg>' +
      '<div class="txt"><div class="k">Taux de retour</div><div class="pc">' + (r.taux == null ? '–' : taux + ' %') + '</div><p>' +
      (r.relances ? '<b>' + r.revenus + ' des ' + pluriel(r.relances, 'client') + '</b> relancés sont revenus.' : 'Pas encore de relance sur la période.') + '</p></div>';
    long = '<div class="lg-cols"><div><div class="k">Revenus · ' + r.revenus_liste.length + '</div><div data-page="rev">' + r.revenus_liste.map(function (x) {
      return '<div class="ln"><span>' + esc(x.prenom) + '</span><em class="ok">revenu le ' + esc(jourFr(x.jour)) + '</em></div>';
    }).join('') + '</div><div class="lg-pied" data-pied="rev"></div></div><div><div class="k">Pas encore revenus · ' + r.pas_encore.length + '</div><div data-page="pas">' + r.pas_encore.map(function (x) {
      return '<div class="ln"><span>' + esc(x.prenom) + '</span><em class="' + (x.expire ? 'vieux' : '') + '">relancé le ' + esc(jourFr(x.relance_le)) + '</em></div>';
    }).join('') + '</div><div class="lg-pied" data-pied="pas"></div><p class="zn">Ils ont ' + r.jours_pour_compter + ' jours après le SMS pour compter.</p></div>' +
      '<div><div class="k">Par prestation</div>' + r.prestations.filter(function (p) { return p.relances; }).slice(0, 8).map(function (p) {
        return '<div class="pr2"><div class="h"><span>' + esc(p.nom) + '</span><b>' + p.taux + ' %</b></div><div class="barre"><i style="width:' + p.taux + '%"></i></div></div>';
      }).join('') + '</div></div>';
    html += tuileHtml('ann', 'ann', 'Taux de retour', court, long);

    // Le parcours.
    var max = Math.max(1, r.relances, r.avis ? r.avis.periode : 0);
    court = '<div class="k">Le parcours ' + esc(r.periode === 'annee' ? 'de l\'année' : r.periode === 'semaine' ? 'de la semaine' : 'du mois') + '</div><div class="pc-col">' +
      [['Relancés', r.relances, '#14161A'], ['Ont dit oui', r.oui, '#14161A'], ['Revenus', r.revenus, '#00917F']]
        .concat(r.avis && r.avis.actif ? [['Avis Google', r.avis.periode, '#E5482B']] : []).map(function (l) {
        return '<div class="pc-l"><span>' + l[0] + '</span><div class="barre"><i style="width:' + (100 * l[1] / max) + '%;background:' + l[2] + '"></i></div><b>' + l[1] + '</b></div>';
      }).join('') + '</div>';
    long = '<div class="lg-cols"><div><div class="k">Relancés · ' + r.relances + '</div><div class="pills">' +
      r.revenus_liste.concat(r.pas_encore).map(function (x) { return '<span>' + esc(x.prenom) + '</span>'; }).join('') + '</div></div>' +
      '<div><div class="k">Ont dit oui · ' + r.oui + '</div><p class="zn">Leurs réponses sont dans Messages, onglet Réponses.</p></div>' +
      '<div><div class="k">Revenus · ' + r.revenus + '</div><div class="pills">' + r.revenus_liste.map(function (x) { return '<span>' + esc(x.prenom) + '</span>'; }).join('') + '</div></div></div>' +
      '<p class="zn">Un client compte comme revenu s\'il repasse dans les ' + r.jours_pour_compter + ' jours après le SMS, même sans avoir répondu.</p>' +
      (r.avis && r.avis.actif ? '<p class="zn">Avis Google : ' + r.avis.periode + ' client' + (r.avis.periode > 1 ? 's ont' : ' a') + ' ouvert votre page Google depuis leur carte ' + esc(r.titre_periode) + ' (' + r.avis.total + ' en tout).</p>' : '');
    html += tuileHtml('parc', '', 'Le parcours', court, long);

    // Ce qui rapporte.
    var top = r.prestations.filter(function (p) { return p.euros > 0; });
    var maxE = Math.max(1, top.length ? top[0].euros : 1);
    court = '<div class="k">Ce qui rapporte</div><div class="pc-col">' + (top.length ? top.slice(0, 3).map(function (p) {
      return '<div class="pr-l"><div class="h"><span>' + esc(p.nom) + '</span><b>' + euros(p.euros) + '</b></div><div class="barre"><i style="width:' + (100 * p.euros / maxE) + '%"></i></div></div>';
    }).join('') : '<p class="vide">Les prestations qui rapportent le plus s\'afficheront ici.</p>') + '</div>';
    long = '<div class="lg-tab"><div class="th"><span>Prestation</span><span>Retours</span><span>Prix</span><span>Total</span><span></span></div><div data-page="presta">' +
      r.prestations.map(function (p) {
        return '<div class="tr"><span>' + esc(p.nom) + '</span><span>' + p.retours + '</span><span class="gris">' + (p.prix ? euros(p.prix) : '–') + '</span><b>' + euros(p.euros) + '</b><div class="barre"><i style="width:' + (100 * p.euros / maxE) + '%"></i></div></div>';
      }).join('') + '</div><div class="lg-pied" data-pied="presta"></div></div>';
    html += tuileHtml('rap', '', 'Ce qui rapporte', court, long);

    // Aujourd'hui.
    var j = r.jour;
    var dernier = j.evenements.filter(function (e) { return e.sorte === 'retour'; })[0];
    court = '<div><div class="k">Aujourd\'hui</div><div class="chif" style="margin-top:6px"><div><b>' + j.passages + '</b><span>passage' + (j.passages > 1 ? 's' : '') + '</span></div><div><b>' + j.grace_a_fidia + '</b><span>grâce à Fidia</span></div><div><b>' + j.sms + '</b><span>SMS partis</span></div></div></div>' +
      (dernier ? '<div class="der">Dernier retour : <b>' + esc(dernier.prenom) + '</b>, ' + esc(dernier.texte.replace('retour grâce à Fidia · ', '')) + ', <b>+' + euros(dernier.euros) + '</b> à\u00a0' + dernier.heure + '.</div>' : '');
    long = '<div class="lg-fil" data-page="fil">' + (j.evenements.length ? j.evenements.map(function (e) {
      var cl = { retour: 'ret', reponse: 'oui', stop: '', sms: 'sms', passage: '' }[e.sorte];
      return '<div class="ev ' + cl + '"><time>' + e.heure + '</time><i></i><span><b>' + esc(e.prenom) + '</b> <span class="m">' + esc(e.texte) + '</span></span><b>' + (e.euros ? '+' + euros(e.euros) : '') + '</b></div>';
    }).join('') : '<p class="zn">Rien pour l\'instant aujourd\'hui.</p>') + '</div><div class="lg-pied" data-pied="fil"></div>';
    html += tuileHtml('jour', 'jour', 'Aujourd\'hui', court, long);

    // Les 7 prochains jours.
    var totalSem = r.semaine.reduce(function (n, x) { return n + x.prenoms.length; }, 0);
    var maxS = Math.max(1, Math.max.apply(null, r.semaine.map(function (x) { return x.prenoms.length; })));
    court = '<div class="k">Les 7 prochains jours · <b>' + pluriel(totalSem, 'SMS') .replace('SMSs', 'SMS') + ' prévu' + (totalSem > 1 ? 's' : '') + '</b></div><div class="sem">' +
      r.semaine.map(function (x) {
        var n = x.prenoms.length;
        return '<div><b>' + (n || '') + '</b><span class="z"><i style="height:' + Math.max(6, 100 * n / maxS) + '%"></i></span>' + x.jour + '</div>';
      }).join('') + '</div>';
    long = '<div class="lg-sem">' + r.semaine.map(function (x) {
      var dd = dateDe(x.date);
      return '<div class="jr"><div class="k">' + x.jour + '. ' + dd.getDate() + '</div><b class="nbj">' + (x.ferme ? '–' : x.prenoms.length) + '</b>' +
        (x.ferme ? '<span style="background:transparent;color:var(--grey);padding:0">' + esc(x.ferie || 'Dimanche') + ', rien ne part</span>' : x.prenoms.slice(0, 12).map(function (p) { return '<span>' + esc(p) + '</span>'; }).join('') +
        (x.prenoms.length > 12 ? '<span>+' + (x.prenoms.length - 12) + '</span>' : '')) + '</div>';
    }).join('') + '</div><p class="zn">Rien ne part le dimanche ni les jours fériés. Si un client revient avant, sa relance se décale.</p>';
    html += tuileHtml('sem', '', 'Les 7 prochains jours', court, long);

    // Les SMS du mois.
    var q = r.sms, pct = Math.min(100, 100 * q.utilises / Math.max(1, q.quota));
    court = '<div class="k">SMS du mois</div><div class="qq"><b>' + nombreFr(q.utilises) + '</b><span>sur ' + nombreFr(q.quota) + ' · il en reste ' + nombreFr(Math.max(0, q.quota - q.utilises)) + '</span></div><div class="barre"><i style="width:' + pct + '%"></i></div>';
    long = '<div class="lg-q"><div><div class="msx"><b>' + nombreFr(q.utilises) + '</b> SMS sur ' + nombreFr(q.quota) + ' ce mois-ci</div><div class="barre"><i style="width:' + pct + '%"></i></div>' +
      '<p class="zn">' + (q.projection ? 'À ce rythme, vous en utiliserez environ ' + nombreFr(q.projection) + ' ce mois-ci. ' : '') + 'Le compteur repart le 1er du mois.</p>' +
      '<div class="dt"><div><b>' + q.relances + '</b><span>relances</span></div><div><b>' + q.accueils + '</b><span>messages d\'accueil</span></div><div><b>' + q.bloques + '</b><span>bloqués</span></div></div></div>' +
      '<div class="offre"><div class="k">Besoin de plus ?</div><div class="of"><b>Pack de SMS</b><span>Bientôt disponible</span><button class="pilule contour-clair" type="button" disabled>Acheter</button></div>' +
      '<div class="of"><b>Formule supérieure</b><span>Bientôt disponible</span><button class="pilule contour-clair" type="button" disabled>Voir</button></div></div></div>';
    html += tuileHtml('quota', 'quota', 'SMS du mois', court, long);

    b.innerHTML = html;
    b.classList.remove('zoom');
    if (TDB.grand) {
      var g = b.querySelector('[data-z="' + TDB.grand + '"]');
      if (g) { b.classList.add('zoom'); g.classList.add('grand'); } else TDB.grand = null;
    }
    brancherTableau(b);
    requestAnimationFrame(apresDessin);
  }

  function apresDessin() {
    document.querySelectorAll('#tdb .graph').forEach(function (g) { if (g.offsetParent) courbeComptoir(g); });
    if (TDB.grand) paginerTableau();
  }

  function brancherTableau(b) {
    b.querySelectorAll('.t[data-z]').forEach(function (t) {
      if (!t.dataset.z) return;
      var ouvrirTuile = function (e) {
        if (b.classList.contains('zoom')) return;
        if (e && e.target.closest('button, a')) return;
        TDB.grand = t.dataset.z;
        TDB.pages = {};
        b.classList.add('zoom');
        t.classList.add('grand');
        requestAnimationFrame(apresDessin);
        setTimeout(apresDessin, 260); // après l'animation d'ouverture, qui change les tailles
      };
      t.addEventListener('click', ouvrirTuile);
      t.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target === t) ouvrirTuile(); });
    });
    b.querySelectorAll('[data-reduire]').forEach(function (x) {
      x.addEventListener('click', function (e) { e.stopPropagation(); fermerTuile(); });
    });
    b.querySelectorAll('[data-vers]').forEach(function (x) {
      x.addEventListener('click', function () {
        var v = x.dataset.vers;
        if (v === 'reponses') { ouvrir('messages'); basculerMessages('reponses'); } else ouvrir(v);
      });
    });
    b.querySelectorAll('[data-fait]').forEach(function (x) {
      x.addEventListener('click', function () {
        x.disabled = true;
        Fidia.api('/api/reponses/' + x.dataset.fait + '/traitee', { method: 'POST', body: { traitee: true } })
          .then(chargerComptoir).catch(function (err) { x.disabled = false; Fidia.toast(err.message); });
      });
    });
  }

  function fermerTuile() {
    var b = document.getElementById('tdb');
    TDB.grand = null;
    b.classList.remove('zoom');
    b.querySelectorAll('.t.grand').forEach(function (t) { t.classList.remove('grand'); });
    requestAnimationFrame(apresDessin);
  }

  // Dans un bloc agrandi : on ne montre que ce qui tient, avec des pages.
  function paginerTableau() {
    document.querySelectorAll('#tdb .t.grand [data-page]').forEach(function (zone) {
      var cle = zone.dataset.page;
      var pied = document.querySelector('#tdb .t.grand [data-pied="' + cle + '"]');
      var liste = Array.prototype.slice.call(zone.children);
      liste.forEach(function (x) { x.hidden = false; });
      if (pied) pied.textContent = '';
      var bas = zone.getBoundingClientRect().bottom;
      var cadre = zone.closest('.t').getBoundingClientRect().bottom - 18;
      var limite = Math.min(bas, cadre) - (pied ? 40 : 0);
      var tient = liste.filter(function (x) { return x.getBoundingClientRect().bottom <= limite + 1; }).length;
      if (zone.classList.contains('lg-att')) {
        // Des cartes en grille : une page = une rangée de cartes.
        tient = getComputedStyle(zone).gridTemplateColumns.split(' ').length;
      }
      if (tient >= liste.length || !pied) {
        if (!pied) liste.forEach(function (x, i) { x.hidden = i >= Math.max(1, tient); });
        return;
      }
      tient = Math.max(1, tient);
      var pages = Math.ceil(liste.length / tient);
      var p = Math.min(TDB.pages[cle] || 0, pages - 1);
      TDB.pages[cle] = p;
      liste.forEach(function (x, i) { x.hidden = i < p * tient || i >= (p + 1) * tient; });
      var av = el('button', '', 'Précédents'), ap = el('button', '', 'Suivants');
      av.type = ap.type = 'button';
      av.disabled = p === 0;
      ap.disabled = p >= pages - 1;
      av.addEventListener('click', function () { TDB.pages[cle] = p - 1; paginerTableau(); });
      ap.addEventListener('click', function () { TDB.pages[cle] = p + 1; paginerTableau(); });
      pied.append(av, el('span', '', (p + 1) + ' / ' + pages), ap);
    });
  }

  function courbeComptoir(g) {
    var r = TDB.r, pts = r.courbe;
    var svg = g.querySelector('svg'), bulle = g.querySelector('.bulle-g');
    var W = g.clientWidth, H = g.clientHeight, pad = 10, n = pts.length;
    if (W < 20 || H < 20 || !n) return;
    var maxV = Math.max(r.abonnement * 1.6, Math.max.apply(null, pts.map(function (p) { return Math.max(p.euros || 0, p.avant); }))) * 1.1;
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    var x = function (i) { return pad + (n > 1 ? i / (n - 1) : 0) * (W - 2 * pad); };
    var y = function (v) { return H - 6 - (v / maxV) * (H - 24); };
    var cur = pts.filter(function (p) { return p.euros != null; });
    var chemin = function (vals) { return vals.map(function (v, i) { return (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(v).toFixed(1); }).join(' '); };
    var dCur = chemin(cur.map(function (p) { return p.euros; }));
    var dAv = chemin(pts.map(function (p) { return p.avant; }));
    var i0 = cur.length - 1, y49 = y(r.abonnement);
    var pas = Math.max(1, Math.ceil(n / 6));
    var html = '<line x1="' + pad + '" x2="' + (W - pad) + '" y1="' + (H - 6) + '" y2="' + (H - 6) + '" stroke="#2A2D32"/>' +
      '<line x1="' + pad + '" x2="' + (W - pad) + '" y1="' + y49 + '" y2="' + y49 + '" stroke="#3A3D42" stroke-dasharray="2 4"/>' +
      '<text x="' + (W - pad) + '" y="' + (y49 - 6) + '" text-anchor="end" fill="#8E9096" font-size="11">' + r.abonnement + ' € · abonnement</text>' +
      '<path d="' + dAv + '" fill="none" stroke="#6B6E75" stroke-width="2" stroke-dasharray="5 5"/>';
    if (cur.length) {
      html += '<path d="' + dCur + ' L' + x(i0) + ' ' + (H - 6) + ' L' + x(0) + ' ' + (H - 6) + ' Z" fill="#2BB3A0" opacity=".12"/>' +
        '<path d="' + dCur + '" fill="none" stroke="#2BB3A0" stroke-width="2.5" stroke-linejoin="round"/>' +
        '<circle cx="' + x(i0) + '" cy="' + y(cur[i0].euros) + '" r="5" fill="#2BB3A0" stroke="#14161A" stroke-width="2"/>';
      var dx = x(i0) > W * 0.7 ? -10 : 10;
      html += '<text x="' + (x(i0) + dx) + '" y="' + (y(cur[i0].euros) - 8) + '" text-anchor="' + (dx < 0 ? 'end' : 'start') + '" fill="#fff" font-size="12" font-weight="600">' + nombreFr(cur[i0].euros) + ' € aujourd\'hui</text>';
    }
    for (var i = 0; i < n; i += pas) {
      html += '<text x="' + x(i) + '" y="' + (H + 12) + '" text-anchor="middle" fill="#6B6E75" font-size="10.5">' + esc(pts[i].etiquette) + '</text>';
    }
    html += '<line class="cr" y1="0" y2="' + (H - 6) + '" stroke="#fff" stroke-opacity=".3" visibility="hidden"/>';
    svg.innerHTML = html;
    g.onmousemove = function (e) {
      var rc = g.getBoundingClientRect();
      var i = Math.round((e.clientX - rc.left - pad) / (W - 2 * pad) * (n - 1));
      i = Math.max(0, Math.min(n - 1, i));
      var cr = svg.querySelector('.cr');
      cr.setAttribute('x1', x(i)); cr.setAttribute('x2', x(i)); cr.setAttribute('visibility', 'visible');
      bulle.style.display = 'block';
      bulle.style.left = Math.min(W - 70, Math.max(70, x(i))) + 'px';
      bulle.style.top = y(Math.max(pts[i].euros || 0, pts[i].avant)) + 'px';
      bulle.innerHTML = '<b>' + esc(pts[i].etiquette) + '</b> · ' + (pts[i].euros != null ? nombreFr(pts[i].euros) + ' €' : 'à venir') +
        '<br><span style="color:#8E9096">' + esc(r.periode_avant) + ' : ' + nombreFr(pts[i].avant) + ' €</span>';
    };
    g.onmouseleave = function () { bulle.style.display = 'none'; svg.querySelector('.cr').setAttribute('visibility', 'hidden'); };
  }

  document.querySelectorAll('#vue-comptoir .seg button').forEach(function (b) {
    b.addEventListener('click', function () { choisirPeriode(b.dataset.periode); });
  });
  window.addEventListener('resize', function () {
    if (TDB.r && !document.getElementById('vue-comptoir').hidden) {
      clearTimeout(TDB.minuteur);
      TDB.minuteur = setTimeout(function () { apresDessin(); placerCurseur(false); caleBande(); }, 120);
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && TDB.grand && !document.getElementById('vue-comptoir').hidden) fermerTuile();
  });

  function remplirEnTete() {
    document.getElementById('nom-commerce').textContent = commerce.nom;
    var initiale = (commerce.nom.trim().charAt(0) || 'F').toUpperCase();
    document.getElementById('a2-nom').textContent = commerce.nom;
    document.getElementById('a2-tel-nom').textContent = commerce.nom;
    document.getElementById('a2-tel-k').textContent = [commerce.metier === 'autre' ? '' : commerce.metier_libelle, commerce.ville].filter(Boolean).join(' · ');
    document.getElementById('a2-ville').textContent = commerce.ville || commerce.nom;
    document.getElementById('a2-mono').textContent = initiale;
    document.getElementById('a2-m').textContent = initiale;
    document.title = commerce.nom + ' · Fidia';
    var exp = document.getElementById('ps-expediteur');
    if (exp) exp.textContent = commerce.nom;
  }

  // ---------- Prestations ----------
  // À gauche : les catégories, puis les prestations d'une catégorie.
  // À droite : le téléphone de la cliente avec la conversation que Fidia aura avec elle.

  var SANS_CATEGORIE = 'Mes prestations';
  // Pas plus de 2 ans et demi : à 3 ans sans visite, Fidia efface le client (c'est promis sur la page Confidentialité).
  var MAX_RELANCE = 913;
  function relanceFr(j) { return j ? 'relance ' + texteDuree(j) : 'sans relance'; }
  var liste = document.getElementById('ps-liste');
  var fil = document.getElementById('ps-fil');
  var menu = document.getElementById('ps-menu');
  var categorieOuverte = null;   // null = la liste des catégories
  var choisie = null;            // id de la prestation affichée dans le téléphone
  var categoriesVides = [];      // catégories créées qui n'ont pas encore de prestation

  function nomCategorie(p) { return p.categorie || SANS_CATEGORIE; }

  function categories() {
    var noms = [];
    commerce.prestations.forEach(function (p) {
      if (noms.indexOf(nomCategorie(p)) === -1) noms.push(nomCategorie(p));
    });
    categoriesVides.forEach(function (n) { if (noms.indexOf(n) === -1) noms.push(n); });
    return noms;
  }
  function prestationsDe(cat) {
    return commerce.prestations.filter(function (p) { return nomCategorie(p) === cat; });
  }
  function prestation(id) {
    return commerce.prestations.filter(function (p) { return p.id === id; })[0];
  }
  function resume(cat) {
    var L = prestationsDe(cat);
    if (!L.length) return 'vide';
    return L.length + (L.length > 1 ? ' prestations' : ' prestation');
  }

  function etatPrestations(texte, ko) {
    var e = document.getElementById('ps-etat');
    if (!e) return;
    e.textContent = texte;
    e.className = 'ps-etat' + (ko ? ' ko' : '');
  }

  // ----- La liste (gauche)
  function dessinerListe() {
    liste.textContent = '';
    if (categorieOuverte === null) {
      var h = el('h1', 'display');
      h.append('Vos ', el('em', '', 'prestations.'));
      liste.appendChild(h);
      var bloc = el('div', 'ps-items');
      categories().forEach(function (cat) {
        var b = el('button', 'ps-item');
        b.type = 'button';
        b.append(el('span', 'n', cat), el('span', 'd', resume(cat)));
        b.addEventListener('click', function () { ouvrirCategorie(cat); });
        bloc.appendChild(b);
      });
      liste.appendChild(bloc);
      liste.appendChild(champAjout('Ajouter une catégorie', 'Nom de la catégorie', function (nom) {
        if (categories().indexOf(nom) === -1) categoriesVides.push(nom);
        ouvrirCategorie(nom);
        ajouterPrestation();
      }));
    } else {
      var retour = el('button', 'ps-retour', 'Toutes les catégories');
      retour.type = 'button';
      retour.addEventListener('click', function () { categorieOuverte = null; fermerMenu(); dessinerListe(); });
      liste.appendChild(retour);

      // Le titre se renomme en cliquant dessus.
      var titre = el('input', 'ps-titre display');
      titre.value = categorieOuverte;
      titre.maxLength = 60;
      titre.setAttribute('aria-label', 'Nom de la catégorie');
      titre.addEventListener('keydown', function (e) { if (e.key === 'Enter') titre.blur(); });
      titre.addEventListener('change', function () { renommerCategorie(titre.value); });
      liste.appendChild(titre);

      var items = el('div', 'ps-items');
      prestationsDe(categorieOuverte).forEach(function (p) { items.appendChild(ligne(p)); });
      liste.appendChild(items);

      var bas = el('div', 'ps-bas');
      var ajout = el('button', 'ps-lien', 'Ajouter une prestation');
      ajout.type = 'button';
      ajout.addEventListener('click', ajouterPrestation);
      var etat = el('span', 'ps-etat');
      etat.id = 'ps-etat';
      etat.setAttribute('aria-live', 'polite');
      bas.append(ajout, etat);
      liste.appendChild(bas);
    }
  }

  // Un lien qui devient un champ quand on clique dessus.
  function champAjout(libelle, aide, quandValide) {
    var zone = el('div', 'ps-bas');
    var b = el('button', 'ps-lien', libelle);
    b.type = 'button';
    b.addEventListener('click', function () {
      var champ = el('input', 'ps-nouveau');
      champ.placeholder = aide;
      champ.maxLength = 60;
      champ.setAttribute('aria-label', aide);
      zone.replaceChild(champ, b);
      champ.focus();
      var fait = false;
      function valider() {
        if (fait) return;
        fait = true;
        var nom = champ.value.replace(/\s+/g, ' ').trim();
        if (nom) quandValide(nom); else if (champ.isConnected) zone.replaceChild(b, champ);
      }
      champ.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') valider();
        if (e.key === 'Escape') { fait = true; zone.replaceChild(b, champ); }
      });
      champ.addEventListener('blur', function () { if (champ.isConnected) valider(); });
    });
    zone.appendChild(b);
    return zone;
  }

  // Une prestation : son nom et son prix. Choisie, elle devient modifiable sur place.
  function ligne(p) {
    var choisi = p.id === choisie;
    var l = el(choisi ? 'div' : 'button', 'ps-item' + (choisi ? ' on' : ''));
    if (!choisi) {
      l.type = 'button';
      l.append(el('span', 'n', p.nom), el('span', 'd', (commerce.agenda_actif ? dureeFr(p.duree) + ' · ' : '') + versEuros(p.prix_centimes) + ' € · ' + relanceFr(p.rythme_jours)));
      l.addEventListener('click', function () { choisir(p.id); });
      return l;
    }
    var nom = el('input', 'n');
    nom.value = p.nom;
    nom.maxLength = 120;
    nom.setAttribute('aria-label', 'Nom de la prestation');
    var prix = el('span', 'd');
    var champPrix = el('input');
    champPrix.value = versEuros(p.prix_centimes);
    champPrix.inputMode = 'decimal';
    champPrix.setAttribute('aria-label', 'Prix en euros');
    prix.append(champPrix, ' €');
    var suppr = el('button', 'ps-suppr', 'Supprimer');
    suppr.type = 'button';
    l.append(nom);
    if (commerce.agenda_actif) {  // la durée sert à l'agenda et aux heures proposées
      var durees = [15, 30, 45, 60, 75, 90, 120, 150, 180, 210, 240, 300, 360];
      if (durees.indexOf(p.duree) === -1) { durees.push(p.duree); durees.sort(function (a, b) { return a - b; }); }
      var selDuree = choix('duree', durees.map(function (x) { return [x, dureeFr(x)]; }), p.duree);
      selDuree.className = 'ps-duree';
      selDuree.setAttribute('aria-label', 'Durée de la prestation');
      selDuree.addEventListener('change', function () { p.duree = Number(selDuree.value); sauverPrestation(p, true); });
      l.append(selDuree);
    }
    l.append(prix, suppr);

    // Quand Fidia le relance : réglé ici, prestation par prestation.
    var ligneR = el('div', 'ps-relance', 'Relancer');
    // Un nombre libre et son unité : 13 jours, 94 jours, 6 semaines, 2 ans… ou jamais.
    var EN_JOURS = { jours: 1, semaines: 7, mois: 30, ans: 365 };
    var r0 = p.rythme_jours;
    var uniteR = !r0 ? 'jamais' : r0 % 365 === 0 ? 'ans' : r0 % 30 === 0 ? 'mois' : r0 % 7 === 0 ? 'semaines' : 'jours';
    var nbR = el('input', 'ps-nb');
    nbR.type = 'text'; nbR.inputMode = 'numeric'; nbR.maxLength = 3;
    nbR.value = r0 ? String(r0 / EN_JOURS[uniteR]) : '';
    nbR.setAttribute('aria-label', 'Nombre');
    var selR = choix('unite', [['jours', 'jours'], ['semaines', 'semaines'], ['mois', 'mois'], ['ans', 'ans'], ['jamais', 'jamais']], uniteR);
    selR.className = 'ps-duree';
    selR.setAttribute('aria-label', 'Unité');
    var finR = el('span', '', 'après sa visite');
    function majRelance() {
      var jamais = selR.value === 'jamais';
      nbR.hidden = finR.hidden = jamais;
      if (jamais) p.rythme_jours = 0;
      else {
        var n = Number(nbR.value);
        if (!/^\d+$/.test(nbR.value.trim()) || n < 1) return etatPrestations('Mettez un nombre, ex. 13.', true);
        if (n * EN_JOURS[selR.value] > MAX_RELANCE) return etatPrestations('2 ans et demi au plus : à 3 ans sans visite, le client est effacé.', true);
        p.rythme_jours = n * EN_JOURS[selR.value];
      }
      sauverPrestation(p);
      dessinerTelephone();
    }
    nbR.addEventListener('input', majRelance);
    nbR.addEventListener('keydown', function (e) { if (e.key === 'Enter') nbR.blur(); });
    selR.addEventListener('change', function () {
      if (selR.value !== 'jamais' && !nbR.value) nbR.value = '1';
      majRelance();
      if (!nbR.hidden) nbR.focus();
    });
    nbR.hidden = finR.hidden = !r0;
    ligneR.append(nbR, selR, finR);
    l.append(ligneR);

    nom.addEventListener('input', function () {
      var v = nom.value.trim();
      if (!v) return etatPrestations('Donnez un nom à la prestation.', true);
      p.nom = v;
      dessinerTelephone();
      sauverPrestation(p);
    });
    champPrix.addEventListener('input', function () {
      var c = versCentimes(champPrix.value);
      if (c === null) return etatPrestations('Le prix doit être un nombre, ex. 45 ou 45,50.', true);
      p.prix_centimes = c;
      sauverPrestation(p);
    });
    [nom, champPrix].forEach(function (c) {
      c.addEventListener('keydown', function (e) { if (e.key === 'Enter') c.blur(); });
    });

    var confirmer = false;
    suppr.addEventListener('click', async function () {
      if (!confirmer) {
        confirmer = true;
        suppr.textContent = 'Confirmer';
        setTimeout(function () { confirmer = false; suppr.textContent = 'Supprimer'; }, 3000);
        return;
      }
      try {
        await enCours;
        await Fidia.api('/api/prestations/' + p.id, { method: 'DELETE' });
        commerce.prestations = commerce.prestations.filter(function (x) { return x.id !== p.id; });
        var reste = prestationsDe(categorieOuverte);
        if (!reste.length && categoriesVides.indexOf(categorieOuverte) === -1) categoriesVides.push(categorieOuverte);
        choisie = reste.length ? reste[0].id : null;
        fermerMenu();
        dessinerListe();
        dessinerTelephone();
        Fidia.toast('Prestation supprimée');
      } catch (err) {
        if (!sortirSiDeconnecte(err)) etatPrestations(err.message, true);
      }
    });
    return l;
  }

  function ouvrirCategorie(cat) {
    categorieOuverte = cat;
    var L = prestationsDe(cat);
    if (L.length && !L.some(function (p) { return p.id === choisie; })) choisie = L[0].id;
    fermerMenu();
    dessinerListe();
    dessinerTelephone();
  }

  function choisir(id) {
    choisie = id;
    fermerMenu();
    dessinerListe();
    dessinerTelephone();
    var champ = liste.querySelector('.ps-item.on input');
    if (champ) champ.focus({ preventScroll: true });
  }

  // ----- Enregistrement : une requête à la fois, un peu après la dernière frappe.
  var enCours = Promise.resolve();
  var minuteurs = {};
  function corpsDe(p) {
    return { nom: p.nom, prix_centimes: p.prix_centimes, rythme_jours: p.rythme_jours, categorie: p.categorie || '', duree: p.duree };
  }
  function sauverPrestation(p, tout_de_suite) {
    clearTimeout(minuteurs[p.id]);
    etatPrestations('Enregistrement…');
    minuteurs[p.id] = setTimeout(function () {
      enCours = enCours.then(async function () {
        try {
          await Fidia.api('/api/prestations/' + p.id, { method: 'PUT', body: corpsDe(p) });
          etatPrestations('Enregistré');
        } catch (err) {
          if (!sortirSiDeconnecte(err)) etatPrestations(err.message, true);
        }
      });
    }, tout_de_suite ? 0 : 600);
  }

  async function ajouterPrestation() {
    var voisines = prestationsDe(categorieOuverte);
    var corps = {
      nom: 'Nouvelle prestation',
      prix_centimes: 0,
      rythme_jours: voisines.length ? voisines[voisines.length - 1].rythme_jours : 28,
      categorie: categorieOuverte === SANS_CATEGORIE ? '' : categorieOuverte
    };
    try {
      await enCours;
      var cree = await Fidia.api('/api/prestations', { method: 'POST', body: corps });
      commerce.prestations.push(cree);
      categoriesVides = categoriesVides.filter(function (n) { return n !== categorieOuverte; });
      choisir(cree.id);
      var champ = liste.querySelector('.ps-item.on input');
      if (champ) champ.select();
    } catch (err) {
      if (!sortirSiDeconnecte(err)) etatPrestations(err.message, true);
    }
  }

  function renommerCategorie(nouveau) {
    nouveau = nouveau.replace(/\s+/g, ' ').trim();
    var ancien = categorieOuverte;
    if (!nouveau || nouveau === ancien) { dessinerListe(); return; }
    prestationsDe(ancien).forEach(function (p) { p.categorie = nouveau; sauverPrestation(p, true); });
    categoriesVides = categoriesVides.map(function (n) { return n === ancien ? nouveau : n; });
    categorieOuverte = nouveau;
    dessinerListe();
  }

  // ----- Le téléphone (droite)
  function dessinerTelephone() {
    var p = prestation(choisie);
    if (!p && categorieOuverte === null) {
      p = commerce.prestations.filter(function (x) { return x.rythme_jours > 0; })[0];
    }
    fil.textContent = '';
    if (!p) {
      fil.appendChild(el('div', 'ps-vide', 'Ajoutez une prestation pour voir le SMS que recevront vos clients.'));
      return;
    }
    if (!p.rythme_jours) {
      var vide = el('div', 'ps-vide');
      vide.append('Pas de SMS pour cette prestation.', el('br'));
      var lien = el('button', 'ps-mot', 'Lui donner un rythme');
      lien.type = 'button';
      lien.addEventListener('click', function () { ouvrirMenu(p, lien); });
      vide.appendChild(lien);
      fil.appendChild(vide);
      return;
    }
    var duree = texteDuree(p.rythme_jours);
    var quandPs = el('div', 'ps-quand', duree + ' après sa visite');
    fil.appendChild(quandPs);

    var b1 = el('div', 'ps-bulle');
    var mot = el('button', 'ps-mot', duree);
    mot.type = 'button';
    mot.setAttribute('aria-label', 'Changer quand le SMS part : ' + duree);
    mot.addEventListener('click', function () { ouvrirMenu(p, mot); });
    if (commerce.agenda_actif) {  // la relance propose 3 heures libres de l'agenda
      quandPs.textContent = '';
      quandPs.append(mot, ' après sa visite');
      b1.style.whiteSpace = 'pre-line';
      if (commerce.relance_lien) {
        b1.append(commerce.nom + ' : Bonjour Sarah, on vous garde une place ? Choisissez votre heure : ' + location.host + '/r/K7P2XMQA');
        fil.append(b1, el('div', 'ps-quand', 'Elle touche le lien, choisit une heure libre, et c\u2019est dans votre agenda.'));
        return;
      }
      b1.append(commerce.nom + ' : Bonjour Sarah, on vous garde une place ?\nA = jeudi 10h\nB = samedi 16h\nC = lundi 15h\nD = autre');
      fil.append(b1, el('div', 'ps-moi', 'B'), el('div', 'ps-bulle', 'C\u2019est noté Sarah : samedi à 16h chez ' + commerce.nom + '. A samedi !'));
      return;
    }
    var discret = commerce.metier === 'maquillage';  // la prestation n'est jamais écrite dans le SMS
    b1.append('Bonjour Sarah, cela fait ', mot, ' depuis votre ', el('b', '', discret ? 'dernière visite' : p.nom.toLowerCase()),
      '. Un créneau cette semaine ? Répondez OUI.', el('br'), el('span', 'ps-stop', 'STOP = plus de SMS'));
    fil.appendChild(b1);
    fil.appendChild(el('div', 'ps-moi', 'OUI'));
    fil.appendChild(el('div', 'ps-quand', 'Sarah arrive dans vos Réponses : à vous de la rappeler.'));
  }

  // ----- Le menu « quand le SMS part », à côté du téléphone
  function fermerMenu() { menu.hidden = true; }
  function ouvrirMenu(p) {  // le mot souligné dans le SMS mène au réglage, sur la prestation
    categorieOuverte = nomCategorie(p);
    choisir(p.id);
    var c = liste.querySelector('.ps-relance .ps-nb:not([hidden])') || liste.querySelector('.ps-relance select');
    if (c) { c.focus(); if (c.select) c.select(); }
  }
  document.addEventListener('click', function (e) {
    if (menu.hidden) return;
    if (menu.contains(e.target) || e.target.closest('.ps-mot')) return;
    fermerMenu();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !menu.hidden) fermerMenu(); });

  function demarrerPrestations() {
    var initiales = commerce.nom.split(/\s+/).map(function (m) { return m.charAt(0); }).join('').slice(0, 2).toUpperCase();
    document.getElementById('ps-av').textContent = initiales || 'F';
    document.getElementById('ps-expediteur').textContent = commerce.nom;
    categorieOuverte = null;
    choisie = null;
    dessinerListe();
    dessinerTelephone();
  }

  // ---------- Mon affiche ----------

  var reglages = null;          // ce que renvoie /api/affiche
  var afficheChargee = false;
  var minuteurAffiche = null;

  function etatAffiche(texte) { document.getElementById('af-etat').textContent = texte; }

  function dessinerAffiche() {
    document.querySelectorAll('#af-couleurs button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.c === reglages.couleur ? 'true' : 'false');
    });
    document.getElementById('af-phrase-perso').hidden = reglages.phrase !== 'perso';
    document.querySelectorAll('#af-phrases .af-phrase').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.p === reglages.phrase ? 'true' : 'false');
    });
    document.getElementById('af-recompense-perso').hidden = reglages.recompense !== 'perso';
    document.querySelectorAll('#af-recompenses button').forEach(function (b) {
      b.setAttribute('aria-pressed', b.dataset.r === reglages.recompense ? 'true' : 'false');
    });
    dessinerAffiche2();
    dessinerPage();
  }

  // ---------- Modèle « Téléphone » ----------
  // Le fond change selon le métier : quelques petits dessins au trait, très légers.
  var A2_DESSINS = {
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
  var A2_METIERS = {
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
  var A2_PLACES = [[8, 10, -15], [100, 6, 10], [52, 58, 25], [134, 74, -20], [10, 112, 5], [92, 128, -8]];
  var A2_ICONES = {
    carte: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3 10h18M7 15h4"/>',
    cadeau: '<rect x="4" y="9" width="16" height="11" rx="1.5"/><path d="M3 9h18M12 9v11M12 9c-2-4-6-4-6-1.5S10 9 12 9zM12 9c2-4 6-4 6-1.5S14 9 12 9z"/>',
    sms: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9.5h8M8 12.5h5"/>',
    tel: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M10.5 18.5h3"/>'
  };

  function motifMetier(metier, couleurTrait) {
    var noms = A2_METIERS[metier] || A2_METIERS.autre;
    var g = A2_PLACES.map(function (p, i) {
      return '<g transform="translate(' + p[0] + ' ' + p[1] + ') rotate(' + p[2] + ' 20 20)">' + A2_DESSINS[noms[i % noms.length]] + '</g>';
    }).join('');
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="180" viewBox="0 0 180 180" fill="none" stroke="' + couleurTrait +
      '" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' + g + '</svg>';
    return 'url("data:image/svg+xml,' + encodeURIComponent(svg) + '")';
  }

  function ligneA2(icone, texte) {
    var l = el('div', 'a2-l');
    var i = el('i');
    i.innerHTML = '<svg viewBox="0 0 24 24">' + A2_ICONES[icone] + '</svg>';
    l.append(i, el('span', '', texte));
    return l;
  }

  function dessinerAffiche2() {
    document.getElementById('affiche2').className = 'affiche2 t-' + reglages.couleur;
    document.getElementById('a2-motif').style.backgroundImage = motifMetier(reglages.metier || commerce.metier, reglages.couleur === 'cream' ? '#14161A' : '#FFFFFF');

    // La phrase : le début en italique, la fin en très gros.
    var debut = '', fin = '';
    if (reglages.phrase === 'perso') fin = reglages.phrase_perso || 'Votre phrase ici';
    else {
      var ph = reglages.phrases.filter(function (x) { return x.code === reglages.phrase; })[0] || reglages.phrases[0];
      debut = ph.debut; fin = ph.fin;
    }
    document.getElementById('a2-debut').textContent = debut;
    document.getElementById('a2-fin').textContent = fin;

    // La carte du téléphone et la liste « En scannant ».
    document.getElementById('a2-carte-t').textContent = titreCarte().replace(/\.$/, '');
    var tamp = document.getElementById('a2-tamp');
    tamp.textContent = '';
    for (var t = 0; t < reglages.tampons; t++) tamp.appendChild(el('span', t < 3 ? 'ok' : ''));
    var liste = document.getElementById('a2-liste');
    liste.querySelectorAll('.a2-l').forEach(function (x) { x.remove(); });
    liste.appendChild(ligneA2('carte', 'Votre carte de fidélité sur votre téléphone'));
    if (aUneRecompense()) liste.appendChild(ligneA2('cadeau', titreCarte().replace(/\.$/, '')));
    liste.appendChild(ligneA2('sms', 'Un SMS quand un créneau se libère'));
    liste.appendChild(ligneA2('tel', 'Aucune appli à installer'));

    requestAnimationFrame(ajusterAffiche2);
  }

  // Taille : l'affiche remplit la place disponible ; le titre rétrécit s'il est long.
  function ajusterAffiche2() {
    var a2 = document.getElementById('affiche2');
    if (a2.hidden) return;
    var scene = document.getElementById('af-scene');
    var place = document.querySelector('.afb').clientWidth - 300 - 64;   // la colonne de gauche et l'espace
    var k = Math.min((scene.clientHeight - 8) / 1050, (place - 8) / 740, 1);
    if (window.innerWidth <= 1100) k = Math.min((scene.clientWidth - 8) / 740, .62);
    a2.style.setProperty('--k', Math.max(.3, k).toFixed(4));
    var boite = document.getElementById('a2-accroche');
    var gros = document.getElementById('a2-fin');
    var script = document.getElementById('a2-debut');
    for (var taille = 26; taille >= 18; taille -= 1) {
      script.style.fontSize = taille + 'px';
      if (script.scrollWidth <= script.clientWidth + 1 && script.scrollHeight <= 64) break;
    }
    for (var g = 54; g >= 26; g -= 2) {
      gros.style.fontSize = g + 'px';
      if (boite.scrollHeight <= boite.clientHeight + 1 && gros.scrollWidth <= gros.clientWidth + 1) break;
    }
  }
  window.addEventListener('resize', ajusterAffiche2);

  // La colonne de gauche ne doit jamais défiler : si elle déborde, on cache l'aide (sauf quand des choix sont ouverts).
  function serrerCote() {
    var cote = document.querySelector('.af-cote');
    if (!cote || !cote.offsetParent) return;
    cote.classList.remove('serre');
    if (cote.scrollHeight > cote.clientHeight + 1) cote.classList.add('serre');
  }
  window.addEventListener('resize', serrerCote);
  new MutationObserver(function () { requestAnimationFrame(serrerCote); })
    .observe(document.querySelector('.af-cote'), { attributes: true, subtree: true, attributeFilter: ['hidden'] });
  document.fonts && document.fonts.ready.then(function () { if (reglages) ajusterAffiche2(); });

  function dessinerLogo() {
    var zone = document.getElementById('af-zone');
    zone.textContent = '';
    if (reglages.a_un_logo) {
      var src = '/api/affiche/logo?v=' + Date.now();
      var img = el('img');
      img.src = src;
      img.alt = 'Votre logo';
      zone.appendChild(img);
      ['a2-logo', 'a2-m-logo'].forEach(function (id) { var i = document.getElementById(id); i.src = src; i.hidden = false; });
      document.getElementById('a2-mono').hidden = true;
      document.getElementById('a2-m').hidden = true;
    } else {
      ['a2-logo', 'a2-m-logo'].forEach(function (id) { var i = document.getElementById(id); i.hidden = true; i.removeAttribute('src'); });
      document.getElementById('a2-mono').hidden = false;
      document.getElementById('a2-m').hidden = false;
    }
    document.getElementById('af-retirer').hidden = !reglages.a_un_logo;
    logoVersion = Date.now();
    dessinerPage();
  }

  function construireChoix() {
    var phrases = document.getElementById('af-phrases');
    phrases.textContent = '';
    reglages.phrases.concat([{ code: 'perso' }]).forEach(function (ph) {
      var b = el('button', 'af-phrase');
      b.type = 'button';
      b.dataset.p = ph.code;
      b.appendChild(el('i'));
      var t = el('span');
      if (ph.code === 'perso') {
        t.textContent = 'Écrire ma propre phrase';
      } else {
        t.append(ph.debut + ' ');
        t.appendChild(el('em', '', ph.fin));
      }
      b.appendChild(t);
      b.addEventListener('click', function () {
        reglages.phrase = ph.code;
        dessinerAffiche();
        sauverAffiche();
        if (ph.code === 'perso') { placerPop(); document.getElementById('af-phrase-perso').focus(); }
        else fermerPop();
      });
      phrases.appendChild(b);
    });

    var recs = document.getElementById('af-recompenses');
    recs.textContent = '';
    [{ code: '', libelle: 'Aucune' }].concat(reglages.recompenses, [{ code: 'perso', libelle: 'La mienne' }]).forEach(function (r) {
      var b = el('button', '', r.code === 'dixieme' ? reglages.tampons + 'e visite offerte' : r.libelle);
      b.type = 'button';
      b.dataset.r = r.code;
      b.addEventListener('click', function () {
        reglages.recompense = r.code;
        dessinerAffiche();
        sauverAffiche();
        if (r.code === 'perso') { placerPop(); document.getElementById('af-recompense-perso').focus(); }
        else fermerPop();
      });
      recs.appendChild(b);
    });
  }

  async function chargerAffiche() {
    if (afficheChargee) return;
    try {
      reglages = await Fidia.api('/api/affiche');
      afficheChargee = true;
      document.getElementById('af-phrase-perso').value = reglages.phrase_perso;
      document.getElementById('af-recompense-perso').value = reglages.recompense_perso;
      document.getElementById('a2-qr').src = '/api/affiche/qr.svg';
      document.getElementById('pc-ouvrir').href = reglages.lien_scan;
      construireChoix();
      dessinerAffiche();
      dessinerLogo();
    } catch (err) {
      if (!sortirSiDeconnecte(err)) etatAffiche(err.message);
    }
  }

  function sauverAffiche() {
    clearTimeout(minuteurAffiche);
    etatAffiche('Enregistrement…');
    minuteurAffiche = setTimeout(async function () {
      try {
        var r = await Fidia.api('/api/affiche', {
          method: 'PUT',
          body: {
            couleur: reglages.couleur,
            phrase: reglages.phrase,
            phrase_perso: reglages.phrase_perso,
            recompense: reglages.recompense,
            recompense_perso: reglages.recompense_perso,
            tampons: reglages.tampons,
            page_prestations: reglages.page_prestations
          }
        });
        reglages.lien_scan = r.lien_scan;
        etatAffiche('Enregistré');
      } catch (err) {
        if (!sortirSiDeconnecte(err)) etatAffiche(err.message);
      }
    }, 500);
  }

  // On règle directement sur l'affiche : un clic sur la phrase ou la récompense ouvre ses choix à côté.
  var popOuvert = null;   // { zone, pop }
  var POPS = { 'a2-accroche': 'af-pop-phrase', 'a2-coupon': 'af-pop-rec' };

  // L'aide est rangée dans la colonne de gauche : plus rien à placer.
  function placerAide() {}
  // Les choix s'ouvrent dans la colonne de gauche, sous « Texte » : rien à placer.
  function placerPop() {}
  function fermerPop() {
    if (!popOuvert) return;
    popOuvert.pop.hidden = true;
    popOuvert.zone.classList.remove('actif');
    popOuvert.zone.setAttribute('aria-expanded', 'false');
    popOuvert = null;
  }
  function ouvrirPop(zone) {
    var memeZone = popOuvert && popOuvert.zone === zone;
    fermerPop();
    if (memeZone) return;
    var pop = document.getElementById(POPS[zone.id]);
    pop.hidden = false;
    zone.classList.add('actif');
    zone.setAttribute('aria-expanded', 'true');
    popOuvert = { zone: zone, pop: pop };
    placerPop();
    var choisi = pop.querySelector('[aria-pressed="true"]') || pop.querySelector('button');
    if (choisi) choisi.focus({ preventScroll: true });
  }
  Object.keys(POPS).forEach(function (id) {
    var zone = document.getElementById(id);
    zone.addEventListener('click', function () { ouvrirPop(zone); });
    zone.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ouvrirPop(zone); }
    });
  });
  document.addEventListener('click', function (e) {
    if (!popOuvert) return;
    if (popOuvert.pop.contains(e.target) || popOuvert.zone.contains(e.target)) return;
    fermerPop();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && popOuvert) { var z = popOuvert.zone; fermerPop(); z.focus(); }
  });
  window.addEventListener('resize', placerPop);

  document.querySelectorAll('#af-couleurs button').forEach(function (b) {
    b.addEventListener('click', function () {
      reglages.couleur = b.dataset.c;
      dessinerAffiche();
      sauverAffiche();
    });
  });
  document.getElementById('af-phrase-perso').addEventListener('input', function (e) {
    reglages.phrase_perso = e.target.value;
    dessinerAffiche();
    sauverAffiche();
  });
  document.getElementById('af-recompense-perso').addEventListener('input', function (e) {
    reglages.recompense_perso = e.target.value;
    dessinerAffiche();
    sauverAffiche();
  });

  // Logo : on le réduit dans le navigateur (512 px max) avant de l'envoyer.
  function reduireImage(fichier) {
    return new Promise(function (resoudre, rejeter) {
      var lecteur = new FileReader();
      lecteur.onerror = function () { rejeter(new Error('Impossible de lire cette image.')); };
      lecteur.onload = function () {
        var img = new Image();
        img.onerror = function () { rejeter(new Error('Ce fichier n’est pas une image lisible.')); };
        img.onload = function () {
          var cote = 512;
          var echelle = Math.min(1, cote / Math.max(img.width, img.height));
          var canvas = document.createElement('canvas');
          canvas.width = Math.round(img.width * echelle);
          canvas.height = Math.round(img.height * echelle);
          canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
          resoudre(canvas.toDataURL('image/png'));
        };
        img.src = lecteur.result;
      };
      lecteur.readAsDataURL(fichier);
    });
  }

  document.getElementById('af-fichier').addEventListener('change', async function (e) {
    var fichier = e.target.files[0];
    e.target.value = '';
    if (!fichier) return;
    if (!/^image\/(png|jpeg|webp)$/.test(fichier.type)) return etatAffiche('Choisissez une image PNG, JPEG ou WebP.');
    if (fichier.size > 10 * 1024 * 1024) return etatAffiche('Cette image dépasse 10 Mo.');
    etatAffiche('Envoi du logo…');
    try {
      var image = await reduireImage(fichier);
      await Fidia.api('/api/affiche/logo', { method: 'PUT', body: { image: image } });
      reglages.a_un_logo = true;
      dessinerLogo();
      etatAffiche('Logo ajouté');
    } catch (err) {
      if (!sortirSiDeconnecte(err)) etatAffiche(err.message);
    }
  });

  document.getElementById('af-retirer').addEventListener('click', async function () {
    try {
      await Fidia.api('/api/affiche/logo', { method: 'DELETE' });
      reglages.a_un_logo = false;
      dessinerLogo();
      etatAffiche('Logo retiré');
    } catch (err) {
      if (!sortirSiDeconnecte(err)) etatAffiche(err.message);
    }
  });

  // ---------- La page client (dans Mon affiche) ----------
  // Même dessin que la vraie page : le commerçant voit exactement ce que voient ses clients.
  var apercu = document.getElementById('pc-apercu');
  var pcPop = document.getElementById('pc-pop');
  var vueStudio = 'affiche';
  var zoneOuverte = null;
  var logoVersion = Date.now();

  function titreCarte() {
    var n = reglages.tampons;
    if (reglages.recompense === 'dixieme') return 'La ' + n + 'e visite vous est offerte.';
    if (reglages.recompense === 'moins10') return '-10 % après ' + n + ' visites.';
    if (reglages.recompense === 'perso' && reglages.recompense_perso.trim()) return reglages.recompense_perso.trim() + ' après ' + n + ' visites.';
    return 'Vos visites chez ' + commerce.nom + '.';
  }
  function aUneRecompense() {
    return reglages.recompense === 'dixieme' || reglages.recompense === 'moins10' ||
      (reglages.recompense === 'perso' && !!reglages.recompense_perso.trim());
  }

  function prestationsProposees() {
    var choix = reglages.page_prestations;
    return commerce.prestations.filter(function (p) { return !choix || choix.indexOf(p.id) !== -1; });
  }

  function dessinerPage() {
    if (!reglages || vueStudio !== 'page') return;
    FidiaCarte.dessiner(apercu, {
      commerce: {
        nom: commerce.nom, metier: reglages.metier_libelle, metier_code: reglages.metier || commerce.metier, ville: commerce.ville,
        couleur: reglages.couleur, titre: titreCarte(), tampons: reglages.tampons, recompense: aUneRecompense(),
        recompense_case: reglages.recompense === 'dixieme' ? 'offert' : reglages.recompense === 'moins10' ? '-10 %' : 'cadeau',
        prestations: prestationsProposees().map(function (p) { return { id: p.id, nom: p.nom }; })
      },
      logo: reglages.a_un_logo ? '/api/affiche/logo?v=' + logoVersion : '',
      etat: 'nouveau',
      apercu: true
    });
    FidiaCarte.ajuster(apercu);
    if (zoneOuverte) {
      var z = apercu.querySelector('[data-zone="' + zoneOuverte + '"]');
      if (z) z.classList.add('actif');
    }
    placerPcPop();
    placerPcAide();
  }

  function placerPcAide() {}

  function choixPop(libelle, actif, quandClic) {
    var b = el('button', '', libelle);
    b.type = 'button';
    b.setAttribute('aria-pressed', actif ? 'true' : 'false');
    b.addEventListener('click', quandClic);
    return b;
  }

  function remplirPcPop() {
    pcPop.textContent = '';
    var liste = el('div', 'af-recompenses');
    if (zoneOuverte === 'titre') {
      pcPop.appendChild(el('p', 'pc-k', 'La récompense'));
      [['', 'Aucune'], ['dixieme', reglages.tampons + 'e visite offerte'], ['moins10', '-10 % sur la visite suivante'], ['perso', 'La mienne']].forEach(function (r) {
        liste.appendChild(choixPop(r[1], reglages.recompense === r[0], function () {
          reglages.recompense = r[0];
          dessinerAffiche();
          sauverAffiche();
          if (r[0] === 'perso') { remplirPcPop(); placerPcPop(); pcPop.querySelector('input.af-champ').focus(); } else fermerPcPop();
        }));
      });
      pcPop.appendChild(liste);
      var champ = el('input', 'af-champ');
      champ.maxLength = 40;
      champ.placeholder = 'Ex. Un soin des mains offert';
      champ.setAttribute('aria-label', 'Votre récompense');
      champ.value = reglages.recompense_perso;
      champ.hidden = reglages.recompense !== 'perso';
      champ.addEventListener('input', function () {
        reglages.recompense_perso = champ.value;
        document.getElementById('af-recompense-perso').value = champ.value;
        dessinerAffiche();
        sauverAffiche();
      });
      pcPop.appendChild(champ);
      pcPop.appendChild(el('p', 'pc-note', 'La même récompense apparaît sur votre affiche.'));
    } else if (zoneOuverte === 'tampons') {
      pcPop.appendChild(el('p', 'pc-k', 'Nombre de visites pour la récompense'));
      [5, 8, 10].forEach(function (n) {
        liste.appendChild(choixPop(n + ' visites', reglages.tampons === n, function () {
          reglages.tampons = n;
          construireChoix();
          dessinerAffiche();
          sauverAffiche();
          fermerPcPop();
        }));
      });
      pcPop.appendChild(liste);
    } else if (zoneOuverte === 'prestations') {
      pcPop.appendChild(el('p', 'pc-k', 'Prestations proposées au client'));
      var boite = el('div', 'pc-coches');
      commerce.prestations.forEach(function (p) {
        var lab = el('label', 'pc-coche');
        var c = el('input');
        c.type = 'checkbox';
        c.checked = !reglages.page_prestations || reglages.page_prestations.indexOf(p.id) !== -1;
        c.addEventListener('change', function () {
          var coches = [];
          boite.querySelectorAll('input').forEach(function (x, i) { if (x.checked) coches.push(commerce.prestations[i].id); });
          reglages.page_prestations = coches.length === commerce.prestations.length ? null : coches;
          dessinerPage();
          sauverAffiche();
        });
        lab.append(c, el('span', '', p.nom));
        boite.appendChild(lab);
      });
      pcPop.appendChild(boite);
      pcPop.appendChild(el('p', 'pc-note', '« Autre » est toujours proposé.'));
    }
  }

  function ouvrirPcPop(zone) {
    zoneOuverte = zoneOuverte === zone ? null : zone;
    if (!zoneOuverte) return fermerPcPop();
    remplirPcPop();
    pcPop.hidden = false;
    dessinerPage();
    var actif = pcPop.querySelector('[aria-pressed="true"], input');
    if (actif) actif.focus({ preventScroll: true });
  }
  function fermerPcPop() {
    zoneOuverte = null;
    pcPop.hidden = true;
    apercu.querySelectorAll('.actif').forEach(function (z) { z.classList.remove('actif'); });
  }
  function placerPcPop() {}   // les choix s'ouvrent dans la colonne de gauche


  apercu.addEventListener('click', function (e) {
    var z = e.target.closest('[data-zone]');
    if (z) ouvrirPcPop(z.dataset.zone);
  });
  document.addEventListener('click', function (e) {
    if (pcPop.hidden) return;
    // composedPath : l'élément cliqué peut avoir été redessiné entre-temps.
    var chemin = e.composedPath();
    if (chemin.indexOf(pcPop) !== -1 || chemin.indexOf(apercu) !== -1) return;
    fermerPcPop();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !pcPop.hidden) fermerPcPop(); });
  window.addEventListener('resize', function () { if (vueStudio === 'page') dessinerPage(); });

  // L'affiche ou la page client
  document.querySelectorAll('.af-seg button').forEach(function (b) {
    b.addEventListener('click', function () {
      vueStudio = b.dataset.vue;
      document.querySelectorAll('.af-seg button').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      var page = vueStudio === 'page';
      document.getElementById('af-scene').hidden = page;
      document.getElementById('pc-scene').hidden = !page;
      document.getElementById('af-imprimer').hidden = page;
      document.getElementById('af-pdf').hidden = page;
      document.getElementById('pc-ouvrir').hidden = !page;
      document.getElementById('af-aide').hidden = page;
      document.getElementById('pc-aide').hidden = !page;
      document.getElementById('af-lab-couleur').textContent = page ? 'Couleur de la carte' : 'Couleur';
      fermerPop();
      fermerPcPop();
      if (page) dessinerPage(); else requestAnimationFrame(function () { placerAide(); ajusterAffiche2(); });
    });
  });

  // PDF et impression : le navigateur imprime seulement l'affiche, au format A5.
  // Pour un PDF, choisir « Enregistrer au format PDF » dans la fenêtre d'impression.
  document.getElementById('af-pdf').addEventListener('click', function () {
    Fidia.toast('Choisissez « Enregistrer au format PDF »');
    setTimeout(function () { window.print(); }, 400);
  });
  document.getElementById('af-imprimer').addEventListener('click', function () { window.print(); });

  // ---------- Mon commerce ----------

  var form = document.getElementById('form-commerce');

  // La pause du commerçant : visible seulement avec l'agenda, et la fin toujours après le début.
  function majPause() {
    var actif = form.agenda_actif.checked, debut = Number(form.pause_debut.value);
    document.getElementById('cm-places').hidden = !actif;
    document.getElementById('cm-pause').hidden = !actif;
    document.getElementById('cm-pause-fin').hidden = !debut;
    if (debut && Number(form.pause_fin.value) <= debut) form.pause_fin.value = String(debut + (debut < 960 ? 60 : 30));
  }
  form.pause_debut.addEventListener('change', majPause);
  // Ces réglages sont dans la ligne à cocher : toucher leur texte ne doit pas décocher l'agenda.
  ['cm-places', 'cm-pause'].forEach(function (id) {
    document.getElementById(id).addEventListener('click', function (e) { if (e.target.tagName !== 'SELECT') e.preventDefault(); });
  });
  form.pause_fin.addEventListener('change', majPause);

  var erreurCommerce = document.getElementById('erreur-commerce');

  // L'avis Google n'a de sens qu'avec un lien : sans lien, la case est grisée.
  function majAvis() {
    var lien = /^https:\/\//.test(form.lien_avis_google.value.trim());
    form.avis_actif.disabled = !lien;
    document.getElementById('cm-avis').classList.toggle('off', !lien);
  }
  form.lien_avis_google.addEventListener('input', majAvis);

  // L'onglet Agenda n'existe que si l'agenda est activé. Les cases s'enregistrent tout de suite.
  function majAgendaOnglet() {
    document.getElementById('tab-agenda').hidden = !(commerce && commerce.agenda_actif);
    majPause();
  }
  ['agenda_actif', 'avis_actif', 'places', 'bilan_mail'].forEach(function (n) {
    form[n].addEventListener('change', function () {
      majPause();
      form.requestSubmit();
    });
  });

  form.addEventListener('submit', async function (e) {
    e.preventDefault();
    Fidia.cacherErreur(erreurCommerce);
    var bouton = form.querySelector('button');
    bouton.disabled = true;
    try {
      var prestations = commerce.prestations;
      commerce = await Fidia.api('/api/moi', {
        method: 'PUT',
        body: {
          nom: form.nom.value,
          ville: form.ville.value,
          lien_avis_google: form.lien_avis_google.value,
          avis_actif: form.avis_actif.checked,
          agenda_actif: form.agenda_actif.checked,
          heure_ouverture: Number(form.heure_ouverture.value),
          heure_fermeture: Number(form.heure_fermeture.value),
          pause_debut: Number(form.pause_debut.value),
          pause_fin: Number(form.pause_fin.value),
          places: Number(form.places.value),
          bilan_mail: form.bilan_mail.checked,
          delai_tampons_jours: Number(form.delai_tampons_jours.value)
        }
      });
      commerce.prestations = commerce.prestations || prestations;
      remplirEnTete();
      majAgendaOnglet();
      Fidia.toast('Enregistré');
    } catch (err) {
      if (!sortirSiDeconnecte(err)) Fidia.afficherErreur(erreurCommerce, err.message);
    } finally {
      bouton.disabled = false;
    }
  });

  // ---------- Mon commerce : Infos | Fermetures ----------
  // Un calendrier : on touche un jour (ou on glisse) pour choisir des jours, puis on enregistre.
  // Ces jours-là, aucun SMS ne part : ils attendent la réouverture.

  var FE = { d: null, mois: null, debut: null, fin: null, glisse: false, choisie: null, apercu: null };
  var MOIS_LONGS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  var JOURS_LETTRES = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
  var JOURS_NOMS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'];

  function isoDe(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function dateLongue(iso) { var d = dateDe(iso); return d.getDate() + (d.getDate() === 1 ? 'er' : '') + ' ' + MOIS_LONGS[d.getMonth()]; }
  function jourSemaine(iso) { return (dateDe(iso).getDay() + 6) % 7; } // 0 = lundi
  function periodeTexte(a, b) {
    if (a === b) return 'Le ' + dateLongue(a);
    var da = dateDe(a), db = dateDe(b);
    if (da.getMonth() === db.getMonth() && da.getFullYear() === db.getFullYear()) {
      return 'Du ' + da.getDate() + (da.getDate() === 1 ? 'er' : '') + ' au ' + dateLongue(b);
    }
    return 'Du ' + dateLongue(a) + ' au ' + dateLongue(b);
  }

  function basculerCommerce(fermetures) {
    document.querySelectorAll('#cm-seg button').forEach(function (b) {
      b.classList.toggle('on', b.dataset.partie === (fermetures ? 'fermetures' : 'infos'));
    });
    document.getElementById('form-commerce').hidden = fermetures;
    document.getElementById('cm-fermetures').hidden = !fermetures;
    document.getElementById('vue-commerce').classList.toggle('cm-large', fermetures);
    document.getElementById('cm-titre').innerHTML = fermetures ? 'Vos <em>fermetures.</em>' : 'Votre <em>commerce.</em>';
    document.getElementById('cm-intro').textContent = fermetures
      ? 'Touchez un jour pour le fermer, ou glissez pour en fermer plusieurs. Ces jours-là, aucun SMS ne part.'
      : 'Ces informations apparaissent dans les messages envoyés à vos clients.';
    if (fermetures) chargerFermetures();
  }

  async function chargerFermetures() {
    try {
      FE.d = await Fidia.api('/api/fermetures');
      if (!aujourdhui) aujourdhui = FE.d.aujourdhui;
      if (!FE.mois) { var t = dateDe(aujourdhui); FE.mois = new Date(t.getFullYear(), t.getMonth(), 1); }
      dessinerFermetures();
    } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
  }

  function fermetureDu(iso) {
    return FE.d.fermetures.find(function (f) { return f.debut <= iso && iso <= f.fin; }) || null;
  }
  function raye(iso) {
    var j = jourSemaine(iso);
    return j === 6 || FE.d.jours_fermes.indexOf(j) !== -1 || !!FE.d.feries[iso];
  }
  function dansChoix(iso) {
    if (!FE.debut) return false;
    var a = FE.debut, b = FE.fin || FE.debut;
    if (a > b) { var x = a; a = b; b = x; }
    return a <= iso && iso <= b;
  }

  function dessinerFermetures() {
    var m = FE.mois;
    document.getElementById('fe-mois').textContent = MOIS_LONGS[m.getMonth()].replace(/^./, function (c) { return c.toUpperCase(); }) + ' ' + m.getFullYear();
    var t = dateDe(aujourdhui);
    document.getElementById('fe-avant').disabled = m.getFullYear() === t.getFullYear() && m.getMonth() === t.getMonth();
    var grille = document.getElementById('fe-grille');
    grille.textContent = '';
    JOURS_LETTRES.forEach(function (l) { grille.appendChild(el('span', 'fe-l', l)); });
    var decalage = (m.getDay() + 6) % 7;
    for (var i = 0; i < decalage; i++) grille.appendChild(el('span'));
    var nb = new Date(m.getFullYear(), m.getMonth() + 1, 0).getDate();
    for (var d = 1; d <= nb; d++) {
      var iso = isoDe(new Date(m.getFullYear(), m.getMonth(), d));
      var b = el('button', 'fe-j', String(d));
      b.type = 'button';
      b.dataset.iso = iso;
      var f = fermetureDu(iso);
      if (iso < aujourdhui) b.classList.add('passe');
      if (iso === aujourdhui) b.classList.add('auj');
      if (f) {
        b.classList.add('ferme');
        if (iso === f.debut || jourSemaine(iso) === 0) b.classList.add('deb');
        if (iso === f.fin || jourSemaine(iso) === 6) b.classList.add('fin');
      } else if (raye(iso)) b.classList.add('raye');
      if (dansChoix(iso)) b.classList.add('choix');
      if (FE.choisie && f && f.id === FE.choisie.id) b.classList.add('vue');
      var titre = FE.d.feries[iso] || (jourSemaine(iso) === 6 ? 'Dimanche : jamais de SMS' : FE.d.jours_fermes.indexOf(jourSemaine(iso)) !== -1 ? 'Fermé chaque ' + JOURS_NOMS[jourSemaine(iso)] : '');
      if (f) titre = (f.motif || 'Fermé') + ' · ' + periodeTexte(f.debut, f.fin);
      if (titre) b.title = titre;
      grille.appendChild(b);
    }
    dessinerCote();
  }

  // Choisir des jours : appuyer, glisser, relâcher. Un simple toucher choisit un jour, un 2e toucher étend.
  var grilleFe = document.getElementById('fe-grille');
  grilleFe.addEventListener('pointerdown', function (e) {
    var b = e.target.closest('.fe-j');
    if (!b || b.classList.contains('passe')) return;
    var f = fermetureDu(b.dataset.iso);
    if (f) { FE.choisie = f; FE.debut = FE.fin = null; FE.apercu = null; dessinerFermetures(); return; }
    FE.choisie = null;
    if (FE.debut && !FE.glisse && FE.fin === FE.debut && b.dataset.iso !== FE.debut) {
      FE.fin = b.dataset.iso;          // 2e toucher : on étend jusqu'à ce jour
    } else {
      FE.debut = FE.fin = b.dataset.iso;
      FE.glisse = true;
      grilleFe.setPointerCapture && grilleFe.setPointerCapture(e.pointerId);
    }
    dessinerFermetures();
  });
  grilleFe.addEventListener('pointermove', function (e) {
    if (!FE.glisse) return;
    var b = document.elementFromPoint(e.clientX, e.clientY);
    b = b && b.closest ? b.closest('.fe-j') : null;
    if (!b || b.classList.contains('passe') || b.dataset.iso === FE.fin) return;
    FE.fin = b.dataset.iso;
    dessinerFermetures();
  });
  function finGlisse() {
    if (!FE.glisse) return;
    FE.glisse = false;
    if (FE.debut) chargerApercu();
  }
  grilleFe.addEventListener('pointerup', finGlisse);
  grilleFe.addEventListener('pointercancel', finGlisse);

  async function chargerApercu() {
    var a = FE.debut, b = FE.fin || FE.debut;
    if (a > b) { var x = a; a = b; b = x; }
    FE.apercu = null;
    dessinerCote();
    try {
      var r = await Fidia.api('/api/fermetures/apercu?debut=' + a + '&fin=' + b);
      if (FE.debut) { FE.apercu = r; dessinerCote(); }
    } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
  }

  function dessinerCote() {
    var cote = document.getElementById('fe-cote');
    cote.textContent = '';
    var haut = el('div', 'fe-haut');
    if (FE.debut) {
      var a = FE.debut, b = FE.fin || FE.debut;
      if (a > b) { var x = a; a = b; b = x; }
      var n = Math.round((dateDe(b) - dateDe(a)) / 86400000) + 1;
      haut.append(el('h3', '', periodeTexte(a, b)), el('p', 'fe-mut', 'Fidia ne relancera personne pendant ' + (n > 1 ? 'ces ' + n + ' jours.' : 'ce jour.')));
      var note = el('p', 'fe-note');
      if (!FE.apercu) note.textContent = '…';
      else if (FE.apercu.sms) {
        note.append(el('b', '', FE.apercu.sms + ' SMS'), ' prévu' + (FE.apercu.sms > 1 ? 's' : '') + ' ' + (n > 1 ? 'pendant ces jours' : 'ce jour-là') + ' partir' + (FE.apercu.sms > 1 ? 'ont' : 'a') + ' le ', el('b', '', JOURS_NOMS[jourSemaine(FE.apercu.reouverture)] + ' ' + dateLongue(FE.apercu.reouverture)), '.');
      } else {
        note.append('Aucun SMS prévu ' + (n > 1 ? 'ces jours-là' : 'ce jour-là') + '. Réouverture le ', el('b', '', JOURS_NOMS[jourSemaine(FE.apercu.reouverture)] + ' ' + dateLongue(FE.apercu.reouverture)), '.');
      }
      var champ = el('label', 'fe-champ');
      var motif = el('input', 'input');
      motif.maxLength = 80;
      motif.placeholder = 'Vacances, formation…';
      champ.append(el('span', '', 'Motif (pour vous)'), motif);
      var actions = el('div', 'fe-actions');
      var ok = el('button', 'bouton', n > 1 ? 'Fermer ces jours' : 'Fermer ce jour');
      var annuler = el('button', 'cs-mini', 'Annuler');
      ok.type = annuler.type = 'button';
      ok.addEventListener('click', async function () {
        ok.disabled = true;
        try {
          FE.d = await Fidia.api('/api/fermetures', { method: 'POST', body: { debut: a, fin: b, motif: motif.value } });
          FE.debut = FE.fin = null; FE.apercu = null;
          dessinerFermetures();
          Fidia.toast('Jours fermés enregistrés');
        } catch (err) { ok.disabled = false; if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
      });
      annuler.addEventListener('click', function () { FE.debut = FE.fin = null; FE.apercu = null; dessinerFermetures(); });
      actions.append(ok, annuler);
      haut.append(note, champ, actions);
    } else if (FE.choisie) {
      var f = FE.choisie;
      haut.append(el('h3', '', periodeTexte(f.debut, f.fin)), el('p', 'fe-mut', f.motif || 'Fermé'));
      var n2 = el('p', 'fe-note');
      n2.append('Les SMS prévus pendant ces jours partiront le ', el('b', '', JOURS_NOMS[jourSemaine(f.reouverture)] + ' ' + dateLongue(f.reouverture)), '.');
      var act = el('div', 'fe-actions');
      var rouvrir = el('button', 'cs-mini', 'Rouvrir ces jours');
      var retour = el('button', 'cs-mini', 'Fermer');
      rouvrir.type = retour.type = 'button';
      rouvrir.addEventListener('click', async function () {
        rouvrir.disabled = true;
        try {
          FE.d = await Fidia.api('/api/fermetures/' + f.id, { method: 'DELETE' });
          FE.choisie = null;
          dessinerFermetures();
          Fidia.toast('Jours rouverts');
        } catch (err) { rouvrir.disabled = false; if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
      });
      retour.addEventListener('click', function () { FE.choisie = null; dessinerFermetures(); });
      act.append(rouvrir, retour);
      haut.append(n2, act);
    } else {
      haut.append(el('h3', '', 'À venir'));
      if (!FE.d.fermetures.length) haut.appendChild(el('p', 'fe-mut', 'Aucune fermeture prévue. Touchez des jours dans le calendrier pour en ajouter.'));
      var liste = el('div', 'fe-liste');
      FE.d.fermetures.slice(0, 4).forEach(function (f) {
        var l = el('button', 'fe-ligne');
        l.type = 'button';
        l.append(el('b', '', periodeTexte(f.debut, f.fin)), el('small', '', f.motif || 'Fermé'));
        l.addEventListener('click', function () {
          FE.choisie = f;
          var d = dateDe(f.debut);
          FE.mois = new Date(d.getFullYear(), d.getMonth(), 1);
          dessinerFermetures();
        });
        liste.appendChild(l);
      });
      if (FE.d.fermetures.length > 4) liste.appendChild(el('p', 'fe-mut', 'et ' + (FE.d.fermetures.length - 4) + ' autre' + (FE.d.fermetures.length > 5 ? 's' : '') + ' plus tard'));
      haut.appendChild(liste);
    }
    cote.appendChild(haut);

    // Les jours fermés chaque semaine.
    var bas = el('div', 'fe-semaine');
    bas.appendChild(el('h4', '', 'Fermé chaque semaine'));
    var rangee = el('div', 'fe-jours');
    JOURS_LETTRES.forEach(function (l, j) {
      var b = el('button', 'fe-js' + (j === 6 || FE.d.jours_fermes.indexOf(j) !== -1 ? ' off' : ''), l);
      b.type = 'button';
      b.title = j === 6 ? 'Le dimanche, jamais de SMS' : (FE.d.jours_fermes.indexOf(j) !== -1 ? 'Rouvrir le ' : 'Fermer le ') + JOURS_NOMS[j];
      b.setAttribute('aria-pressed', String(j === 6 || FE.d.jours_fermes.indexOf(j) !== -1));
      if (j === 6) b.disabled = true;
      else b.addEventListener('click', async function () {
        var jours = FE.d.jours_fermes.slice();
        var k = jours.indexOf(j);
        if (k === -1) jours.push(j); else jours.splice(k, 1);
        try {
          FE.d = await Fidia.api('/api/fermetures/semaine', { method: 'PUT', body: { jours: jours } });
          dessinerFermetures();
        } catch (err) { if (!sortirSiDeconnecte(err)) Fidia.toast(err.message); }
      });
      rangee.appendChild(b);
    });
    bas.appendChild(rangee);
    var fermes = FE.d.jours_fermes.map(function (j) { return JOURS_NOMS[j]; });
    bas.appendChild(el('p', 'fe-mut', fermes.length
      ? 'Fermé le ' + fermes.join(' et le ') + ' et le dimanche : les SMS de ces jours partent le jour ouvert suivant.'
      : 'Le dimanche, Fidia n\u2019envoie jamais de SMS.'));
    cote.appendChild(bas);
  }

  document.getElementById('fe-avant').addEventListener('click', function () { FE.mois = new Date(FE.mois.getFullYear(), FE.mois.getMonth() - 1, 1); dessinerFermetures(); });
  document.getElementById('fe-apres').addEventListener('click', function () { FE.mois = new Date(FE.mois.getFullYear(), FE.mois.getMonth() + 1, 1); dessinerFermetures(); });

  document.getElementById('sortir').addEventListener('click', async function () {
    try { await Fidia.api('/api/auth/deconnexion', { method: 'POST' }); } catch (e) { /* on sort quand même */ }
    location.replace('/connexion');
  });

  // ---------- Démarrage ----------

  async function demarrer() {
    try {
      var resultats = await Promise.all([Fidia.api('/api/moi'), null, chargerPeriode(TDB.periode)]);
      commerce = resultats[0];

      form.nom.value = commerce.nom;
      document.getElementById('cm-metier').textContent = commerce.metier_libelle;
      form.ville.value = commerce.ville;
      form.lien_avis_google.value = commerce.lien_avis_google;
      form.avis_actif.checked = commerce.avis_actif !== false;
      form.agenda_actif.checked = !!commerce.agenda_actif;
      form.heure_ouverture.value = String(commerce.heure_ouverture || 9);
      form.heure_fermeture.value = String(commerce.heure_fermeture || 19);
      form.places.value = String(commerce.places || 1);
      form.pause_debut.value = String(commerce.pause_debut || 0);
      form.pause_fin.value = String(commerce.pause_fin || 840);
      majPause();
      form.bilan_mail.checked = commerce.bilan_mail !== false;
      var delai = commerce.delai_tampons_jours === undefined ? 3 : commerce.delai_tampons_jours;
      if (!form.delai_tampons_jours.querySelector('option[value="' + delai + '"]')) {
        var o = el('option', '', delai + ' jours');
        o.value = String(delai);
        form.delai_tampons_jours.appendChild(o);
      }
      form.delai_tampons_jours.value = String(delai);
      majAvis();
      majAgendaOnglet();

      remplirEnTete();
      dessinerResultats(resultats[2]);
      setTimeout(prechargerAutres, 1500);
      demarrerPrestations();
      chargerPastille();

      document.getElementById('chargement').hidden = true;
      document.getElementById('cpt').hidden = false;
      var onglet = location.hash.replace('#', '');
      if (new URLSearchParams(location.search).has('bienvenue')) {
        onglet = 'prestations';
        Fidia.toast('Bienvenue ! Vérifiez vos prestations et leurs prix.');
      }
      ouvrir(onglet || 'comptoir', !onglet);
    } catch (err) {
      if (sortirSiDeconnecte(err)) return;
      document.getElementById('chargement').textContent = err.message;
    }
  }

  demarrer();
})();
