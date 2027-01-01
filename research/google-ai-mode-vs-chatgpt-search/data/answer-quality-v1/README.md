# SXF AI Search Benchmark 2027 — Answer-quality supplement v2027.2

[Canonical study](https://sxf.si/research/google-ai-mode-vs-chatgpt-search/) · [Original public data, prompts, reference ledger and acquisition analysis](https://sxf.si/research/google-ai-mode-vs-chatgpt-search/#data) · [Research archive](https://github.com/rab2323s-creator/sxf-ai-research)

Rabeh Abou Ghazy and SXF / AI Research Team. Released 1 January 2027; original observations collected 28–29 December 2026 UTC.

This supplement publishes the research team's reported question-level composite assessment for all 100 questions (600 scheduled attempts; 599 reported numeric ratings). The response-count-weighted averages are 91.73/100 for ChatGPT Search and 89.67/100 for Google AI Mode. Equal-question means are 91.71 and 89.67; 53 questions favor ChatGPT, 35 favor Google, and 12 tie at the reported precision. These are composite quality scores, not percentages of factually correct answers.

| File | Purpose |
| --- | --- |
| question-scores.csv | All 100 reported paired question means, topic, response counts and relevant exceptions |
| assessment-protocol.md | Rubric, weighting, review provenance, denominators and sensitivity definitions |
| quality-results.json | Recomputed aggregates, phase results, paired bootstrap and sensitivities |
| category-quality.csv | Recomputed topic summaries |
| analyze-quality.py | Standard-library analysis script |
| google-ai-mode-vs-chatgpt-search-benchmark-2027.pdf | Updated study report (v2.1) |
| CITATION.cff, citation.bib | Versioned citation metadata |
| release-manifest.json | SHA-256 integrity manifest |

Run `python3 analyze-quality.py --check` to reproduce the two calculation outputs. The original capture archive and v2027.1 release remain unchanged. The assessment reports contain question-level results, not the underlying per-answer criterion ledger; the replay checks aggregation rather than rejudging each answer.

SXF-owned analysis and original assessment data: CC BY 4.0. Original code: MIT. Provider outputs and source documents remain subject to their own rights.
