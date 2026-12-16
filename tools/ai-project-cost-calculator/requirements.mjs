import {nativeProfiles} from "./native.mjs";
import "../../assets/workload-prefill.js";
import {cacheKinds, capabilities, modalities, presets, priorities, usePreset, maxRequests} from "./scenario.mjs";
import {dimensions, endpointOptions, pricing} from "./catalog.mjs";
import {h, p, title, section, box, fields, numeric, input, select, many, check, btn, details, lazyDetails, table, link, usd, num, notice} from "./dom.mjs";

export const deploymentLabels = {api: "Managed API", local: "Self-hosted or local", either: "Either deployment"};
const contracts = {
  redirected: "Automatic redirection", "announced-shutdown": "Announced shutdown",
  "earliest-retirement": "Earliest possible retirement", successor: "Published successor"
};
export const modelLabel = model => model ?
  [model.model, model.provider, model.limited_access ? "Provider approval required" : null].filter(Boolean).join(" · ") :
  "Select a model";
export const modelOptions = (models, placeholder = "Select a model") =>
  [["", placeholder], ...models.map(model => [model.model_id, modelLabel(model)])];

export function contractNotes(row) {
  return row.contract.transitions.map(item => h("li", {},
    [contracts[item.kind], item.effective_at, item.target_id].filter(Boolean).join(" · "), " ",
    link("Official lifecycle notice", item.source_url), " · verified ", item.verified_at));
}

export function rateFields(ctx, w, write, model, id, date) {
  const tiers = model ? pricing.serviceTiersFor(model) : ["Standard", ...new Set(ctx.catalog.models.flatMap(item => pricing.serviceTiersFor(item).slice(1)))];
  const options = model ? endpointOptions(model, date, w.tier) : ctx.endpoints;
  const endpoints = new Map(options.map(item => [JSON.stringify([item.scope, item.region]), item.scope + " · " + item.region]));
  const selectedEndpoint = w.scope ? JSON.stringify([w.scope, w.region]) : "";
  const availableDimensions = model ? dimensions(model) : [];
  const reset = (key, value) => write({...w, [key]: value});
  return fields(
    numeric(id + "-input", "Uncached input tokens", w.input, n => reset("input", n), 10_000_000),
    numeric(id + "-cached", "Cached input tokens", w.cached, n => reset("cached", n), 10_000_000),
    numeric(id + "-write", "Cache-write tokens", w.cacheWrite, n => reset("cacheWrite", n), 10_000_000),
    numeric(id + "-output", "Output tokens", w.output, n => reset("output", n), 10_000_000),
    select(id + "-cachekind", "Cache write charge", cacheKinds.map(k => [k, k.replaceAll("_", " ")]),
      w.cacheKind, value => reset("cacheKind", value)),
    select(id + "-tier", "Service tier", tiers.map(k => [k, k]), w.tier, tier => write({...w, tier, scope: "", region: ""})),
    select(id + "-endpoint", "Billing scope and region", [["", "Catalog default"], ...endpoints],
      selectedEndpoint, value => {
        const [scope, region] = value ? JSON.parse(value) : ["", ""];
        write({...w, scope, region});
      }),
    select(id + "-dimension", "Native or media dimension",
      [["", "Use model's default meter"], ...availableDimensions.map(item => [item.id, item.label])],
      w.dimension, value => reset("dimension", value), "Select a reference model for its documented dimensions."),
    numeric(id + "-units", "Billed units per invocation", w.units, n => reset("units", n), 1_000_000, "any"));
}

export function modelCostsLink(ctx, row) {
  if (row?.quote?.meter !== "tokens" || !row.model.calculator_eligible || ctx.s.workload.cacheWrite ||
      ctx.s.workload.tier !== "Standard" || ctx.s.workload.scope || ctx.s.priceFactor !== 1) return null;
  const s = ctx.s;
  const query = globalThis.SXFWorkloadPrefill.query({model: row.model.model_id, input: s.workload.input, cached: s.workload.cached,
    output: s.workload.output, requests: s.requests, date: s.workload.date});
  return link("Open cost calculator", "/tools/ai-model-cost-calculator/?" + query);
}

