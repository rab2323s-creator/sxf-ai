(() => {
  "use strict";
  const explorer = document.querySelector("[data-qwen-explorer]");
  const form = explorer?.querySelector("[data-filters]");
  if (!form) return;

  const panel = explorer.querySelector("[data-filter-panel]");
  const body = explorer.querySelector("tbody");
  const rows = [...body.rows];
  const count = explorer.querySelector("[data-filter-count]");
  const empty = explorer.querySelector("[data-filter-empty]");
  const keys = ["family", "use", "modality", "access", "lifecycle", "price", "scope"];
  const knownFields = ["query", ...keys, "context", "sort"];
  const collator = new Intl.Collator("en", {numeric: true});
  const tags = (row, key) => (row.dataset[key] || "").split("|").filter(Boolean);
  for (const key of keys) {
    const values = new Set(rows.flatMap(row => tags(row, key)));
    for (const value of [...values].sort(collator.compare)) {
      form.elements[key].add(new Option(value.replaceAll("-", " "), value));
    }
  }

  const comparators = {
    name: (a, b) => collator.compare(a.dataset.name, b.dataset.name),
    context: (a, b) => Number(b.dataset.context) - Number(a.dataset.context),
    verified: (a, b) => b.dataset.verified.localeCompare(a.dataset.verified),
  };

  function update() {
    const values = Object.fromEntries(new FormData(form));
    const query = values.query.toLocaleLowerCase("en").trim();
    const sorted = Object.hasOwn(comparators, values.sort) ? [...rows].sort(comparators[values.sort]) : rows;
    let visible = 0;
    for (const row of sorted) {
      body.append(row);
      const matches = row.dataset.search.toLocaleLowerCase("en").includes(query)
        && keys.every(key => !values[key] || tags(row, key).includes(values[key]))
        && (!values.context || Number(row.dataset.context) >= Number(values.context));
      row.hidden = !matches;
      if (matches) visible++;
    }
    count.textContent = visible + " of " + rows.length + " models";
    empty.hidden = visible !== 0;
  }

  function restore() {
    const hasFilters = location.hash.startsWith("#explorer?");
    const params = new URLSearchParams(hasFilters ? location.hash.slice("#explorer?".length) : "");
    for (const key of knownFields) {
      const field = form.elements[key];
      const value = params.get(key) || "";
      field.value = key === "query" || [...field.options].some(option => option.value === value) ? value : "";
    }
    if (hasFilters) {
      panel.open = true;
      explorer.scrollIntoView();
    }
    update();
  }

  function save() {
    update();
    const params = new URLSearchParams([...new FormData(form)].filter(([, value]) => value.trim()));
    if (params.size) {
      history.replaceState(history.state, "", "#explorer?" + params.toString());
    } else if (location.hash.startsWith("#explorer?")) {
      history.replaceState(history.state, "", "#explorer");
    }
  }

  form.addEventListener("input", save);
  form.addEventListener("submit", event => event.preventDefault());
  form.addEventListener("reset", event => {
    event.preventDefault();
    for (const key of knownFields) form.elements[key].value = "";
    save();
  });
  window.addEventListener("hashchange", restore);
  panel.open = !matchMedia("(max-width: 575px)").matches;
  restore();
  panel.hidden = false;
  form.hidden = false;
})();
