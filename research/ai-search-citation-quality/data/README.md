# AI Search Citation Quality · v1.0

[Canonical study](https://sxf.si/research/ai-search-citation-quality/) · [Original benchmark](https://sxf.si/research/google-ai-mode-vs-chatgpt-search/) · [Methodology](methodology.md)

Rabeh Abou Ghazy and SXF / AI Research Team. Secondary analysis of the December 2026 Google AI Mode and ChatGPT Search benchmark. The analytical release contains derived statistics and selected document identifications. It does not redistribute the underlying response corpus.

## Reproduce

Use Python 3.12 or later and its standard library. Obtain the exact two upstream releases from the [pinned research archive](https://github.com/rab2323s-creator/sxf-ai-research/tree/92d05ffebc09b03ca78067ac852bf3866feb74f3/studies/google-ai-mode-vs-chatgpt-search). For each source, `release-manifest.json` lists its original path and full digest. The read-only check verifies both releases and every derived file against that manifest, then recomputes all six numerical outputs and compares their bytes.

```sh
python3 analyze.py --benchmark /path/to/v2027.1 --quality /path/to/v2027.2 --check
```

To regenerate the numerical outputs, omit `--check` and optionally pass `--out path/to/output`. For results, only the six named analytic files are rewritten. The website repository also contains the page renderer. The PDF is a print rendering of the article and shares its tables and data. Its bytes, along with those of the static documentation and codebooks, are validated by the manifest.

## Deliverables and field definitions

| File | Contents |
| --- | --- |
| `source-domain-analysis.csv` | One row per engine and registrable domain in the primary cohort. Occurrence shares use distinct-URL occurrences within responses as the denominator. Answer and question prevalence count presence once per unit. Operator evidence identifies the host operator or restricted namespace. |
| `source-category-analysis.csv` | Ten topics per engine. Capture means, unique counts, pooled Jaccard, coverage numerators/denominators and equal-question reported composites. Operator counters and IDs for link-free questions are JSON within the CSV fields. |
| `question-citation-metrics.csv` | One paired row per question. Round numbers are slash-separated. Source means use primary matched rounds. Composite means and rating counts come directly from the supplement. Shared counts refer to same-round pairs. Empty coverage cells indicate no relevant reference set. |
| `citation-stability.csv` | One row per engine and complete primary matched prompt. Three comparisons per URL, document, host and domain lens. Empty numeric fields indicate undefined empty–empty Jaccard. Persistent element counts use the three-way intersection. |
| `source-quality-correlation.csv` | Cohort, coefficient, available question count, percentile interval and number of defined bootstrap draws. The paired contrast takes Google minus ChatGPT for both variables. |
| `results.json` | Comprehensive results including cohort sizes, paired bootstrap intervals, grouped operator shares as counts, same-round and pooled overlap, the document-role panel and selected case evidence. |
| `source-operator-codebook.csv` | Limited publisher-operator classifications with identity sources. |
| `source-role-evidence.csv` | Purposive, question-specific official primary and secondary document rules, with observed candidate URLs and the classification basis. |
| `public-suffix-list.dat` | Pinned Public Suffix List, used offline. See `MPL-2.0.txt`. |
| `ai-search-citation-quality.pdf` | Downloadable research article with the main tables and figures. |
| `release-manifest.json` | Source commit, versions and file comparisons, plus size and SHA-256 of each release file other than the manifest itself. |
| `citation.bib`, `CITATION.cff` | Citation and attribution metadata. |

## Rights

Original SXF-owned methodology, codebooks, editorial material and derived data are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Eligible original analysis code is available under the archive's [MIT license](https://github.com/rab2323s-creator/sxf-ai-research/blob/main/LICENSES/MIT.txt). The Public Suffix List retains its MPL-2.0 terms. No new rights are granted for provider outputs, third-party documents, quoted material or trademarks. Attribute Rabeh Abou Ghazy and SXF / AI Research Team, cite both the derivative and underlying benchmark when applicable, and indicate changes. See the [SXF rights policy](https://github.com/rab2323s-creator/sxf-ai-research/blob/main/RIGHTS.md).
