// Fidia — fait apparaître les conversations de la mosaïque quand elles arrivent à l'écran.
(function () {
  var root = document.documentElement;
  root.classList.remove('no-js');
  root.classList.add('js');

  var tiles = document.querySelectorAll('.reveal');
  if (!('IntersectionObserver' in window)) {
    tiles.forEach(function (t) { t.classList.add('is-visible'); });
    return;
  }
  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.35 });
  tiles.forEach(function (t) { observer.observe(t); });
})();

// Bandeau métiers : le mot change et la lumière se pose sur la bonne personne,
// puis tout le monde est éclairé avec la phrase de fin.
(function () {
  var band = document.querySelector('.ticker-band');
  if (!band) return;
  var title = band.querySelector('.metiers-title');
  var lead = title.querySelector('.lead');
  var word = title.querySelector('.word');
  var img = band.querySelector('.metiers-photo img');
  var photo = band.querySelector('.metiers-photo');
  // position horizontale de chaque personne dans la photo (0 à 1)
  var people = [
    ['ongleries.', 0.09], ['barbiers.', 0.23], ['toiletteurs.', 0.36], ['garages.', 0.51],
    ['salles de sport.', 0.66], ['tatoueurs.', 0.80], ['opticiens.', 0.93]
  ];
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var i = 0, timer = null;

  // Convertit la position dans la photo en pixels à l'écran (la photo peut être recadrée sur mobile).
  function toScreen(fx) {
    var w = photo.clientWidth, h = img.clientHeight;
    var nw = img.naturalWidth || 1672, nh = img.naturalHeight || 871;
    var scale = Math.max(w / nw, h / nh);
    var shown = nw * scale;
    return fx * shown - (shown - w) / 2;
  }

  function show(leadText, wordText, spotX) {
    var leadChanges = lead.textContent !== leadText;
    if (leadChanges) lead.classList.add('is-changing');
    title.classList.add('is-out');
    setTimeout(function () {
      lead.textContent = leadText;
      word.textContent = wordText;
      title.classList.remove('is-out');
      lead.classList.remove('is-changing');
    }, 250);
    if (spotX === null) {
      band.classList.remove('is-spot');
    } else {
      band.style.setProperty('--spot-x', spotX + 'px');
      band.classList.add('is-spot');
    }
  }

  function next() {
    if (i < people.length) {
      var x = toScreen(people[i][1]);
      i++;
      // sur mobile, on saute les personnes coupées par le recadrage
      if (x < 20 || x > photo.clientWidth - 20) return next();
      show('Pour les ', people[i - 1][0], x);
      timer = setTimeout(next, 1600);
    } else {
      i = 0;
      show('Pour tous ceux qui ont ', 'des habitués.', null);
      timer = setTimeout(next, 3200);
    }
  }

  function start() {
    clearTimeout(timer);
    if (reduce && reduce.matches) {
      lead.textContent = 'Pour tous ceux qui ont ';
      word.textContent = 'des habitués.';
      band.classList.remove('is-spot');
      return;
    }
    i = 0;
    next();
  }

  if (img.complete) start(); else img.addEventListener('load', start);
  if (reduce && reduce.addEventListener) reduce.addEventListener('change', start);
})();

// Comment ça marche : les 3 volets s'ouvrent l'un après l'autre (4 s chacun).
// Un clic, Entrée ou Espace ouvre un volet. Pause quand le bloc n'est pas à l'écran.
(function () {
  var list = document.querySelector('.panels');
  if (!list) return;
  var pans = Array.prototype.slice.call(list.querySelectorAll('.pan'));
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  var current = 0, timer = null, visible = false;

  function open(k) {
    current = k;
    pans.forEach(function (p, j) {
      p.classList.remove('is-open');
      void p.offsetWidth; // relance la barre de progression
      if (j === k) p.classList.add('is-open');
      p.setAttribute('aria-expanded', j === k ? 'true' : 'false');
    });
    schedule();
  }
  function schedule() {
    clearTimeout(timer);
    var play = visible && !(reduce && reduce.matches);
    list.classList.toggle('is-playing', play);
    if (play) timer = setTimeout(function () { open((current + 1) % pans.length); }, 4000);
  }

  pans.forEach(function (p, k) {
    p.addEventListener('click', function () { open(k); });
    p.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(k); }
    });
  });

  if ('IntersectionObserver' in window) {
    new IntersectionObserver(function (entries) {
      visible = entries[0].isIntersecting;
      schedule();
    }, { threshold: 0.4 }).observe(list);
  } else {
    visible = true;
  }
  if (reduce && reduce.addEventListener) reduce.addEventListener('change', schedule);
  open(0);
})();

// Bloc avis : la note passe de 4,1 à 4,8 et les avis de 31 à 96 quand le bloc arrive à l'écran.
(function () {
  var card = document.querySelector('.rating-card');
  if (!card || !('IntersectionObserver' in window) || !window.requestAnimationFrame) return;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
  if (reduce && reduce.matches) return; // on garde directement 4,8 et 96
  var big = card.querySelector('.rating-big');
  var count = card.querySelector('.rating-count span');
  function setStart() {
    card.classList.add('is-low');
    big.textContent = '4,1';
    count.textContent = '31';
  }
  function play() {
    card.classList.add('is-playing');
    card.classList.remove('is-low');
    // la 5e étoile et la pastille attendent la fin
    card.classList.add('is-low');
    var start = null, dur = 2400;
    function frame(t) {
      if (start === null) start = t;
      var k = Math.min((t - start) / dur, 1);
      var e = 1 - Math.pow(1 - k, 3);
      big.textContent = (4.1 + 0.7 * e).toFixed(1).replace('.', ',');
      count.textContent = Math.round(31 + 65 * e);
      if (k < 1) requestAnimationFrame(frame);
      else card.classList.remove('is-low');
    }
    requestAnimationFrame(function () {
      card.querySelector('.rating-bar i').style.width = '96%';
      requestAnimationFrame(frame);
    });
  }
  setStart();
  var obs = new IntersectionObserver(function (entries) {
    if (entries[0].isIntersecting) { obs.disconnect(); setTimeout(play, 300); }
  }, { threshold: 0.5 });
  obs.observe(card);
})();

// Tarif : la carte touchée passe devant, les deux autres se rangent de chaque côté.
(function () {
  var fan = document.querySelector('.fan');
  if (!fan) return;
  var plans = Array.prototype.slice.call(fan.querySelectorAll('.plan'));
  plans.forEach(function (plan) {
    plan.querySelector('.plan-pick').addEventListener('click', function () {
      var others = plans.filter(function (p) { return p !== plan; });
      plans.forEach(function (p) { p.classList.remove('is-front', 'is-left', 'is-right'); });
      plan.classList.add('is-front');
      others[0].classList.add('is-left');
      others[1].classList.add('is-right');
      var cta = plan.querySelector('.plan-cta');
      setTimeout(function () { cta.focus({ preventScroll: true }); }, 400);
    });
  });
})();

// La barre du haut fonce un peu quand on quitte la photo, pour rester lisible.
(function () {
  var nav = document.querySelector('.hx-nav');
  if (!nav) return;
  function maj() { nav.classList.toggle('fonce', window.scrollY > window.innerHeight * 0.6); }
  window.addEventListener('scroll', maj, { passive: true });
  maj();
})();
