# Decision Lab product and discovery release

The starting point is the hardened workspace from PR #341. Google Search Console reported “URL is unknown to Google” on 4 December 2026 in the owner’s inspection. The Model Cost Calculator and Model Selection Guide were already indexed. The canonical Decision Lab URL remains `https://sxf.si/tools/ai-project-cost-calculator/`.

## Search and product decisions

The homepage’s main action links to the Lab. Twelve contextual HTML entry pages, including the homepage, connect the existing model, guide, pricing, comparison and calculator surfaces to the relevant planning workflow. The published tool uses the approved title, main heading, description and subtitle. The interactive workspace precedes nine static reference sections. The page has a product image for sharing, a free WebApplication offer and a breadcrumb matching visible navigation.

The Lab owns model screening and multi-model workflow economics. The calculator owns direct API-token estimates. The Compare hub owns model-to-model comparisons. Pricing owns provider rates. The selection guide teaches evaluation. VRAM Finder owns memory and hardware screening. Feed generation retains the links in generated pages. Sitemap dates track significant page and catalog changes through the site’s existing content fingerprints.

On small screens, the primary planning action scrolls to the requirements and moves keyboard focus to the heading. The report opens on an executive summary with workflow, budget, ownership cost, outcome costs, ROI, payback and break-even. The same values appear in report JSON and CSV. The existing scenario format and PDF workflow continue to apply. Worked examples deliberately use hypothetical rates so provider price changes cannot turn an example into a false quote.

## Editorial approval package

The [hardening report](decision-lab-hardening.md#catalog-coverage-and-review-boundary) has the official source links and proposed dispositions for GPT-6.2 Astra, GPT-6.2 Sol, Claude Fable 5.2, and Gemini 4 Argon, Carbon, Neon and Hydrogen. Approve current additions separately from Argon’s deprecated identity and announced redirect. The same report links evidence for the Haiku cache and US-only endpoint, Gemini 3.1 Pro Preview cache, and Opus 5.5 tool use. The [candidate queue](../data/model-candidates/queue.json) carries the proposed changes. Record explicit human review before promoting any record under the [catalog publication policy](../data/model-catalog/README.md#adding-a-model).

An actual-date scan of all 113 records on 4 December initially identified 59 models with a due review, expiring Standard period, or a gap in its recorded Standard timeline. Freshness screening is a triage signal. Start with the default recommendation, Claude Haiku 5.5, aged Gemini 3.8 Flash evidence, and the missing current Standard period for GPT-5.6 Sol. Haiku’s official overview continues to list entry rates of $0.10 input and $0.50 output per million, and a 512-token cache minimum. Google’s official pricing documentation lists dated Flex, Batch and Priority changes for Gemini 3.8 Flash. The prior GPT-5.6 Sol catalog period ended on 30 November. On 4 December, OpenAI listed $5 input, $0.50 cache read and $30 output per million short-context Standard tokens, alongside separate long-context, Batch, Flex, Fast and cache-write rates. The new observation `cand_decision_lab_gpt_5_6_sol_standard_and_service_rates` records both bands, all four tiers and the cache-write durations. The observed rows do not establish when the rates changed, so the candidate leaves the effective date unresolved. No catalog verification dates were advanced on the basis of a retrieved page or prior audit alone. [Haiku](https://platform.claude.com/docs/en/models/haiku-5-5/overview) · [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.8-flash) · [OpenAI pricing](https://developers.openai.com/api/docs/pricing)

The existing read-only monitor now reports ending and lapsed service-tier windows, including known successor start dates, and observes additional documented regional and lifecycle sources. Source changes and outages remain observations for editorial review. The scanner validates the structure and age of all records. Full manual reverification of every underlying rate and endpoint remains open.

## Acceptance scorecard

| Dimension | Evidence and acceptance condition |
| --- | --- |
| Mathematical correctness | The graph and shared project economics regressions include four independently specified public examples. Route spend is $220 instead of $600 under the stated assumptions. RAG costs $127. The local example fits two hypothetical devices and estimates $600 versus $900 in cloud inference. The ROI example yields 60% first-year ROI and three-month payback. |
| Data integrity | The canonical catalog and public API build checks must pass. Every candidate remains subject to identity checks and editorial approval. |
| Data freshness | The actual-date queue is generated from provider provenance. Manual numeric reverification and approval remain open as above. |
| Engineering architecture | The Lab continues to consume public SXF datasets, existing pricing policy and shared economics. No additional service or runtime dependency. |
| Product functionality | Quick and Advanced entry, model selection, architecture, report and export have executable checks. The inherited regression suite covers import, local recovery, scenarios and evidence. |
| User experience | A representative Quick path can start from the main action, adjust volume, and add an eligible model. Browser automation measures this path separately from a human usability study. |
| Visual design | Desktop and narrow captures show the actual product, metrics and inputs. The social card includes a screenshot of the real workspace. |
| Mobile experience | Browser checks cover 320, 390, 430, 768, 1024, 1440 and 1920 px, including viewport containment, focus and access to the primary task. |
| Accessibility | Keyboard navigation, focus and disclosure behavior plus axe scans across the Chromium workflow. Manual assistive-technology validation remains open. |
| Performance | CLS must stay below 0.1 and the local desktop lab LCP below 2.5 seconds. The existing monotonic edit gate remains 180 ms and rejects a deliberate 200 ms delay. These are laboratory checks. |
| Security and privacy | The existing report, local storage, CSV, import and share regressions remain active. Production verification checks CSP and restricted engineering files. |
| Technical SEO | Static raw HTML, canonical, robots policy, sitemap, metadata, structured data, contextual links, product social image and rendered no-JS references are covered. Actual Google indexing is measured in Search Console. |
| Competitive differentiation | Artificial Analysis documents benchmark methodology. OpenRouter documents live request fallbacks. SXF uses provider records to screen potential models and simulate the expected cost of an entire configured workflow, including local capacity and human review. Pricing and quality assumptions are visible in exports. [Artificial Analysis](https://artificialanalysis.ai/methodology) · [OpenRouter](https://openrouter.ai/docs/guides/routing/model-fallbacks) |
| Report quality | Executive summary is present in the rendered report, JSON and CSV. Print/PDF includes expanded report details and source-linked assumptions. |
| Maintainability | Existing site generation preserves contextual links. The new SEO contract test runs after regeneration. Firefox and WebKit have separate CI smoke jobs. |

## Production checks

Record the main-branch baseline before merging. Validate the exact release with the site workflow and Cloudflare Workers Builds. Confirm live source, routes, HTTP status, robots headers, sitemap, social image and usable browser output. Compare the deployed page and changed assets with the release revision. A rollback uses a revert of the release merge commit, preserving any later feed updates.

Submit the canonical URL through Google Search Console’s URL Inspection interface. Index status and ranking remain Google’s decisions.
