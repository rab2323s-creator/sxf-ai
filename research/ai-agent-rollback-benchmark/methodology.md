# SXF AI Agent Recovery Benchmark — pilot protocol

100 deterministic synthetic cases: five domains × five fault conditions × four transaction magnitudes. Each case is executed under three strategies (300 runs). SQLite models local transactional state; an in-memory ledger models remote effects. No real email, payment, CRM or LLM is used.

Primary endpoint: both local and remote residual effects equal zero. Secondary endpoints: duplicate remote actions and compensation counts. Email delivery is modeled as irreversible. Recovery failure blocks compensation. Hybrid uses a modeled idempotent retry and local rollback; compensation commits local state then reverses it. These are deliberately simplified mechanisms, not production implementations. The four magnitudes are sensitivity variants, not independent samples. Outcomes are conditional on modeled assumptions, not estimates of real-world success rates. No statistical inference or timing claims are justified.

Run from this directory: `python -m unittest -v` then `python run.py`. JSON and CSV are generated under data/. Review the protocol and results before publication. No website page is published by this pilot.
