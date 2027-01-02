"""Owner-authorized Grok 5 research reference. Live list rates come from the catalog;
launch benchmarks and promotional observations are immutable, dated evidence.
"""
from decimal import Decimal
from html import escape

TITLE = "Grok 5: Benchmarks, API Pricing, Reasoning Modes & Technical Analysis (2027)"
DESCRIPTION = ("Grok 5 Beta benchmarks, 576K context, API pricing and reasoning modes. "
               "Compare Grok 5 with GPT-6.3 Astra, Claude Opus 5.6 and Gemini 4 Neon.")
CANONICAL = "https://sxf.si/models/grok-5/"
DATE = "2027-01-02"
CARD = "https://docs.grok.com/developers/models/grok-5-beta"
GUIDE = "https://docs.grok.com/developers/grok-5-beta"
PRICING = "https://docs.grok.com/developers/pricing"
REASONING = "https://docs.grok.com/developers/model-capabilities/text/reasoning"
LAUNCH = "https://spacexsi.com/news/grok-5"
AA = "https://artificialanalysis.ai/articles/grok-5"
AA_MODEL = "https://artificialanalysis.ai/models/grok-5"
KEYS = ("input", "cached_input", "output")
# Launch promotion, not a permanent public rate. Keep a dated record so future
# automated list-price changes never rewrite this historical observation.
BETA_SHORT = tuple(map(Decimal, ("1", "0.10", "3")))
BETA_LONG = tuple(map(Decimal, ("2", "0.20", "6")))
BETA_THRESHOLD = 256000
VENDOR_ROWS = (
    ("AA Intelligence Index v5.1.1", "60", "34", "61", "65", "59"),
    ("CodeBench 4.1", "67.5%", "48.6%", "67.7%", "63.9%", "65.4%"),
    ("TeslaBench", "85.3%", "68.9%", "82.0%", "82.7%", "81.0%"),
    ("Terminal-Bench 4.1", "67.7%", "25.3%", "66.2%", "73.7%", "65.2%"),
    ("APEX-Agents", "84.0%", "70.0%", "79.9%", "Not reported", "82.9%"),
    ("OfficeQA Pro V2", "78.9%", "51.1%", "74.4%", "68.9%", "78.9%"),
    ("AA-Briefcase v1.1 (Elo)", "1822", "1628", "1747", "1756", "1691"),
    ("HLE-Diamond", "60.2%", "23.2%", "73.9%", "75.9%", "71.3%"),
    ("Terminal-Bench-Science", "78.6%", "13.3%", "82.9%", "80.0%", "71.9%"),
)


def money(n):
    return f"${Decimal(str(n)):.2f}"


def rate(n):
    return "$" + format(Decimal(str(n)), "f")


def quote(prompt, cached, output, short, long, threshold):
    """Prompt includes cache hits; threshold selects rates for the entire call."""
    if not 0 <= cached <= prompt or output < 0:
        raise ValueError("Invalid token counts")
    rates = long if prompt >= threshold else short
    return ((prompt-cached)*rates[0] + cached*rates[1] + output*rates[2])/Decimal(1_000_000)


def link(url, label):
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'


def table(head, rows, caption):
    return ('<div class="model-table-wrap" role="region" aria-label="'+escape(caption, quote=True)+'" tabindex="0">'
            '<table class="model-compare-table"><caption>'+escape(caption)+'</caption><thead><tr>'
            + "".join(f'<th scope="col">{escape(h)}</th>' for h in head)
            + '</tr></thead><tbody>'
            + "".join('<tr><th scope="row">'+escape(str(row[0]))+'</th>'
                      + "".join(f'<td>{escape(str(v))}</td>' for v in row[1:])+'</tr>' for row in rows)
            + '</tbody></table></div>')


def section(id_, title, content):
    return f'<section class="model-deep-section" id="{id_}"><div class="model-section-head"><h2>{escape(title)}</h2></div>{content}</section>'


