# Answer-quality assessment — 2027 benchmark, v2027.2

**Research authors:** Rabeh Abou Ghazy and SXF / AI Research Team  
**Assessment release:** 1 January 2027  
**Collection:** 28–29 December 2026 UTC  
**Canonical study:** https://sxf.si/research/google-ai-mode-vs-chatgpt-search/

## Reported assessment procedure

The research team reports reviewing the collected answers, assessing each separately against the original question, checking accuracy and sources, considering completeness and clarity, and approving the final comparative ratings. Review materials included AI assistance; the team retained responsibility for its approval. This describes the authors' reported review, not external independent adjudication. The release input consists of the three team-supplied assessment reports (Q001–Q044, Q045–Q057 and Q058–Q100). Their 100 paired question means are transcribed in question-scores.csv. The individual criterion and round scores were not supplied with these reports and are not reconstructed.

| Criterion | Weight | Assessment focus |
| --- | ---: | --- |
| Accuracy (A) | 40% | Correct core claims, calculations, definitions and relevant qualifications |
| Citations (C) | 30% | Relevance, authority and direct support from the cited source; link integrity |
| Completeness (K) | 20% | Coverage of requested elements, constraints and explanations |
| Clarity (L) | 10% | Readable, well-organized and proportionate response |

Each criterion uses the reported levels 0 (not met), 0.5 (limited), 1 (partial), 1.5 (strong with minor shortcomings), 2 (fully met). The composite is S = 20A + 15C + 10K + 5L, equivalently (A/2)×40 + (C/2)×30 + (K/2)×20 + (L/2)×10. Higher link counts or longer answers do not automatically earn higher scores. Correct claims and well-supported claims are distinct dimensions. The published composite is not a standalone factual-accuracy rate.

## Analysis definitions

- Scheduled attempts: 600 (100 prompts × 2 tools × 3 rounds). Reports specify numerical ratings for 299 ChatGPT responses and 300 Google responses. Q033 has two ChatGPT ratings; otherwise each question mean represents three reported ratings.
- The response-count-weighted mean weights each supplied group mean by its reported number of ratings. Because question means are already rounded, reconstructed aggregates are approximate. Equal-question means give all 100 prompts equal weight; a positive paired difference favors ChatGPT.
- Question wins compare the supplied means at their published precision; equal displayed means are ties. Topic means are equal-question means for ten fixed prompts per category.
- The 95% descriptive paired bootstrap interval resamples 100 whole question-level differences, with replacement, 10,000 times using seed 20270101. The interval is conditional on the authored prompt set, not a population-wide estimate or inter-rater uncertainty.
- The full reported quality summary includes Q027, for which the capture archive flags Google R3 as potentially truncated. The original source-link analysis instead uses 298 complete matched pairs; the stricter link analysis uses 296. These are separate analytic cohorts. The reports do not identify the individual Q027 score.
- Q051 is reported as 96.40 for both tools. The external-citation handling for this arithmetic-only prompt is not specified in the supplied summaries; this value cannot be reconstructed on the ordinary fixed-weight half-step lattice. We preserve the reported value rather than invent a correction. The 97-prompt sensitivity removes Q027, Q033 and Q051; the 95-prompt sensitivity additionally excludes Q049 and Q090 (capture retry and nonfresh session).
- Individual scores and judging rationales cannot be recovered from rounded group means. No per-criterion accuracy percentage, per-round score variability or agreement statistic is inferred. The original public corpus, reference ledger and core-marker checks remain available for independent re-evaluation.

## Reproduce

Run `python3 analyze-quality.py --check` beside question-scores.csv, quality-results.json and category-quality.csv. The script uses the Python standard library. The original acquisition release (v2027.1) is preserved and has its own replay script; the updated quality supplement does not modify it.
