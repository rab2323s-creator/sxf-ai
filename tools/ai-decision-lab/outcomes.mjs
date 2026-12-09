import {sampleApplicability} from "./measurements.mjs";
import {maxRequests, validate} from "./scenario.mjs";

export const outcomeStates = {
  lower: "Lower estimated cost under stated assumptions",
  higher: "Higher estimated cost under stated assumptions",
  inconclusive: "Inconclusive",
  noncomparable: "Not comparable",
  unverified: "Capacity unverified",
  insufficient: "Capacity insufficient",
  missing: "Missing outcome assumptions",
  zero: "No accepted outcomes",
  evaluated: "Estimate available"
};

export function wilson95(accepted, tested) {
  if (!Number.isSafeInteger(tested) || tested <= 0 ||
      !Number.isSafeInteger(accepted) || accepted < 0 || accepted > tested) return null;
  const z = 1.959963984540054;
  const rate = accepted / tested;
  const adjustment = z * z / tested;
  const center = (rate + adjustment / 2) / (1 + adjustment);
  const radius = z * Math.sqrt((rate * (1 - rate) + adjustment / 4) / tested) / (1 + adjustment);
  return [Math.max(0, center - radius), Math.min(1, center + radius)];
}

function assumptions(result, useMeasured) {
  const {scenario, modeledCompletion} = result;
  const sample = useMeasured || scenario.measurements.useForEstimate ?
    sampleApplicability(scenario, result.evaluationFingerprint?.()) : null;
  if (useMeasured || sample?.usedForEstimate) {
    const {tested, accepted, completed, notes, rates, state, label} = sample;
    return {basis: rates ? "Measured sample" : label, applicability: state,
      rate: rates?.endToEnd ?? null, completion: rates?.completion ?? null,
      conditionalAcceptance: rates?.acceptance ?? null, tested, completed, accepted,
      interval: rates ? wilson95(accepted, tested) : null, protocol: notes || null};
  }
  const completion = scenario.economics.completion ?? modeledCompletion ?? null;
  const conditionalAcceptance = scenario.economics.acceptance;
  const rate = completion === null || conditionalAcceptance === null ? null : completion * conditionalAcceptance;
  return {completion, conditionalAcceptance, rate,
    basis: rate === null ? "Unknown" : scenario.economics.completion === null ?
      "Modelled completion and user-assumed conditional acceptance" : "User-assumed"};
}

function reviewerHours(result) {
  const {economics, requests} = result.scenario;
  const graph = economics.reviewLayers === "project" ? 0 : (result.graph?.rows || [])
    .filter(row => row.node.type === "review").reduce((sum, row) => sum + row.calls * row.node.minutes / 60, 0);
  const project = economics.reviewLayers === "graph" ? 0 : requests * economics.reviewRate * economics.reviewMinutes / 60;
  return {project, graph, total: project + graph};
}

function alternative(result, config, evaluate, useMeasured) {
  const assumed = assumptions(result, useMeasured);
  const summary = {name: result.scenario.name, pricingDate: result.scenario.workload.date, assumed};
  if (assumed.rate === null) return {...summary, state: "missing",
    reason: assumed.applicability ? assumed.basis + ". Record a fresh sample for this workflow." : null};
  const fixedOutcomes = config.mode === "accepted";
  if (fixedOutcomes && assumed.rate === 0) return {...summary, state: "zero"};
  const requests = fixedOutcomes ? Math.ceil(config.goal / assumed.rate) : config.goal;
  if (!Number.isSafeInteger(requests) || requests < 1 || requests > maxRequests)
    return {...summary, state: "noncomparable", requests, reason: "Required volume is outside the supported request range."};
  const scenario = {...result.scenario, requests, economics: {
    ...result.scenario.economics, completion: assumed.completion, acceptance: assumed.conditionalAcceptance
  }};
  validate(scenario);
  const estimate = evaluate(scenario);
  const {local} = estimate;
  const capacity = estimate.hasLocal ? {
    state: local.capacityFits === false ? "insufficient" : estimate.noCapacity ? "unverified" : "verified",
    invocations: local.invocations, maxInvocations: local.maxInvocations,
    measurement: local.measurement?.state, compatible: local.compatible
  } : null;
  const expected = estimate.total?.accepted ?? requests * assumed.rate;
  const row = {...summary, requests, capacity, expected, monthly: estimate.total?.monthly ?? null,
    reviewHours: reviewerHours(estimate)};
  if (capacity?.state === "insufficient" || capacity?.state === "unverified") return {...row, state: capacity.state};
  if (!estimate.ok || !estimate.total) return {...row, state: "noncomparable", reason: estimate.error || "A complete quote is required."};
  if (expected <= 0) return {...row, state: "zero"};
  return {...row, state: "evaluated", perAccepted: fixedOutcomes ? estimate.total.monthly / config.goal : estimate.total.costPerAccepted,
    perExpectedAccepted: estimate.total.costPerAccepted};
}

export function outcomeComparison(a, b, evaluate, {mode = "volume", goal, measuredA = false, measuredB = false} = {}) {
  const config = {mode, goal};
  if (!["volume", "accepted"].includes(mode) || !Number.isFinite(goal) || goal <= 0 ||
      mode === "volume" && (!Number.isSafeInteger(goal) || goal > maxRequests) || mode === "accepted" && goal > maxRequests)
    return {...config, state: "noncomparable", reason: "Enter a valid comparison volume or accepted-outcome target.", sides: []};

  const sides = [alternative(a, config, evaluate, measuredA), alternative(b, config, evaluate, measuredB)];
  const [reference, candidate] = sides;
  const result = {...config, sides};
  const failed = sides.find(side => side.state !== "evaluated");
  if (failed) return {...result, state: "noncomparable", reason: failed.reason || outcomeStates[failed.state]};
  if (sides.some(side => side.assumed.applicability === "applicable")) return {...result, state: "noncomparable",
    reason: "Evaluation protocol compatibility is unverified. Sample intervals describe end-to-end acceptance only."};
  const delta = candidate.perAccepted - reference.perAccepted;
  const parity = mode === "volume" && reference.perAccepted > 0 ?
    candidate.monthly / candidate.requests / reference.perAccepted : null;
  return {...result, delta, state: Math.abs(delta) <= 1e-12 ? "inconclusive" : delta < 0 ? "lower" : "higher",
    parity: parity === null ? {state: "unavailable", reason: mode === "accepted" ?
      "Changing the outcome rate changes the required volume and may change feasibility." : "The reference outcome cost is zero."} :
      parity > 1 ? {state: "impossible", required: parity} : {state: "available", required: parity},
    reason: "Scenario B is compared with A using workload-specific outcome assumptions."};
}