def render_page(model, price, price_verified, *, page_head, page_header, page_footer,
                change_watch="", history=""):
    rule = model["pricing"]["long_context"]
    threshold = rule["threshold_input_tokens"]
    short = tuple(Decimal(str(price[k])) for k in KEYS) if price and all(price.get(k) is not None for k in KEYS) else None
    long = tuple(short[i]*Decimal(str(rule["multipliers"][k])) for i,k in enumerate(KEYS)) if short else None
    list_label = f'{rate(short[0])} / {rate(short[2])}' if short else "Unavailable"
    price_faq = (f"Cataloged Global list prices below {threshold:,} prompt tokens are {rate(short[0])} input, "
                 f"{rate(short[1])} cached input and {rate(short[2])} output per million. "
                 f"At {threshold:,} or more prompt tokens, the rates are {rate(long[0])}, {rate(long[1])} and {rate(long[2])}. "
                 if short else "A current catalog List price cannot be quoted from the approved evidence. ")
    price_faq += "At the December 31, 2026 launch, eligible beta teams received a 50% discount; confirm eligibility and current rates with the provider."
    faq = [
        ("Is Grok 5 released?", "Yes. SpaceX Super Intelligence announced Grok 5 Beta on December 31, 2026. Direct API access at launch was restricted to selected enterprise teams."),
        ("What is the Grok 5 API model ID?", "Use grok-5-beta, not grok-5. The official Global Responses API is at https://api.grok.com/v1/responses. You need an entitled API team."),
        ("How much does the Grok 5 API cost?", price_faq),
        ("What is the Grok 5 context window?", f"The official API guide specifies {model['context_window']:,} combined input and output tokens. The default {model['max_output']:,}-token output budget includes reasoning and tool calls; the guide describes exceptions for server tools and files."),
        ("What are the Grok 5 reasoning modes?", "Low, medium (the default), high and max. Higher effort may use more output tokens and time. Artificial Analysis measured the same rounded Intelligence Index score for high and max at launch, not identical task-level performance."),
        ("Is Grok 5 better than Grok 4.7?", "Artificial Analysis independently reported a substantially higher Intelligence Index score and stronger terminal and professional-work benchmarks. Production migration should still be tested for accuracy, latency, costs and access."),
        ("Is Grok 5 better than GPT-6.3 Astra, Claude Opus 5.6 or Gemini 4 Neon?", "There is no universal winner. The December 31 launch table shows Grok 5 close on overall scores and strong on engineering and knowledge-work tasks; Opus 5.6 and Astra lead it on HLE-Diamond. Use the same tasks and grading rubric for your own decision."),
        ("Is Grok 5 free or open source?", "It is a proprietary model with paid, limited-access API pricing at launch. A temporary discount is not free access or an open-weight release."),
        ("Did SXF independently run Grok 5?", "No. This reference analyzes primary documentation and Artificial Analysis measurements, and provides transparent cost calculations. SXF has not run paid inference or measured production success rates."),
    ]
    schema = {"@context":"https://schema.org","@graph":[
        {"@type":"TechArticle","@id":CANONICAL+"#article","headline":TITLE,"description":DESCRIPTION,
         "url":CANONICAL,"mainEntityOfPage":CANONICAL,"datePublished":DATE,
         "dateModified":max(DATE, price_verified, model["provenance"]["verified_at"]),
         "author":{"@type":"Organization","name":"SXF / AI","url":"https://sxf.si/about/"},
         "publisher":{"@type":"Organization","name":"SXF / AI","url":"https://sxf.si/"},
         "citation":[CARD, GUIDE, PRICING, REASONING, LAUNCH, AA, AA_MODEL]},
        {"@type":"BreadcrumbList","@id":CANONICAL+"#breadcrumb","itemListElement":[
            {"@type":"ListItem","position":i,"name":label,"item":url} for i,(label,url) in enumerate(
                [("SXF / AI","https://sxf.si/"),("Models","https://sxf.si/models/"),("Grok 5",CANONICAL)],1)]},
        {"@type":"FAQPage","@id":CANONICAL+"#faq","mainEntity":[
            {"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faq]},
    ]}
    sections = []
    sections.append(section("overview","Grok 5 Beta: release, availability and what changed",f'''
      <p>Grok 5 is the frontier successor to the Grok 4 generation, announced on December 31, 2026 by SpaceX Super Intelligence (the developer tracked as xAI in SXF's catalog). Its intended use is difficult software development, engineering, multi-step reasoning and document-centric agent work. The release is real, but the API is a gated beta, not a general-availability launch.</p>
      <p><strong>Bottom line:</strong> the early independent evaluations justify a carefully controlled pilot, particularly for coding and knowledge workflows. They do not establish that Grok 5 is the best model for every task, nor that your organization can obtain access. The model's improved cache economics and high-effort results are more actionable than the parameter count alone.</p>
      <p class="reference-note">Evidence categories in this reference: <strong>Official documentation</strong> for API contracts; <strong>developer-reported</strong> launch tests; <strong>independent evaluator</strong> results from Artificial Analysis; <strong>SXF analysis</strong> for calculations and engineering interpretation. No SXF-run performance claims.</p>
      <div class="model-related-links"><a href="/models/grok-4-7/"><span>PREVIOUS GENERATION</span><strong>Grok 4.7 API and benchmarks</strong><b>↗</b></a>
      <a href="/compare/grok-4-7-vs-grok-4-6/"><span>COMPARISON</span><strong>Grok 4.7 vs Grok 4.6</strong><b>↗</b></a></div>
      <p>Primary sources: {link(LAUNCH,"launch announcement")} and {link(CARD,"API model card")}.</p>'''))
    specs = [("API ID",model["model_id"]),("Lifecycle","Restricted beta at launch"),("Context (input + output)",f'{model["context_window"]:,} tokens'),("Default output budget",f'{model["max_output"]:,} tokens, including reasoning and tool calls'),("Input / output","Text and image / text"),("Reasoning","Low, medium (default), high, max"),("Tools","Function calling, web search, X search, code execution; structured outputs"),("Endpoint","Global Responses API"),("Knowledge cutoff","Not confirmed"),("Weights / public self-hosting","Proprietary; not published")]
    sections.append(section("technical-specifications","Grok 5 technical specifications and context window",
      table(("Specification","Verified value"),specs,"Official API contract, checked January 2, 2027")
      + f'<p>The context limit is a combined budget, not 576K input plus 128K output. A 490K-token prompt, for example, leaves at most 86K tokens inside the documented total before accounting for any other context. The default output cap includes reasoning and tool calls, but the provider documents exceptions when using server-side tools or file attachments. See the {link(GUIDE,"developer guide")}.</p>'
      + f'<p>Artificial Analysis lists 500K context on its {link(AA_MODEL,"model profile")}; for API integration SXF uses the provider’s exact 576,000-token contract. Neither figure is a guarantee of effective retrieval quality at the boundary.</p>'))
    sections.append(section("architecture","Architecture and training: what the disclosure does and does not establish",f'''
      <div class="model-fact-grid"><div><span>PARAMETERS · DEVELOPER</span><strong>1.8T</strong></div><div><span>TRAINING TOKENS · DEVELOPER</span><strong>100T</strong></div><div><span>TRAINING COMPUTE · DEVELOPER</span><strong>220K GPUs</strong></div><div><span>REPORTED RUN</span><strong>11 days</strong></div></div>
      <p>The {link(LAUNCH,"developer announcement")} describes a looped transformer, trained with a new C++ stack and NVIDIA GB300 NVL72 infrastructure. It reports separately redesigned data pipelines and reinforcement-learning infrastructure. These are engineering disclosures, not independently audited measurements.</p>
      <p>A looped transformer may reuse transformations across computation steps; however, the launch description does not specify enough layer structure, recurrence depth, active parameters, routing or precision to derive inference FLOPs per token or memory requirements. The stated training cluster size and run length cannot by themselves establish total lifecycle training cost or efficiency. The published internal perplexity comparison is also not a cross-provider benchmark.</p>
      <p><strong>SXF interpretation:</strong> architecture is useful context for a researcher but not an operational sizing contract. For hosted workloads, measure billed tokens, first-answer latency, tool calls and accepted outputs instead of extrapolating throughput from total parameters.</p>'''))
    sections.append(section("benchmarks","Grok 5 benchmarks: official results vs independent testing",f'''
      <p><strong>Independent evidence, December 31, 2026:</strong> {link(AA,"Artificial Analysis' launch evaluation")} uses its v5.1.1 Intelligence Index. High and max both scored 60 (rounded). Max attained 1,822 Elo on AA-Briefcase and roughly 68% on Terminal-Bench 4.1; the evaluator describes a 6% hallucination rate on its specific AA-Omniscience test. These results belong to the tested configurations and harness, not all production interactions.</p>
      {table(("Independent metric","Grok 5 high","Grok 5 max"),[("AA Intelligence Index v5.1.1","60","60"),("Average index-task cost, evaluator estimate","$2.98","$6.97"),("AA-Briefcase Elo","Not reported here","1,822"),("Terminal-Bench-Science","Not reported here","79%")],"Artificial Analysis launch snapshot — independent, not SXF-run")}
      <p>On this measured aggregate, high reduces estimated index-task cost by approximately 57% versus max at the same rounded score. Scores can conceal different failures on individual tests. AA cost estimates depend on its workload mix and token accounting; they are not enterprise invoices or a guaranteed beta-discount total.</p>
      <h3>Developer's launch comparison</h3><p>The following numbers are from the {link(LAUNCH,"SpaceX launch table")}. Even where a named benchmark belongs to a third party, this table is the developer's reproduction of results. An absent value means not reported, never zero. Percentage results, composite scores and Elo are not interchangeable.</p>
      {table(("Evaluation","Grok 5 max","Grok 4.7 xhigh","GPT-6.3 Astra max","Claude Opus 5.6 max","Gemini 4 Neon xhigh"),VENDOR_ROWS,"Developer-reported results, December 31, 2026")}
      <p>Compare like-for-like benchmark versions and effort levels. The table cannot establish confidence intervals, identical scaffolding across all runs, or statistical significance without more evaluation details. In-house engineering tests such as TeslaBench are particularly relevant to the developer's workloads but should not be treated as independently replicated general coding results.</p>'''))
    sections.append(section("grok-5-vs-gpt-claude-gemini","Grok 5 vs GPT-6.3 Astra, Claude Opus 5.6 and Gemini 4 Neon",'''
      <div class="model-capability-grid"><article><h3>Grok 5 vs GPT-6.3 Astra</h3><p>The launch table places these models one point apart on the composite index (60 vs 61). Astra leads on HLE-Diamond and by 0.2 percentage points on CodeBench 4.1; Grok leads on the reported APEX-Agents result. Prefer a task-matched trial over rounding-based rankings.</p><a href="/models/gpt-6-3-astra/">GPT-6.3 Astra reference ↗</a></article>
      <article><h3>Grok 5 vs Claude Opus 5.6</h3><p>Opus has a higher reported overall score and leads on Terminal-Bench 4.1 and HLE-Diamond. Grok leads the reported TeslaBench and OfficeQA rows. Opus is a useful baseline for difficult tasks that demand strong verification.</p><a href="/models/claude-opus-5-6/">Claude Opus 5.6 reference ↗</a></article>
      <article><h3>Grok 5 vs Gemini 4 Neon</h3><p>Grok and Neon tie on the developer's OfficeQA Pro V2 and are close on the index, but Neon leads on HLE-Diamond. Cross-check image handling, context fidelity and enterprise access before deciding.</p><a href="/models/gemini-4-neon/">Gemini 4 Neon reference ↗</a></article></div>
      <p>For a Grok 4.7 migration, prioritize changes in reasoning effort names (max rather than xhigh), default effort, output budget, billing threshold, cache eligibility and access. Re-run the same regression cases before routing live traffic. These competitor versions were explicitly included in the provider's December 31 benchmark comparison; later releases are outside this dated snapshot.</p>'''))
    price_rows = ([("Below "+f"{threshold:,}",*(rate(n) for n in short)),(f"{threshold:,} or more",*(rate(n) for n in long))] if short else [])
    latest = table(("Total prompt tokens","Uncached input","Cached input","Output"),price_rows,"Catalog Global list rates (USD per million tokens)") if price_rows else "<p>Current quote unavailable from catalog evidence. Consult the provider rate card.</p>"
    promo_table = table(("Total prompt tokens","Uncached input","Cached input","Output"),[("Below 256,000",*(money(n) for n in BETA_SHORT)),("256,000 or more",*(money(n) for n in BETA_LONG))],"Launch beta promotional rates (USD per million tokens, December 31, 2026)")
    sections.append(section("api-pricing","Grok 5 API pricing: Standard list, beta discount and long context",f'''
      <p>Prices below separate the approved catalog list rates from the temporary launch offer. List-rate evidence last checked: <strong>{escape(price_verified)}</strong>. Selected enterprise teams received a 50% beta discount at release, with no confirmed ending date in the cited guide. Verify your entitlement before budgeting at the promotional rate. Official sources: {link(CARD,"model pricing")} and {link(PRICING,"API rate card")}.</p>
      {latest}{promo_table}
      <p>Long-context billing selects a band using the total prompt length, including any cached part, then applies that band to every billed token in the request. It is not a progressive surcharge on the excess. Cache reads and uncached input are separate dimensions, and cached tokens must not also be billed as uncached. Reasoning tokens count toward output usage. Tool charges, storage, application infrastructure and taxes are not captured here.</p>
      <p>The canonical record intentionally uses list rates for broad price comparisons, not temporary promotional numbers or a currently inaccessible public API. The weekly source reviewer checks the official Markdown price table, with separate promotional evidence; the launch promo snapshot above is historical. Check the <a href="/models/pricing/">SXF pricing directory</a> for other models.</p>'''))
    scenarios=[("Short coding call",20000,0,5000),("Repeated context",100000,80000,10000),("Just below launch boundary",255999,0,10000),("At launch boundary",256000,0,10000),("Long document",300000,240000,20000)]
    cost_rows=[]
    for label,p,c,o in scenarios:
        cost_rows.append((label,f"{p:,}",f"{c:,}",f"{o:,}",money(quote(p,c,o,short,long,threshold)) if short else "Unavailable",money(quote(p,c,o,BETA_SHORT,BETA_LONG,BETA_THRESHOLD))))
    sections.append(section("cost-examples","Practical Grok 5 API cost examples",f'''
      <p>For a single request, compute <code>((prompt − cached) × input rate + cached × cache rate + output × output rate) / 1,000,000</code>. First select the applicable prompt-length band. All token counts below are hypothetical; output includes reasoning. The examples assume the official cache-hit count, not a guaranteed caching hit.</p>
      {table(("Scenario","Prompt","Cached","Output","Catalog list","Launch beta"),cost_rows,"SXF calculated estimates per request, USD")}
      <p>The launch-beta boundary example jumps from about $0.286 to $0.572 despite adding only one prompt token, because all rates double. Segmenting a document into separate requests may avoid a pricing cliff but can lose information or incur repeated reasoning and tool charges. Test quality and total workload cost before introducing chunking.</p>
      <p>These are standalone estimates, not API calls. For other eligible models, use the <a href="/tools/ai-project-cost-calculator/">AI Project Cost Calculator</a>.</p>'''))
    sections.append(section("reasoning","Grok 5 reasoning modes: low, medium, high and max",f'''
      {table(("Mode","Suggested starting workload","What to monitor"),[("Low","Classification, extraction, straightforward fixes","Format compliance, missed edge cases"),("Medium (default)","Routine multi-step tasks","Accepted outputs, output tokens"),("High","Hard coding, analytical and tool workflows","Retry rate, latency, total cost"),("Max","Difficult cases for which high is inadequate","Incremental pass rate vs added time and cost")],"SXF evaluation guidance, not vendor guarantees")}
      <p>Effort changes the computation spent on reasoning; it does not switch to a different API ID. The {link(REASONING,"reasoning guide")} documents the four values and does not offer a reasoning-off setting for Grok 5. Artificial Analysis' identical rounded high/max index scores make high a reasonable first candidate for tough jobs, but max may still solve cases that high misses. A budgeted escalation policy should be tuned on your task distribution rather than the aggregate score.</p>'''))
    code = """import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["XAI_API_KEY"],
    base_url="https://api.grok.com/v1",
)
response = client.responses.create(
    model="grok-5-beta",
    input="Review this function for boundary-condition errors.",
    reasoning={"effort": "high"},
    max_output_tokens=8000,
)
print(response.output_text)"""
    sections.append(section("coding-agents","Grok 5 for coding, AI agents and mathematical reasoning",f'''
      <p>The launch table and independent terminal tests make repository work a natural test target. For coding, evaluate real issue-to-patch tasks against hidden tests, check whether edits are minimal, and track regressions and wall time. For mathematics, grade derivations and counterexamples independently rather than accepting fluent explanations. For document agents, require citations to source spans and validate tool outputs before taking action.</p>
      <p>Function calling and structured outputs help build bounded agents. Use typed tool contracts, least-privilege credentials, execution sandboxes, explicit approval for external mutations, and deterministic stopping conditions. In multi-turn Responses calls, preserve returned encrypted reasoning items as directed by the provider; do not treat them as inspectable chain-of-thought. A single request does not support sampling with <code>n &gt; 1</code>.</p>
      <h3>Python Responses API example</h3><p>For approved enterprise teams only. Based on the {link(GUIDE,"official API guide")} and {link(REASONING,"effort parameter documentation")}; SXF has not executed a paid call. Keep secrets in environment variables.</p>
      <pre><code>{escape(code)}</code></pre>
      <p>Log actual billed usage and tool fees, timeout errors, retries and final validation. The 8K output cap in this example is a user-selected budget, not the model maximum. A reasoning run can exhaust it before producing a complete response.</p>'''))
    sections.append(section("cost-per-success","SXF analysis: cost per successful task, not just cost per token",'''
      <p>Model economics are about accepted work. If an attempt costs <em>C</em> and independently succeeds with probability <em>p</em>, repeating identical attempts until success has expected token cost <em>C / p</em>. It assumes stationary independent trials, perfect failure detection and no retry cap. Real agent failures cluster; do not interpret this as an observed Grok 5 success rate.</p>
      <p>For a high-first strategy with at most one max fallback, expected cost per submitted job is <em>C<sub>high</sub> + (1 − p<sub>high</sub>) × C<sub>max</sub></em>. Acceptance probability is <em>p<sub>high</sub> + (1 − p<sub>high</sub>) × p<sub>max|high failed</sub></em>. Divide expected cost by that probability for the cost per accepted job across many submissions. Include review and orchestration costs in each attempt.</p>
      <p>As a sensitivity example, assume $0.30 high cost, a hypothetical 75% high acceptance rate, $0.80 max fallback cost, and 60% conditional fallback acceptance. That gives $0.50 expected cost per submission, 90% acceptance, and approximately $0.56 per accepted output. These are illustrative assumptions, not measured Grok 5 outcomes. Compare the same calculation with your incumbent model.</p>
      <p>Choose representative tasks, lock the grader and environment, use the same tool budget, and report success, total cost, p50/p95 latency, repeated-failure categories and human intervention. Escalate only if the new output's measured acceptance gain justifies its incremental cost and delay.</p>'''))
    sections.append(section("limitations","Grok 5 limitations and unconfirmed information",f'''
      <ul><li>Restricted enterprise beta: API credentials and eligibility must be confirmed. No claim of open public self-service access.</li><li>Pricing promotion can change or end; published list prices and actual agreements differ.</li><li>Default output budget counts reasoning. Large context does not guarantee exact retrieval or feasible output size.</li><li>The published training figures lack independently audited implementation details. Active parameter count, knowledge cutoff and deployment-level throughput remain unconfirmed in this reference.</li><li>Benchmark scores change with evaluator suite, effort, tools and version. Artificial Analysis results are independent but not a representative sample of every production task.</li><li>Tool-using agents can make invalid or unsafe decisions. Require human approvals, access controls, and independent verification for consequential operations.</li></ul>
      <p>Review the {link(GUIDE,"current API restrictions")} and {link(AA_MODEL,"independent profile")} before production deployment. SXF has not verified availability for a particular customer account.</p>'''))
    sections.append(section("who-should-use","Who should use Grok 5?",'''
      <p>Teams with authorized beta access and a strong regression harness should consider it for difficult code changes, technical research, and structured knowledge-work agents. High effort is a sensible evaluation baseline; max belongs in a controlled escalation path. For straightforward high-volume extraction or latency-critical UI interactions, include a cheaper or faster candidate and a deterministic fallback.</p>
      <p>Organizations requiring guaranteed self-service access, stable contractual rates, open weights, data residency commitments or published SLA terms should validate those requirements before committing to this beta.</p>'''))
    sections.append(section("sxf-verdict","SXF independent editorial assessment",'''
      <p><strong>Verdict: promising for a pilot, not an unconditional production replacement.</strong> The independent index and terminal-work results show a meaningful generational improvement, while the developer's table points to competitive coding and professional-work performance. The economic opportunity is most interesting when caching is actually realized and high effort avoids unnecessary max-level spending.</p>
      <p>The strongest reason to defer deployment is limited availability and incomplete production evidence. Our recommendation is a head-to-head accepted-task trial against GPT-6.3 Astra, Claude Opus 5.6, Gemini 4 Neon and your existing Grok 4.7 workflow, using the same data and grader. No paid inference or custom SXF benchmark was performed for this article.</p>'''))
    sections.append(section("faq","Grok 5 FAQ",'<div class="model-faq">'+''.join(f'<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>' for q,a in faq)+'</div>'))
    sections.append(section("sources","Sources and methodology",f'''
      <div class="model-sources">{''.join(link(u,t) for u,t in [(CARD,"Official model card"),(GUIDE,"Official developer guide"),(PRICING,"Official API pricing"),(REASONING,"Reasoning parameters"),(LAUNCH,"Developer launch and benchmark table, Dec 31, 2026"),(AA,"Independent Artificial Analysis report, Dec 31, 2026"),(AA_MODEL,"Artificial Analysis model profile")])}</div>
      <p>Primary and independent sources checked January 2, 2027. Historical benchmark and promotional observations remain dated; the catalog list-rate section is generated from approved price evidence. SXF calculations use the formulas and assumptions shown above. See <a href="/about/">SXF methodology</a>.</p>'''))
    nav = [("overview","Overview"),("technical-specifications","Specs"),("architecture","Architecture"),("benchmarks","Benchmarks"),("grok-5-vs-gpt-claude-gemini","Comparisons"),("api-pricing","API pricing"),("cost-examples","Cost examples"),("reasoning","Reasoning"),("coding-agents","AI agents"),("cost-per-success","Cost per success"),("limitations","Limitations"),("who-should-use","Who it suits"),("sxf-verdict","SXF verdict"),("faq","FAQ")]
    return f'''<!doctype html><html lang="en">{page_head(TITLE+" | SXF", DESCRIPTION, CANONICAL, schema, page_type="article")}
    <body class="intel-page model-page">{page_header("models")}<main>
    <section class="collection-hero shell"><nav class="intel-breadcrumb" aria-label="Breadcrumb"><a href="/">SXF</a><span>/</span><a href="/models/">Models</a><span>/</span><span>Grok 5</span></nav>
      <p class="eyebrow">SXF TECHNICAL REFERENCE · RESTRICTED BETA</p><h1>{escape(TITLE)}</h1>
      <p>Source-backed engineering analysis, verified API economics and independent benchmark context. Released December 31, 2026.</p>
      <div class="collection-stats"><div><strong>{model["context_window"]//1000}K</strong><span>official context</span></div><div><strong>{escape(list_label)}</strong><span>short-context list input/output per 1M</span></div><div><strong>60</strong><span>AA Index v5.1.1 (launch)</span></div></div>
      <p class="reference-note">Model ID <code>{escape(model["model_id"])}</code> · Selected enterprise teams only at launch · Analysis {DATE}</p>
    </section>
    <article class="model-reference model-reference-deep shell" id="sxf-grok5-research-guide">
      <nav class="model-related-links" aria-label="On this page">{''.join(f'<a href="#{i}"><strong>{escape(t)}</strong><b>↓</b></a>' for i,t in nav)}</nav>
      {''.join(sections)}
    </article>{change_watch}{history}</main>{page_footer()}</body></html>'''
