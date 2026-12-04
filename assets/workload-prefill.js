/* SXF workload URL contract v1. The query contains only public model and numerical billing inputs. */
(function (root) {
  "use strict";
  function parse(search, validateModel) {
    if (typeof search !== "string" || search.length > 1024) return null;
    const q = new URLSearchParams(search);
    if (q.get("v") !== "1" || !validateModel(q.get("model"))) return null;
    const result = {model: q.get("model"), date: q.get("date")};
    const limit = {input: 10000000, cached: 10000000, output: 10000000, requests: 100000000};
    for (const [field, max] of Object.entries(limit)) {
      const raw = q.get(field);
      if (!/^\d{1,9}$/.test(raw || "") || Number(raw) > max) return null;
      result[field] = Number(raw);
    }
    const date = result.date;
    if (result.requests < 1 || result.input + result.cached + result.output < 1 ||
        typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date)) ||
        new Date(date).toISOString().slice(0, 10) !== date) return null;
    return result;
  }

  function query({model, date, input, cached, output, requests}) {
    return new URLSearchParams({v: "1", model, date, input, cached, output, requests}).toString();
  }

  const api = Object.freeze({parse, query});
  if (root) root.SXFWorkloadPrefill = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
