# SXF AI Search Benchmark 2027 — version 2.0

Canonical study: https://sxf.si/research/google-ai-mode-vs-chatgpt-search/

Authors: Rabeh Abou Ghazy and SXF / AI Research Team. The authors report reading and checking the full corpus, without retained item scores. No external independent or peer review is documented.

## Reproduce

Keep the files in the same directory and run `python3 analyze.py` (Python 3, standard library). It validates the public corpus's response hashes, verifies scheduled slots, and regenerates results.json, category-results.csv and round-results.csv. Core checks use the released rule/evidence files. The original acquisition archive is not public; its verified checksum and original hashes are recorded in the manifest and metadata. The corpus contains sanitized copies, not exact provider transcripts.

## Data dictionary

- prompts.csv: frozen question IDs, categories, legacy IDs where applicable, prompt and draft source candidates.
- reference-ledger.csv: draft expected claims, draft URLs, retrieval records, source check scope and location, review status. Retrieved means a source was accessed; it does not mean all answer claims were supported. Limited means source retrieval or validation could not be completed to the intended scope. Arithmetic-only requires no external reference.
- capture-metadata.csv: one row per scheduled attempt, question/round/tool/order, timestamps, original hashes, flags, public response hash, word and candidate-link measures, reference-host overlap.
- response-corpus.zip: responses.jsonl (one JSON object per slot, including 599 answer-like texts and one withheld invalid clipboard record), plus supplemental-captures.json. Original capture is not altered by supplements.
- core-check-rules.json / core-check-evidence.csv: post-collection selected core claim screen, marker rules, observed matches and contextual evidence. "All markers present" is not a full correctness judgment.
- collection-manifest.json: frozen protocol, archive integrity and environment.
- acquisition-exceptions.csv: four known departures from the intended collection process.
- supplemental-captures.json: operator-attested recovery and divergent supplemental copy, kept outside primary results.
- results.json, category-results.csv, round-results.csv: descriptive aggregate results.
- citation.bib: suggested citation; 2027 is the edition, not the collection year.

## Eligibility

600 scheduled attempts (100 prompts × 2 tools × 3 rounds). 599 answer-like captures; 598 direct captures not flagged as truncated or wrong clipboard. Primary analysis uses 298 matched pairs; strict sensitivity additionally excludes two known protocol deviations, yielding 296. For each pair, both counterparts must be eligible. Each engine has 300 scheduled slots. Jaccard uses 98 complete paired three-round questions, omitting empty-empty comparisons. Reference-host overlap excludes the arithmetic-only Q051. URL counts describe distinct normalized candidate URLs captured in copied text, not all source cards, citation correctness or completeness. Word counts are approximate regex counts excluding URLs. Bootstrap intervals use a fixed seeded 10,000 resamples of prompts and are design-conditioned, not representative of the whole internet.

## Human review and future claim-level scoring

The original collection mode froze a draft reference bank before acquisition. An original provisional rubric proposed accuracy 40%, citation quality 30%, completeness 20%, and clarity 10%. It was **not applied to generate final scores**. We do not present invented composite, accuracy, hallucination or reliability percentages. Full-corpus reading and checking was performed by the author/team as reported by the author, with no preserved item-level grades. The reference lookup and targeted marker checks are AI-assisted, post-collection research aids.

For an independent follow-up: (1) establish dated gold claims and accepted alternative answers without looking at engine outputs; (2) randomize and blind answer identities as far as practical; (3) label each claim supported, contradicted, ambiguous, or not assessable; (4) verify a cited source actually entails the claim, not merely that the host is relevant; (5) assess required coverage and clarity separately; (6) use two reviewers, record disagreements and adjudication, publish per-item scores and exclusions, and report inter-rater agreement. No such independently scored full audit is represented here.

## Privacy and reuse

Public release removes the unrelated clipboard log and normalizes query parameters to avoid tracking/session leakage; link lists can differ from private originals. No provider transcript or screenshots are claimed. Underlying generated text may contain quoted or linked third-party materials; no license to those materials is granted by SXF. Cite the research and original primary sources, respect their respective rights, and document derivatives. No external data or results from the 14-prompt pilot are combined with this cohort.
