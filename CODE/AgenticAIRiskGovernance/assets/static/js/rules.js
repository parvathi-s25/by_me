document.querySelectorAll('.gv-filter button').forEach(function (button) {
    button.addEventListener('click', function () {
        document.querySelectorAll('.gv-filter button').forEach(function (other) {
            other.classList.toggle('on', other === button);
            other.setAttribute('aria-pressed', other === button);
        });
        document.querySelectorAll('#rules .gv-rule').forEach(function (card) {
            card.hidden = button.dataset.article !== 'all' && card.dataset.article !== button.dataset.article;
        });
    });
});
