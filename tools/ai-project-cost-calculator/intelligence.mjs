import {roundBridgeAmount} from "./diff.mjs";
import {outcomeStates} from "./outcomes.mjs";
import {budgetTargets, costDrivers, targetLevers, targetStates} from "./targets.mjs";
import {maxRequests, scenarioLimit} from "./scenario.mjs";
import {box, btn, check, details, fields, h, num, numeric, p, percent, select, table, usd} from "./dom.mjs";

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

export function targetSummary(analysis, action) {
  if (!analysis) return null;
  return box(h("h3", {}, "Monthly budget targets"),
    p(targetStates[analysis.state] + (analysis.reason ? " · " + analysis.reason : "")),
    analysis.rows?.length ? table("Monthly budget levers", ["Change", "Current", "Boundary", "Change from current", "Monthly", "Savings", "Status", ...(action ? ["Create alternative"] : [])],
      analysis.rows.map(row => [row.label, targetValue(row.kind, row.current), targetValue(row.kind, row.target),
        targetValue(row.kind, row.change, true) + (row.relative == null ? "" : " (" + percent(row.relative) + ")"),
        usd(row.monthly), usd(row.savings), [targetStates[row.state], h("small", {}, row.reason)], ...(action ? [action(row)] : [])])) : null);
}

export function targetPanel(ctx) {
  const {result, decisions} = ctx;
  const [dominant] = costDrivers(result);
  const levers = result.overBudget && !result.noCapacity ? targetLevers(result) : [];
  const analysis = decisions.targets;
  return details("decision-targets", "Decision Targets",
    p("Find the nearest supported change to one assumption at a time. The active workflow, model prices and entered throughput stay fixed."),
    dominant && result.total.monthly > 0 ? p("Share of estimated recurring cost from " + dominant[0].toLowerCase() + " is " + percent(dominant[1] / result.total.monthly) + ".") : null,
    levers.length ? h("fieldset", {}, h("legend", {}, "Lock assumptions that must stay fixed"),
      fields(levers.map(lever => check("target-lock-" + lever.id, lever.label, decisions.locks.has(lever.id), enabled => {
        if (enabled) decisions.locks.add(lever.id);
        else decisions.locks.delete(lever.id);
        ctx.setDecision("targets", null);
      })))) : null,
    btn("Calculate budget targets", () => ctx.setDecision("targets", budgetTargets(result, ctx.evaluateFrozen, decisions.locks)),
      {id: "calculate-targets", "data-requires-valid": true, disabled: ctx.stale}),
    ctx.lab.scenarios.length >= scenarioLimit ? p("The workspace has " + scenarioLimit + " scenarios. Remove one to try a new alternative.") : null,
    targetSummary(analysis, row => row.state === "reachable" ? btn("Try as new scenario", () =>
      ctx.tryTarget(row.scenario, row.label), {id: "try-" + row.id, "aria-label": "Try as new scenario for " + row.label,
        "data-requires-valid": true, disabled: ctx.stale || ctx.lab.scenarios.length >= scenarioLimit}) : null));
}

