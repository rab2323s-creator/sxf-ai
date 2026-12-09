# SXF Data Operations: daily report (S1)

Scheduled daily at 07:17 UTC; also manually dispatchable on main. The PR workflow runs offline tests only. The report reads the two most recent completed operational pricing monitor runs and the most recent external audit run, never silently substituting an older successful run for a failed latest run. Missing or stale evidence is a P2 finding. Numeric differences reported by an official verifier are P1 review findings, not authorization to change published pricing. Aggregator differences are leads only.

Today's reverification queue uses the existing build_queue and review_queue functions, without rewriting committed queues. Local catalog age, existing pending candidates, monitor candidate IDs, recorded lifecycle counts and operational workflow history are reported. A successful manual run can clear a workflow failure alarm; the next scheduled run still needs monitoring.

Outputs: Actions summary, JSON and Markdown artifacts (90 days), and a single bot-created rolling issue marked data-ops when a P1 exists. Existing managed issue is updated and reopened/closed as required. Issue edits are not a guarantee of notifications; watch Actions for failures. The issue contains only constructed counts, safe catalog identifiers, fixed statuses and timestamps, not raw URLs or responses. A P1 makes the report job red intentionally. Failed collection never means all clear. No data writes, model calls, or paid keys. Public issue is not a private alert channel.

Deferred: S2 candidate intake/deduplication (IDs absent from queue are only leads), S3 independent lifecycle discovery, S6 deployment-aware production parity, S7 benchmark freshness. The report explicitly identifies these checks as not implemented. First manual main run must verify artifact retrieval, issue permissions, and behavior on real data. Do not treat successful fixture CI as proof of the live workflow.

Offline tests: python tests/test_daily_data_report.py
