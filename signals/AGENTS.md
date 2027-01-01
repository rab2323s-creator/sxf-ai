# SXF AI Intelligence — News Publishing Instructions

## 1. Scope and Objectives

These instructions govern news and editorial article publishing within the `signals/` directory.

Primary objectives:

- Editorial accuracy and content integrity.
- Strong technical SEO and search discoverability.
- AI search visibility and machine-readable content.
- Relevant bidirectional internal linking.
- Website stability and automation compatibility.
- Efficient execution with minimal tool calls and credit consumption.

These instructions also apply to directly related news publishing files outside the `signals/` directory when modifications are necessary to complete the approved publishing task.

## 2. Repository Inspection

- Read existing repository-level instructions.
- Inspect only files directly relevant to publishing the article.
- Use one recent, successfully published article as the structural reference.
- Reuse existing templates, components, styles, and publishing mechanisms.
- Identify the existing news registration, card generation, sitemap, and editorial protection mechanisms.
- Do not perform a full repository audit.
- Do not repeatedly inspect unchanged files.
- Do not assume file paths or publishing mechanisms without verifying them.

## 3. Article Content

- Preserve the approved article text.
- Do not rewrite, shorten, expand, or translate approved content without permission.
- Preserve factual claims, publication dates, headings, tables, and technical terminology.
- Preserve the approved editorial tone and article structure.
- Never invent specifications, benchmarks, prices, sources, or quotations.
- Only make formatting and internal linking adjustments authorized by these instructions.
- Report material factual inconsistencies instead of silently changing approved content.

## 4. Design and Formatting

- Match the existing news article layout.
- Reuse existing CSS, navigation, typography, components, and footer.
- Maintain responsive design and accessibility.
- Preserve the existing visual identity of SXF AI Intelligence.
- Follow existing article conventions for headings, tables, images, citations, and author information.
- Do not introduce new design systems or unnecessary dependencies.
- Do not modify global styles to accommodate an individual article.

## 5. SEO and Metadata

Apply the user-approved:

- SEO title.
- Meta description.
- URL slug.
- Publication date.
- Hero image path.

Generate the corresponding metadata using existing website conventions:

- Canonical URL.
- Open Graph title.
- Open Graph description.
- Open Graph image.
- Open Graph URL.
- Twitter Card metadata.
- Descriptive image alt text.
- Article publication and modification metadata where applicable.

Additional requirements:

- Maintain one clear H1 heading.
- Preserve a logical heading hierarchy.
- Use clean, descriptive URLs.
- Ensure the article is indexable.
- Avoid duplicate metadata and conflicting canonical URLs.
- Avoid keyword stuffing and misleading claims.
- Preserve existing website SEO conventions.
- Do not modify global SEO settings.
- Do not change approved SEO titles, descriptions, or slugs without permission.

## 6. Structured Data and AI Search Visibility

- Use valid JSON-LD NewsArticle structured data.
- Include accurate headline, description, author, publisher, image, publication date, and canonical article URL.
- Include dateModified when applicable and accurate.
- Use mainEntityOfPage where appropriate.
- Follow existing publisher identity and entity conventions.
- Reuse existing organization and author identifiers where available.
- Include BreadcrumbList structured data when consistent with the existing website structure.
- Add FAQPage structured data only when matching FAQ content is visible on the article page.
- Ensure structured data accurately reflects visible article content.
- Maintain consistency between HTML metadata and structured data.
- Preserve original sources, attribution, and supporting evidence.
- Keep article content accessible in machine-readable HTML.
- Do not hide essential article content behind unnecessary client-side rendering.
- Never fabricate structured data, authorship, ratings, citations, or publication dates.
- Never claim guaranteed Google rich results, rankings, indexing, or AI citations.
- Do not add unnecessary schema types solely for perceived SEO benefits.

## 7. Bidirectional Internal Linking

### 7.1. Outbound Internal Links

- Add four relevant contextual internal links from the new article to existing articles or relevant website pages.
- Distribute the four links naturally throughout the article body.
- Place links in different relevant sections whenever possible.
- Use descriptive, contextually relevant anchor text.
- Prioritize topical relevance over keyword matching.
- Avoid grouping all links in a single paragraph or section.
- Do not count navigation, footer, breadcrumbs, or related article cards toward the four contextual links.

