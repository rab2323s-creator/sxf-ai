/* Shared SXF project economics. All monetary values are USD. */
(function (root) {
  "use strict";

  function reviewCost(tasks, fraction, minutes, hourly) {
    return tasks * fraction * minutes / 60 * hourly;
  }

  function summarize({requests, variable, fixed, implementation, completion, acceptance, valuePerAccepted}) {
    const monthly = variable + fixed;
    const annual = monthly * 12;
    const firstYear = annual + implementation;
    const completed = completion === null ? null : requests * completion;
    const accepted = completed === null || acceptance === null ? null : completed * acceptance;
    const monthlyValue = accepted === null || valuePerAccepted === null ? null : accepted * valuePerAccepted;
    const perRequest = requests > 0 ? monthly / requests : null;
    const costPerCompleted = completed > 0 ? monthly / completed : null;
    const costPerAccepted = accepted > 0 ? monthly / accepted : null;
    const roi = firstYear > 0 && monthlyValue !== null ? 100 * (monthlyValue * 12 - firstYear) / firstYear : null;
    const marginPerRequest = monthlyValue !== null && requests > 0 ? (monthlyValue - variable) / requests : null;
    return {
      monthly, annual, firstYear, completed, accepted, monthlyValue, perRequest, costPerCompleted, costPerAccepted,
      firstYearPerAccepted: accepted > 0 ? firstYear / (12 * accepted) : null,
      roi, breakEvenRequests: marginPerRequest > 0 ? (fixed + implementation / 12) / marginPerRequest : null,
      payback: monthlyValue !== null && monthlyValue > monthly ? implementation / (monthlyValue - monthly) : null
    };
  }

  const api = Object.freeze({reviewCost, summarize});
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.SXFProjectEconomics = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
