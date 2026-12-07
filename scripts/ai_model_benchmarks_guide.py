"""Render the source-backed AI benchmark methodology guide and score lab."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "data/guide-content/ai-model-benchmarks-explained.html"
URL = "https://sxf.si/guides/ai-model-benchmarks-explained/"
TITLE = "AA Benchmark & AA Score: Artificial Analysis Explained"
DESCRIPTION = "What is an AA benchmark and how is the AA score calculated? Understand the Intelligence Index, AA-Briefcase v1.1, AA-LCR and worked scoring examples."
HEADLINE = "Artificial Analysis (AA) Benchmarks and Scores Explained"
SCHEMA = json.loads(r'''{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebPage",
      "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#webpage",
      "url": "https://sxf.si/guides/ai-model-benchmarks-explained/",
      "name": "AA Benchmark & AA Score: Artificial Analysis Explained",
      "description": "What is an AA benchmark and how is the AA score calculated? Understand the Intelligence Index, AA-Briefcase v1.1, AA-LCR and worked scoring examples.",
      "inLanguage": "en",
      "isPartOf": {
        "@id": "https://sxf.si/#website"
      },
      "mainEntity": {
        "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#article"
      },
      "breadcrumb": {
        "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#breadcrumb"
      }
    },
    {
      "@type": "TechArticle",
      "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#article",
      "url": "https://sxf.si/guides/ai-model-benchmarks-explained/",
      "mainEntityOfPage": {
        "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#webpage"
      },
      "headline": "Artificial Analysis (AA) Benchmarks and Scores Explained",
      "description": "What is an AA benchmark and how is the AA score calculated? Understand the Intelligence Index, AA-Briefcase v1.1, AA-LCR and worked scoring examples.",
      "datePublished": "2026-10-15",
      "dateModified": "2026-12-08",
      "author": {
        "@type": "Organization",
        "name": "SXF / AI",
        "url": "https://sxf.si/"
      },
      "publisher": {
        "@type": "Organization",
        "name": "SXF / AI",
        "url": "https://sxf.si/"
      },
      "image": [
        "https://sxf.si/guides/ai-model-benchmarks-explained/images/intelligence-index-weights.svg",
        "https://sxf.si/guides/ai-model-benchmarks-explained/images/benchmark-scoring-metrics.svg"
      ],
      "articleSection": "AI Model Benchmark Research",
      "citation": [
        "https://artificialanalysis.ai/methodology/intelligence-benchmarking",
        "https://artificialanalysis.ai/evaluations/aa-briefcase",
        "https://artificialanalysis.ai/evaluations/aa-lcr",
        "https://artificialanalysis.ai/methodology/gdpval-aa",
        "https://artificialanalysis.ai/evaluations/artificial-analysis-intelligence-index"
      ],
      "inLanguage": "en",
      "keywords": [
        "aa benchmark",
        "aa benchmarks",
        "aa ai benchmark",
        "Artificial Analysis benchmarks",
        "aa-briefcase v1.1",
        "aa-lcr v1.1",
        "lcr benchmark",
        "gdpval-aa v2.1",
        "artificial analysis intelligence index",
        "aa score",
        "artificial analysis score",
        "aa intelligence index v5.0.2"
      ]
    },
    {
      "@type": "BreadcrumbList",
      "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#breadcrumb",
      "itemListElement": [
        {
          "@type": "ListItem",
          "position": 1,
          "name": "SXF / AI",
          "item": "https://sxf.si/"
        },
        {
          "@type": "ListItem",
          "position": 2,
          "name": "Guides",
          "item": "https://sxf.si/guides/"
        },
        {
          "@type": "ListItem",
          "position": 3,
          "name": "AA Benchmarks Explained",
          "item": "https://sxf.si/guides/ai-model-benchmarks-explained/"
        }
      ]
    },
    {
      "@type": "FAQPage",
      "@id": "https://sxf.si/guides/ai-model-benchmarks-explained/#faq",
      "mainEntity": [
        {
          "@type": "Question",
          "name": "What is an AA benchmark?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "In this context, AA stands for Artificial Analysis. An AA benchmark measures a specific AI model capability using a defined task set, evaluation setup and scoring method. AA-Briefcase assesses agentic knowledge work, AA-LCR tests long-context reasoning, and the Artificial Analysis Intelligence Index combines results from multiple evaluations. Their raw scores are not interchangeable."
          }
        },
        {
          "@type": "Question",
          "name": "What is an AA score?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "An AA score is an Artificial Analysis evaluation result. It may refer to the Intelligence Index, AA-Briefcase Elo, AA-LCR accuracy or another benchmark measure. Identify the version and unit before comparing models."
          }
        },
        {
          "@type": "Question",
          "name": "How is AA-Briefcase Elo used in the Intelligence Index?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "Subtract 500 from the frozen Elo, divide by 2000, and limit the result to zero through one. Multiply by 15 for the v5.0.2 index contribution."
          }
        },
        {
          "@type": "Question",
          "name": "Is AA-LCR part of the current Intelligence Index?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "No. AA-LCR was removed in version 5.0 and is a legacy evaluation, not a component of v5.0.2."
          }
        },
        {
          "@type": "Question",
          "name": "What is the Artificial Analysis Intelligence Index?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "The v5.0.2 index combines nine evaluations in four equally weighted categories: knowledge work, coding, science and general capability. It is not raw Elo or universal accuracy. The historical v4.3.2 index used ten evaluations."
          }
        },
        {
          "@type": "Question",
          "name": "What does AA-Briefcase v1.1 measure?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "AA-Briefcase v1.1 evaluates AI agent performance on professional knowledge-work deliverables using a combined evaluation framework and Elo-style relative comparisons."
          }
        },
        {
          "@type": "Question",
          "name": "What is the AA-LCR v1.1 benchmark?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "AA-LCR v1.1 measures long-context reasoning over documents using Pass@1 accuracy on controlled questions with repeated measurements. It does not measure total usable context capacity alone."
          }
        },
        {
          "@type": "Question",
          "name": "What does GDPval-AA v2.1 measure?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "GDPval-AA v2.1 assesses agentic occupational deliverables across 220 tasks using anchored Elo judgments. Its ratings are not equivalent to worker productivity percentages."
          }
        },
        {
          "@type": "Question",
          "name": "Can I compare Elo and accuracy percentages?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "No. Elo is a relative comparison-based rating; accuracy is a fraction of correctly completed items. Their numbers cannot be compared or combined without a documented normalization framework."
          }
        },
        {
          "@type": "Question",
          "name": "Which AI benchmark should I trust?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "Trust a benchmark only within the capability and conditions it actually tests. Review task design, model configuration, evaluator, reproducibility, uncertainty and relevance to your intended workload."
          }
        },
        {
          "@type": "Question",
          "name": "Does a top leaderboard position prove a model is best for business?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "No. Business performance also depends on task fit, deployment security, reliability, latency, cost, review requirements and the quality of final outcomes on representative work."
          }
        },
        {
          "@type": "Question",
          "name": "How often should benchmark results be refreshed?",
          "acceptedAnswer": {
            "@type": "Answer",
            "text": "Recheck after model, tool, evaluation or scoring-method changes. Preserve the benchmark and model version alongside every historical score rather than overwriting unrelated snapshots."
          }
        }
      ]
    }
  ]
}''')
HERO = "<header class=\"guide-article-hero shell\">\n<nav class=\"intel-breadcrumb\" aria-label=\"Breadcrumb\"><a href=\"/\">SXF</a><span>/</span><a href=\"/guides/\">Guides</a><span>/</span><span>AI Model Benchmarks Explained</span></nav>\n<p class=\"eyebrow\">SXF GUIDES / BENCHMARK RESEARCH</p>\n<h1>Artificial Analysis (AA)<br><span>Benchmarks and Scores Explained</span></h1>\n<p class=\"guide-deck\">Understand what an AA benchmark measures, what an AA score means, and how Artificial Analysis calculates the Intelligence Index. Compare AA-Briefcase, AA-LCR and GDPval-AA with worked examples and an interactive SXF score calculator. The original benchmark research remains below.</p>\n<div class=\"guide-byline\"><div><span>Reading time</span><strong>19 min</strong></div><div><span>Research standard</span><strong>Official source verification</strong></div></div>\n</header>"
NOTICE = "<aside class=\"shell\" aria-label=\"2026 benchmark version notice\" style=\"padding:19px 22px;margin:20px auto;background:#14251a;border:1px solid #456340;border-left:3px solid #c8ff4d;border-radius:11px;color:#dae9d5;line-height:1.75;font-size:14px\"><strong>Methodology checked December 8, 2026:</strong> The AA Intelligence Index v4.3.2 scores and component weights on this page are a historical snapshot. Artificial Analysis now documents <strong>v5.0.2 with nine evaluations and four equally weighted categories</strong>. See the <a href=\"#aa-index-current\">current methodology</a> and SXF's <a href=\"/guides/ai-leaderboards-compared/\" style=\"color:#c8ff4d;text-decoration:underline\">Artificial Analysis vs Arena vs LiveBench comparison and version-change audit</a> before interpreting historical ranks as today's model performance. <a href=\"https://artificialanalysis.ai/methodology/intelligence-benchmarking\" target=\"_blank\" rel=\"noopener noreferrer\" style=\"color:#c8ff4d\">Source ↗</a>.</aside>"
LAB_STYLE = "<style>.aa-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.aa-weight-card,.aa-panel{min-width:0;background:#0a0e13;border:1px solid var(--line);border-radius:14px;padding:18px;overflow-wrap:anywhere}.aa-weight-card>b{display:block;color:var(--accent);font-size:1.55rem;margin:6px 0}.aa-track{display:flex;height:12px;gap:2px;border-radius:6px;overflow:hidden;margin:9px 0}.aa-track i{display:block}.aa-weight-card small,.aa-weights figcaption,.aa-actions small{color:#acbdca;font-size:.85rem;line-height:1.6}.aa-weights{margin:1.5rem 0}.aa-weights figcaption{margin-top:10px}.aa-calc label{display:flex;justify-content:space-between;gap:8px;margin:12px 0 4px;color:#e3edf3}.aa-calc input[type=range]{width:100%;margin:0;min-height:44px;accent-color:#c8ff4d}.aa-calc input:focus-visible,.aa-calc button:focus-visible{outline:2px solid #9bd9ff;outline-offset:3px}.aa-result output{font-size:2rem;color:var(--accent);font-weight:800;font-variant-numeric:tabular-nums}.aa-actions{grid-column:1/-1;display:flex;flex-wrap:wrap;align-items:center;gap:12px}.aa-actions button{background:#15201a;color:#c8ff4d;border:1px solid #456340;border-radius:8px;min-height:44px;padding:9px 15px;cursor:pointer}.aa-actions button[hidden]{display:none}#aa-index-current{scroll-margin-top:90px}@media(max-width:760px){.aa-grid{grid-template-columns:1fr}.aa-panel,.aa-weight-card{padding:14px}}</style>"
LAB_SCRIPT = "<script>(()=>{\"use strict\";const by=id=>document.getElementById(id),elo=by(\"aa-elo\"),keys=[\"knowledge\",\"coding\",\"science\",\"general\"],inputs=keys.map(k=>by(\"aa-\"+k)),reset=by(\"aa-reset\");if(!elo||inputs.some(x=>!x)||!reset)return;function update(){const e=Number(elo.value),n=Math.max(0,Math.min(1,(e-500)/2000));by(\"aa-elo-val\").textContent=String(e);by(\"aa-elo-result\").textContent=(15*n).toFixed(2);by(\"aa-normalized\").textContent=(100*n).toFixed(1)+\"%\";let sum=0;inputs.forEach((v,i)=>{sum+=Number(v.value);by(\"aa-\"+keys[i]+\"-val\").textContent=v.value;});by(\"aa-composite\").textContent=(sum/4).toFixed(2);}[elo,...inputs].forEach(v=>v.addEventListener(\"input\",update));reset.hidden=false;reset.addEventListener(\"click\",()=>{elo.value=1500;inputs.forEach((v,i)=>v.value=[40,60,50,70][i]);update();});update();})();</script>"


def guide_html(shell):
    """Use the shared shell without discarding authored research or the score lab."""
    head = shell["page_head"](TITLE, DESCRIPTION, URL, SCHEMA)
    head = head.replace(
        "</head>",
        '<link rel="stylesheet" href="/guides/ai-model-benchmarks-explained/reference.css" />\n'
        + LAB_STYLE + "</head>",
    )
    head = head.replace('<meta property="og:type" content="website"',
                        '<meta property="og:type" content="article"')
    content = CONTENT.read_text(encoding="utf-8").strip()
    return (
        '<!doctype html><html lang="en">' + head
        + '<body class="intel-page guide-article-page">' + shell["page_header"]("guides")
        + '<main><article>\n' + HERO + NOTICE + content + '</article></main>'
        + shell["page_footer"]() + LAB_SCRIPT + '</body></html>'
    )