const displayValue = (value, key) => {
  if (value == null || value === "") return "Unspecified";
  if (Array.isArray(value)) return value.join(", ") || "None";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value !== "number") return ({
    reviewLayers: {unconfirmed: "Awaiting scope selection", both: "Graph and project-wide", graph: "Graph review only", project: "Project-wide review only"},
    deployment: {api: "Managed API", local: "Self-hosted or local", either: "Either deployment"},
    workload: {chat: "Text", vision: "Vision", coding: "Coding"},
    cacheKind: {cache_write: "Cache write", cache_write_5m: "5-minute cache write", cache_write_1h: "1-hour cache write",
      cache_write_12h: "12-hour cache write", explicit_cache_creation: "Explicit cache creation"}
  }[key]?.[value]) || value;
  return ["reviewRate", "completion", "acceptance", "utilization", "failure"].includes(key) ? percent(value) : num(value);
};
const signedUSD = value => value >= .0000005 ? "+" + usd(value) : usd(value);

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
    ["Local throughput and capacity", ...diff.sides.map(side => side.localState + " · " + side.localFeasibility)],
    ["Recorded sample applicability", ...diff.sides.map(side => side.sampleState)],
    ["Completion rate", ...diff.sides.map(side => side.completion)],
    ["Conditional acceptance", ...diff.sides.map(side => side.conditionalAcceptance)],
    ...diff.warnings.map(value => ["Comparison note", value]), [],
    ...diffRows(diff).map(([label, amount]) => [label, amount == null ? null : roundBridgeAmount(amount)]), [],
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
  const bridge = diff.bridge?.rows;
  const largest = bridge?.some(row => row.state === "Ambiguous") ? null :
    bridge?.reduce((best, row) => !best || Math.abs(row.delta) > Math.abs(best.delta) ? row : best, null);
  const assumptions = rows => rows.map(row =>
    [row.group, row.label, displayValue(row.before, row.key), displayValue(row.after, row.key)]);
  return box(h("h3", {}, "Scenario difference"), p(diff.sides[0].name + " → " + diff.sides[1].name),
    table("Pricing and measurement basis", ["Scenario", "Pricing date (UTC)", "Catalog snapshot", "Local throughput", "Local capacity", "Recorded sample"],
      diff.sides.map(side => [side.name, side.pricingDate, side.catalogDate, side.localState, side.localFeasibility, side.sampleState])),
    h("ul", {class: "stat-list"}, diff.warnings.map(warning => h("li", {}, warning))),
    diff.error ? p(diff.error) : [
      table("Ownership differences", ["Cost", "Change from A to B"], diffRows(diff).map(([label, amount]) => [label, signedUSD(roundBridgeAmount(amount))])),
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
  const {pair} = ctx.lab;
  const options = ctx.scenarioLabels.map((label, i) => [String(i), label]);
  return details("comparison-options", "Explain scenario differences",
    fields(
      select("comparison-a", "Scenario A", options, String(pair.a), value => ctx.setPair("a", Number(value))),
      select("comparison-b", "Scenario B", options, String(pair.b), value => ctx.setPair("b", Number(value)))),
    pair.a === pair.b ? p("Choose two distinct saved scenarios.") : null,
    ctx.pairStale ? p("Correct invalid inputs in both selected scenarios.") : null,
    btn("Explain difference", ctx.calculateDiff, {id: "explain-difference", "data-requires-valid": true,
      disabled: ctx.stale || ctx.pairStale || pair.a === pair.b}),
    diffSummary(ctx.diff),
    h("h3", {}, "Compare accepted outcomes"),
    p("Completion means completed out of attempted tasks. Conditional acceptance means accepted out of completed tasks. Their product is end-to-end acceptance."),
    fields(
      select("outcome-mode", "Comparison mode", [["volume", "Fixed request volume"], ["accepted", "Fixed accepted-outcome target"]],
        ctx.outcomeConfig.mode, value => ctx.setOutcome("mode", value)),
      numeric("outcome-goal", ctx.outcomeConfig.mode === "accepted" ? "Target accepted outcomes per month" : "Requests per month in each scenario",
        ctx.outcomeGoal, value => ctx.setOutcome(ctx.outcomeConfig.mode, value), maxRequests, 1, null, false, 1),
      check("outcome-measured-a", "Use recorded sample rates for Scenario A", ctx.outcomeConfig.measuredA, value => ctx.setOutcome("measuredA", value)),
      check("outcome-measured-b", "Use recorded sample rates for Scenario B", ctx.outcomeConfig.measuredB, value => ctx.setOutcome("measuredB", value))),
    p("Each case uses its own outcome assumptions. Enter rates in Enterprise costs or select a recorded sample. Protocol compatibility needs independent review."),
    btn("Compare outcomes", ctx.calculateOutcomes, {id: "calculate-outcomes", "data-requires-valid": true,
      disabled: ctx.stale || ctx.pairStale || pair.a === pair.b}),
    outcomeSummary(ctx.outcomes));
}

export function outcomeReportRows(result) {
  if (!result) return [];
  return [
    ["Outcome comparison", result.mode === "accepted" ? "Fixed accepted-outcome target" : "Fixed request volume", result.goal],
    ["Status", outcomeStates[result.state], result.reason],
    ["Scenario", ...result.sides.map(side => side.name)],
    ["Pricing date (UTC)", ...result.sides.map(side => side.pricingDate)],
    ["Outcome rate basis", ...result.sides.map(side => side.assumed.basis)],
    ["Status by scenario", ...result.sides.map(side => outcomeStates[side.state])],
    ["Projected monthly requests", ...result.sides.map(side => side.requests)],
    ["Completion rate", ...result.sides.map(side => side.assumed.completion)],
    ["Acceptance conditional on completion", ...result.sides.map(side => side.assumed.conditionalAcceptance)],
    ["End-to-end acceptance probability", ...result.sides.map(side => side.assumed.rate)],
    ["Expected accepted outcomes", ...result.sides.map(side => side.expected)],
    ["Recurring monthly cost (USD)", ...result.sides.map(side => side.monthly)],
    ["Cost per accepted outcome at comparison volume or target (USD)", ...result.sides.map(side => side.perAccepted)],
    ["Reviewer workload (hours/month)", ...result.sides.map(side => side.reviewHours?.total)],
    ["Local capacity", ...result.sides.map(side => side.capacity?.label)],
    ["Local throughput source", ...result.sides.map(side => side.capacity?.throughputSource)],
    ["Local throughput applicability", ...result.sides.map(side => side.capacity?.throughputStatus)],
    ["Local costs", ...result.sides.map(side => side.capacity?.costsStatus)],
    ["Local invocations needed", ...result.sides.map(side => side.capacity?.invocations)],
    ["Estimated local capacity (invocations/month)", ...result.sides.map(side => side.capacity?.maxInvocations)],
    ["Measured sample size", ...result.sides.map(side => side.assumed.tested)],
    ["Sample accepted", ...result.sides.map(side => side.assumed.accepted)],
    ["Sample acceptance Wilson 95% lower", ...result.sides.map(side => side.assumed.interval?.[0])],
    ["Sample acceptance Wilson 95% upper", ...result.sides.map(side => side.assumed.interval?.[1])],
    ["Evaluation notes", ...result.sides.map(side => side.assumed.protocol)],
    ["Cost parity status", result.parity?.state, result.parity?.required, result.parity?.reason]
  ];
}

export function outcomeSummary(result) {
  if (!result) return null;
  const targetMode = result.mode === "accepted";
  const methods = [
    ["Evidence basis", side => side.assumed.basis],
    ["Pricing date (UTC)", side => side.pricingDate],
    ["Estimate status", side => outcomeStates[side.state]],
    ["Requested volume per month", side => num(side.requests)],
    ["Completion rate", side => percent(side.assumed.completion)],
    ["Acceptance conditional on completion", side => percent(side.assumed.conditionalAcceptance)],
    ["End-to-end acceptance", side => percent(side.assumed.rate)],
    ["Expected accepted outcomes", side => num(side.expected)],
    ["Recurring monthly cost", side => usd(side.monthly)],
    [targetMode ? "Recurring cost per target outcome" : "Recurring cost per expected accepted outcome", side => usd(side.perAccepted)],
    ["Reviewer hours per month", side => num(side.reviewHours?.total)],
    ["Local capacity", side => side.capacity ? [
      side.capacity.label,
      h("small", {}, side.capacity.throughputStatus + " · " + side.capacity.costsStatus),
      h("small", {}, num(side.capacity.invocations) + " needed · " + num(side.capacity.maxInvocations) + " estimated monthly capacity")
    ] : "No active local stage"]
  ];
  if (result.sides.some(side => side.assumed.tested !== undefined)) methods.push(
    ["Measured sample", side => side.assumed.tested > 0 ? num(side.assumed.accepted) + " accepted of " + num(side.assumed.tested) + " tested" : "Unavailable"],
    ["Wilson 95% interval for end-to-end acceptance", side => side.assumed.interval?.map(percent).join(" to ") || "Unavailable"],
    ["Evaluation notes", side => side.assumed.protocol || "Unspecified"]);
  const {parity} = result;
  return h("div", {class: "box outcome-summary"}, h("h3", {}, "Outcome comparison results"),
    p((targetMode ? "Fixed accepted-outcome target · " : "Fixed request volume · ") + num(result.goal) + " per month"),
    p([outcomeStates[result.state], result.reason].filter(Boolean).join(" · ")),
    result.sides.length ? table("Outcome cost and feasibility", ["Metric", ...result.sides.map(side => side.name)],
      methods.map(([label, format]) => [label, ...result.sides.map(format)])) : null,
    result.sides.map(side => side.reason ? p(side.name + " · " + side.reason) : null),
    parity ? p(parity.state === "unavailable" ? "Cost parity unavailable. " + parity.reason :
      "At this fixed request volume, Scenario B " + (parity.state === "impossible" ?
        "would need an impossible " : "would need ") + percent(parity.required) +
      " end-to-end acceptance to match A’s cost per accepted outcome at unchanged recurring cost.") : null,
    p("Outcome cost estimates depend on each project’s rates, review and workload. Financial parity does not establish equivalent quality."));
}
