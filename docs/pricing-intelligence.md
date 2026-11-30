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

## Extended workload quotes
The browser policy supports explicit regional request tiers without treating an observation date as a historical effective date. It rejects unsupported cache rates, invalid quantities and requests outside published limits. The workload ranking includes only recently verified current models with compatible Global or Standard rates. Native-unit estimates are explicitly partial dimension charges and preserve quantities such as 60 audio minutes. Filtered JSON export preserves the original catalog schema and history entries display before/after pricing periods.

## Data Engine V2
Private discovery runs with the six-hour monitor. Provider API inventory adapters use optional repository secrets, report missing credentials, and never treat an inventory omission as a retirement. External identities are non-authoritative hints; unknown hosting providers are separate from model developers. Exact provider-native identities and aliases resolve through the existing registry. Only official API observations can create pending candidate records; the existing candidate validator must accept them. No observation or report updates canonical prices. Review tasks combine actual UTC age, expiring periods, document changes and external discrepancies. The pure planning engine is regression-tested on 10,000 synthetic identities. Live adapter connectivity and candidate field-level review are separate release requirements.

## November 30 source-backed expansion batch
Eight new identities are staged in the existing candidate queue with official Standard token-rate observations, including the December 1 Gemini 4 Carbon/Argon transitions. Observed amounts are decimal strings, and unknown effective start dates are explicitly null. The canonical database and generated pages remain unchanged until the candidates pass full schema/field verification and publication regeneration. The public evidence workflow checks actual document reachability and public discovery without secrets; authenticated provider inventories remain a distinct operational check. A successful document request is not proof of numeric price correctness.
