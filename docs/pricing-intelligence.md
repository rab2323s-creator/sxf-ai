# SXF Pricing Intelligence
The current public route is retained. The provider catalog remains the sole approved source for rates; generated HTML and shared browser policy are derived from it.

## Review and release
- Run the catalog validator and pricing regressions before publishing. The scheduled site rebuild also runs the all-row integrity tests.
- The official-document monitor runs every six hours and retains observations in Actions artifacts. A changed document, inaccessible document, expired rate or overdue verification is a review signal, not authorization to change prices.
- Review exact provider/model identity, service tier, region, meter, dimensions, effective dates and published values. Never infer a future rate from a promotion ending or treat an unlisted rate as zero.
- Correct the provider JSON, regenerate the catalog/index/review queue, append the ledger using the existing history mechanism, regenerate HTML, and require successful CI and browser verification.
- Existing third-party discovery reports remain discovery only. No external code or data is incorporated into the public pricing explorer.

## Controls
Search, provider and native billing unit filters, lifecycle and status filters, sorting, CSV export, expandable billing details, verification dates, monthly token estimate and the existing append-only history are supported. No-JavaScript HTML preserves the table and model links.

## Limitations
A document fingerprint is not proof of numeric price correctness. The monitor may report false positives from editorial changes and unavailable dynamic pages. Human confirmation and field-level evidence remain mandatory. Current supported calculators intentionally exclude unsupported pricing dimensions, including time-of-day pricing and complex media billing. Stale estimates are identified as requiring review rather than silently presented as confirmed.