function screeningBlockers(rows) {
  const counts = new Map();
  for (const row of rows) {
    for (const reason of new Set([...row.excluded, ...row.uncertain])) {
      counts.set(reason, (counts.get(reason) || 0) + 1);
    }
  }
  return [...counts].sort(([a, ac], [b, bc]) => bc - ac || a.localeCompare(b)).slice(0, 6);
}

export function workflowPricing({result, catalog}, open) {
  const quotes = new Map();
  for (const {node, calls, api} of result.graph?.rows || []) {
    if (!node.modelId || node.type === "local" || !(calls > 0)) continue;
    const name = catalog.byId.get(node.modelId)?.model || node.modelId;
    const date = api.priceObserved || api.checked;
    const dateLabel = api.priceObserved ? "Pricing observed " : "Pricing checked ";
    quotes.set(JSON.stringify([name, date, dateLabel, api.reviewRequired]), {
      name, date, dateLabel, review: Boolean(api.reviewRequired)
    });
  }
  const sources = [...quotes.values()];
  const describe = ({name, date, dateLabel, review}) => [
    h("strong", {}, name), " · ", date ? [dateLabel, h("time", {datetime: date}, date)] : "Pricing date unavailable",
    review ? " · Pricing reverification due" : null
  ];
  if (!sources.length) return h("span", {}, "Workflow pricing date unavailable");
  if (sources.length === 1) return h("span", {}, describe(sources[0]));
  const due = sources.some(source => source.review);
  return h("details", {open}, h("summary", {}, describe(sources[0]), " · +" + (sources.length - 1) + " workflow pricing records",
    due && !sources[0].review ? " · Other pricing needs reverification" : null),
    h("ul", {}, sources.slice(1).map(source => h("li", {}, describe(source)))));
}

