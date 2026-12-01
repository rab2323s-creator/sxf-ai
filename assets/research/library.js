/* The static list and pagination remain the fallback when the catalog cannot be loaded. */
(async () => {
  const library = document.querySelector(".case-library");
  const source = document.querySelector("#case-publications");
  const form = document.querySelector("#case-search");
  const original = document.querySelector("#case-static-library");
  const workspace = document.querySelector("#case-results");
  const status = document.querySelector("#case-results-status");
  const featured = document.querySelector("#featured");
  const more = document.querySelector(".case-more");
  const empty = document.querySelector(".case-empty");
  const views = document.querySelector(".case-views");
  const heading = document.querySelector("#case-library-heading");
  const query = form?.querySelector("input[type=search]");
  if (!(library instanceof HTMLElement) || !(source instanceof HTMLScriptElement)
    || !(form instanceof HTMLFormElement) || !(query instanceof HTMLInputElement)
    || !(original instanceof HTMLElement) || !(workspace instanceof HTMLOListElement)
    || !(status instanceof HTMLElement) || !(more instanceof HTMLButtonElement)
    || !(empty instanceof HTMLElement) || !(views instanceof HTMLElement)
    || !(heading instanceof HTMLElement)) return;

  /** @typedef {{src: string, alt: string, width: number, height: number}} Artwork */
  /** @typedef {{path: string, title: string, abstract: string, date: string, type: string, category: string, categories: string[], tags: string[], authors: string[], featured: number, artwork: Artwork | null, byline?: {name: string, url?: string}[]}} Study */
  /** @type {Study[]} */
  let catalog;
  try {
    const data = JSON.parse(source.textContent || "{}");
    if (data.url) {
      const response = await fetch(data.url);
      if (!response.ok) return;
      catalog = await response.json();
    } else {
      catalog = data.records;
    }
    if (!Array.isArray(catalog)) return;
  } catch {
    return;
  }

  const batchSize = Number(source.dataset.pageSize);
  const originalStatus = status.textContent;
  const dateFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" });
  const categories = Array.from(form.querySelectorAll("input[name=category]"))
    .filter(input => input instanceof HTMLInputElement);
  const categoryLabels = new Map(categories.map(input => [
    input.value, input.nextElementSibling?.firstChild?.textContent?.trim() || ""
  ]));
  /** @param {string} value */
  const normalize = value => value.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  const indexed = catalog.map(study => ({
    study,
    text: normalize([study.title, study.abstract, study.type, study.category, ...study.tags, ...study.authors,
      ...study.categories.map(key => categoryLabels.get(key) || "")].join(" ")),
  }));
  /** @type {Study[]} */
  let matches = [];
  let visible = 0;

  /** @param {string} tag @param {string} [value] @param {string} [className] */
  const node = (tag, value = "", className = "") => {
    const element = document.createElement(tag);
    if (value) element.textContent = value;
    if (className) element.className = className;
    return element;
  };

  /** @param {Study} study */
  const card = study => {
    const item = node("li", "", "case-card");
    item.dataset.area = study.categories[0];
    const article = node("article");
    const art = node("div", "", "case-card-art");
    if (study.artwork) {
      const img = document.createElement("img");
      img.src = study.artwork.src;
      img.alt = study.artwork.alt;
      img.width = study.artwork.width;
      img.height = study.artwork.height;
      img.loading = "lazy";
      img.decoding = "async";
      art.append(img);
    }
    const copy = node("div", "", "case-card-copy");
    const title = node("h3");
    const link = document.createElement("a");
    link.href = study.path;
    link.textContent = study.title;
    title.append(link);
    const date = document.createElement("time");
    date.dateTime = study.date;
    date.textContent = dateFormat.format(new Date(study.date));
    const meta = node("p", "", "case-meta");
    meta.append(node("span", study.type), date);
    copy.append(node("p", study.category, "case-card-label"), title,
      node("p", study.abstract, "case-abstract"), meta);
    if (study.byline) {
      const byline = node("p", "", "case-meta case-byline");
      study.byline.forEach((author, index) => {
        if (index) byline.append(" & ");
        if (author.url) {
          const authorLink = node("a", author.name);
          authorLink.href = author.url;
          byline.append(authorLink);
        } else {
          byline.append(author.name);
        }
      });
      copy.append(byline);
    }
    article.append(art, copy);
    item.append(article);
    return item;
  };

  const showNext = () => {
    const batch = matches.slice(visible, visible + batchSize);
    visible += batch.length;
    workspace.append(...batch.map(card));
    more.hidden = visible >= matches.length;
    empty.hidden = matches.length > 0;
    status.textContent = matches.length > batchSize ? `Showing ${visible} of ${matches.length} publications`
      : `${matches.length} ${matches.length === 1 ? "publication" : "publications"}`;
  };

  const apply = () => {
    const data = new FormData(form);
    const terms = normalize(query.value.trim()).split(/\s+/).filter(Boolean);
    const area = data.get("category") || "";
    const type = data.get("type") || "";
    const sort = data.get("sort") || "recent";
    const active = Boolean(terms.length || area || type || sort !== "recent" || library.dataset.view === "list");
    const candidates = indexed.filter(({ study, text }) =>
      (!type || type === study.type) && terms.every(term => text.includes(term)));
    const totals = new Map([["", candidates.length]]);
    for (const { study } of candidates) {
      for (const key of study.categories) totals.set(key, (totals.get(key) || 0) + 1);
    }
    for (const input of categories) {
      const counter = input.nextElementSibling?.querySelector("[data-count]");
      if (counter) counter.textContent = String(totals.get(input.value) || 0);
    }
    if (featured instanceof HTMLElement && featured.hidden !== active) {
      const top = form.getBoundingClientRect().top;
      featured.hidden = active;
      if (window.scrollY > 0 && top < window.innerHeight) {
        window.scrollBy({ top: form.getBoundingClientRect().top - top, behavior: "instant" });
      }
    }
    original.hidden = active;
    workspace.hidden = !active;
    workspace.replaceChildren();
    if (!active) {
      more.hidden = true;
      empty.hidden = true;
      status.textContent = originalStatus;
      return;
    }
    matches = candidates.map(({ study }) => study).filter(study => !area || study.categories.some(key => key === area));
    if (sort === "oldest") matches.sort((a, b) => a.date.localeCompare(b.date));
    if (sort === "featured") matches.sort((a, b) => (a.featured || Number.MAX_SAFE_INTEGER) - (b.featured || Number.MAX_SAFE_INTEGER));
    visible = 0;
    showNext();
  };

  form.addEventListener("submit", event => { event.preventDefault(); apply(); });
  form.addEventListener("change", event => { if (event.target !== query) apply(); });
  query.addEventListener("input", apply);
  empty.querySelector("[data-case-reset]")?.addEventListener("click", () => {
    form.reset();
    apply();
    query.focus();
  });
  more.addEventListener("click", () => {
    const next = visible;
    showNext();
    workspace.children.item(next)?.querySelector("a")?.focus();
  });
  views.querySelectorAll("button").forEach(button => button.addEventListener("click", () => {
    library.dataset.view = button.dataset.view;
    views.querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-pressed", "true");
    apply();
  }));
  for (const topic of document.querySelectorAll("[data-case-topic]")) {
    if (!(topic instanceof HTMLAnchorElement)) continue;
    topic.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const selection = categories.find(input => input.value === topic.dataset.caseTopic);
      if (!selection) return;
      event.preventDefault();
      form.reset();
      selection.checked = true;
      apply();
      heading.focus();
      library.scrollIntoView();
    });
  }
  form.hidden = false;
  views.hidden = false;
})();