### 7.2. Inbound Internal Links

- Select four distinct, existing, topically relevant news articles.
- Add one contextual internal link from each existing article to the newly published article.
- Integrate each link naturally into the existing article body.
- Use descriptive and varied anchor text.
- Preserve the original content, metadata, publication dates, and design of the existing articles.
- Make only the minimal changes necessary to insert each link.
- Do not rewrite or expand existing articles unnecessarily.
- Treat these four related article edits as explicitly authorized publishing changes.

### 7.3. Internal Linking Quality

- Target four outbound and four inbound contextual internal links for each new article.
- Establish meaningful bidirectional connections between the new article and relevant existing content.
- Use existing, valid canonical URLs.
- Prefer genuinely related content.
- Avoid broken links, duplicate links, irrelevant links, and excessive keyword optimization.
- Never invent internal pages.
- Do not force links into unrelated articles.
- If fewer than four genuinely relevant pages or articles exist in either direction, use the available relevant content and report the limitation.
- Do not create additional articles merely to satisfy the internal linking target.

## 8. Images

- Use the exact hero image path provided by the user for the current article.
- Verify that the specified image exists in the repository.
- Follow existing image directory and naming conventions.
- Use the approved hero image in the article.
- Reuse the approved image for the news card, Open Graph, Twitter Cards, and NewsArticle structured data.
- Use descriptive and accurate alt text.
- Preserve image optimization and responsive behavior.
- Follow existing image loading and performance conventions.
- Do not generate, replace, rename, or modify approved images without permission.
- Do not use unrelated placeholder images.
- If the required image is missing, report the issue rather than silently substituting another image.

## 9. News Automation Protection

- Identify the existing mechanism for preserving manually published articles.
- Ensure the new article survives automated news generation and scheduled updates.
- Reuse existing editorial protection mechanisms.
- Register the article wherever required by the existing publishing system.
- Update the existing editorial allowlist, registry, manifest, or equivalent mechanism when required.
- Ensure generated files and manually authored files remain compatible.
- Protect the article and its associated news card from unintended deletion or overwriting.
- Make only the minimum changes required by the existing automation architecture.
- Do not redesign the automation system.
- Do not disable automated updates.
- Do not modify unrelated automation logic.

## 10. News Card and Article Discovery

- Create or register one news card for the newly published article using the existing news card template and publishing mechanism.
- Include the article title, short description, hero image, publication date, category, and canonical article link.
- Follow the existing website card design.
- Display the card in the main news listing and other applicable existing discovery sections.
- Follow existing chronological ordering and category conventions.
- Ensure the card is responsive and consistent with existing news cards.
- Prevent duplicate cards.
- Ensure the card remains available after automated news generation and scheduled updates.
- Reuse the existing data-driven card generation mechanism where available.
- Do not create a parallel news card system.
- Do not redesign the news listing.
- Do not modify unrelated news cards.

## 11. Sitemap and Search Discoverability

- Register the canonical article URL using the existing sitemap mechanism.
- Include the article in the applicable XML sitemap.
- Include image sitemap information when supported by the existing system.
- Include the article in an existing news sitemap when applicable.
- Use accurate publication and modification dates.
- Ensure the article is discoverable through existing news listings and internal links.
- Ensure the canonical article URL is consistent across metadata, structured data, sitemap entries, and news cards.
- Prevent duplicate sitemap entries.
- Preserve existing sitemap generation mechanisms.
- Do not create unnecessary additional sitemaps.
- Do not modify robots.txt, global indexing rules, or unrelated sitemap entries without explicit authorization.
- Do not claim that sitemap registration guarantees indexing or rankings.

## 12. Strict Change Boundaries

Never modify unrelated systems to publish a news article.

Protected areas include:

- Model catalog and model-index.json.
- Model pricing and regional pricing.
- Model Explorer.
- Model comparison tools.
- Calculators.
- Databases unrelated to news publishing.
- Global website design.
- Global SEO settings.
- Unrelated articles.
- Unrelated news cards.
- Deployment infrastructure.
- CI/CD workflows.
- Unrelated validation tests.
- Unrelated automation scripts.
- Security and authentication systems.

