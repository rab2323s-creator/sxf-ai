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

## SXF Brief daily editorial publishing

The live `brief/index.html` is manually edited independently of the automated Signals feed.
Keep the stable /brief/ canonical URL, indexability, editorial masthead, design, social
image and evergreen introduction. Rotate the SEO title, H1 and description with every
new issue. Choose two concise topics from the five actual report headlines, the
lead topic first, and a distinct second story. Put the specific news first and
the recurring search phrase last. Use the same topic pair in:
- SEO title: [Lead topic] & [Second topic] | AI News Today
- H1: [Lead topic] & [Second topic] — AI News Today
- Archive input: AI News [Mon D, YYYY]: [Lead topic] & [Second topic] | SXF Brief

Write an accurate, unique landing description (aim for 120–160 characters) that
starts with the lead topic, includes the second topic, and uses the phrase
"AI news today" naturally near the end. Include other relevant news if space
allows. Synchronize Open Graph/Twitter titles and descriptions and CollectionPage
name/description. Keep the dated archive description separate, mentioning the issue
date and both topics. Update the issue date, visible Top 5 H2, cover date, five
reports, article schema, archive links, and full-report introduction/date/navigation.
Set data-issue-title and data-issue-description for the next immutable archive.
The check_landing_seo test verifies topic relevance and consistent metadata instead
of locking the landing page to generic keywords. Do not promise rankings or stuff
keywords; monitor Search Console impressions and clicks over comparable periods.

When archiving the previous edition, use those issue-specific values for the dated
page's title, description, social metadata and CollectionPage name/description.
Keep the archive's existing dated H1 convention and self-canonical URL, and update
all its schema IDs/URLs accordingly. Remove the landing-only evergreen cover,
intro and Top 5 heading when preparing the dated archive, preserving all five
reports and the existing archive layout. Never overwrite prior archived issues.
Run `python tests/test_brief_archive_seo.py` before publishing; for a daily rollover
also run `python tests/test_brief_archive_seo.py --base-ref <previous-commit>`.

### Original Gemini speech-to-text benchmark

[Gemini Transcribe 1 vs. Gemini Transcribe Live 1](https://sxf.si/research/gemini-transcribe-benchmark/) — 240 evaluated transcripts, 120 paired audio conditions, WER, latency and noise robustness. [Results JSON](research/gemini-transcribe-benchmark/data/results.json) · [CSV](research/gemini-transcribe-benchmark/data/results.csv) · [Reproduce the analysis](research/gemini-transcribe-benchmark/data/analyze.py).
