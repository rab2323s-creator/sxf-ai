# SXF AI Decision Lab

The static workspace at `/tools/ai-project-cost-calculator/` screens the public model catalog, estimates workflow costs, and helps teams plan a workload-specific model evaluation. It runs in the browser with no accounts, model APIs, or server-side project storage.

## Data and module boundaries

| Area | Source |
| --- | --- |
| Canonical model identity, capabilities and billing | `api/v1/models.json`, generated from `data/model-catalog/`. The existing site tools use its byte-identical `data/model-pricing.json` artifact. |
| Pricing policy | `assets/pricing-policy.js` and `assets/pricing-media.js` select dated rates, regional snapshots, service tiers, bands, and published native charges. The Compare workload calculator shares the token quote implementation. |
| Lifecycle | Catalog status and fact provenance, plus `data/model-lifecycle.json` for explicitly sourced transitions. A successor, an earliest retirement date, an announced shutdown, and an automatic redirect have distinct meanings. |
| Evaluation registry | `data/model-evaluations.json` loads on demand. The Lab links existing observations and records their configuration without republishing numerical scores. |
| Local hardware | The VRAM Finder's `selector.js` and generated artifact catalog provide source-linked artifact sizes and runtime allowances. |
| Scenario contracts | `scenario.mjs` validates version 2 scenarios, migrates v1, and provides serialization. `storage.mjs` handles local recovery and deduplicated intake. `assets/workload-prefill.js` shares a narrower, versioned cost-calculator query. |
| Decision calculations | `catalog.mjs`, `native.mjs`, `graph.mjs`, `local.mjs`, `economics.mjs` and `evidence.mjs` process requirements, workflow graphs, outcomes and evaluation plans. `assets/project-economics.js` also serves the enterprise agent economics study. |
| Presentation | The workspace state in `lab.mjs` assembles separate requirements, workflow, deployment, evidence and reporting views. Catalog and user text enter the DOM as text nodes. |

Update model facts through the existing canonical approval and regeneration process. Keep pending candidates pending until their source verification and review requirements are satisfied. Add a lifecycle transition only when a primary source supports its exact identifier, counterpart and date. A transition can reference a provider-native target outside the SXF catalog. A source change that affects historical applicability requires a new dated record. Never alter historical rate periods to reflect a different model's successor price.

## Calculation methodology

- Token volume is the sum of uncached input, cache reads and cache writes. These counts are disjoint. Multiply each by its own rate divided by the recorded billing quantity. Add output charges separately. The shared policy applies long-context bands to the documented token threshold and rejects unpublished charge dimensions.
- Native quotes apply the selected billing dimension and provider unit. For a first-megapixel starting rate, the Lab withholds a full-image estimate. Resolve supplements such as tools, extended cache storage, and additional media dimensions before budgeting.
- For a component reached with expected volume \(q\), failure probability \(f\) per independently modeled attempt, and \(r\) extra retries, expected invocation volume is \(q(1+f+…+f^r)\). Terminal failure probability is \(f^{r+1}\). Each active incoming connection invokes its target. Mandatory paths and parallel work add costs. Exclusive route shares total 100% for their source. Conditional branches use terminal success or failure.
- Monthly project cost adds component spend, project-wide review, and recurring fixed costs. Human review costs equal reviewed cases multiplied by minutes divided by 60 multiplied by loaded hourly cost. Fallback spend is a subset of component spend. It can overlap retry costs and is presented separately from additive line items.
- Annual recurring cost is twelve times the configured month. First-year ownership adds one-time implementation. Completed tasks equal requests multiplied by the supplied completion rate. Accepted outcomes then apply acceptance conditional on completion. Missing inputs or zero outcomes yield unavailable unit economics where division is undefined.
- First-year ROI uses projected accepted business value supplied by the user. Break-even workload divides recurring fixed cost plus a twelfth of first-year implementation by the contribution per additional request. It is defined only for positive contribution under constant unit economics.
- Local hardware amortization divides acquisition by the selected months. Electricity applies the utilization-weighted active and idle power to a 730-hour month. The pool is charged once even if multiple stages use it. Expected local invocations include routing and retries. Scale per-device expenses with the configured identical-device count and require a matching measured throughput before feasibility and break-even. Memory fit is an artifact-based screen with the existing VRAM Finder allowance. Run memory and throughput tests on the intended hardware, runtime and concurrency.
- Optimization explores configurations with catalog-eligible candidates and holds the user-selected reference traffic floor for modeled route templates. The cost difference is arithmetic. It does not establish interchangeable quality. Chart points are explicit what-if cases with no predictive confidence interval.

## Competitive review

Artificial Analysis offers benchmark comparisons, recommendations and custom evaluations. Arena publishes preference-based rankings. OpenRouter documents live request routing and fallback. LLM Stats, Modelgrep and Price Per Token support discovery or price comparison, and Gradually AI publishes practical AI tools and training. The Lab focuses on bringing a user's hard constraints, explicit workflow probabilities, forecast-independent cost scenarios and evaluation plan together in a browser-owned project. It uses SXF data contracts and links its own sources.

- [Artificial Analysis](https://artificialanalysis.ai/)
- [Arena leaderboard](https://arena.ai/leaderboard)
- [OpenRouter model fallbacks](https://openrouter.ai/docs/guides/routing/model-fallbacks)
- [LLM Stats](https://llm-stats.com/)
- [Modelgrep](https://modelgrep.com/)
- [Gradually AI](https://www.gradually.ai/)
- [Price Per Token](https://pricepertoken.com/)

## Validation and release

Run `node tests/test_decision_lab.mjs`, `python scripts/validate_site.py`, `python scripts/build_model_catalog.py --check`, and `python scripts/build_pricing_api.py --check`. The site validation workflow runs the Chromium journey, independent pricing and graph fixtures, and related regressions. Use `SXF_AXE_SCRIPT` to enable the axe scan and `SXF_DECISION_LAB_SCREENSHOTS` to retain browser screenshots. The Chromium journey also checks narrow viewports, keyboard controls, local saving, shared links, JSON/CSV and print.

For release, capture the Git SHA of the working production version. Merge through the normal repository workflow after the critical checks pass. Cloudflare Workers Builds serves the static site. The feed workflow also triggers the deployment hook after a generated-site commit. Verify the public route, canonical, sitemap, dataset responses and working interaction using `SXF_DECISION_LAB_ORIGIN=https://sxf.si python tests/test_decision_lab_browser.py`. Use the site repository's normal revert and rebuild procedure if the release needs rollback. The Cloudflare deployment history also retains a prior deployment for an authorized operator.

Local storage is scoped to the current browser and origin. Save or export before switching browsers. A link contains a complete scenario in its fragment. The fragment is not transmitted with HTTP requests, but its recipient can decode it. Use private JSON files for confidential scenarios. Refetch the latest catalog when a regional snapshot or service tier reports that verification is due. Historic dates, undocumented billing dimensions, missing artifact data and missing workload measurements can legitimately produce an unavailable estimate.

See the [hardening verification and F1–F30 audit disposition](decision-lab-hardening.md) for before-and-after checks, pricing evidence, and editorial review dependencies.

See the [product and discovery release](decision-lab-product-release.md) for the acceptance scorecard, editorial package and indexing checks.

See the [Decision Lab intelligence upgrade](decision-lab-intelligence-upgrade.md) for workflow trust, budget targets, scenario differences, outcome comparisons and the independent browser acceptance package.