Authorized publishing changes are limited to:

- The new article and its required metadata.
- The approved hero image reference.
- Four relevant existing articles for inbound internal linking.
- Required news card registration.
- Required news listing registration.
- Required sitemap registration.
- Required editorial preservation registration.
- Minimal directly related publishing changes necessary under the existing architecture.

If an unrelated failure blocks publication, stop and report it.

Obtain explicit user approval before modifying any unrelated system.

Never update model prices or catalog data merely to make an unrelated news publishing check pass.

Never disable tests, bypass validation, weaken requirements, or alter unrelated data to make a pull request pass.

## 13. Validation

Perform only necessary checks covering:

- Article HTML validity.
- Outbound internal links.
- Inbound internal links.
- Hero image references.
- News card registration.
- News listing registration.
- SEO metadata.
- Canonical URL consistency.
- Structured data validity.
- Sitemap registration.
- Editorial article preservation.
- Compatibility with existing news generation mechanisms.

Use existing validation commands where applicable.

Additional requirements:

- Inspect the final changes for unintended modifications.
- Verify that the approved article content has been preserved.
- Verify that the four inbound links modify only the intended related articles.
- Do not repeatedly execute successful checks.
- Do not run redundant or unrelated audits.
- If a check fails, identify its actual cause before making changes.
- Fix directly related publishing errors within the authorized scope.
- Report unrelated failures without modifying protected systems.
- Never claim that a check passed unless its result confirms success.
- Clearly distinguish local validation from GitHub Actions results.

## 14. Credit and Tool Efficiency

- Minimize tool calls and unnecessary reasoning.
- Batch related file reads and modifications when supported.
- Avoid repeatedly reading unchanged files.
- Avoid full repository scans.
- Avoid unrelated research and exploratory work.
- Reuse information already available in the current task.
- Prepare the complete publishing changes before writing files whenever practical.
- Avoid incremental commits for changes that can be grouped together.
- Do not repeatedly poll GitHub Actions.
- Do not perform additional audits unless explicitly requested.
- Do not generate additional content, images, reports, or artifacts unless requested.
- Do not expand the task beyond the approved publishing scope.
- Prioritize completing the approved publishing task efficiently.

Accuracy and website integrity must not be sacrificed to reduce tool usage.

## 15. GitHub Workflow

- Use one dedicated branch per publishing task.
- Follow existing repository branch naming conventions.
- Keep changes minimal and directly related to the article.
- Group related modifications into one commit whenever practical.
- Open one pull request.
- Include a concise description of the article and related changes.
- Never merge automatically.
- Never deploy manually without explicit authorization.
- Never push directly to the production branch without explicit authorization.
- Do not repeatedly monitor GitHub Actions after opening the pull request.
- Return the pull request URL and stop.
- If the user subsequently requests a correction, update the existing pull request instead of opening a duplicate.

## 16. Final Report

Provide a concise report containing:

- Article title.
- Canonical article URL.
- Pull request URL.
- Modified files.
- Number of outbound contextual internal links.
- Number of inbound contextual internal links.
- Titles or URLs of the existing articles receiving inbound link updates.
- News card registration status.
- Sitemap registration status.
- Editorial preservation status.
- Confirmed validation results.
- Unresolved failures or blockers.
- Any changes requiring user review.

Clearly distinguish completed work from unverified results.

Do not claim that the article is live, indexed, deployed, or merged unless confirmed.

Do not perform additional work after delivering the report unless requested.

## 17. Execution Priority

When publishing a news article, follow this priority order:

1. Preserve website integrity.
2. Preserve approved editorial content.
3. Complete the authorized publishing requirements.
4. Maintain SEO and structured data accuracy.
5. Establish relevant bidirectional internal linking.
6. Ensure compatibility with existing automation.
7. Minimize unnecessary tool calls and credit consumption.

When an unrelated issue conflicts with these priorities, stop and report the issue rather than expanding the task without authorization.
