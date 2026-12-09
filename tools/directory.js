/* Filter server-rendered tool cards. The complete directory works without JavaScript. */
(() => {
  const directory = document.getElementById('tools-directory');
  if (!directory) return;
  const controls = directory.querySelector('[data-tool-controls]');
  const search = directory.querySelector('#tool-directory-search');
  const status = directory.querySelector('[data-tool-status]');
  const empty = directory.querySelector('[data-tool-empty]');
  const jump = directory.querySelector('[data-tool-jump]');
  const cards = [...directory.querySelectorAll('[data-tool-card]')];
  const groups = [...directory.querySelectorAll('[data-tool-group]')];
  const filters = [...directory.querySelectorAll('[data-tool-filter]')];
  if (!controls || !search || !status || !empty || !cards.length || !filters.length) return;
  const normalize = text => String(text).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const index = cards.map(card => ({
    card,
    category: card.dataset.toolCategory,
    text: normalize(card.textContent + ' ' + (card.querySelector('.tool-open')?.getAttribute('href') || ''))
  }));
  let active = 'all';
  function render() {
    const terms = normalize(search.value).split(/\s+/).filter(Boolean);
    let count = 0;
    for (const {card, category, text} of index) {
      const match = (active === 'all' || category === active) && terms.every(term => text.includes(term));
      card.hidden = !match;
      if (match) count++;
    }
    for (const group of groups) {
      const visible = group.querySelectorAll('[data-tool-card]:not([hidden])').length;
      group.hidden = visible === 0;
      const label = group.querySelector('[data-tool-group-count]');
      if (label) label.textContent = visible + (visible === 1 ? ' tool' : ' tools');
    }
    status.textContent = count + ' of ' + cards.length + ' tools shown.';
    empty.hidden = count !== 0;
  }
  function select(category) {
    active = category;
    filters.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.toolFilter === active)));
    render();
  }
  for (const button of filters) button.addEventListener('click', () => select(button.dataset.toolFilter));
  search.addEventListener('input', render);
  for (const button of directory.querySelectorAll('[data-tool-reset]')) button.addEventListener('click', () => {
    search.value = '';
    select('all');
    search.focus();
  });
  controls.hidden = false;
  if (jump) jump.hidden = true;
  render();
})();
