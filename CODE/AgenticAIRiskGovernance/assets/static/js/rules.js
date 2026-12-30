// Compliance rules page: article filter, "Full explanation" toggles, glossary state. Without JS everything is open.
(function () {
    'use strict';
    var filters = document.querySelectorAll('.gv-filter button'), glossary = document.getElementById('glossary');
    filters.forEach(function (button) {
        button.addEventListener('click', function () {
            filters.forEach(function (other) {
                other.classList.toggle('on', other === button);
                other.setAttribute('aria-pressed', other === button);
            });
            document.querySelectorAll('#rules .gv-rule').forEach(function (card) {
                card.hidden = button.dataset.article !== 'all' && card.dataset.article !== button.dataset.article;
            });
        });
    });

    document.querySelectorAll('.gv-toggle').forEach(function (toggle) {
        var card = toggle.closest('.gv-rule');
        function set(open) {
            toggle.setAttribute('aria-expanded', open);
            card.classList.toggle('closed', !open);
        }
        toggle.hidden = false;
        set(false);
        toggle.addEventListener('click', function () { set(card.classList.contains('closed')); });
    });

    // Open on the first visit, closed on later ones unless the reader opened it again.
    function store(value) { try { localStorage.setItem('glossary', value); } catch (error) { /* storage is blocked */ } }
    var stored = null, wasOpen;
    try { stored = localStorage.getItem('glossary'); } catch (error) { /* storage is blocked */ }
    if (stored === 'closed') { glossary.open = false; }
    if (!stored) { store('closed'); }
    glossary.querySelector('summary').addEventListener('click', function () { store(glossary.open ? 'closed' : 'open'); });
    window.addEventListener('beforeprint', function () { wasOpen = glossary.open; glossary.open = true; });
    window.addEventListener('afterprint', function () { glossary.open = wasOpen; });
}());
