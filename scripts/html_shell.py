"""Reusable pure HTML builders for SXF navigation, footer and SEO head.

These functions intentionally preserve the existing output contract byte for byte.
Filesystem normalization and site orchestration remain in update_news.py.
"""
from __future__ import annotations

import json
from html import escape


def page_header(active="", *, brand_aria_label="SXF AI home"):
    links = [
        ("/models/", "Models", "models"),
        ("/compare/", "Compare", "compare"),
        ("/topics/", "Topics", "topics"),
        ("/tools/", "Tools", "tools"),
        ("/research/", "Research", "research"),
        ("/open-source/", "Open Source", "open-source"),
        ("/guides/", "Guides", "guides"),
        ("/superintelligence/", "Superintelligence", "superintelligence"),
        ("/brief/", "Brief", "brief"),
        ("/about/", "About", "about"),
    ]
    brand_label = f' aria-label="{escape(brand_aria_label, quote=True)}"' if brand_aria_label else ""
    nav_parts = []
    for href, label, key in links:
        current = ' aria-current="page"' if key == active else ""
        nav_parts.append(f'<a href="{href}"{current}>{label}</a>')
    nav = "".join(nav_parts)
    return f'''<header class="site-header"><div class="header-inner">
      <a class="brand" href="/"{brand_label}><span class="brand-mark">SXF</span><span class="brand-divider">/</span><span class="brand-ai">AI</span></a>
      <nav class="top-nav" aria-label="Primary navigation">{nav}</nav>
      <div class="header-status"><span class="pulse-dot"></span>LIVE</div>
    </div></header>'''


def page_footer(home=False, *, contact_aria_label: str | None = "Email SXF at info@sxf.si",
                brand_aria_label="SXF AI home"):
    attribution_url = "https://vivamediacreative.com/labs/" if home else "/about/#origin-title"
    brand_label = f' aria-label="{escape(brand_aria_label, quote=True)}"' if brand_aria_label else ""
    contact_label = f' aria-label="{escape(contact_aria_label)}"' if contact_aria_label else ""
    return f'''<footer class="footer shell">
      <div class="footer-main">
        <div class="footer-identity">
          <a class="brand footer-brand" href="/"{brand_label}><span class="brand-mark">SXF</span><span class="brand-divider">/</span><span class="brand-ai">AI</span></a>
          <p class="footer-statement">AI intelligence,<br><span>mapped in motion.</span></p>
          <p class="footer-description">Primary-source signals, model intelligence, expert guides and research context — organized for fast understanding.</p>
          <a class="footer-contact" href="mailto:info@sxf.si"{contact_label}><span class="footer-contact-dot" aria-hidden="true"></span><span class="footer-contact-label">CONTACT</span><strong>info@sxf.si</strong><b aria-hidden="true">↗</b></a>
        </div>
        <nav class="footer-nav" aria-label="Footer navigation">
          <div class="footer-nav-group"><p>INTELLIGENCE</p><a href="/models/">Models <span>↗</span></a><a href="/models/pricing/">Model Pricing <span>↗</span></a><a href="/signals/">Signals <span>↗</span></a><a href="/topics/">Topics <span>↗</span></a><a href="/research/">Research <span>↗</span></a></div>
          <div class="footer-nav-group"><p>EXPLORE</p><a href="/compare/">Compare Models <span>↗</span></a><a href="/guides/">Guides <span>↗</span></a><a href="/superintelligence/">Superintelligence <span>↗</span></a><a href="/open-source/">Open Source <span>↗</span></a><a href="/brief/">SXF Brief <span>↗</span></a></div>
          <div class="footer-nav-group"><p>SXF</p><a href="/about/">About & Method <span>↗</span></a><a href="mailto:info@sxf.si">Contact <span>↗</span></a><a href="https://www.facebook.com/sxf.si" aria-label="SXF / AI on Facebook">Facebook <span aria-hidden="true">↗</span></a><a href="https://www.linkedin.com/showcase/sxf-ai/" aria-label="SXF / AI on LinkedIn">LinkedIn <span aria-hidden="true">↗</span></a></div>
        </nav>
      </div>
      <div class="footer-bottom"><span>© <span id="year"></span> SXF / AI</span><span>Curated AI intelligence · Built for signal.</span><span>Developed within <a href="{attribution_url}">VMC Labs</a></span></div>
    </footer><script>document.getElementById("year").textContent=new Date().getFullYear();</script>'''


