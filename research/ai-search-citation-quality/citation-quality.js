const figure = document.querySelector('#question-scatter');

if (figure) {
  const control = figure.querySelector('.scatter-control');
  const select = control.querySelector('select');
  const status = control.querySelector('[role="status"]');
  const panels = [...figure.querySelectorAll('.scatter-panel')];
  let selected = [];

  control.hidden = false;
  select.addEventListener('change', () => {
    for (const point of selected) point.classList.remove('selected');
    selected = [];
    figure.toggleAttribute('data-filtered', Boolean(select.value));

    if (!select.value) {
      status.textContent = '';
      return;
    }

    const values = panels.map((panel) => {
      const point = panel.querySelector(`[data-question="${CSS.escape(select.value)}"]`);
      point.classList.add('selected');
      selected.push(point);
      return `${panel.dataset.name} · ${point.dataset.values}`;
    });
    status.textContent = `${select.value} · ${values.join(' | ')}`;
  });
}

document.querySelector('#year').textContent = new Date().getFullYear();
