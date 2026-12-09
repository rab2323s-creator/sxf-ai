import {cleanDisplayText} from "./scenario.mjs";
const dollars = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", maximumFractionDigits: 2});
const cents = new Intl.NumberFormat("en-US", {style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 6});
const count = new Intl.NumberFormat("en-US", {maximumFractionDigits: 2});
export const num = value => Number.isFinite(value) ? count.format(Math.abs(value) < .005 ? 0 : value) : "—";
export const usd = value => Number.isFinite(value) ? (Math.abs(value) < 1 ? cents : dollars).format(Math.abs(value) < .0000005 ? 0 : value) : "—";
export const percent = value => Number.isFinite(value) ? num(value * 100) + "%" : "—";

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "value") node.value = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

export const p = (value, className = "section-copy") => h("p", {class: className}, value);
export const btn = (label, action, attrs = {}) => h("button", {type: "button", class: "quiet", onclick: action, ...attrs}, label);
export const fields = (...items) => h("div", {class: "fields"}, items);
export const box = (...items) => h("div", {class: "box"}, items);
export const title = (name, description, actions) => h("div", {class: "heading"},
  h("div", {}, h("h2", {id: "view-heading", tabindex: "-1"}, name), description ? p(description) : null), actions);
export const section = (name, note) => h("div", {class: "section-head"}, h("h3", {}, name), note ? p(note) : null);
export const notice = message => p(message, "notice");
export const details = (id, label, ...children) => h("details", {id}, h("summary", {}, label), children);
export function lazyDetails(id, label, content) {
  const block = details(id, label);
  const populate = () => {
    if (!block.open) return;
    block.removeEventListener("toggle", populate);
    block.append(content());
  };
  block.addEventListener("toggle", populate);
  return block;
}
export const field = (label, control, hint) => h("label", {class: "field"}, label, control, hint ? h("small", {}, hint) : null);

export function input(id, label, value, set, attrs = {}, hint) {
  const validity = (target, invalid, message) => target.dispatchEvent(new CustomEvent("sxf-field-validity", {
    bubbles: true, detail: {id, value: target.value, invalid, message}
  }));
  function markInvalid(target, message) {
    target.setAttribute("aria-invalid", "true");
    validity(target, true, message);
  }
  function commit(target) {
    target.setCustomValidity("");
    if (!target.validity.valid) {
      markInvalid(target, target.validationMessage);
      return;
    }
    target.removeAttribute("aria-invalid");
    validity(target, false);
    const next = attrs.type === "number" ? (target.value === "" ? null : target.valueAsNumber) : cleanDisplayText(target.value);
    const result = set(next);
    if (typeof result === "string") {
      target.setCustomValidity(result);
      markInvalid(target, result);
    }
  }
  const control = h("input", {id, value: value ?? "", ...attrs,
    oninput: e => {
      const target = e.currentTarget;
      target.setCustomValidity("");
      if (!target.validity.valid) markInvalid(target, target.validationMessage);
      else if (target.hasAttribute("aria-invalid")) validity(target, true, "Leave the field to commit the correction.");
    },
    onchange: e => commit(e.currentTarget),
    onblur: e => {
      const target = e.currentTarget;
      if (target.isConnected && target.hasAttribute("aria-invalid") && target.validity.valid) commit(target);
    }});
  return field(label, control, hint);
}

export const numeric = (id, label, value, set, max, step = 1, hint, optional = false, min = 0) =>
  input(id, label, value, set, {type: "number", required: !optional, min, max, step, inputmode: step === 1 ? "numeric" : "decimal"}, hint);
export const fraction = (id, label, value, set, hint, optional = false) =>
  numeric(id, label, value === null ? null : Number((value * 100).toFixed(8)), n => set(n === null ? null : n / 100), 100, "any", hint, optional);
export function check(id, text, checked, action) {
  return h("label", {class: "field check"}, h("input", {id, type: "checkbox", checked, onchange: e => action(e.currentTarget.checked)}), text);
}

export function select(id, label, values, selected, action, hint) {
  const control = h("select", {id, onchange: e => action(e.currentTarget.value)},
    values.map(([value, name]) => h("option", {value}, name)));
  control.value = selected;
  if (control.selectedIndex < 0 && control.options.length) {
    control.prepend(h("option", {value: selected, selected: true}, selected + " · unavailable"));
    control.value = selected;
  }
  return field(label, control, hint);
}
export function many(id, label, values, selected, action) {
  return field(label, h("select", {id, multiple: true, size: 5,
    onchange: e => action([...e.currentTarget.selectedOptions].map(item => item.value))},
    values.map(name => h("option", {value: name, selected: selected.includes(name)}, name))));
}

export function link(label, url, className) {
  if (!url || !(/^(https:\/\/[^\s]+|\/(?!\/)[a-zA-Z0-9][^\s]*)$/).test(url)) return null;
  let external = url.startsWith("https://");
  return h("a", {href: url, class: className, ...(external ? {rel: "noopener noreferrer", target: "_blank"} : {})}, label);
}

export function table(label, columns, rows) {
  return h("div", {class: "table-wrap", tabindex: "0", role: "region", "aria-label": label},
    h("table", {class: "result-table", role: "table"},
      h("thead", {role: "rowgroup"}, h("tr", {role: "row"}, columns.map(name => h("th", {scope: "col", role: "columnheader"}, name)))),
      h("tbody", {role: "rowgroup"}, rows.map(row => h("tr", {role: "row"}, row.map((value, i) => h(i === 0 ? "th" : "td",
        i === 0 ? {scope: "row", role: "rowheader"} : {role: "cell", "data-label": columns[i], class: typeof value === "number" ? "num" : null}, value)))))));
}

export function bars(label, rows) {
  const max = Math.max(0, ...rows.map(([, value]) => Number.isFinite(value) ? value : 0));
  return h("div", {class: "chart", role: "list", "aria-label": label}, rows.map(([name, value, formatted]) => {
    const bar = h("i");
    bar.style.width = (max > 0 && Number.isFinite(value) ? value / max * 100 : 0) + "%";
    return h("div", {class: "chart-row", role: "listitem"}, h("span", {}, name),
      h("span", {class: Number.isFinite(value) ? "chart-track" : null, "aria-hidden": "true"}, Number.isFinite(value) ? bar : null), h("strong", {}, formatted || usd(value)));
  }));
}
