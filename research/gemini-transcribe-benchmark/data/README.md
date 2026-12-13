# SXF Gemini Transcribe benchmark v1.0

Research by [Rabeh Abou Ghazy](https://www.linkedin.com/in/rabeh-abou-ghazy/) and the [SXF / AI Research Team](https://sxf.si/research/). Published 2026-12-12. [Research article](https://sxf.si/research/gemini-transcribe-benchmark/).

- `results.json`: 120 paired condition records, reference texts, final hypotheses, source IDs, PCM fingerprints, primary WER, baseline secondary WER and latency. This is a selected evidence export, not the full API event log.
- `results.csv`: one record per condition; reference word count and edit totals, model timings in seconds.
- `summary.json`: aggregated WER, latency and reader-cluster percentile bootstrap.
- `analyze.py`: Python 3 standard library; run `python3 analyze.py` from this directory. No API calls or credentials required.

## Definitions

Baseline: 100 LibriSpeech utterances (50 test-clean / 50 test-other), 10 fixed pilot plus 90 seeded random rows. Noise: ten baseline clips repeated with target +5 dB whole-clip RMS SNR white Gaussian noise. Accent: ten VCTK speakers, source labels. Separate groups, no combined WER. `offline` = gemini-transcribe-1; `live` = gemini-transcribe-live-1. Primary score = Levenshtein edits / reference tokens. Secondary dictionary is pilot-informed; applied symmetrically. Connection time separate from stream-start clock; first text provisional; final-minus-send-end signed. Client-observed timings, not server compute. Bootstrap samples the 55 reader clusters with replacement (20,000 draws, fixed LCG seed 20261212); no equivalence claim.

## Attribution and reuse

Source references and IDs: LibriSpeech (Panayotov, Chen, Povey, Khudanpur), https://www.openslr.org/12/; CSTR VCTK Corpus v0.92 (Yamagishi, Veaux, MacDonald, University of Edinburgh), https://doi.org/10.7488/ds/2645; accessed through https://huggingface.co/datasets/kth-tmh/vctk. Source corpus license: https://creativecommons.org/licenses/by/4.0/. SXF added transcripts and measurements; source audio is not distributed. Preserve corpus attribution and indicate modifications. Cite Abou Ghazy, R., & SXF / AI Research Team, December 12, 2026, v1.0, https://sxf.si/research/gemini-transcribe-benchmark/. No claim of peer review or official Google endorsement.

## Version 1.1 extension — 2026-12-13

Original v1.0 files remain unchanged. The ten new VoiceCodeBench workplace records are in `workplace-v1.1.json`, with a per-recording CSV and `summary-v1.1.json`. Run `python3 analyze.py` for v1.0 and `python3 analyze-workplace.py` for the extension. Together: 130 paired conditions and 260 final transcripts; no pooled cross-corpus WER. The JSON retains source references, outputs, entity annotations, scores, fingerprints and client timings, but excludes raw service payloads and event logs. Source non-audio materials: Copyright (c) 2026 BeSimple AI; see [license notice](VOICECODEBENCH-LICENSE.txt) and [upstream dataset](https://huggingface.co/datasets/besimple-ai/voice-code-bench). No source audio distributed. Case-sensitive canonical substring and normalized contiguous acoustic token matches are exploratory, not official CTEM or format-invariant WER. Both reference lengths differ. Cite the same research URL as version 1.1, December 13, 2026.
