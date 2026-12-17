# SXF MoneyTrace — public research evidence, version 1.0

**Invoice OCR Accuracy Benchmark: When Three Engines Agree on the Wrong Amount**

Rabeh Abou Ghazy and SXF / AI Research Team · 17 December 2026

Report: https://sxf.si/research/invoice-ocr-benchmark/

## Offline audit (no OCR inference, no network requests)

Extract the evidence ZIP. With Python, Pillow and matplotlib available, run `python verify.py` from the extracted directory. This uses the original policy implementations and validates 3,240 policy decisions per main archive, 2,160 controlled and 1,800 real-receipt gate decisions, and the 60 repeated raw-text hashes and policy values. For real receipts the published replay begins with extracted numeric spans; raw receipt text and geometry are intentionally omitted.

## Contents

- `v03_original.py`, `v03_protocol.json`, `v03_environment.json`, `v03_fonts.json`: original controlled experiment and recorded setup.
- `v03_dataset.json`, `v03_results.csv`, `v03_gates.csv`, `v03_summary.csv`, `v03_family_bootstrap.csv`: fixture manifest, raw synthetic OCR text, decisions, aggregate results and family-bootstrap summaries.
- `run_final.py`, `final_protocol.json`, `final_environment.json`, `final_manifest.json`, `excluded.json`, `selection_skipped.json`: original final run and source selection. Source: SROIE test split, Hugging Face mirror `jsdnrs/ICDAR2019-SROIE`, revision `bffe40c26759f3376ec2b3ae9031dbba54cd587c`. The upstream dataset terms remain applicable; cite the original SROIE challenge and mirror if using receipts.
- `final_results_numeric.csv`, `final_gates.csv`, `final_summary.csv`: real receipt source indices, amount spans and decisions; full real-document text, token geometry and receipt images withheld to minimize disclosure of incidental personal and commercial identifiers. `reference_total` blank means unscorable under the original reference parser. `raw_sha256` is the hash of UTF-8 OCR text, not an image hash. Original scores are unchanged by subsequent image review.
- `repeat_manifest.json`, `repeat_baseline.json`, `repeat_comparison.csv`: original selected synthetic images' identities and prior values, exact text and value repeat comparisons. `images/` contains the 20 selected source images and three original M008 demonstration fixtures (overlap deduplicated).
- `development/`: earlier experiment records and summaries; developmental rather than independent primary validation. `archive-checksums.json` identifies the retained complete original archives; it does not imply they are all redistributed.
- `audit.json`: results of the full private-archive integrity and recomputation audit. `verify.py` verifies the published subset. `CITATION.cff` and `citation.bib`: citation records.

## Re-running OCR (optional, local CPU)

The original scripts expect English Tesseract 5.3.4, EasyOCR 1.7.2, PaddleOCR 3.8.0, PaddlePaddle 3.2.0 and the recorded Python/Pillow/font environment. Models are downloaded by their libraries if not cached. Check the original environment records. Model weight hashes and CPU SKU were not recorded. No paid inference API is required, but compute and network access may incur costs in your environment. Do not use paid compute without explicit authorization.

For the controlled experiment, set `SXF_V03_ROOT` to a new writable directory and run `python v03_original.py`. The generator and stored hash manifest identify all 120 images; exact reproduction depends on the recorded renderer and fonts. Do not overwrite the archived results.

For the final run, the original script expects `/content/sxf_moneytrace_final` as its output location (edit `ROOT` for other systems) and requires the adjacent original selected repeat images, exclusions and baseline included here. It downloads the pinned test dataset and runs 360 calls. Use a fresh output directory. Review the source and verify the input hashes before execution. Third-party OCR and dataset terms are distinct from this research publication.

## Scope

The primary failure result is a synthetic stress test (4/24 all-decimal-fade families under unanimous cleanup and arithmetic). It is not a real-world error-rate estimate. The real receipt parser is an adapted baseline, and its arithmetic policies abstain on all eligible receipts. The 60 repeats are included in the 1,308 cumulative OCR evaluations. This report has not been independently peer reviewed. No software or dataset license is asserted beyond applicable source terms.
