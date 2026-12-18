// Pages légales : une rubrique à la fois.
(function () {
  var boutons = document.querySelectorAll('.lg-rub');
  var textes = document.querySelectorAll('.lg-texte');
  function montrer(i) {
    boutons.forEach(function (b) { b.classList.toggle('actif', b.dataset.i === i); });
    textes.forEach(function (t) { t.hidden = t.dataset.i !== i; });
    var droite = document.querySelector('.lg-droite');
    if (window.matchMedia('(max-width: 760px)').matches) droite.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  boutons.forEach(function (b) { b.addEventListener('click', function () { montrer(b.dataset.i); }); });
})();
