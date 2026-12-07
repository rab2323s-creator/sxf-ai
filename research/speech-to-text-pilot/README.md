# SXF speech-to-text robustness pilot v1

Status: protocol and runner; measured results are only available once a run finishes and validation passes. This is a pilot, not a ranking of commercial APIs.

## Registered design

Eight distinct human readers from LibriSpeech test-clean, chosen by a fixed SHA-256 ordering of speaker and utterance IDs with predeclared 4–15 second and 8–40 normalized-word eligibility. Three matched conditions per utterance: original, additive white noise at target 10 dB SNR (deterministic seed per utterance), and simulated telephone-band filtering (300–3400 Hz, resampling to 8 kHz and back). No real calls or private data. Eight independent utterances, 24 audio variants. Three Whisper English-only sizes (tiny.en, base.en, small.en) through faster-whisper, CPU INT8, beam size 5, no VAD, fixed temperature and language. Three repeated warm runs per configuration, 216 attempts total. Accuracy uses repeat one; repeated trials support timing and do not increase independent sample size. Corpus WER/CER report normalized edit counts. RTF is offline wall-clock inference seconds / audio seconds, not live latency. Failures are retained and block a complete-run designation.

## Reproduce

Python 3.11, install requirements.txt; download the OpenSLR test-clean archive from https://www.openslr.org/resources/12/test-clean.tar.gz and verify MD5 32fa31d27d2e1cad72775fee3f4849a9. Run:

    python research/speech-to-text-pilot/run_pilot.py --archive test-clean.tar.gz --out results

The model repository revision, dependency versions, platform, run ID and source/derived audio checksums are recorded. For exact future reruns, use the revisions and versions recorded in metadata.json. Results include all hypotheses, manifest, audio, summaries, validation and attribution. The GitHub workflow uses standard public CPU runners, no secrets, no cloud transcription calls, no paid API. Artifacts expire after 7 days; do not rely on them for permanent citation before review.

## Limitations

Public test speech may overlap training data. Read speech and artificial perturbations are not real meetings or calls. Eight independent utterances are inadequate for broad claims or significance testing. No multilingual, diarization, business entity or streaming evaluation in v1. No inference cost claim beyond no paid API usage. Publish no measured result before validation.

LibriSpeech: Vassil Panayotov, Guoguo Chen, Daniel Povey, Sanjeev Khudanpur (2015). https://www.openslr.org/12/ — CC BY 4.0. Derivatives by SXF. Whisper: https://github.com/openai/whisper ; faster-whisper: https://github.com/SYSTRAN/faster-whisper .
