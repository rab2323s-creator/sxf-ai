"""Generator-owned copy, navigation and schema for the evergreen Topics index."""
from __future__ import annotations

from html import escape
from typing import Callable, NamedTuple

HEADING = "AI Topics: Explore the Modern AI Landscape"
TITLE = HEADING + " | SXF / AI"
DESCRIPTION = (
    "Explore modern AI topics from agents and coding to security, open-source models, "
    "multimodal AI and safety. Find source-backed guides, research and tools."
)
CANONICAL = "https://sxf.si/topics/"


class Subject(NamedTuple):
    summary: str
    start_url: str
    start_label: str
    icon: str


# One starting point per field. The longer decision paths belong to the guides.
SUBJECTS = {
    "ai-agents": Subject(
        "An agent chooses tools and acts on their results. Trace one task from request to completion to see where it needs memory, a retry or human approval.",
        "/guides/what-is-agentic-ai/", "How agentic AI works",
        "M8 5h8M5 8v8m14-8v8M8 19h8M7.2 7.2l9.6 9.6M7.2 16.8l9.6-9.6"
        "M8 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M22 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0"
        "M8 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0M22 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    ),
    "coding-ai": Subject(
        "Coding assistants range from inline autocomplete to agents that edit a repository. Start with a small patch and check which files the tool reads, changes and tests.",
        "/research/ai-coding-agent-architecture/", "Inside a coding agent",
        "M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16",
    ),
    "ai-security": Subject(
        "An instruction hidden in a document can steer an agent toward an unauthorized action. Follow the path from untrusted input to the tools and data it can reach.",
        "/guides/ai-agent-security/", "Securing tools and permissions",
        "M12 2Q8 5 3.5 5.5V11Q4 18 12 22Q20 18 20.5 11V5.5Q16 5 12 2ZM8.5 12l2.4 2.4 4.8-5",
    ),
    "open-source-ai": Subject(
        "Downloadable weights let you run a model on your own hardware. Check the license before modifying or distributing it, then match the model size to available memory.",
        "/guides/open-source-ai-models/", "Open models and their licenses",
        "M12 2 2 7.5 12 13 22 7.5 12 2ZM2 12l10 5.5L22 12M2 16.5 12 22l10-5.5",
    ),
    "multimodal-ai": Subject(
        "Multimodal models connect text with images, audio or video. Check which formats a model accepts and produces before testing whether it can read a chart or follow a voice request.",
        "/models/qwen3-vl-8b-instruct/", "Qwen3-VL vision and text inputs",
        "M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4",
    ),
    "ai-safety": Subject(
        "A model can meet a target while violating the intent behind it. Examine how researchers distinguish a simple mistake from behavior that changes under supervision.",
        "/guides/ai-deception-alignment-faking/", "Evidence for alignment faking",
        "M12 2v19M5 5h14M8 21h8M5 5 1 14h8L5 5ZM19 5l-4 9h8l-4-9ZM1 14q4 5 8 0M15 14q4 5 8 0",
    ),
}
PLATFORMS = {
    "openai": "GPT model releases, ChatGPT features and changes to the OpenAI API.",
    "google-ai": "Gemini capabilities, Google DeepMind research and developer releases.",
    "github-copilot": "Coding agents, editor integrations and pull request workflows on GitHub.",
}
SUBJECT_ORDER = tuple(SUBJECTS)
PLATFORM_ORDER = tuple(PLATFORMS)

# Each pair moves from a decision or setup step to a practical check.
PATHS = (
    ("Build and deploy an agent",
     ("/guides/ai-agent-frameworks-comparison/", "Compare agent frameworks"),
     ("/guides/deploy-ai-agents-production/", "Plan a production rollout")),
    ("Choose a coding assistant",
     ("/guides/best-ai-coding-tools/", "Compare coding tools by workflow"),
     ("/guides/github-copilot-alternatives/", "Check alternatives to Copilot")),
    ("Compare models and benchmarks",
     ("/guides/how-to-choose-ai-model/", "Choose a model for your workload"),
     ("/guides/ai-model-benchmarks-explained/", "Interpret benchmark scores")),
    ("Run an open model locally",
     ("/tools/local-llm-vram-finder/", "Estimate GPU memory needs"),
     ("/guides/run-ai-models-locally/", "Set up local inference")),
    ("Check security, reliability and safety",
     ("/research/ai-agent-reliability/", "Identify agent failure modes"),
     ("/guides/ai-agent-evaluation-checklist/", "Test safeguards with a scorecard")),
    ("Test image and audio capabilities",
     ("/research/invoice-ocr-benchmark/", "Inspect invoice reading errors"),
     ("/research/speech-to-text-benchmark/", "Compare transcription under noise")),
)

RESOURCES = (
    ("Research", "/research/ai-agent-memory/", "How agents remember",
     "Compare retrieval and long-term memory, including when an agent should forget information."),
    ("Simulation", "/research/ai-agent-recovery-benchmark/", "Recovering from failed actions",
     "See how rollback and compensation performed in simulated workflows before choosing a recovery strategy."),
    ("Evaluations", "/evaluations/explorer/", "Benchmark explorer",
     "Compare scores within the same evaluation setup and inspect the trade-off between cost and performance."),
    ("Tool", "/compare/", "Model comparison",
     "Check input formats, context limits and pricing side by side for the models on your shortlist."),
)


def topic_name(slug, groups):
    return "AI Coding" if slug == "coding-ai" else groups[slug][0]["name"]


def subject_html(slug, groups):
    field = SUBJECTS[slug]
    return f'''
    <article class="topics-field" id="{slug}" tabindex="-1">
      <h3><a href="/topics/{slug}/">
        <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true"><path d="{field.icon}"/></svg>
        {escape(topic_name(slug, groups))}<span class="topics-arrow" aria-hidden="true"></span>
      </a></h3>
      <p>{escape(field.summary)}</p>
      <a class="topics-start" href="{field.start_url}">{escape(field.start_label)} <span aria-hidden="true">→</span></a>
    </article>'''


def path_html(goal, first, second):
    links = "".join(
        f'<a href="{url}">{escape(label)} <span class="topics-arrow" aria-hidden="true"></span></a>'
        for url, label in (first, second)
    )
    return f'\n    <div class="topics-path"><h3>{escape(goal)}</h3>{links}</div>'


def resource_html(kind, url, title, description):
    return f'''
    <a class="topics-resource" href="{url}">
      <span class="topics-tag">{kind}</span>
      <div><h3>{escape(title)}</h3><p>{escape(description)}</p></div>
      <span class="topics-arrow" aria-hidden="true"></span>
    </a>'''


def platform_html(slug, groups):
    return f'''
    <a class="topics-platform" href="/topics/{slug}/">
      <h3>{escape(topic_name(slug, groups))} <span class="topics-arrow" aria-hidden="true"></span></h3>
      <p>{escape(PLATFORMS[slug])}</p>
    </a>'''


def topic_schema(groups: dict) -> dict:
    order = [slug for slug in (*SUBJECT_ORDER, *PLATFORM_ORDER) if slug in groups]
    entries = [
        {
            "@type": "ListItem", "position": pos,
            "name": topic_name(slug, groups),
            "url": CANONICAL + slug + "/",
        }
        for pos, slug in enumerate(order, 1)
    ]
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": CANONICAL + "#webpage",
                "url": CANONICAL,
                "name": HEADING,
                "description": DESCRIPTION,
                "inLanguage": "en",
                "isPartOf": {"@id": "https://sxf.si/#website"},
                "publisher": {"@id": "https://vivamediacreative.com/labs/#organization"},
                "breadcrumb": {"@id": CANONICAL + "#breadcrumb"},
                "mainEntity": {"@id": CANONICAL + "#topic-list"},
                "about": [{"@type": "Thing", "name": "Artificial intelligence"}],
            },
            {
                "@type": "ItemList",
                "@id": CANONICAL + "#topic-list",
                "name": "AI technology areas, companies and platforms",
                "numberOfItems": len(entries),
                "itemListOrder": "https://schema.org/ItemListOrderAscending",
                "itemListElement": entries,
            },
            {
                "@type": "BreadcrumbList",
                "@id": CANONICAL + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "Home", "item": "https://sxf.si/"},
                    {"@type": "ListItem", "position": 2, "name": "AI Topics", "item": CANONICAL},
                ],
            },
        ],
    }


