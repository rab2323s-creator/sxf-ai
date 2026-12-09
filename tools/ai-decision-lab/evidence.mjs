// The registry's measurements stay on SXF's evidence surfaces. This view references observations and protocols.
export const benchmarkFamilies = Object.freeze({
  general: {"professional-knowledge-work": "Tests knowledge-work deliverables."},
  coding: {"agentic-coding": "Exercises work on real codebases.", "scientific-coding": "Tests implementation against technical specifications."},
  agent: {"agentic-coding": "Exercises tool-mediated repository changes.", "business-automation": "Tests multi-step completion with tools."},
  support: {"professional-knowledge-work": "Covers work-like outputs. Validate support policies on your own ticket set."},
  pdf: {"long-context-reasoning": "Tests reasoning over long evidence. Measure OCR and extraction separately."},
  "document-rag": {"long-context-reasoning": "Tests use of retrieved context. Evaluate retrieval separately."},
  rag: {"long-context-reasoning": "Tests long evidence handling. Retrieval quality needs a separate labeled corpus."},
  research: {"multidisciplinary-reasoning": "Exercises reasoning across disciplines.", "frontier-science-reasoning": "Exercises expert science problems."},
  automation: {"business-automation": "Measures completion of business workflows.", "agentic-knowledge-work": "Exercises tool-mediated knowledge work."},
  extraction: {"long-context-reasoning": "Exercises locating relevant evidence. Schema validity needs its own test."},
  vision: {}, voice: {}, image: {}, video: {}, embeddings: {},
  local: {"professional-knowledge-work": "Can inform task selection. Validate the specific local artifact and runtime separately."}
});

export function evidenceIndex(data, project) {
  const out = new Map();
  if (!Array.isArray(data?.observations) || !Array.isArray(data?.benchmarks)) return out;
  const byBenchmark = new Map(data.benchmarks.map(b => [b.benchmark_id, b]));
  const latest = new Map();
  const items = [];
  for (const row of data.observations) {
    const benchmark = byBenchmark.get(row.benchmark_id);
    if (!benchmark) continue;
    const configuration = JSON.stringify(Object.entries(row.model_configuration || {}).sort(([a], [b]) => a.localeCompare(b)));
    const key = JSON.stringify([row.model_id, row.benchmark_id, row.comparable_group, row.evidence_type, row.evaluator, configuration]);
    const sourceAvailable = data.source_availability?.[row.source_url] !== "unavailable";
    if (sourceAvailable && (!latest.has(key) || latest.get(key) < row.observed_at)) latest.set(key, row.observed_at);
    items.push({key, row, benchmark, sourceAvailable});
  }
  for (const item of items) {
    const {row, benchmark, sourceAvailable, key} = item;
    const relevant = benchmarkFamilies[project]?.[benchmark.category] || null;
    const current = sourceAvailable && benchmark.status === "active" && latest.get(key) === row.observed_at;
    if (!out.has(row.model_id)) out.set(row.model_id, []);
    const {score, ...reference} = row;
    out.get(row.model_id).push({row: reference, benchmark, sourceAvailable, relevant, current});
  }
  for (const items of out.values()) items.sort((a, b) => Number(b.current && !!b.relevant) - Number(a.current && !!a.relevant) ||
    b.row.observed_at.localeCompare(a.row.observed_at));
  return out;
}

const taskTests = {
  general: ["Run a representative set of grounded questions, edge cases and out-of-scope requests."],
  coding: ["Freeze repository snapshots and score compiler, unit test and review outcomes."],
  agent: ["Repeat authorized tasks in isolated repositories. Score test outcomes, permission handling and safe recovery."],
  support: ["Sample ticket urgency, escalation and policy exceptions. Have reviewers grade resolution and tone."],
  pdf: ["Use representative PDFs, including scans and figures. Grade page citations, reasoning, and unsupported answers."],
  "document-rag": ["Measure ingestion costs, retrieval recall and citation support separately. Freeze the corpus and index."],
  documents: ["Stratify by format, page count, scan quality and table density. Compare extraction against reference values."],
  rag: ["Freeze the document corpus and retrieval index. Grade citation support, recall and abstention."],
  research: ["Verify each material claim and source. Test questions with insufficient evidence and conflicting references."],
  automation: ["Capture expected system state for each workflow. Measure schema validity, approval gates and recovery."],
  extraction: ["Compare fields with labeled records. Count schema violations, missing fields and unsupported values."],
  vision: ["Sample lighting, image sizes and ambiguous cases. Include images with missing or obscured content."],
  voice: ["Use licensed clips across accents, noise and speech rates. Measure word errors, streaming delay and escalation."],
  image: ["Score prompt adherence and consistency with a fixed rubric. Verify asset rights before use."],
  video: ["Use prompts with motion and timing constraints. Score continuity, clip length and per-deliverable cost."],
  embeddings: ["Freeze query, document and relevance sets. Measure recall and precision before changing vector spaces."],
  local: ["Pin the checkpoint, artifact, quantization and runtime. Measure memory headroom and throughput at the intended context."]
};

export function evaluationPlan(s) {
  return [
    ...taskTests[s.project],
    "Freeze the rubric, acceptance threshold, test split, prompt version, model ID and settings before running comparisons.",
    "Use the same held-out cases for each candidate. Log completion, correctness, human acceptance and exceptions.",
    "Record p95 end-to-end latency and observed input, output and cached token usage at " + s.concurrency + (s.concurrency === 1 ? " concurrent request." : " concurrent requests."),
    "Exercise timeouts, retries, fallbacks and manual review with fixed seeds or repeated runs where supported.",
    "Verify retention, endpoint location, access boundaries and sensitive-data handling before using project data.",
    "Reconcile actual invoices and review labor. Divide the total by accepted outcomes and report the sample size."
  ];
}

export function measured(s) {
  const {tested, completed, accepted, cost} = s.measurements;
  return {completion: tested > 0 && completed !== null ? completed / tested : null,
    acceptance: completed > 0 && accepted !== null ? accepted / completed : null,
    outcomeCost: accepted > 0 && cost !== null ? cost / accepted : null};
}

export function screenMeasured(scenarios, constraints) {
  return scenarios.map(scenario => {
    const {tested, completed, accepted, cost} = scenario.measurements;
    const completionFailure = tested > 0 && completed !== null ? 1 - completed / tested : null;
    const acceptance = tested > 0 && accepted !== null ? accepted / tested : null;
    const outcomeCost = accepted > 0 && cost !== null ? cost / accepted : null;
    const checks = [
      [constraints.acceptance, acceptance, (value, threshold) => value >= threshold, "acceptance"],
      [constraints.failure, completionFailure, (value, threshold) => value <= threshold, "failure"],
      [constraints.maxCost, outcomeCost, (value, threshold) => value <= threshold, "cost per accepted"]
    ];
    const gaps = checks.filter(([threshold, value]) => threshold !== null && value === null).map(row => row[3]);
    const rejects = checks.filter(([threshold, value, pass]) => threshold !== null && value !== null &&
      !pass(value, threshold)).map(row => row[3]);
    return {scenario, tested, completionFailure, acceptance, outcomeCost, gaps, rejects};
  });
}
