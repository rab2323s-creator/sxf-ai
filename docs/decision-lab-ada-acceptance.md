# Ada browser acceptance package

Use a clean browser profile or private window. The test only needs a read-only web preview. Use fake project data. Report the browser version, viewport, scenario name, billing date, steps, visible result and relevant export. Mark an expected result that you cannot verify as untested.

The repository route is `/tools/ai-project-cost-calculator/`. The owner can open the private Codex preview. For independent acceptance, use the review preview shared by the Product Owner. The local scenario workspace belongs to the preview origin and browser profile.

## A1 · Document workflows and catalog visibility

1. Open Requirements and choose **PDF Understanding**. Check Required input is PDF. In Advanced, check token billing, text output and no OCR requirement.
2. Select a provider whose catalog records lack PDF documentation. Inspect the blocking constraints and expand the reason lists. Check that relaxing a filter requires an explicit edit.
3. Choose **OCR & Document Extraction**. Check generic document input, OCR capability and the pages meter. In Advanced, try different pages per request and record the per-model quote. An existing v2 scenario with project `documents` still loads with its saved values.
4. Choose **Document RAG**. Open Architecture and select **Configure Document RAG workflow**. Inspect query embeddings, retrieval, generation, document extraction, indexing embeddings and the 1% ingestion route. Configure billing for each stage before expecting a complete quote. Test a missing model or missing billing dimension.
5. In Requirements confirm that the snapshot date is distinct from model and pricing observations, and that candidates awaiting review are outside coverage. Confirm lifecycle and documented sources in the report. Leave approval-pending Claude or Google entries out of financial comparisons.

## A2 · Stale values, correction and exports

1. In a valid case, enter 0 for Requests per month and −1 for Monthly budget. Verify both fields remain identified, the last valid estimate remains visible and the status explains its basis.
2. Move to Decision report. Report JSON, CSV and Print/PDF should be disabled. Scenario JSON can still save the last committed scenario. Use the status links to return to the invalid fields. Check that focus moves to the field and the draft numeric value is preserved.
3. Correct requests and then budget. Verify the stale notice remains until both are corrected. Use Discard invalid edits to return explicitly to the last committed settings. Repeat with fractional requests, 100,000,001 requests, nine retries and a 101% failure probability. Save, share, reload and import a committed scenario. Check that numeric costs agree across report views and the CSV displays normal precision.

## A3 · Local measurement and reference

1. Configure a text project. On Deployment, choose the Ollama Qwen3 4B artifact, 24 GB, 4,096 context, text runtime, 25% active time, one device and a measurable runtime identity such as `QA device / runtime 1`. Record a hypothetical throughput of 1 invocation/second and confirm the costs.
2. Change VRAM to 32 GB. Confirm the original 1 invocation/second is shown as retained, the original configuration table highlights GPU memory, and the active measurement field is unavailable. Revert VRAM and confirm the measurement returns.
3. Repeat with a different runtime identity, workload token count and concurrency. Check a warning at the point of change. Change the electricity price and confirm the measurement remains valid. With 25% active time and 1 invocation/second, confirm the pool supports 657,000 monthly invocations. A larger active local workload should report insufficient capacity.
4. Select another API comparison reference and confirm the active graph stays the same. Check that the quote describes the one-invocation boundary, project-wide review and fixed expenses. Graph retries and connections belong in active workflow totals. With two active API stages and no explicit reference, the comparison should ask for one.

## A4 · Graph editing and reports

1. Start with one model. Add a Human review component costing three minutes at $60/hour, link the model to review with Always, set 10% model failure and add an On failure edge to the same review. At 1,000 requests without retries the reviewer receives 1,100 calls. The warning should quantify 100 additional calls. Swap Always for On success and verify 1,000 calls with no overlap warning.
2. Delete the review stage and verify its links disappear. Undo once and compare the restored duration, rate and conditions. Add an exact duplicate edge and verify the graph cannot calculate until it is removed.
3. Choose a model that falls outside the shortlist through a labeled override. Check its quote status and sources in **Models used in your workflow**. Archive and unavailable observations should be distinct. Print and export the report. Verify readable connection descriptions and that report JSON retains IDs and the scenario.

## A5 · Decision Targets and a separate alternative

1. Start a new General assistant scenario. In Advanced choose **GPT-6 Astra**, Standard, and billing date **2026-12-04**. Use **2,000 uncached input tokens**, **0 cached and cache-write tokens**, **800 output tokens**, **1,000 requests/month** and a **$50 monthly budget**. Leave other costs at zero. The observed Standard rates for this case produce $0.06 per invocation, $60 monthly and a $10 excess.
2. Open **Explore budget targets** and select **Calculate budget targets**. The request boundary is 833 at $49.98. At 834 it would be $50.04. Lock requests and verify the row reports Locked. Unlock, calculate and select **Try as new scenario** for request volume.
3. Confirm the new scenario has 833 requests and the original still has 1,000. Display the requested billing date in both. Add $51 fixed monthly operations to an over-budget case and verify reducing requests alone cannot meet $50. Verify a missing quote or unverified local pool does not generate a recommendation.

## A6 · Explain difference

1. In Scenarios choose the two A5 cases in **Explain scenario differences** and select **Explain difference**. With the original as A, the bridge shows −$10.02 monthly, −$120.24 annual and zero implementation change. The change is entirely quantity. Swap the cases and check the signs reverse. Selecting the same case twice disables the action.
2. Add a $400 implementation cost and $100 monthly operations to the smaller scenario. Explain again. Expect +$89.98 recurring, +$1,079.76 annual and +$1,479.76 first-year from A to B. Verify the bridge uses the monthly delta and identifies only changed assumptions. Revert these changes for A7.
3. Compare independent scenarios with repeated indistinguishable components. Check that ambiguous matches are explained and a broken graph cannot produce a cost bridge.

## A7 · Compare accepted outcomes

1. For the 1,000-request case A, set completion **95%** and conditional acceptance **90%**. Set B's separate rates to **85%** and **80%**. Check **85.5%** and **68%** end-to-end.
2. Compare at **1,000 fixed requests**. Both cases cost $60 monthly and B costs more per accepted outcome. The fixed-volume cost parity threshold for B is 85.5%.
3. Compare at a **fixed target of 855 accepted outcomes**. A needs 1,000 requests and $60. B needs 1,258 requests and $75.48. The result should distinguish the 855 target from B's 855.44 expected accepted outcomes.
4. Use Evidence to record 100 tested, 85 completed and 80 accepted for B. Explicitly select B's recorded sample. Verify 80% end-to-end acceptance with a Wilson 95% interval of about 71.12% to 86.66%. The sample needs protocol review before ranking. Clear an assumption and test a zero acceptance rate. Set up a measured local case and repeat with insufficient and then invalidated capacity.
5. Recalculate Explain difference and Compare outcomes. Open the Decision report and verify both analyses appear in HTML, JSON, CSV and print. Check report dates, input rates, sample basis, reviewer hours and capacity status.

## A8 · Shared use and responsive layout

Exercise keyboard-only navigation, open disclosures with Enter, use visible focus, and verify that the budget, comparison and report controls remain reachable at 320, 390, 430, 768, 1024, 1440 and 1920 px. Wide detailed tables scroll inside their own region on smaller screens. Save a scenario, switch between tabs, return through a share link and import a file. Verify distinct scenarios survive reload and that invalid drafts do not become saved inputs.

The mathematical fixture results and both audit lists are in the [engineering report](decision-lab-intelligence-upgrade.md).
