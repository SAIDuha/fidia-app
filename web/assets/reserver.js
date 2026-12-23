// La page du lien reçu par SMS : 3 heures proposées, ou toutes les heures libres, ou une autre prestation.
(function () {
  var page = document.getElementById('page');
  var code = decodeURIComponent(location.pathname.split('/')[2] || '');
  var base = '/api/r/' + encodeURIComponent(code);
  var JOURS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
  var COURTS = ['Dim.', 'Lun.', 'Mar.', 'Mer.', 'Jeu.', 'Ven.', 'Sam.'];
  var MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  var d = null;          // ce que dit le serveur
  var prestation = null; // celle choisie sur la page (vide : celle que Fidia connaît)

  function el(nom, classe, texte) {
    var e = document.createElement(nom);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    if (nom === 'button') e.type = 'button';
    return e;
  }
  function jourDe(iso) { var p = iso.slice(0, 10).split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function heureFr(hhmm) { var p = hhmm.split(':'); return +p[0] + ' h' + (p[1] !== '00' ? ' ' + p[1] : ''); }
  function dureeFr(m) { var h = Math.floor(m / 60), r = m % 60; return h ? h + ' h' + (r ? ' ' + (r < 10 ? '0' : '') + r : '') : r + ' min'; }
  function jourLong(iso) { var j = jourDe(iso); var n = JOURS[j.getDay()]; return n.charAt(0).toUpperCase() + n.slice(1) + ' ' + j.getDate() + ' ' + MOIS[j.getMonth()]; }

  function ecran(debut, fin) {
    page.textContent = '';
    page.appendChild(el('p', 'nom', d ? d.commerce.nom : 'Fidia'));
    var h1 = el('h1', '', debut + ' ');
    h1.appendChild(el('em', '', fin));
    page.appendChild(h1);
    window.scrollTo(0, 0);
  }
  function pied() { var p = el('div', 'pied'); page.appendChild(p); return p; }
  function lignePresta(p) {
    var l = el('div', 'presta');
    var g = el('div');
    if (p) g.append(el('b', '', p.nom), ' ', el('span', '', dureeFr(p.duree)));
    else g.append(el('span', '', 'Votre rendez-vous'));
    l.appendChild(g);
    if (d.prestations.length > (p ? 1 : 0)) {
      var b = el('button', '', p ? 'Changer' : 'Préciser');
      b.addEventListener('click', ecranPrestations);
      l.appendChild(b);
    }
    page.appendChild(l);
  }
  function erreur(message) {
    var e = page.querySelector('.erreur');
    if (!e) { e = el('p', 'erreur'); e.setAttribute('role', 'alert'); page.insertBefore(e, page.querySelector('.pied')); }
    e.textContent = message;
  }

  async function charger() {
    try {
      d = await Fidia.api(base + (prestation ? '?prestation_id=' + prestation.id : ''));
    } catch (err) {
      ecran(err.statut === 404 ? 'Ce lien' : 'Oups,', err.statut === 404 ? 'n\u2019est plus valable.' : 'ça ne répond pas.');
      page.appendChild(el('p', 'sous', err.statut === 404 ? 'Contactez directement votre commerçant.' : err.message));
      if (err.statut !== 404) {
        var r = el('button', 'gros', 'Réessayer');
        r.addEventListener('click', charger);
        pied().appendChild(r);
      }
      return;
    }
    document.title = 'Rendez-vous · ' + d.commerce.nom;
    if (d.rdv) return ecranReserve();
    if (!d.ouvert) {
      ecran('Ce lien', 'n\u2019est plus valable.');
      page.appendChild(el('p', 'sous', 'Pour prendre rendez-vous, contactez ' + d.commerce.nom + '.'));
      return;
    }
    ecranPropositions();
  }

  // 1. Les 3 heures proposées
  function ecranPropositions() {
    ecran(d.prenom + ', on vous garde', 'une\u00a0place\u00a0?');
    lignePresta(d.prestation);
    var liste = el('div', 'liste');
    d.heures.forEach(function (h) {
      var b = el('button', 'choix');
      b.append(el('span', '', jourLong(h)), el('b', '', heureFr(h.slice(11, 16))));
      b.addEventListener('click', function () { reserver(h, b); });
      liste.appendChild(b);
    });
    page.appendChild(liste);
    if (!d.heures.length) page.appendChild(el('p', 'sous', 'Plus rien de libre en ce moment. Contactez ' + d.commerce.nom + '.'));
    else {
      var p = pied(), t = el('button', 'gros clair', 'Voir toutes les heures');
      t.addEventListener('click', ecranHeures);
      p.appendChild(t);
    }
  }

  // 2. Une autre prestation
  function ecranPrestations() {
    ecran('Vous venez', 'pour\u00a0quoi\u00a0?');
    var actuelle = prestation || d.prestation;
    var liste = el('div', 'liste');
    d.prestations.forEach(function (x) {
      var b = el('button', 'choix p' + (actuelle && x.id === actuelle.id ? ' on' : ''));
      b.append(el('b', '', x.nom), el('small', '', dureeFr(x.duree)));
      b.addEventListener('click', function () { prestation = x; ecranHeures(); });
      liste.appendChild(b);
    });
    page.appendChild(liste);
    retour();
  }
  function retour() {
    var b = el('button', 'texte', 'Retour');
    b.addEventListener('click', charger);
    (page.querySelector('.pied') || pied()).appendChild(b);
  }

  // 3. Toutes les heures libres, jour par jour
  async function ecranHeures() {
    var v;
    try {
      v = await Fidia.api(base + '/heures' + (prestation || d.prestation ? '?prestation_id=' + (prestation || d.prestation).id : ''));
    } catch (err) { erreur(err.message); return; }
    var premier = v.jours.findIndex(function (j) { return j.heures.length; });
    var semaine = premier < 0 ? 0 : Math.floor(premier / 5), jour = premier, heure = null;
    var pages = Math.ceil(v.jours.length / 5);

    function dessiner() {
      ecran('Quelle heure', 'vous\u00a0va\u00a0?');
      lignePresta(v.prestation);
      if (premier < 0) {
        page.appendChild(el('p', 'sous', 'Rien de libre dans les 3 prochaines semaines. Contactez ' + d.commerce.nom + '.'));
        retour();
        return;
      }
      var bande = el('div', 'jours');
      v.jours.slice(semaine * 5, semaine * 5 + 5).forEach(function (j, i) {
        var n = semaine * 5 + i, date = jourDe(j.date);
        var b = el('button', n === jour ? 'on' : '');
        b.append(COURTS[date.getDay()], el('b', '', String(date.getDate())));
        b.disabled = !j.heures.length;
        b.setAttribute('aria-label', jourLong(j.date) + (j.heures.length ? '' : ', rien de libre'));
        b.setAttribute('aria-pressed', n === jour ? 'true' : 'false');
        b.addEventListener('click', function () { jour = n; heure = null; dessiner(); });
        bande.appendChild(b);
      });
      page.appendChild(bande);
      var nav = el('div', 'semaines');
      var tot = el('button', 'texte', 'Plus tôt'), tard = el('button', 'texte', 'Plus tard');
      tot.disabled = semaine === 0;
      tard.disabled = semaine >= pages - 1;
      function aller(sens) {
        semaine += sens;
        var k = v.jours.findIndex(function (j, n) { return n >= semaine * 5 && n < semaine * 5 + 5 && j.heures.length; });
        jour = k; heure = null;
        dessiner();
      }
      tot.addEventListener('click', function () { aller(-1); });
      tard.addEventListener('click', function () { aller(1); });
      var milieu = jourDe(v.jours[semaine * 5].date);
      nav.append(tot, el('span', '', MOIS[milieu.getMonth()] + ' ' + milieu.getFullYear()), tard);
      page.appendChild(nav);

      if (jour >= 0) {
        [['Matin', function (h) { return h < '12:00'; }], ['Après-midi', function (h) { return h >= '12:00'; }]].forEach(function (m) {
          var L = v.jours[jour].heures.filter(m[1]);
          if (!L.length) return;
          page.appendChild(el('p', 'moment', m[0]));
          var g = el('div', 'heures');
          L.forEach(function (h) {
            var b = el('button', h === heure ? 'on' : '', heureFr(h));
            b.setAttribute('aria-pressed', h === heure ? 'true' : 'false');
            b.addEventListener('click', function () { heure = h; var y = window.scrollY; dessiner(); window.scrollTo(0, y); });
            g.appendChild(b);
          });
          page.appendChild(g);
        });
      } else page.appendChild(el('p', 'sous', 'Rien de libre ces jours-là.'));

      var p = pied(), ok = el('button', 'gros', heure ? 'Réserver ' + JOURS[jourDe(v.jours[jour].date).getDay()] + ' à ' + heureFr(heure) : 'Choisissez une heure');
      ok.disabled = !heure;
      ok.addEventListener('click', function () { reserver(v.jours[jour].date + 'T' + heure, ok, ecranHeures); });
      p.appendChild(ok);
      retour();
    }
    dessiner();
  }

  var enCours = false;
  async function reserver(quand, bouton, siPris) {
    if (enCours) return;
    enCours = true;
    bouton.classList.add('on');
    var choisie = prestation || d.prestation;
    try {
      d.rdv = await Fidia.api(base + '/reserver', { method: 'POST', body: { quand: quand, prestation_id: choisie ? choisie.id : null } });
      prestation = null;
      ecranReserve();
    } catch (err) {
      if (err.statut === 409) await (siPris || charger)();  // l'heure est partie : on remontre celles qui restent
      else bouton.classList.remove('on');
      erreur(err.message);
    }
    enCours = false;
  }

  // 4. C'est réservé
  function ecranReserve() {
    var r = d.rdv;
    ecran('C\u2019est noté,', 'à\u00a0' + JOURS[jourDe(r.quand).getDay()] + '\u00a0!');
    var carte = el('div', 'bravo');
    if (r.prestation) carte.appendChild(el('p', '', r.prestation + ', ' + dureeFr(r.duree)));
    var b = el('b', '', jourLong(r.quand));
    b.append(el('br'), 'à ' + heureFr(r.quand.slice(11, 16)));
    carte.append(b, el('p', '', d.commerce.nom + (d.commerce.ville ? ', ' + d.commerce.ville : '')));
    page.appendChild(carte);
    if (r.modifiable) {
      var deux = el('div', 'deux'), changer = el('button', '', 'Changer'), annuler = el('button', '', 'Annuler');
      changer.addEventListener('click', function () {
        d.prestation = d.prestations.find(function (x) { return x.nom === r.prestation; }) || d.prestation;
        ecranHeures();
      });
      var sur = false;
      annuler.addEventListener('click', async function () {
        if (!sur) { sur = true; annuler.textContent = 'Oui, annuler'; annuler.classList.add('danger'); return; }
        annuler.disabled = true;
        try { await Fidia.api(base + '/annuler', { method: 'POST' }); ecranAnnule(); }
        catch (err) { annuler.disabled = false; erreur(err.message); }
      });
      deux.append(changer, annuler);
      page.appendChild(deux);
    } else {
      var s = el('p', 'sous', 'Pour changer ou annuler, contactez ' + d.commerce.nom + '.');
      s.style.marginTop = '16px';
      page.appendChild(s);
    }
    var cal = el('a', 'gros clair', 'Ajouter à mon calendrier');
    cal.href = '/r/' + encodeURIComponent(code) + '/rendez-vous.ics';
    pied().appendChild(cal);
  }

  function ecranAnnule() {
    d.rdv = null;
    ecran('C\u2019est', 'annulé.');
    page.appendChild(el('p', 'sous', d.commerce.nom + ' est prévenu.'));
    var b = el('button', 'gros', 'Reprendre un rendez-vous');
    b.addEventListener('click', charger);
    pied().appendChild(b);
  }

  charger();
})();
