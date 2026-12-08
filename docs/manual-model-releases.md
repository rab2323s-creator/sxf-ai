# Manual AI model release tracker

Canonical page: /models/latest/. The authoritative source is models/latest/index.html. No ingestion, scheduled content update, API, or automated expiry is connected to this page.

For each real new model or substantial new model version, check the original publisher, model card or API documentation; distinguish release date from a new platform availability date, and do not invent missing specifications or licenses. Edit the HTML cards manually, newest event first, retaining earlier cards. Copy the pattern of an existing card, use a unique id, ISO date, clear type and access labels, one official HTTPS source, and an existing SXF link if useful. Update the matching ItemList entries (sameAs must equal the official HTTPS source URL, not prose; description must equal the visible card summary), count, dateModified and visible update date only on genuine changes. The filter script only filters the already published HTML; it never fetches new models. The generator maintains the sitemap and protects the authored HTML.

Before committing run python tests/test_latest_model_releases.py and node --check models/latest/releases.js. Then use the usual pull request and build checks; after regeneration run python tests/test_latest_model_releases.py --post-build. When no qualifying new release exists, leave the content and modification date unchanged.