def render_topics_hub(groups: dict, *, page_head: Callable, page_header: Callable, page_footer: Callable) -> str:
    subjects = [slug for slug in SUBJECT_ORDER if slug in groups]
    platforms = [slug for slug in PLATFORM_ORDER if slug in groups]
    pins = "".join(
        f'\n    <a href="#{slug}">{escape(topic_name(slug, groups))}</a>'
        for slug in subjects
    )
    title, subtitle = HEADING.split(": ", 1)
    main = f'''
<section class="topics-hero shell" aria-labelledby="topics-hub-title">
  <div>
    <nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span aria-current="page">AI Topics</span></nav>
    <p class="topics-kicker">Knowledge map</p>
    <h1 id="topics-hub-title">{title}<span>:</span> <span>{subtitle}</span></h1>
    <p class="topics-intro">SXF maps artificial intelligence topics for developers and technical teams. Choose a field to follow primary sources, or start with a task to find guides, research and model evaluations.</p>
    <nav class="topics-actions" aria-label="Shortcuts">
      <a href="#start-here">Explore by goal <span aria-hidden="true">↓</span></a>
      <a href="#resources">Research &amp; tools <span aria-hidden="true">↓</span></a>
    </nav>
  </div>
  <nav class="topics-map" aria-label="Jump to a technology area">{pins}
  </nav>
</section>
<section class="topics-section shell" id="browse-by-topic" aria-labelledby="topics-subject-heading">
  <div class="topics-heading"><h2 id="topics-subject-heading">Technology areas</h2>
    <a href="#platforms">Companies &amp; platforms <span aria-hidden="true">↓</span></a>
  </div>
  <div class="topics-fields">{''.join(subject_html(slug, groups) for slug in subjects)}
  </div>
</section>
<section class="topics-section shell" id="start-here" aria-labelledby="topics-start-heading">
  <h2 id="topics-start-heading">Explore by goal</h2>
  <div class="topics-paths">{''.join(path_html(*path) for path in PATHS)}
  </div>
</section>
<section class="topics-section shell" id="platforms" aria-labelledby="topics-platform-heading">
  <h2 id="topics-platform-heading">Companies &amp; platforms</h2>
  <div class="topics-platforms">{''.join(platform_html(slug, groups) for slug in platforms)}
  </div>
</section>
<section class="topics-section topics-evidence shell" id="resources" aria-labelledby="topics-resource-heading">
  <div>
    <h2 id="topics-resource-heading">Research &amp; tools</h2>
    <p>Start with a failure you need to prevent, or shortlist candidates in the <a href="/models/">model explorer</a> and compare the evidence for each one.</p>
    <a href="/tools/">Browse all decision tools <span class="topics-arrow" aria-hidden="true"></span></a>
  </div>
  <div>{''.join(resource_html(*resource) for resource in RESOURCES)}
  </div>
</section>
<section class="topics-section shell" aria-labelledby="topics-method-heading">
  <h2 id="topics-method-heading">How to read the evidence</h2>
  <p>In <a href="/signals/">Signals</a>, SXF links announcements to the original publisher. A release claim still needs independent testing. Our <a href="/research/">research</a> links to supporting studies or describes the experiments we ran. For <a href="/evaluations/">benchmark results</a>, check who measured the score, which version they tested and under what conditions. Recommendations in <a href="/guides/">guides</a> reflect SXF’s editorial judgment.</p>
  <div class="topics-heading"><a href="/about/#method">SXF editorial methodology <span class="topics-arrow" aria-hidden="true"></span></a><a href="#browse-by-topic">Back to topics <span aria-hidden="true">↑</span></a></div>
</section>
'''
    return (
        '<!doctype html><html lang="en">'
        + page_head(TITLE, DESCRIPTION, CANONICAL, topic_schema(groups))
        + '<body class="intel-page topics-page topics-hub-page">'
        + '<a class="skip-link" href="#main-content">Skip to content</a>'
        + page_header("topics") + '<main id="main-content">' + main
        + '</main>' + page_footer()
        + '<script src="/assets/topic-navigation.js" defer></script></body></html>'
    )