export function requirements(ctx) {
  const {s, update, replace, lab, catalog, found} = ctx;
  const set = key => value => update({[key]: value});
  const updateW = workload => update({workload});
  const project = select("project", "What are you building?", Object.entries(presets).map(([id, preset]) => [id, preset.label]), s.project,
    value => replace(usePreset(s, value)));
  const history = check("historical", "Include historical models", s.historical, set("historical"));
  const configured = catalog.byId.get(s.workload.modelId);
  const shortlist = found.eligible.slice(0, lab.allModels ? undefined : 5);
  const filters = fields(
    project,
    numeric("requests", "Requests per month", s.requests, set("requests"), maxRequests, 1, null, false, 1),
    numeric("budget", "Monthly budget (USD)", s.budget, set("budget"), 1_000_000_000, "any", "Leave blank for no limit.", true),
    select("deployment", "Where should it run?", Object.entries(deploymentLabels), s.deployment, set("deployment")),
    select("input-mode", "Required input", [["", "Any"], ...(s.inputMedia.length > 1 ? [["multiple", "Multiple selected in Advanced"]] : []), ...modalities.map(m => [m, m])],
      s.inputMedia.length > 1 ? "multiple" : s.inputMedia[0] || "", value => {
        if (value !== "multiple") update({inputMedia: value ? [value] : []});
      }),
    select("priority", "Most important constraint", Object.entries(priorities), s.priority, set("priority")));
  const tuning = details("advanced-details", "Workload, billing and capability filters",
    p("Token counts are per invocation. Cached and cache-write inputs are separate from uncached inputs. Native unit estimates apply to the documented charge only."),
    fields(
      select("reference-model", "Reference model or billing contract", modelOptions(catalog.models, "Automatic shortlist reference"),
        s.workload.modelId, modelId => updateW({...s.workload, modelId, dimension: "", scope: "", region: ""})),
      input("billing-date", "Billing date (UTC)", s.workload.date, date => updateW({...s.workload, date}), {type: "date", required: true}),
      select("meter", "Workload billing meter",
        ["catalog", "tokens", "pages", "minutes", "images", "characters", "requests", "search_units", "instance_hours"].map(m => [m, m === "catalog" ? "Any catalog meter" : m.replaceAll("_", " ")]), s.meter, meter => update({meter, nativeContract: ""})),
      s.meter !== "tokens" && s.deployment !== "local" ? select("native-profile", "Comparable native workload", [["", "Show all documented contracts"], ...Object.entries(nativeProfiles)],
        s.nativeContract, set("nativeContract"), "Compare charges only within a workload class.") : null,
      numeric("context", "Minimum context tokens", s.context, set("context"), 10_000_000),
      numeric("max-output", "Minimum maximum output", s.maxOutput, set("maxOutput"), 10_000_000),
      numeric("concurrency", "Evaluation concurrency", s.concurrency, set("concurrency"), 10000, 1, "Used in the measurement plan.", false, 1),
      many("input-media", "Required input modalities", modalities, s.inputMedia, set("inputMedia")),
      many("output-media", "Required output modalities", modalities, s.outputMedia, set("outputMedia")),
      many("capabilities", "Required capabilities", capabilities, s.required, set("required")),
      many("providers", "Allowed providers (none = all)", [...new Set(catalog.models.map(m => m.provider))].sort(), s.providers, set("providers")),
      check("verified-only", "Require current pricing verification", s.verifiedOnly, set("verifiedOnly")), history),
    rateFields(ctx, s.workload, updateW, configured, "workload", s.workload.date));
  const options = h("div", {class: "segment", role: "group", "aria-label": "Experience level"},
    btn("Quick decision", () => ctx.mode("quick"), {id: "mode-quick", "aria-pressed": String(lab.mode === "quick")}),
    btn("Advanced lab", () => ctx.mode("advanced"), {id: "mode-advanced", "aria-pressed": String(lab.mode === "advanced")}));
  const current = presets[s.project];
  const autoModel = ctx.result.auto && ctx.result.scenario?.nodes.length === 2 ?
    found.rows.find(row => row.model.model_id === ctx.result.scenario.nodes[1].modelId) : null;
  const presetText = [current.label + " preset", s.workload.input + s.workload.cached + s.workload.cacheWrite > 0 ?
    num(s.workload.input + s.workload.cached + s.workload.cacheWrite) + " input / " + num(s.workload.output) + " output tokens per invocation" :
    num(s.workload.units) + " billed " + (s.meter === "catalog" ? "units" : s.meter) + " per invocation",
    "Editable assumptions"].join(" · ");
  const reference = configured ? found.rows.find(row => row.model.model_id === configured.model_id) : null;
  const referenceNote = reference ? box(h("h3", {}, "Reference quote"),
    p(modelLabel(configured) + " · " + (reference.quote?.ok ? usd(reference.monthly) + " per month · " + reference.quote.label :
      reference.quote?.message || reference.excluded.join(" · ") || "Quote unavailable")),
    modelCostsLink(ctx, reference), " ", link("Pricing source", reference.quote?.sourceUrl)) : null;
  if (lab.mode === "advanced") tuning.open = true;

  const comparison = shortlist.length ? h("div", {class: "shortlist"}, table("Eligible models", ["Model", "Capacity", "Monthly estimate", "Action"], shortlist.map(row => [
    [link(row.model.model, row.model.sxf_url) || row.model.model,
      h("small", {}, row.model.provider + " · " + row.model.model_id)],
    [num(row.model.context_window), h("small", {}, row.model.context_window == null ? "Context unpublished" : "context tokens")],
    [usd(row.monthly), h("small", {}, row.quote?.ok ? [row.quote.label, row.priceProfile ? " · " + row.priceProfile : "", " · " + row.quote.displayUnit] : "Local analysis needed")],
    btn("Use in workflow", () => ctx.addModel(row.model.model_id, s.deployment === "local" || !row.quote?.ok ? "local" : "model"),
      {id: "choose-" + row.model.model_id.replace(/[^\w-]/g, "-")})
  ]))) : notice("No models meet every documented requirement at these settings. Inspect the evidence gaps and exclusion reasons below.");
  const notes = shortlist.length ? details("candidate-notes", "Why these models are eligible", shortlist.map(row =>
    box(h("h3", {}, modelLabel(row.model)), p("Documented requirements met: " + [...s.required, ...s.inputMedia, ...s.outputMedia].join(", ")),
      p("Catalog verification: " + (row.model.provenance?.verified_at || "unavailable")),
      h("ul", {class: "stat-list"}, row.warnings.map(value => h("li", {}, value)), contractNotes(row),
        h("li", {}, link("Provider specifications", row.model.provenance?.evidence?.model_identity), " ",
          link("Published pricing", row.quote?.sourceUrl), " ", modelCostsLink(ctx, row))))))
    : null;
  const missing = found.rows.filter(row => row.uncertain.length && !row.excluded.length);
  const blocked = found.rows.filter(row => row.excluded.length);
  const allReasons = rows => rows.length ? table("Model screening reasons", ["Model", "Reasons"], rows.map(row => [
    [link(row.model.model, row.model.sxf_url), h("small", {}, row.model.model_id)], [...row.excluded, ...row.uncertain].join(" · ")
  ])) : p("None.");
  return [title("Project requirements", "Screen the source-linked catalog against your workload and hard constraints.", options),
    ctx.startPreset ? h("fieldset", {id: "quick-start"}, h("legend", {}, "What are you trying to estimate?"),
      h("div", {class: "lab-actions"}, [
        ["support", "Chatbot or customer support"], ["document-rag", "Documents or RAG"],
        ["agent", "Multi-model AI agent"], ["local", "Cloud versus local"]
      ].map(([id, label]) => btn(label, () => ctx.startPreset(id), {disabled: ctx.stale, "data-requires-valid": true})))) : null,
    filters, h("p", {class: "section-copy", style: "margin-top:10px"}, presetText +
      (s.budget !== null ? " · Budget " + usd(s.budget) + " per month" : " · No budget cap")),
    current.note ? p(current.note) : null,
    autoModel?.quote?.ok ? p((s.workload.modelId ? "Selected reference " : "Initial estimate uses ") + autoModel.model.model +
      (s.workload.modelId ? "" : " based on the shortlist order") + " · " + autoModel.quote.label +
      (autoModel.quote.reviewRequired ? " · price reverification due." : ".")) : null,
    tuning, referenceNote,
    s.workload.modelId && !configured ? notice("Saved reference " + s.workload.modelId +
      " is unavailable. Select another model explicitly to change this scenario.") : null,
    section("Eligible shortlist", found.eligible.length + " eligible · " + missing.length + " need evidence · " + blocked.length + " excluded"),
    p(s.priority === "cost" && !found.comparable ?
      "Costs are ordered within comparable workload classes. Choose a class or a reference model to calculate a single-model estimate." :
      "Order by " + found.strategy.toLowerCase() + "."),
    s.deployment !== "local" && s.meter !== "tokens" && lab.mode === "quick" ?
      select("quick-native-profile", "Billing workload", [["", "Compare within documented classes"], ...Object.entries(nativeProfiles)],
        s.nativeContract, set("nativeContract")) : null,
    p("Coverage includes published catalog records. Models and rates awaiting verification or editorial approval are outside these estimates."),
    comparison,
    !found.eligible.length ? box(p("No model meets all current requirements. A model can have several blocking reasons."),
      p("Presets set the initial input, output and billing requirements. Use Advanced lab to change incompatible combinations."),
      table("Most frequent screening blockers", ["Constraint", "Models"], screeningBlockers(found.rows)),
      btn("Inspect or change filters", () => {
        tuning.open = true;
        tuning.querySelector("summary").focus();
      })) : null,
    found.eligible.length > 5 ? btn(lab.allModels ? "Show five candidates" : "Show all " + found.eligible.length + " eligible models", () => ctx.toggleModels(), {id: "show-models"}) : null,
    notes,
    lazyDetails("uncertain-candidates", "Insufficient evidence (" + missing.length + ")", () => allReasons(missing)),
    lazyDetails("excluded-candidates", "Exclusion reasons (" + blocked.length + ")", () => allReasons(blocked))];
}
