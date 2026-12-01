# SXF / AI

**Independent AI Intelligence & Research Platform**

[SXF.SI](https://sxf.si)

## About

SXF / AI is an independent intelligence platform focused on artificial intelligence models, agents, pricing, benchmarks, and emerging technologies.

We transform fragmented information into structured, source-backed intelligence to support informed decisions across the AI ecosystem.

## Platform

- AI Model Intelligence
- API Pricing & Cost Analysis
- Model Benchmarks & Comparisons
- AI Agent Research
- AI Industry Signals
- Interactive Decision-Support Tools
- Structured AI Data

## Our Principles

- Accuracy and transparency
- Primary-source evidence
- Independent analysis
- Continuous verification
- Research-driven intelligence

## Explore

Visit [sxf.si](https://sxf.si) to explore the platform, research, and interactive tools.

## Developed by

**Viva Media Creative — Labs**

[vivamediacreative.com/labs](https://vivamediacreative.com/labs/)

## SXF / AI Research case studies

`scripts/research_catalog.json` is the publication registry for
`/research/case-studies/`. Published entries can point to an existing
self-canonical article or generate a new HTML publication at
`/research/case-studies/<slug>/`. Use a positive `featured` rank to select and
order the featured studies. Omit the ranking to list a study in the archive only.
Add an optional `card_cover` with the same fields as `cover` to supply
editorial artwork for the library without replacing the publication’s own
artwork. The library derives its research areas, publication types, counts
and search index from published records.

For a new HTML publication, supply its sections as a JSON list of objects with
`heading` and `paragraphs` fields in
`scripts/research_manuscripts/<slug>.json`. Keep downloadable evidence, artwork,
and any equivalent PDF in `scripts/research_assets/<slug>/` and reference files
as `/research/case-studies/<slug>/assets/<filename>` in the published catalog
record. The generator copies only cited files and emits an HTML canonical
header on a local PDF. Use an actual review date for revisions and explain
each meaningful revision in the catalog.

Keep confidential manuscripts and assets outside this public Git repository.
The build excludes `draft` and `archived` records and removes previously generated
pages and assets for those records from the deployment. Historical
`/research/<slug>/` articles retain their original routes and sitemap policies.

Run `python scripts/update_news.py --render-only` to build the hub and sitemap
using checked-in snapshots. Run `python scripts/research_case_studies.py --check`
and `python tests/test_research_case_studies.py` to verify the generated pages
and publishing rules.