def page_head(title, description, canonical, schema, page_type="website", robots="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1",
              *, social_image: tuple[str, str, int, int] | None = None, intelligence_css: bool = True):
    safe_description = escape(description[:180], quote=True)
    if social_image:
        image, alt = (escape(value, quote=True) for value in social_image[:2])
        width, height = social_image[2:]
        social_image_meta = f'''<meta property="og:image" content="{image}" />
      <meta property="og:image:width" content="{width}" />
      <meta property="og:image:height" content="{height}" />
      <meta property="og:image:alt" content="{alt}" />
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:image" content="{image}" />
      <meta name="twitter:image:alt" content="{alt}" />'''
    elif canonical == "https://sxf.si/brief/" and page_type == "website":
        social_image_meta = '''<meta property="og:image" content="https://sxf.si/assets/og/sxf-brief-social.webp" />
      <meta property="og:image:type" content="image/webp" />
      <meta property="og:image:width" content="1200" />
      <meta property="og:image:height" content="630" />
      <meta property="og:image:alt" content="SXF Brief — Daily AI News, source-backed updates, signals and analysis" />
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:image" content="https://sxf.si/assets/og/sxf-brief-social.webp" />
      <meta name="twitter:image:alt" content="SXF Brief — Daily AI News, source-backed updates, signals and analysis" />'''
    elif page_type == "article":
        social_image_meta = '<meta name="twitter:card" content="summary" />'
    else:
        social_image_meta = '''<meta property="og:image" content="https://sxf.si/assets/og/sxf-ai-social.webp" />
      <meta property="og:image:width" content="1200" />
      <meta property="og:image:height" content="630" />
      <meta property="og:image:alt" content="SXF / AI — The AI Signals Hub" />
      <meta name="twitter:card" content="summary_large_image" />
      <meta name="twitter:image" content="https://sxf.si/assets/og/sxf-ai-social.webp" />
      <meta name="twitter:image:alt" content="SXF / AI — The AI Signals Hub" />'''
    intelligence_link = '<link rel="stylesheet" href="/intelligence.css" />' if intelligence_css else ""
    return f'''<head>
      <meta charset="utf-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1" />
      <meta name="color-scheme" content="dark" />
      <title>{escape(title)}</title>
      <meta name="description" content="{safe_description}" />
      <meta name="robots" content="{escape(robots, quote=True)}" />
      <meta name="googlebot" content="{escape(robots, quote=True)}" />
      <meta name="theme-color" content="#07090d" />
      <link rel="canonical" href="{escape(canonical, quote=True)}" />
      <link rel="alternate" hreflang="en" href="{escape(canonical, quote=True)}" />
      <link rel="alternate" hreflang="x-default" href="{escape(canonical, quote=True)}" />
      <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
      <meta property="og:type" content="{escape(page_type, quote=True)}" />
      <meta property="og:site_name" content="SXF / AI" />
      <meta property="og:title" content="{escape(title, quote=True)}" />
      <meta property="og:description" content="{safe_description}" />
      <meta property="og:url" content="{escape(canonical, quote=True)}" />
      {social_image_meta}
      <meta name="twitter:title" content="{escape(title, quote=True)}" />
      <meta name="twitter:description" content="{safe_description}" />
      <script type="application/ld+json">{json.dumps(schema, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")}</script>
      <link rel="stylesheet" href="/styles.css" />
      {intelligence_link}
    </head>'''
