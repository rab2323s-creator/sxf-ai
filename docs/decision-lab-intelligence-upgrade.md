# Decision Lab intelligence upgrade

Baseline `0eb025b9c44adf327016a5999a320bb32a211b29` was the tip of `main` when work began. Code and candidate validation are recorded at `20e1c57889853c8d2d0c3b8f2b00d82819a4dadb`. The implementation is organized as four dependent changes. Earlier development is recorded in [PR #340](https://github.com/rab2323s-creator/sxf-ai/pull/340), [PR #341](https://github.com/rab2323s-creator/sxf-ai/pull/341) and [PR #342](https://github.com/rab2323s-creator/sxf-ai/pull/342).

| Review stage | Branch | Draft | Scope |
| --- | --- | --- | --- |
| Correctness and trust | `codex/decision-lab-correctness` | [#355](https://github.com/rab2323s-creator/sxf-ai/pull/355) | Document workflows, shortlist blockers, catalog candidates, targeted monitoring, input validation, measurement context, comparison reference, graph recovery and report evidence |
| Decision Targets | `codex/decision-lab-targets` | [#356](https://github.com/rab2323s-creator/sxf-ai/pull/356) | Frozen-workflow monthly budget variants, locked levers, cost drivers and independent alternatives |
| Scenario Diff | `codex/decision-lab-diff` | [#357](https://github.com/rab2323s-creator/sxf-ai/pull/357) | Two-scenario cost bridge, changed assumptions, components and connections |
| Outcome intelligence | `codex/decision-lab-outcomes` | [#358](https://github.com/rab2323s-creator/sxf-ai/pull/358) | Outcome comparisons, local capacity, parity, measured sample context, reports and browser acceptance |

## Financial and data contracts

The browser continues to use `compute`, the graph evaluator, the canonical pricing policy and shared project economics. The three decision features use resolved scenarios and request volumes. Existing graph accounting keeps retries, fallback calls, route shares and shared local pools in the same recurring total. An explicit project-only or graph-only review selection charges that layer, including when the other layer has zero volume.

Decision Targets searches supported input increments. Request volume and review duration are affine while per-invocation terms and graph structure stay fixed. A two-edge exclusive split is affine in a DAG. Failure with zero retries is affine. With retries, the solver uses monotonicity only if the changed component has no success branch. An incomplete quote at a boundary, a path change involving an active local deployment or an unverified monotonic relationship withholds the recommendation. A final evaluation checks the rounded boundary. Request reductions are changes in demand. The largest of four disjoint recurring cost categories is calculated from charged review, other graph spend, the hardware pool and common fixed expenses.

Scenario Diff matches validated session lineage first. Session duplication and target variants inherit component identities. Imported or reloaded scenarios use deterministic matching on role, type, model and label. Repeated indistinguishable components can be ambiguous. For matched active components the quantity effect is `(qB − qA) × (uA + uB) / 2` and the unit-cost effect is `(uB − uA) × (qA + qB) / 2`. Unmatched costs, common expenses and the local pool have separate rows. An explicit display rounding row reconciles cent-rounded amounts. The first-year total includes implementation, which remains outside the recurring bridge.

Outcome comparisons use each scenario's completion and conditional acceptance. Their product is the probability of acceptance per attempt. Fixed-outcome mode rounds request counts upward and re-runs the evaluator at the new volume with the same per-invocation billing terms and local pool. It shows both expected accepted outcomes and cost per target outcome. Fixed-volume parity uses the alternative's recurring cost divided by its request volume and by the reference cost per accepted outcome. A fixed-outcome parity rate is withheld because changing acceptance changes volume and can change feasibility. A valid local rate, compatible configuration and confirmed costs are required before comparative ranking. Reviewer hours come from the configured durations and expected review calls.

A measured sample can be explicitly selected for either case. The Wilson interval uses accepted divided by tested with the observed sample size. Recorded notes can identify the evaluation setup. The product cannot verify that test set, protocol, rubric and settings are comparable, so it withholds ranking whenever a recorded sample is used. Sample intervals describe acceptance uncertainty only.

Scenario schema stays at v2. The existing `documents` preset identifier retains its OCR/page semantics and takes the label OCR & Document Extraction. Existing v1 migration and backup preservation still apply. The Deployment comparison selector, invalid drafts, component removal undo, comparison selections and analysis results are session state. Reports carry selected analyses. Saving and sharing continue to encode the committed scenario. Imported component IDs supply no lineage evidence.

Document RAG starts with separate query embedding, retrieval, generation, document extraction and indexing stages. Its starter assumes 1% new ingestion with one billed page per extraction and requires users to configure rates, workload and actual ingestion frequency. PDF Understanding requires separately documented PDF input and token pricing. Generic `document` remains a catalog-native file input category. PDF, scanned images, OCR and extracted text are distinct.

## Findings and disposition

The supplied upgrade brief references F1–F13 without attaching a numbered finding sheet. The first table preserves the repository's existing F1–F13 labels from PR #341. The second tracks the findings described in the current brief. [Original hardening audit](decision-lab-hardening.md#decision-lab-hardening-and-audit-disposition)

| Prior audit | Disposition in this revision |
| --- | --- |
| F1 | Canonical Quick and Advanced modality filters retained. PDF now has its own preset and undocumented-capability reason. |
| F2 | Full-workspace, shared-link and worksheet deduplication retained. |
| F3 | Independent record recovery, preserved raw backup and failure-safe quota behavior retained. |
| F4 | Graph-weighted local sizing retained. Invalidated measurements and their original configuration are now visible. |
| F5 | Native classes remain separate. Document OCR stays on its native pages meter. |
| F6 | Explicit graph/project review scope retained and applied consistently at zero review volume. |
| F7 | Explicit routing reference and workload constraints retained. Deployment has separate comparison selection. |
| F8 | Equivalent one-invocation API/local boundary retained and labeled, with active graph cost shown separately. |
| F9 | Last-valid committed state is retained, now with persistent invalid field feedback and report actions disabled. |
| F10 | Reliability preset modifies model retries. Target analysis includes only supported component failure levers. |
| F11 | Previously queued model identities remain under editorial review. The pending coverage count excludes historical, rejected, published and duplicate identities. |
| F12 | Haiku unambiguous endpoint behavior retained. New Claude PDF capability evidence is pending review. |
| F13 | Proposed cache contracts remain queued. Published and historical amounts remain governed by the catalog. |

| Upgrade finding | Disposition |
| --- | --- |
| Document Analysis conflated document tasks and billing | Separate PDF Understanding, OCR & Document Extraction, and Document RAG. Legacy scenario semantics retained. |
| PDF model evidence incomplete | Existing canonical PDF-capable entries screen independently. Source-backed Claude additions queued. |
| Snapshot date obscured model coverage and pricing freshness | Coverage notice and contract-level verification, observation and effective period. Targeted monitoring remains advisory. |
| Retained throughput invalidation unexplained | Original measurement, changed fields and status shown on Deployment and in the relevant workspace views. |
| Invalid inputs left stale estimates unexplained | Persistent per-field draft state, navigation back to fields and blocked targets and report exports. |
| API comparison reference was hidden | Separate selector on Deployment with explicit, active model and automatic shortlist precedence. Multi-model graphs prompt for an explicit choice. |
| Model role and workload fit admitted misleading choices | Role filters use capability, modality and billing evidence. Explicit overrides still require valid quotes. |
| Detailed source cards omitted active models | Active workflow evidence and pricing have dedicated report entries, separate from shortlist evidence. |
| Deleting a component discarded configuration and edges | Session undo restores the component and its incident edges. |
| Mixed conditions could invoke the same target twice | Additive math retained. Same-target Always or route overlap warns and quantifies the incremental expected calls above the largest path. |
| CSV contained floating-point artifacts | Presentation CSV uses up to 15 significant digits. Scenario JSON retains numeric precision and CSV formula guard still applies. |
| Default project and Baseline shared a name | New sessions start with My project. Baseline remains a preset. |
| Historical or missing benchmark versions were unclear | Archived observations and unavailable sources have distinct labels. Missing versions do not render null or undefined. |

## Editorial approval and reverification

The candidate queue retains review-pending status. Claude's official PDF support page explicitly covers all active models. Exact model overviews support source-linked candidates for Sonnet 5.5, Haiku 5.5, Opus 5.5 and Fable 5.1. The existing Fable 5.2 candidate now carries PDF evidence. The article distinguishes PDF processing from a page-metered OCR contract and documents platform-specific limits. [Claude PDF support](https://platform.claude.com/docs/en/build-with-claude/pdf-support)

OpenAI's file-input documentation scopes PDF uploads to models with image and text support. PDF handling also depends on the endpoint and uploaded content. Google separately documents the Gemini models and PDF file path. Mistral documents document OCR as a separate task. These sources informed the workflow boundaries. Capability recording continues per documented model and platform. [OpenAI file inputs](https://developers.openai.com/api/docs/guides/pdf-files) · [Gemini document processing](https://ai.google.dev/gemini-api/docs/document-processing) · [Mistral OCR](https://docs.mistral.ai/capabilities/document_ai/basic_ocr)

Google's model documentation identifies stable `gemini-4-live` and `gemini-nano-banana-3`. Live has separate input and output media rates. Nano Banana has distinct image and text/thinking output charges with resolution-dependent output. Both have source-linked pending candidates with observed figures and unresolved effective start dates. Model and meter records require editorial validation before publication. Argon remains a historical identity with documented December 15 redirection to Carbon. Its price period is kept distinct from the successor. The six other named queued additions retain their independent review. [Gemini 4 Live](https://aistudio.google.com/docs/models/gemini-4-live) · [Gemini Nano Banana 3](https://aistudio.google.com/docs/models/gemini-nano-banana-3) · [Gemini 4 Argon](https://aistudio.google.com/docs/models/gemini-4-argon) · [Google pricing](https://aistudio.google.com/docs/pricing) · [Existing approval package](decision-lab-hardening.md#catalog-coverage-and-review-boundary)

Use `python scripts/pricing_integrity_monitor.py --previous PREVIOUS --output TARGETED --model claude-haiku-5-5 --model gemini-3.8-flash --model gpt-5.6-sol` to observe only the selected source set. Add `--queue-only` for offline triage. The optional private report counts unique current coverage candidates and retains a separate output from the full monitor state. Changed and reachable pages are observations. Manual comparison of model, rates, units, effective dates and scope is required before marking a proposed record verified. [Catalog publication policy](../data/model-catalog/README.md#adding-a-model)

## Independent mathematical checks

| Fixture | Verified result |
| --- | --- |
| A recurring | $2,125.7632. Router 50,000 calls/$10, Haiku 43,200/$11.232, Sonnet 10,256/$53.3312, review 1,025.6/$2,051.20. |
| Budget boundary | 11,760 requests, 0.82 review minutes, 2.07% Sonnet failure, 4.03% Sonnet share. The following increment fails in each case. Haiku failure alone leaves $2,072.40 at zero. |
| A to B | $8,434.2368 recurring change and $8,000 one-time. Router −$10, Haiku −$11.232, Sonnet +$206.6688, review +$7,948.80 and operations +$300. Review is 94.24% of the recurring increase. |
| B outcomes | $10,560 recurring, 42,750 expected accepted, $0.2470175439 per accepted. |
| Local at same target | 62,868 requests, $31,992.35 recurring, $0.7483590643 per target accepted outcome, 1,047.8 reviewer hours. Test pool verifies 65,700 invocations/month at 0.10 invocations/second and 25% active time. At 0.08 invocations/second the increased volume is infeasible. |
| Equal volume and equal review | $10,558.35 local recurring and 85.486640625% local end-to-end acceptance parity at 50,000 requests. |

These fixture prices and outcome rates are hypothetical. The automated test injects isolated rates into the existing calculator. The browser acceptance case below uses a separately documented catalog price snapshot.

## Validation and release

The original baseline passed the Decision Lab unit suite, catalog and public API parity, site and SEO checks. Browser setup initially lacked Playwright browser binaries. After setup, the Chromium suite and both additional compatibility smoke tests passed on the unchanged baseline.

| Verification | Executed result |
| --- | --- |
| `node tests/test_decision_lab.mjs` | Passed. Includes fixture boundaries, same-workflow price thresholds, graph overlap, old scenario compatibility, bridge reconciliation, shared local pools, parity and Wilson intervals. |
| `node tests/test_pricing_policy.cjs`, `node tests/test_compare_engine.cjs`, `node tests/test_enterprise_agent_economics.cjs` | Passed. |
| `python scripts/validate_site.py` | Passed. 6 current, 428 archived and 489 sitemap URLs. |
| `python scripts/build_model_catalog.py --check`, `python scripts/build_pricing_api.py --check`, `python scripts/build_model_index.py --check`, `python scripts/build_reverification_queue.py --check` | Passed. |
| `python scripts/validate_model_candidates.py`, `python tests/test_pricing_candidate_evidence.py`, `python tests/test_pricing_integrity_monitor.py` | Passed. 21 pending candidates and 13 normalized source observations, including the two new media-specific contracts. The live targeted scan captured five source fingerprints and marked all three targeted records for review. |
| `python tests/test_decision_lab_seo.py`, `python tests/test_homepage_decision_pathways.py` | Passed. |
| `python tests/test_decision_lab_browser.py` with axe and screenshots | Passed. Full Chromium journey on the local preview with same-origin CSP, seven viewport widths, invalid edits, outcome sizing, JSON/CSV/print and existing storage/recovery, sharing and imports. |
| `python tests/test_decision_lab_compat.py` for Chromium, Firefox and WebKit | Passed. Smoke tests exercised model selection, budget targets, differences, outcomes, report and export. The Cloud browser build used a writable cache, isolated WebKit libraries and environment-specific host/sandbox settings. Existing assertions and timing budgets were kept. |
| GitHub reviews | Draft PRs contain the check records. An early inherited Chromium test tried to export after an unresolved invalid edit. The test now verifies blocking and correction. An early candidate check assumed a single Standard text rate and was extended to validate explicit, source-linked media dimensions. Cloudflare reported that preview creation failed because the configured Worker was unavailable to the integration. |

| Chromium lab metric | Baseline | Upgrade |
| --- | ---: | ---: |
| Initial response bodies | 718,788 B | 786,816 B |
| Workspace ready | 463 ms | 478 ms |
| Cold desktop LCP | 208 ms | 148 ms |
| Edit median / maximum | 23.8 / 30.5 ms | 19.7 / 22.6 ms |
| Cold CLS at 390 / 1,440 px | 0.0266 / 0 | 0.0266 / 0 |

Cold CLS at 320 and 768 px was 0.0105 on both revisions. The deliberate 200 ms edit still failed the 180 ms edit gate. The explicit test actions reached visible results in 193 ms for targets, 125 ms for difference and 990 ms for outcome comparison, including Playwright interaction and polling. A separate 24-component browser benchmark ran 76 authoritative engine evaluations per target analysis in ten samples of 60.8–282.2 ms. Targets, diffs and outcome comparisons run on request. Screenshots were captured for the desktop and mobile journeys. Visual inspection led to displaying both outcome columns without horizontal scrolling on a 390 px viewport.

Repository paths are unchanged. Existing metadata, structured data, internal navigation and sitemap contracts have executable regressions. Preview requests and workspace calculations use same-origin static data. User scenario content stays in the browser, local exports and explicit share fragments. Visibility of the candidate queue stays limited to engineering and editorial tooling. Delivery consists of draft PRs and a private owner preview. Production release awaits Product Owner approval.

The CSS, keyboard and automated axe results supplement independent acceptance. Waiting items are editorial approvals, cross-scenario protocol verification, independent Ada testing, and the Product Owner's release decision. Production Cloudflare behavior remains a separate release verification step. Revert the applied commits in reverse dependency order if rolling back after release, and rebuild via the existing Cloudflare workflow. Download scenario JSON before switching preview origins or browsers.

Continue with the [Ada browser acceptance package](decision-lab-ada-acceptance.md).

## Changed paths

- `.assetsignore`
- `assets/pricing-policy.js`
- `data/model-candidates/queue.json`
- `docs/decision-lab-ada-acceptance.md`
- `docs/decision-lab-intelligence-upgrade.md`
- `docs/decision-lab.md`
- `scripts/pricing_integrity_monitor.py`
- `scripts/validate_pricing_candidate_evidence.py`
- `tests/test_decision_lab.mjs`
- `tests/test_decision_lab_browser.py`
- `tests/test_decision_lab_compat.py`
- `tests/test_pricing_candidate_evidence.py`
- `tests/test_pricing_integrity_monitor.py`
- `tools/ai-decision-lab/catalog.mjs`
- `tools/ai-decision-lab/diff.mjs`
- `tools/ai-decision-lab/dom.mjs`
- `tools/ai-decision-lab/economics.mjs`
- `tools/ai-decision-lab/evidence.mjs`
- `tools/ai-decision-lab/graph.mjs`
- `tools/ai-decision-lab/index.html`
- `tools/ai-decision-lab/intelligence.mjs`
- `tools/ai-decision-lab/lab.css`
- `tools/ai-decision-lab/lab.mjs`
- `tools/ai-decision-lab/local.mjs`
- `tools/ai-decision-lab/outcomes.mjs`
- `tools/ai-decision-lab/requirements.mjs`
- `tools/ai-decision-lab/review.mjs`
- `tools/ai-decision-lab/scenario.mjs`
- `tools/ai-decision-lab/targets.mjs`
- `tools/ai-decision-lab/workflows.mjs`
