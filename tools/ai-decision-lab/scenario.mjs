export const version = 2;
export const maxBytes = 48000;
export const scenarioLimit = 12;
export const maxNodes = 24;
export const maxEdges = 72;
export const maxRequests = 100_000_000;
export const maxRetries = 8;
export const capabilities = [
  "agents", "audio", "coding", "embeddings", "general", "image-generation", "long-context",
  "moderation", "music-generation", "ocr", "reasoning", "rerank", "speech-to-speech",
  "tool-use", "transcription", "tts", "video", "video-generation", "vision"
];
export const modalities = ["text", "image", "document", "PDF", "PPT", "audio", "video", "embedding", "embeddings", "ranking", "classification", "code"];
export const cacheKinds = ["cache_write", "cache_write_5m", "cache_write_1h", "cache_write_12h", "explicit_cache_creation"];
export const types = {
  source: "Incoming requests", classifier: "Classification", router: "Router", model: "Language model",
  reasoning: "Reasoning model", coding: "Coding model", specialist: "Specialist model", vision: "Vision model",
  embedding: "Embedding model", retrieval: "Retrieval", cache: "Cache", tool: "Tool execution",
  review: "Human review", fallback: "Fallback model", validation: "Output validation", local: "Local inference"
};
export const modelTypes = {
  model: null, reasoning: "reasoning", coding: "coding", specialist: null, vision: "vision",
  embedding: "embeddings", fallback: null, local: null
};
export const edgeKinds = {next: "Always", route: "Route share", success: "On success", failure: "On failure"};
export const presets = {
  general: {label: "General assistant", cap: "general", input: "text", output: "text", tokens: [1800, 400]},
  coding: {label: "Software development", cap: "coding", input: "text", output: "text", tokens: [5000, 1200]},
  agent: {label: "Coding agents", cap: "coding", extra: "tool-use", input: "text", output: "text", tokens: [6000, 1500]},
  support: {label: "Customer support", cap: "general", input: "text", output: "text", tokens: [1300, 260]},
  pdf: {label: "PDF Understanding", cap: "general", input: "PDF", output: "text", tokens: [4000, 500],
    note: "Estimate provider-metered PDF tokens, including any visual processing. Check file and page limits and validate accuracy on scanned pages, tables and figures."},
  documents: {label: "OCR & Document Extraction", cap: "ocr", input: "document", output: "text", tokens: [0, 0], unit: "pages",
    note: "Use the provider’s billed pages per invocation. Generic document support alone does not establish support for any specific file format."},
  "document-rag": {label: "Document RAG", cap: "general", input: "text", output: "text", tokens: [4000, 450],
    note: "The shortlist prices generation on retrieved text. Use separate components for document extraction, embeddings, retrieval and generation, with ingestion frequency and fees entered explicitly."},
  rag: {label: "Retrieval-augmented generation", cap: "general", input: "text", output: "text", tokens: [4000, 450]},
  research: {label: "Research and reasoning", cap: "reasoning", input: "text", output: "text", tokens: [12000, 1400]},
  automation: {label: "Enterprise automation", cap: "tool-use", input: "text", output: "text", tokens: [3400, 600]},
  extraction: {label: "Structured extraction", cap: "general", input: "text", output: "text", tokens: [2200, 400]},
  vision: {label: "Multimodal analysis", cap: "vision", input: "image", output: "text", tokens: [2400, 400]},
  voice: {label: "Voice transcription", cap: "transcription", input: "audio", output: "text", tokens: [0, 0], unit: "minutes"},
  image: {label: "Image generation", cap: "image-generation", input: "text", output: "image", tokens: [0, 0], unit: "images"},
  video: {label: "Video generation", cap: "video-generation", input: "text", output: "video", tokens: [0, 0], unit: "catalog"},
  embeddings: {label: "Embeddings", cap: "embeddings", input: "text", output: "embeddings", tokens: [1000, 0]},
  local: {label: "Local and private AI", cap: "general", input: "text", output: "text", tokens: [1400, 300]}
};

