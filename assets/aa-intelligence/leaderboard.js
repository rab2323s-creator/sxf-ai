(() => {
  const panel = document.querySelector("[data-aa-leaderboard]");
  if (!panel) return;

  const form = panel.querySelector("[data-aa-controls]");
  const table = panel.querySelector("table");
  const body = table.tBodies[0];
  const rows = [...body.rows];
  const controls = panel.querySelector("[data-aa-tools]");
  const count = controls.querySelector("[data-aa-count]");
  const clear = controls.querySelector("[data-aa-clear]");
  const empty = panel.querySelector("[data-aa-empty]");
  const comparison = panel.querySelector("[data-aa-compare]");
  const message = comparison.querySelector("[data-aa-selection]");
  const cards = comparison.querySelector("[data-aa-cards]");
  const selection = new Set();
  const maxSelection = 3;
  const collator = new Intl.Collator("en", { sensitivity: "base", numeric: true });

  const filters = ["effort", "access", "status", "version"];
  const fields = ["score", "configuration", "observed", "evidence"];
  const labels = ["Score / index version", "Tested configuration", "Observation date", "Evidence status"];
  const scoreDescending = (a, b) => Number(b.dataset.score) - Number(a.dataset.score);
  const sorting = {
    "score-desc": scoreDescending,
    "score-asc": (a, b) => scoreDescending(b, a),
    provider: (a, b) => collator.compare(a.dataset.provider, b.dataset.provider) || scoreDescending(a, b)
  };

  function updateTable() {
    const data = new FormData(form);
    const query = data.get("search").trim().toLowerCase();
    const sorted = rows.slice().sort(sorting[data.get("sort")]);
    let visible = 0;
    for (const row of sorted) {
      const match = (row.dataset.name + " " + row.dataset.provider).toLowerCase().includes(query)
        && filters.every(key => !data.get(key) || row.dataset[key] === data.get(key));
      row.hidden = !match;
      visible += Number(match);
      body.append(row);
    }
    table.parentElement.hidden = visible === 0;
    empty.hidden = visible > 0;
    count.textContent = `${visible} of ${rows.length} observations shown. Select up to ${maxSelection} to compare.`;
  }

  function buildCard(row) {
    const card = document.createElement("article");
    const heading = document.createElement("h4");
    heading.append(row.querySelector('[data-field="model"] a').cloneNode(true));
    const details = document.createElement("dl");
    fields.forEach((field, index) => {
      const label = document.createElement("dt");
      label.textContent = labels[index];
      const value = document.createElement("dd");
      const source = row.querySelector(`[data-field="${field}"]`);
      if (field === "evidence") {
        value.textContent = source.querySelector("span").textContent;
      } else {
        const copy = source.cloneNode(true);
        copy.querySelectorAll("small, br").forEach(element => element.before("\n"));
        value.textContent = copy.textContent.trim();
      }
      details.append(label, value);
    });
    card.append(heading, details);
    return card;
  }

  function updateComparison() {
    const chosen = [...selection];
    const compatible = (a, b) => Boolean(a.dataset.group) && ["version", "group", "tools"]
      .every(key => a.dataset[key] === b.dataset[key]);
    for (const row of rows) {
      const button = row.querySelector('input[type="checkbox"]');
      button.checked = selection.has(row);
      button.disabled = !button.checked
        && (chosen.length >= maxSelection || (chosen.length > 0 && !compatible(chosen[0], row)));
    }
    comparison.hidden = chosen.length === 0;
    clear.hidden = chosen.length === 0;
    cards.replaceChildren(...chosen.map(buildCard));

    let note = `${chosen.length} selected. Selection requires the same index version, comparison group and recorded tools policy.`;
    if (chosen.length === 2) {
      const gap = Math.abs(Number(chosen[0].dataset.score) - Number(chosen[1].dataset.score));
      note += ` Archived gap: ${Number(gap.toFixed(3))} index points. Settings and source status still matter.`;
    }
    message.textContent = note;
  }

  form.addEventListener("submit", event => event.preventDefault());
  form.addEventListener("input", updateTable);
  form.addEventListener("reset", () => requestAnimationFrame(updateTable));
  clear.addEventListener("click", () => {
    selection.clear();
    updateComparison();
    form.elements.search.focus();
  });
  body.addEventListener("change", event => {
    if (!event.target.matches('input[type="checkbox"]')) return;
    const row = event.target.closest("tr");
    if (event.target.checked) {
      selection.add(row);
    } else {
      selection.delete(row);
    }
    updateComparison();
  });

  for (const cell of panel.querySelectorAll("[data-aa-pick]")) cell.hidden = false;
  form.hidden = false;
  controls.hidden = false;
  updateTable();
  updateComparison();
})();
