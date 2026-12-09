import {budgetTargets, costDrivers, targetLevers, targetStates} from "./targets.mjs";
import {scenarioLimit} from "./scenario.mjs";
import {box, btn, check, details, fields, h, num, p, percent, select, table, usd} from "./dom.mjs";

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

const displayValue = (value, key) => {
  if (value == null || value === "") return "Unspecified";
  if (Array.isArray(value)) return value.join(", ") || "None";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value !== "number") return value;
  return ["reviewRate", "completion", "acceptance", "utilization", "failure"].includes(key) ? percent(value) : num(value);
};
const signedUSD = value => value > 0 ? "+" + usd(value) : usd(value);

function diffRows(diff) {
  return [
    ["Monthly recurring", diff.monthly], ["Annual recurring", diff.annual],
    ["One-time implementation", diff.implementation], ["First-year ownership", diff.firstYear]
  ];
}

export function diffReportRows(diff) {
  if (!diff) return [];
  return [
    ["Scenario difference", diff.sides[0].name, diff.sides[1].name],
    ["Status", diff.error || "Evaluated"], ["Pricing date (UTC)", ...diff.sides.map(side => side.pricingDate)],
    ["Catalog snapshot", ...diff.sides.map(side => side.catalogDate)],
    ["Local measurement and feasibility", ...diff.sides.map(side => side.localState + " · " + side.localFeasibility)],
    ["Completion rate", ...diff.sides.map(side => side.completion)],
    ["Conditional acceptance", ...diff.sides.map(side => side.conditionalAcceptance)],
    ...diff.warnings.map(value => ["Comparison note", value]), [],
    ...diffRows(diff), [],
    ["Bridge component", "Change USD", "Quantity effect USD", "Unit-cost effect USD", "Status"],
    ...(diff.bridge?.display || []).map(row => [row.label, row.displayDelta, row.quantity, row.unitCost, row.state]), [],
    ["Assumptions group", "Changed setting", "Scenario A", "Scenario B"],
    ...diff.assumptions.map(row => [row.group, row.label, displayValue(row.before, row.key), displayValue(row.after, row.key)]), [],
    ...diff.components.flatMap(row => [[row.label, row.state],
      ...row.changes.map(change => [change.label, displayValue(change.before, change.key), displayValue(change.after, change.key)])]),
    ...diff.connections.map(row => [row.from, row.to, row.condition, row.change, row.before, row.after])
  ];
}

export function diffSummary(diff) {
  if (!diff) return null;
  const largest = diff.bridge?.rows.reduce((best, row) => !best || Math.abs(row.delta) > Math.abs(best.delta) ? row : best, null);
  const assumptions = rows => rows.map(row =>
    [row.group, row.label, displayValue(row.before, row.key), displayValue(row.after, row.key)]);
  return box(h("h3", {}, "Scenario difference"), p(diff.sides[0].name + " → " + diff.sides[1].name),
    table("Pricing and measurement basis", ["Scenario", "Pricing date (UTC)", "Catalog snapshot", "Local measurement", "Local feasibility"],
      diff.sides.map(side => [side.name, side.pricingDate, side.catalogDate, side.localState, side.localFeasibility])),
    h("ul", {class: "stat-list"}, diff.warnings.map(warning => h("li", {}, warning))),
    diff.error ? p(diff.error) : [
      table("Ownership differences", ["Cost", "Change from A to B"], diffRows(diff).map(([label, amount]) => [label, signedUSD(amount)])),
      largest ? p(largest.label + " has the largest absolute recurring change (" + signedUSD(largest.delta) + "). " +
        "Quantity effects can reflect volume, routing and retries. Unit-cost effects describe arithmetic changes.") : null,
      diff.bridge.display.length ? table("Recurring cost bridge", ["Component", "Monthly change", "Quantity effect", "Unit-cost effect", "Component matching"],
        diff.bridge.display.map(row => [row.label, signedUSD(row.displayDelta), signedUSD(row.quantity), signedUSD(row.unitCost), row.state])) :
        p("There is no recurring cost difference to explain.")
    ],
    diff.assumptions.length ? table("Changed assumptions", ["Group", "Setting", "Scenario A", "Scenario B"], assumptions(diff.assumptions)) :
      p("No changes to project assumptions."),
    diff.components.length ? table("Changed components", ["Component", "Change", "Field", "Scenario A", "Scenario B"],
      diff.components.flatMap(row => row.changes.length ?
        assumptions(row.changes).map(([, field, before, after]) => [row.label, row.state, field, before, after]) :
        [[row.label, row.state, "—", "—", "—"]])) : null,
    diff.connections.length ? table("Changed connections", ["From", "To", "Condition", "Change", "Share A", "Share B"],
      diff.connections.map(row => [row.from, row.to, row.condition, row.change, percent(row.before), percent(row.after)])) : null);
}

export function comparisonPanel(ctx) {
  if (ctx.lab.scenarios.length < 2) return p("Create or import a second scenario to explain a difference.");
  const {pair, scenarios} = ctx.lab;
  const options = scenarios.map((scenario, i) => [String(i), scenario.name + " (" + (i + 1) + ")"]);
  return details("comparison-options", "Explain scenario differences",
    fields(
      select("comparison-a", "Scenario A", options, String(pair.a), value => ctx.setPair("a", Number(value))),
      select("comparison-b", "Scenario B", options, String(pair.b), value => ctx.setPair("b", Number(value)))),
    pair.a === pair.b ? p("Choose two distinct saved scenarios.") : null,
    ctx.pairStale ? p("Correct invalid inputs in both selected scenarios.") : null,
    btn("Explain difference", ctx.calculateDiff, {id: "explain-difference", "data-requires-valid": true,
      disabled: ctx.stale || ctx.pairStale || pair.a === pair.b}),
    diffSummary(ctx.diff));
}