export const priorities = {cost: "Lowest estimated cost", capacity: "Documented context capacity", evidence: "Relevant independent evidence", privacy: "Self-hosting and privacy"};
export const number = (max, integer = false) => value => typeof value === "number" &&
  Number.isFinite(value) && value >= 0 && value <= max && (!integer || Number.isSafeInteger(value));
const bidiControls = /[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/gu;
export const cleanDisplayText = value => value.replace(bidiControls, "");
const string = max => value => typeof value === "string" && value.length <= max && cleanDisplayText(value) === value && !/[\u0000-\u001f\u007f]/u.test(value);
const enumeration = values => value => values.includes(value);
const list = (check, max) => value => Array.isArray(value) && value.length <= max && value.every(check) && new Set(value).size === value.length;
const optional = check => value => value === null || check(value);
const date = value => typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
  Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value;
const id = value => typeof value === "string" && /^[a-z][a-z0-9-]{0,31}$/.test(value);
const wholeTokens = number(10_000_000, true);
const money = number(1_000_000_000);
const fraction = number(1);
const text = string(160);
const boolean = value => typeof value === "boolean";

function checked(input, checks, label) {
  if (!input || typeof input !== "object" || Array.isArray(input) ||
      Object.keys(input).length !== Object.keys(checks).length) throw Error("Invalid " + label + " fields.");
  for (const [key, check] of Object.entries(checks)) {
    if (!Object.hasOwn(input, key) || !check(input[key])) throw Error("Invalid " + label + " field: " + key + ".");
  }
  return input;
}

const workloadChecks = {
  modelId: text, input: wholeTokens, cached: wholeTokens, cacheWrite: wholeTokens, output: wholeTokens,
  cacheKind: enumeration(cacheKinds), date, tier: text, scope: text, region: text, dimension: text, units: number(1_000_000)
};
const nodeChecks = {
  id, type: enumeration(Object.keys(types)), label: string(80), modelId: text, custom: boolean,
  input: wholeTokens, cached: wholeTokens, cacheWrite: wholeTokens, output: wholeTokens,
  cacheKind: enumeration(cacheKinds), tier: text, scope: text, region: text, dimension: text, units: number(1_000_000),
  fee: money, failure: fraction, retries: number(maxRetries, true), minutes: number(1440), hourly: money
};
const economicsChecks = {
  reviewRate: fraction, reviewMinutes: number(1440), reviewHourly: money, infrastructure: money, storage: money,
  operations: money, maintenance: money, build: money, completion: optional(fraction), acceptance: optional(fraction),
  value: optional(money), growth: number(100), reviewLayers: enumeration(["unconfirmed", "both", "graph", "project"])
};
const localChecks = {
  artifact: text, vram: number(256), context: enumeration([4096, 8192, 16384, 32768]), workload: enumeration(["chat", "coding", "vision"]),
  acquisition: money, months: number(120, true), idleWatts: number(100000), activeWatts: number(100000),
  powerPrice: money, utilization: fraction, hosting: money, maintenance: money, operations: money,
  deviceHosting: money, devices: number(100_000, true), throughput: optional(number(1_000_000)),
  capacityKey: string(4000), runtime: text, costsConfirmed: boolean
};
const measurementChecks = {
  tested: optional(number(1_000_000, true)), completed: optional(number(1_000_000, true)),
  accepted: optional(number(1_000_000, true)), latency: optional(number(86400)),
  input: optional(wholeTokens), output: optional(wholeTokens), cost: optional(money), notes: string(1000)
};

export const emptyMeasurements = () => ({
  tested: null, completed: null, accepted: null, latency: null, input: null, output: null, cost: null, notes: ""
});

export function validateMeasurements(measurements) {
  const {fingerprint = null, useForEstimate = false, ...values} = measurements || {};
  checked(values, measurementChecks, "measurement");
  if (!(fingerprint === null || string(20000)(fingerprint) && fingerprint.startsWith("sxf-evaluation-v1:")) ||
      !boolean(useForEstimate) || useForEstimate && fingerprint === null)
    throw Error("Invalid measurement provenance.");
  const {tested, completed, accepted} = values;
  if ((completed !== null && tested !== null && completed > tested) ||
      (accepted !== null && completed !== null && accepted > completed) ||
      (accepted !== null && tested !== null && accepted > tested))
    throw Error("Measured counts must satisfy accepted ≤ completed ≤ tested.");
  if (fingerprint !== null && (!(tested > 0) || completed === null || accepted === null))
    throw Error("Recorded measurements require tested, completed and accepted counts.");
  return measurements;
}

export function validate(s) {
  checked(s, {
    version: value => value === version, name: string(80), worksheet: string(100), nativeContract: string(360), project: enumeration(Object.keys(presets)), priority: enumeration(Object.keys(priorities)),
    requests: value => number(maxRequests, true)(value) && value > 0, budget: optional(money),
    deployment: enumeration(["api", "local", "either"]), providers: list(text, 80),
    required: list(enumeration(capabilities), capabilities.length), inputMedia: list(enumeration(modalities), modalities.length),
    outputMedia: list(enumeration(modalities), modalities.length), context: wholeTokens, maxOutput: wholeTokens,
    historical: boolean, verifiedOnly: boolean, meter: enumeration(["catalog", "tokens", "pages", "minutes", "images", "characters", "requests", "search_units", "instance_hours"]),
    concurrency: value => number(10000, true)(value) && value > 0, priceFactor: value => number(100)(value) && value > 0,
    workload: value => Boolean(checked(value, workloadChecks, "workload")),
    economics: value => Boolean(checked(value, economicsChecks, "economics")),
    local: value => Boolean(checked(value, localChecks, "local deployment")),
    measurements: value => Boolean(validateMeasurements(value)),
    nodes: value => Array.isArray(value) && value.length >= 1 && value.length <= maxNodes &&
      value.every(node => checked(node, nodeChecks, "component")),
    edges: value => Array.isArray(value) && value.length <= maxEdges && value.every(edge => checked(edge, {
      from: id, to: id, kind: enumeration(Object.keys(edgeKinds)), share: fraction
    }, "connection"))
  }, "scenario");
  if (s.local.devices < 1 || s.local.throughput === 0) throw Error("Enter a positive device count and measured capacity, or leave capacity blank.");
  if (s.local.months < 1) throw Error("Hardware amortization needs a positive number of months.");
  for (const item of [s.workload, ...s.nodes.filter(node => node.custom)]) {
    if (item.input + item.cached + item.cacheWrite > 10_000_000) throw Error("Total input cannot exceed 10 million tokens.");
  }
  return s;
}

export function makeNode(id, type, modelId = "") {
  return {
    id, type, label: "", modelId, custom: false, input: 0, cached: 0, cacheWrite: 0, output: 0,
    cacheKind: "cache_write", tier: "Standard", scope: "", region: "", dimension: "", units: 1,
    fee: 0, failure: 0, retries: 0, minutes: 0, hourly: 0
  };
}

export function usePreset(s, project) {
  const p = presets[project];
  return {
    ...s, project, nativeContract: "", deployment: project === "local" ? "local" : "api",
    required: [p.cap, p.extra].filter(Boolean), inputMedia: [p.input], outputMedia: [p.output],
    meter: p.unit || "tokens", context: 0, maxOutput: 0,
    workload: {...s.workload, input: p.tokens[0], output: p.tokens[1], cached: 0, cacheWrite: 0, dimension: "", units: 1}
  };
}

export function baseline(today, name = "Baseline") {
  return usePreset({
    version, name, worksheet: "", nativeContract: "", priority: "cost", requests: 10000, budget: 250, providers: [],
    historical: false, verifiedOnly: false, concurrency: 1, priceFactor: 1,
    workload: {modelId: "", input: 0, cached: 0, cacheWrite: 0, output: 0, cacheKind: "cache_write",
      tier: "Standard", scope: "", region: "", date: today, dimension: "", units: 1},
    economics: {reviewRate: 0, reviewMinutes: 0, reviewHourly: 0, infrastructure: 0, storage: 0,
      operations: 0, maintenance: 0, build: 0, completion: null, acceptance: null, value: null, growth: 0.5, reviewLayers: "unconfirmed"},
    local: {artifact: "", vram: 24, context: 4096, workload: "chat", acquisition: 0, months: 36,
      idleWatts: 0, activeWatts: 0, powerPrice: 0, utilization: 0, hosting: 0, maintenance: 0, operations: 0,
      deviceHosting: 0, devices: 1, throughput: null, capacityKey: "", runtime: "", costsConfirmed: false},
    measurements: emptyMeasurements(),
    nodes: [makeNode("source", "source")], edges: []
  }, "general");
}

// A v1 scenario remains recoverable even if its display text contains legacy directional controls.
export function migrate(item) {
  if (item?.version !== 1) return validate(item);
  const oldKeys = item.local && item.economics && Array.isArray(item.nodes);
  if (!oldKeys) throw Error("The version 1 scenario is incomplete.");
  const {fingerprint: omittedFingerprint, useForEstimate: omittedUse, ...measurements} = item.measurements || {};
  return validate({
    ...item, version, name: typeof item.name === "string" ? cleanDisplayText(item.name) : item.name,
    worksheet: "", nativeContract: "",
    local: {...item.local, deviceHosting: 0, devices: 1, throughput: null, capacityKey: "", runtime: "", costsConfirmed: false},
    economics: {...item.economics, reviewLayers: "unconfirmed"},
    nodes: item.nodes.map(node => ({...node, label: typeof node?.label === "string" ? cleanDisplayText(node.label) : node?.label})),
    measurements: {...measurements, notes: typeof item.measurements?.notes === "string" ? cleanDisplayText(item.measurements.notes) : item.measurements?.notes}
  });
}

export function decode(raw) {
  if (typeof raw !== "string" || new TextEncoder().encode(raw).length > maxBytes) throw Error("Scenario exceeds the 48 KB import limit.");
  let data;
  try { data = JSON.parse(raw); } catch { throw Error("Scenario must contain valid JSON."); }
  return migrate(data);
}

export function share(s) {
  const bytes = new TextEncoder().encode(JSON.stringify(validate(s)));
  if (bytes.length > 12000) throw Error("Scenario is too large for sharing by link. Download its JSON instead.");
  return btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export function fromShare(encoded) {
  if (typeof encoded !== "string" || encoded.length > 16000 || !/^[\w-]+$/.test(encoded))
    throw Error("Invalid or oversized scenario link.");
  let bytes;
  try { bytes = Uint8Array.from(atob(encoded.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0)); }
  catch { throw Error("Invalid scenario link encoding."); }
  return decode(new TextDecoder("utf-8", {fatal: true}).decode(bytes));
}

export function csv(rows) {
  return rows.map(row => row.map(value => {
    // Keep 15 significant digits in presentation CSV, including fractional counts
    // and very small charges. Scenario JSON retains the original number.
    const cell = typeof value === "number" && Number.isFinite(value)
      ? String(Number(value.toPrecision(15))) : String(value ?? "");
    const clean = cleanDisplayText(cell);
    const safe = typeof value === "string" && /^(?:[\t\r\n]|[\s]*[=+@-])/.test(clean) ? "'" + clean : clean;
    return '"' + safe.replaceAll('"', '""') + '"';
  }).join(",")).join("\r\n") + "\r\n";
}
