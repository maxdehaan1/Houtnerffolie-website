/* Het Google-cijfer en het aantal reviews van iWrap, live. In de HTML staat de stand van de laatste
   build; lukt het ophalen niet, dan blijft die staan. De API hoort bij de site van iWrap. Het adres op
   vercel.app werkt nu al en ook na de overstap van iwrap.nl; iwrap.nl zelf heeft de API pas daarna. */
(function () {
  'use strict';
  var velden = document.querySelectorAll('[data-rv]');
  if (!velden.length || !window.fetch) return;
  var bronnen = ['https://iwrap-website.vercel.app/api/reviews', 'https://iwrap.nl/api/reviews'];
  function zet(d) {
    velden.forEach(function (v) { v.textContent = v.getAttribute('data-rv') === 'score' ? d.score_tekst : String(d.aantal); });
  }
  (function probeer(i) {
    if (i >= bronnen.length) return;
    fetch(bronnen[i]).then(function (r) { if (!r.ok) throw r; return r.json(); })
      .then(function (d) { if (!d || !(d.aantal > 0) || !d.score_tekst) throw d; zet(d); })
      .catch(function () { probeer(i + 1); });
  })(0);
})();
