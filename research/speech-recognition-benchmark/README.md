# SXF / AI Speech Recognition Benchmark 2027 — registered protocol v2

Status: planned execution; do not cite numerical results until the validation gate passes. Original SXF / AI Research, https://sxf.si/. Study extends the eight-reader pilot without pooling pilot results. Public standard Linux CPU runners; no paid services or API keys.

## Design

40 distinct LibriSpeech readers, 20 each from test-clean/test-other, fixed SHA-256 order with eligibility 4–15 seconds and 8–40 normalized words, one utterance per reader. 160 paired variants: original recording (the test-other baseline is not necessarily acoustically clean), white noise at target 10 and 0 dB SNR, telephone-band simulation (300–3400 Hz, resample to 8 kHz and back). White noise seed tied to source ID; same noise at both levels. Telephone simulation is not an actual call. Sources CC BY 4.0, credited in dataset.json. Original utterance and derived waveform SHA-256 recorded.

Six CPU configurations: Whisper tiny.en, base.en, small.en, Distil-Whisper small.en (CTranslate2 INT8); NVIDIA Parakeet TDT 0.6B v2 (sherpa-onnx INT8), Moonshine Base English (sherpa-onnx INT8). Distil-Whisper is derived from Whisper. The two ONNX configurations use native decoding, not Whisper beam search. This is a whole-system comparison. Hugging Face model revisions, artifact hashes, runtime settings, package versions and CPU model recorded. Model weights stay outside repository. Three warm repeats with fixed randomized order, 480 attempts per model, 2,880 total; first repeat only for accuracy. No paid endpoint, no GPU, no live latency. Same audio arrays and corpus checksum for every model.

## SXF analytical plan

Primary endpoint: micro-averaged normalized WER. Secondary: CER, substitutions/deletions/insertions, WER by condition, paired change versus Whisper Small, warm offline median and p95 real-time factor, process CPU seconds/audio hour, maximum process RSS and model-load wall time excluding download and hashing. Process RSS is a high-water mark including Python/runtime initialization, not pure model footprint; separate runners and CPU variation constrain hardware comparisons. Bootstrap 10,000 replicates stratified by original corpus subset and clustered by original reader, paired conditions retained. Intervals exploratory, unadjusted for multiplicity, not evidence of universal superiority. Descriptive accuracy/speed Pareto front only; interpret against actual runner CPU metadata. No extrapolation to conversational use or hosted APIs.

## Reproduction and integrity

Run benchmark.py selftest, prepare, run, aggregate as specified in the workflow. Aggregator verifies the exact 2,880 trial keys, reference strings, corpus hash and WER edit counts before emitting a complete validation marker. Any failed model blocks a complete six-model publication. Artifacts contain corpus, hypotheses, revisions, metadata, summary and paired differences; retain exact artifacts permanently after review. Do not equate 160 variants or 2,880 repeated trials to independent speakers. Corpus is public read speech, with possible training overlap. The original pilot may share sources; this study is reported separately. No statistical claim of independence from pretraining.

Research page to be published after evidence review; commercial guide remains https://sxf.si/guides/best-speech-to-text-apis/. Cite SXF / AI, study version, run ID and source code commit.

LibriSpeech: Panayotov, Chen, Povey, Khudanpur (2015), https://www.openslr.org/12/, CC BY 4.0. Model cards: https://huggingface.co/Systran/faster-distil-whisper-small.en ; https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8 ; https://huggingface.co/csukuangfj/sherpa-onnx-moonshine-base-en-int8 . Verify original model terms before redistributing any weights (not included here).
