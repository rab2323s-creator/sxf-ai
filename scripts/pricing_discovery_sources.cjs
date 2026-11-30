"use strict";

// Published indexes provide model references for review. A documentation slug
// may denote a model family, an alias or a product other than a native API model.
const documentSources = [
  {
    provider: "OpenAI",
    url: "https://developers.openai.com/api/docs/models/all.md",
    cutoff: /^## Deprecated models/m,
    pattern: /^- \[([^\]\r\n]+)\]\(\/api\/docs\/models\/([a-z0-9._-]+)\.md\)/gm
  },
  {
    provider: "Anthropic",
    url: "https://platform.claude.com/docs/en/models/overview.md",
    prefix: "claude-",
    pattern: /^\| \[([^\]\r\n]+)\]\(https:\/\/platform\.claude\.com\/docs\/en\/models\/([a-z0-9._-]+)\/overview\)/gm
  },
  {
    provider: "Google",
    url: "https://aistudio.google.com/docs/models.md",
    cutoff: /^## Previous models/m,
    pattern: /\[([^\]\r\n]+)\]\(\/docs\/models\/([a-z0-9._-]+)\)/g
  },
  {
    provider: "xAI",
    url: "https://docs.grok.com/developers/models.md",
    cutoff: /^## Which model should I choose\?/m,
    pattern: /^\| ((grok-[a-z0-9._-]+))(?: \([^)]+\))? \|/gm
  }
];

function documentHints(markdown, source) {
  const {provider, url, prefix = "", cutoff, pattern} = source;
  const cutoffIndex = cutoff ? markdown.search(cutoff) : -1;
  const modelList = cutoffIndex >= 0 ? markdown.slice(0, cutoffIndex) : markdown;
  const models = new Map();
  for (const [, name, slug] of modelList.matchAll(pattern)) {
    const id = prefix + slug;
    if (!models.has(id)) models.set(id, {provider, id, name, source: url, kind: "official_document", host: provider});
  }
  if (!models.size) throw Error("Official index returned no recognizable model references");
  return [...models.values()];
}

module.exports = {documentSources, documentHints};
