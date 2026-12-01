/* Progressive enhancement. The chronological library and its links are static HTML. */
(() => {
  const form = document.querySelector(".case-controls");
  if (!(form instanceof HTMLFormElement)) return;

  const original = document.querySelector("#case-static-library");
  const results = document.querySelector("#case-results");
  const status = document.querySelector(".case-results-status");
  const more = document.querySelector(".case-more");
  if (!(original instanceof HTMLElement) || !(results instanceof HTMLOListElement)
      || !(status instanceof HTMLElement) || !(more instanceof HTMLButtonElement)) return;

  const indexUrl = "/research/case-studies/publication-index.json";
  const batchSize = 12;
  const dateFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" });
  /** @typedef {{path: string, title: string, abstract: string, date: string, type: string, category: string, categories: string[], tags: string[], authors: string[]}} Study */
  /** @type {Study[] | null} */
  let index = null;
  /** @type {Study[]} */
  let matches = [];
  let visible = 0;
  let request = 0;

  /** @param {string} tag @param {string} [value] @param {string} [className] */
  function node(tag, value = "", className = "") {
    const element = document.createElement(tag);
    if (value) element.textContent = value;
    if (className) element.className = className;
    return element;
  }

  /** @param {Study} study */
  function row(study) {
    const item = node("li", "", "case-row");
    const article = node("article");
    const meta = node("p", "", "case-meta");
    const date = document.createElement("time");
    date.dateTime = study.date;
    date.textContent = dateFormat.format(new Date(study.date));
    meta.append(node("span", study.type), date);
    const copy = node("div");
    const title = node("h3");
    const link = document.createElement("a");
    link.href = study.path;
    link.textContent = study.title;
    title.append(link);
    copy.append(title, node("p", study.abstract, "case-abstract"));
    article.append(meta, copy, node("p", study.category, "case-row-category"));
    item.append(article);
    return item;
  }

  const showNext = () => {
    const batch = matches.slice(visible, visible + batchSize);
    visible += batch.length;
    results.append(...batch.map(row));
    more.hidden = visible >= matches.length;
    status.textContent = matches.length
      ? `Showing ${visible} of ${matches.length} publications.`
      : "No publications match. Try another term or research area.";
  };

  more.addEventListener("click", () => {
    const next = visible;
    showNext();
    const firstNewLink = results.children.item(next)?.querySelector("a");
    firstNewLink?.focus();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const current = ++request;
    try {
      if (!index) {
        status.textContent = "Loading publications…";
        const response = await fetch(indexUrl);
        if (!response.ok) throw new Error("Research index unavailable");
        index = await response.json();
      }
      if (current !== request || !index) return;
      const data = new FormData(form);
      const terms = String(data.get("query") ?? "").trim().toLowerCase().split(/\s+/).filter(Boolean);
      const category = String(data.get("category") ?? "");
      const sort = String(data.get("sort") ?? "recent");
      matches = index.filter(study => {
        if (category && !study.categories.includes(category)) return false;
        const text = [study.title, study.abstract, study.type, study.category, ...study.tags, ...study.authors]
          .join(" ").toLowerCase();
        return terms.every(term => text.includes(term));
      });
      if (sort === "oldest") matches.sort((a, b) => a.date.localeCompare(b.date));
      if (sort === "title") matches.sort((a, b) => a.title.localeCompare(b.title, "en"));
      results.replaceChildren();
      results.hidden = false;
      original.hidden = true;
      visible = 0;
      showNext();
    } catch {
      if (current !== request) return;
      results.hidden = true;
      more.hidden = true;
      original.hidden = false;
      status.textContent = "Search is temporarily unavailable. Browse the chronological publication list below.";
    }
  });

  form.hidden = false;
})();
