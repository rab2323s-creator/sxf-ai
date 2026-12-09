# Decision Lab release hardening

This change builds on `0fc3d219b4790cd676e74d85b526910e92352a73` and draft PR #358. It addresses Ada’s conditional acceptance findings D1–D9.

| Finding | Disposition |
| --- | --- |
| D1 | Sample entry and recording are separate. Recording binds counts to a versioned fingerprint of the evaluated model, workflow, workload, review and runtime. Inherited target samples remain visible with unverified status. Evidence, scenario screening, outcome comparison and reports use the same applicability check. |
| D2 | The PDF blocker describes the verification status of the SXF catalog. |
| D3 | Reasoning components match documented task, compatible modalities and text-generation billing. Multimodal reasoning models remain available for supported input. |
| D4 | Registry observation recency and benchmark methodology status have separate labels. Archive status comes from the registry’s explicit methodology status. |
| D5 | The Deployment selector offers compatible API quotations. Zero-cost comparisons explain ties, no crossover with a positive-cost pool, and savings from the first request with an eligible zero-cost pool. Singular units use singular wording. |
| D6 | Configuration and review values use display labels. Measurement fingerprints remain in scenario JSON as provenance and are omitted from scenario-difference tables. |
| D7 | The workspace and target controls explain the 12-scenario limit. Existing scenarios, exports and duplicate imports remain available at capacity. |
| D8 | Duplicate imported names receive display suffixes. Stored names, identity and import deduplication are preserved. |
| D9 | Displays normalize negative zero, ambiguous component matches suppress largest-change attribution, and connection removal labels identify the condition and endpoints. |

The fingerprint is an exact deterministic projection with a version prefix. It resolves automatic model selection, normalizes route shares and captures per-invocation settings, concurrency, failures, retries, human review and local hardware/runtime. Names, notes, budget, monthly volume projections, price and labor rates are separate. Recorded rates can drive estimates only when the fingerprint matches. Evaluation protocol compatibility still requires independent review. V1 and v2 imports remain readable. Samples that lack provenance remain unverified, even if notes or draft counts are edited. A fresh recording replaces the scenario’s single stored sample by explicit action.

## Editorial approvals

| Record set | Decision still required |
| --- | --- |
| Claude PDF support | Review the pending Sonnet 5.5, Haiku 5.5, Opus 5.5 and Fable 5.1 capability candidates. Review Fable 5.2 PDF evidence with its model candidate. Confirm scope and model lifecycle. [Provider PDF documentation](https://platform.claude.com/docs/en/build-with-claude/pdf-support) |
| Model additions and redirects | Review the existing GPT-6.2, Claude Fable, Gemini 4 and Gemini Nano Banana candidates with their source-linked usage and billing evidence. Confirm Argon’s historical period and Carbon redirect separately. [Candidate queue](../data/model-candidates/queue.json) |
| Benchmark versions | Verify any proposed methodology succession with its maintainer and keep source, version and observation dates distinct. [Evaluation registry](../data/model-evaluations.json) |
| Price reverification | Resolve outstanding Haiku 5.5, Gemini 3.8 Flash and GPT-5.6 Sol observations through the existing pricing review. Record rates, units, scope and effective dates. [Existing editorial package](decision-lab-intelligence-upgrade.md#editorial-approval-and-reverification) |

## Ada retest

1. Open the Cloudflare preview linked from the release-hardening PR. Use Opus 5.5 with a three-minute project-wide human review. In Evidence, enter 200 tested, 190 completed and 171 accepted, then select **Record sample for this configuration**. Select the sample for Scenario A in Outcome Comparison. Expect 85.5% acceptance and a Wilson interval of approximately 79.95%–89.71%.
2. Change review duration to 1.98 minutes. Evidence should retain all counts and label the sample historical. Editing recorded notes should preserve that status. Try selecting it in Outcome Comparison and inspect JSON/CSV for the historical status and absent current rates. Restore three minutes and expect the original sample to apply again. Repeat with a different model or token workload.
3. Create a Decision Target alternative. Expect inherited counts and unverified status, with current evidence rates and interval absent. Start a fresh sample, enter new counts and explicitly record it. Save and reload, then verify the new sample still applies. Open any older import with counts but no fingerprint and verify its unverified status.
4. At 390 px review the sample and report layout. Spot-check a multimodal reasoning model, a filtered Deployment reference, duplicate scenario names and connection removal labels. At 12 scenarios, check the New and target creation messages.
