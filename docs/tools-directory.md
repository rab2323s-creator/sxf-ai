# SXF tools directory

The canonical directory is `/tools/`. Its cards are static HTML so they remain available to visitors and crawlers without JavaScript. Search and category filters progressively enhance the list. Each entry points at an existing interactive section (or the main page for a dedicated application); "Full page" provides context. The live news feed remains managed separately by the existing snapshot generator.

## Add or change a tool

1. Edit `data/tools-directory.json`. Use a unique internal URL including an existing element ID when the tool is embedded in an article. Keep descriptions short, specific and faithful to the tool.
2. Run `node scripts/build_tools_directory.mjs` to update the directory and its ItemList structured data.
3. Run `node scripts/build_tools_directory.mjs --check` and `node --check tools/directory.js`.
4. Commit the registry and generated HTML together. The validation workflow checks that the directory is current and that every target is in the sitemap and has exactly one matching fragment ID.

A page can host multiple genuinely distinct tools. Count tool entries separately from unique resource pages. Do not list ordinary site search, static articles, downloads, or duplicate links as separate interactive tools. Use the existing canonical paths; do not generate fragment-only pages.

The registry is a reviewed inventory, not automatic detection of all interactions in the repository. Add new eligible tools here as they are published. News refreshes only touch their existing SECTION_FEED and SECTION_SCHEMA markers and do not replace the directory.
