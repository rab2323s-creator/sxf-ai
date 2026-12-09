import {budgetTargets, costDrivers, targetLevers, targetStates} from "./targets.mjs";
import {scenarioLimit} from "./scenario.mjs";
import {box, btn, check, details, fields, h, num, p, percent, table, usd} from "./dom.mjs";

const targetUnits = {requests: "", minutes: " min", rate: "%"};
function targetValue(kind, value, delta = false) {
  if (!Number.isFinite(value)) return "—";
  if (kind === "rate") return num(value * 100) + (delta ? " pp" : "%");
  return num(value) + targetUnits[kind];
}

export function targetReportRows(analysis) {
  if (!analysis) return [];
  return [
    ["Budget (USD/month)", analysis.budget], ["Status", targetStates[analysis.state]], ["Over budget (USD)", analysis.excess],
    ["Finding", analysis.reason], [],
    ["Lever", "Unit", "Current", "Target", "Change", "Relative change", "Monthly USD", "Savings USD", "Status", "Assumptions"],
    ...(analysis.rows || []).map(row => [row.label, {requests: "Requests/month", minutes: "Minutes", rate: "Fraction"}[row.kind],
      row.current, row.target, row.change, row.relative, row.monthly, row.savings, targetStates[row.state], row.reason])
  ];
}

export function targetSummary(analysis) {
  if (!analysis) return null;
  return box(h("h3", {}, "Monthly budget targets"),
    p(targetStates[analysis.state] + (analysis.reason ? " · " + analysis.reason : "")),
    analysis.rows?.length ? table("Monthly budget levers", ["Change", "Current", "Boundary", "Change from current", "Monthly", "Savings", "Status"],
      analysis.rows.map(row => [row.label, targetValue(row.kind, row.current), targetValue(row.kind, row.target),
        targetValue(row.kind, row.change, true) + (row.relative == null ? "" : " (" + percent(row.relative) + ")"),
        usd(row.monthly), usd(row.savings), [targetStates[row.state], h("small", {}, row.reason)]])) : null);
}

export function targetPanel(ctx) {
  const {result, decisions} = ctx;
  const [dominant] = costDrivers(result);
  const levers = result.overBudget && !result.noCapacity ? targetLevers(result) : [];
  const analysis = decisions.targets;
  return details("decision-targets", "Decision Targets",
    p("Find the nearest supported change to one assumption at a time. The active workflow, model prices and measured throughput stay fixed."),
    dominant && result.total.monthly > 0 ? p(dominant[0] + " accounts for " + percent(dominant[1] / result.total.monthly) +
      " of estimated recurring cost.") : null,
    levers.length ? h("fieldset", {}, h("legend", {}, "Lock assumptions that must stay fixed"),
      fields(levers.map(lever => check("target-lock-" + lever.id, lever.label, decisions.locks.has(lever.id), enabled => {
        if (enabled) decisions.locks.add(lever.id);
        else decisions.locks.delete(lever.id);
        ctx.setDecision("targets", null);
      })))) : null,
    btn("Calculate budget targets", () => ctx.setDecision("targets", budgetTargets(result, ctx.evaluateFrozen, decisions.locks)),
      {id: "calculate-targets", "data-requires-valid": true, disabled: ctx.stale}),
    targetSummary(analysis),
    analysis?.rows?.filter(row => row.state === "reachable").map(row => btn("Try as new scenario", () =>
      ctx.tryTarget(row.scenario, row.label), {id: "try-" + row.id, "aria-label": "Try as new scenario for " + row.label,
        "data-requires-valid": true, disabled: ctx.stale || ctx.lab.scenarios.length >= scenarioLimit})));
}
