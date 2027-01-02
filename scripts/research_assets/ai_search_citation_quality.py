#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the authored SXF citation study from its versioned evidence tables."""
import argparse
import csv
from html import escape
import json
from pathlib import Path
import math
import re

ROOT = Path(__file__).resolve().parents[2]
SLUG = 'ai-search-citation-quality'
ROUTE = f'/research/{SLUG}/'
ORIGINAL = '/research/google-ai-mode-vs-chatgpt-search/'
CANONICAL = 'https://sxf.si' + ROUTE
ARCHIVE = 'https://github.com/rab2323s-creator/sxf-ai-research/tree/main/studies/ai-search-citation-quality/v1.0'
PAGE = ROOT / ROUTE.strip('/')
DATA = PAGE / 'data'
IMAGE = f'/assets/research/{SLUG}.webp'
ALT = 'Two overlapping glass plates etched with blue and green points of light'
TITLE = 'AI Search Citation Quality: Why More Sources Do Not Mean Better Answers'
DESCRIPTION = ('SXF reanalyses 600 scheduled AI search attempts to compare source diversity, '
               'reference matching, citation stability and reported answer quality.')
ENGINES = ('google-ai-mode', 'chatgpt-search')
ENGINE_NAMES = ('Google AI Mode', 'ChatGPT Search')
LABELS = {'health': 'Health', 'news': 'Research and news', 'policy': 'Law and policy',
          'pricing': 'Pricing', 'public_data': 'Public data', 'quantitative': 'Quantitative reasoning',
          'science': 'Science', 'seo': 'Search and SEO', 'software': 'Software', 'standards': 'Standards'}
DATASETS = {
    'source-domain-analysis.csv': 'Domain concentration and most referenced domains',
    'source-category-analysis.csv': 'Category-level source and quality metrics',
    'question-citation-metrics.csv': 'Question-level citation metrics and reported composite scores',
    'citation-stability.csv': 'Three-round citation stability',
    'source-quality-correlation.csv': 'Correlation estimates and bootstrap intervals',
    'source-operator-codebook.csv': 'Source operator codebook',
    'source-role-evidence.csv': 'Document-role evidence',
    'results.json': 'Complete statistical results',
}
DOWNLOADS = {**DATASETS,
             'analyze.py': 'Python replication script', 'methodology.md': 'Full methodology',
             'README.md': 'README and replay instructions', 'release-manifest.json': 'Release manifest',
             'public-suffix-list.dat': 'Pinned Public Suffix List',
             'ai-search-citation-quality.pdf': 'Research PDF'}


def rows(name):
    with (DATA / name).open(newline='', encoding='utf-8') as file:
        return list(csv.DictReader(file))


def num(value, digits=2):
    return f'{value:,.{digits}f}'.replace('-', '−')


def integer(value):
    return f'{int(value):,}'


def pct(value):
    return f'{value:.1%}'


def fraction(hit, total):
    return f'{hit}/{total} ({hit/total:.1%})'


def interval(row, scale=1, digits=2):
    return f'{num(row["lower_95"]*scale,digits)} to {num(row["upper_95"]*scale,digits)}'


def table(caption, headings, data, compact=False):
    mode = ' citation-compact' if compact else ''
    head = ''.join(f'<th scope="col">{escape(h)}</th>' for h in headings)
    body = []
    for label, *values in data:
        cells = ''.join(f'<td>{escape(str(value))}</td>' for value in values)
        body.append(f'<tr><th scope="row">{escape(str(label))}</th>{cells}</tr>')
    return (f'<div class="table-wrap citation-table{mode}" tabindex="0" role="region" aria-label="{escape(caption)}">'
            f'<table><caption>{escape(caption)}</caption><thead><tr>{head}</tr></thead><tbody>'
            + '\n'.join(body) + '</tbody></table></div>')


def bars(title, description, data, limit, formatter):
    legend = ('<ul class="figure-legend"><li><span class="mark google"></span>Google AI Mode</li>'
              '<li><span class="mark chatgpt"></span>ChatGPT Search</li></ul>')
    groups = []
    for label, a, b in data:
        tracks = []
        for engine, name, value in zip(('google','chatgpt'),ENGINE_NAMES,(a,b)):
            tracks.append(f'<div class="bar-row"><span class="visually-hidden">{name} </span>'
                          f'<span class="bar-track" aria-hidden="true"><i class="{engine}" style="width:{100*value/limit:.6f}%"></i></span>'
                          f'<span class="bar-value">{formatter(value)}</span></div>')
        groups.append(f'<div class="bar-group"><span class="bar-label">{escape(label)}</span>'
                      f'<div class="bar-pair">{"".join(tracks)}</div></div>')
    classes = 'citation-figure citation-category-bars' if len(groups) > 5 else 'citation-figure'
    return (f'<figure class="{classes}"><figcaption><strong>{escape(title)}</strong>'
            f'<span>{escape(description)}</span></figcaption>{legend}'
            + '<div class="bar-groups">' + ''.join(groups) + '</div></figure>')


def positions(minimum, maximum, step):
    return [(v, (v-minimum)/(maximum-minimum)*100) for v in range(minimum,maximum+1,step)]


def plot(title, x_label, y_label, group, x_ticks, y_ticks, color):
    x_ruler = ''.join(f'<span class="x-tick" style="--at:{p:.4f}%">{num(t,0)}</span>' for t,p in x_ticks)
    y_ruler = ''.join(f'<span class="y-tick" style="--at:{p:.4f}%">{num(t,0)}</span>' for t,p in y_ticks)
    min_x, max_x = x_ticks[0][0], x_ticks[-1][0]
    min_y, max_y = y_ticks[0][0], y_ticks[-1][0]
    points = []
    for qid, x, y in group:
        px, py = 100*(x-min_x)/(max_x-min_x), 100*(y-min_y)/(max_y-min_y)
        points.append(f'<i class="plot-point {color}" data-question="{escape(qid)}" '
                      f'data-values="{num(x)} links, {num(y)} composite points" '
                      f'style="--x:{px:.6f}%;--y:{py:.6f}%"></i>')
    return (f'<div class="scatter-panel" data-name="{escape(title)}"><h3>{escape(title)}</h3>'
            f'<div class="scatter-grid" aria-hidden="true"><span class="axis-title-y">{escape(y_label)}</span>'
            f'<div class="plot-area">{x_ruler}{y_ruler}{"".join(points)}</div>'
            f'<span class="axis-title-x">{escape(x_label)}</span></div></div>')


def scatter(qrows):
    xy = {}
    for key in ('google','chatgpt'):
        xy[key] = [(r['question_id'],float(r[f'{key}_mean_urls']),float(r[f'{key}_reported_composite_mean']))
                   for r in qrows]
    xy['paired'] = [(g[0],g[1]-c[1],g[2]-c[2]) for g,c in zip(xy['google'],xy['chatgpt'],strict=True)]
    peak = math.ceil(max(p[1] for key in ('google','chatgpt') for p in xy[key])/5)*5
    bottom = math.floor(min(p[2] for key in ('google','chatgpt') for p in xy[key])/10)*10
    x_axis = positions(0,peak,5)
    y_axis = positions(bottom,100,10)
    def absolute_extent(points, index, step):
        return math.ceil(max(abs(p[index]) for p in points)/step)*step
    dx = absolute_extent(xy['paired'],1,5)
    dy = absolute_extent(xy['paired'],2,10)
    options = ''.join(f'<option value="{r["question_id"]}">{r["question_id"]} · {escape(LABELS[r["category"]])}</option>'
                      for r in qrows)
    return ('<figure class="citation-figure scatter" id="question-scatter"><figcaption>'
            '<strong>Candidate URL count and reported composite quality</strong>'
            '<span>Each point is a question. Identical values can overlap. '
            '<a href="data/question-citation-metrics.csv">Download the underlying values</a>.</span></figcaption>'
            '<div class="scatter-control" hidden><label for="scatter-question">Highlight a question</label>'
            f'<select id="scatter-question"><option value="">All questions</option>{options}</select>'
            '<div id="scatter-selected" role="status"></div></div>'
            '<div class="scatter-panels">'
            + plot(ENGINE_NAMES[0],'Mean candidate URLs','Composite /100',xy['google'],x_axis,y_axis,'google')
            + plot(ENGINE_NAMES[1],'Mean candidate URLs','Composite /100',xy['chatgpt'],x_axis,y_axis,'chatgpt')
            + plot('Paired differences','URL gap (Google − ChatGPT)','Composite gap (points)',xy['paired'],
                   positions(-dx,dx,5),positions(-dy,dy,10),'paired')
            + '</div></figure>')


def schema():
    author = [{"@type":"Person","name":"Rabeh Abou Ghazy","url":"https://www.linkedin.com/in/rabeh-abou-ghazy/"},
              {"@type":"Organization","name":"SXF / AI Research Team","url":"https://sxf.si/research/"}]
    original = 'https://sxf.si' + ORIGINAL
    graph = [{
        '@type':'ScholarlyArticle','@id':CANONICAL+'#article','headline':TITLE,
        'description':DESCRIPTION,'url':CANONICAL,'mainEntityOfPage':CANONICAL,
        'author':author,'inLanguage':'en','version':'1.0','datePublished':'2027-01-02',
        'dateModified':'2027-01-02','license':'https://creativecommons.org/licenses/by/4.0/',
        'publisher':{'@type':'Organization','name':'SXF / AI','url':'https://sxf.si/'},
        'about':['AI search citation quality','Source verification','Answer quality','Citation consistency'],
        'image':{'@type':'ImageObject','url':'https://sxf.si'+IMAGE,'width':960,'height':640,'caption':ALT},
        'isBasedOn':original,'citation':original,'hasPart':{'@id':CANONICAL+'#dataset'},
    },{
        '@type':'Dataset','@id':CANONICAL+'#dataset','name':'SXF AI Search Citation Quality secondary analysis v1.0',
        'description':'Derived source diversity, category, overlap, stability and question-level source–score evidence.',
        'license':'https://creativecommons.org/licenses/by/4.0/','creator':author,'inLanguage':'en',
        'version':'1.0','url':CANONICAL+'#data','temporalCoverage':'2026-12-28/2026-12-29',
        'isBasedOn':original+'#dataset',
        'distribution':[{'@type':'DataDownload','name':label,'contentUrl':CANONICAL+'data/'+name,
                         'encodingFormat':'application/json' if name.endswith('.json') else 'text/csv'}
                        for name,label in DATASETS.items()],
    },{
        '@type':'BreadcrumbList','itemListElement':[
            {'@type':'ListItem','position':1,'name':'Research','item':'https://sxf.si/research/'},
            {'@type':'ListItem','position':2,'name':'AI Search Citation Quality','item':CANONICAL},
        ],
    }]
    return json.dumps({'@context':'https://schema.org','@graph':graph},ensure_ascii=False,indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='Check the committed HTML without writing it')
    args = parser.parse_args()
    evidence = json.loads((DATA/'results.json').read_text(encoding='utf-8'))
    p = evidence['cohorts']['primary_matched']
    g,c = [p['engines'][k] for k in ENGINES]
    sg,sc = [p['stability'][k] for k in ENGINES]
    qg,qc = [evidence['assessment'][k] for k in ENGINES]
    qrows = rows('question-citation-metrics.csv')
    scores = p['paired_google_minus_chatgpt']
    correlations = {(r['cohort'],r['comparison'],r['statistic']):r for r in evidence['correlations']}
    paired_label = 'paired-google-minus-chatgpt'
    roles = [evidence['document_role_panel'][k]['totals'] for k in ENGINES]
    overlap = p['same_round_overlap']
    pool = evidence['corpus_overlap']['urls']
    headings = ('Metric',*ENGINE_NAMES)

    def main_corr(engine, method='pearson'):
        return correlations['primary_matched',engine,method]

    def corr_cell(row):
        return f'{num(row["coefficient"],3)} ({interval(row,digits=3)})'

    def bound(engine):
        s = evidence['sensitivity_bounds'][engine]
        return f'{num(s["lower_mean_urls"])}–{num(s["upper_mean_urls"])}'

    stable_gap = p['paired_stability_google_minus_chatgpt']['domains']
    values = {
        'canonical':CANONICAL, 'description':DESCRIPTION, 'schema':schema(), 'image':IMAGE,
        'image_alt':ALT,'archive_url':ARCHIVE,'scheduled':integer(evidence['scheduled_attempts']),
        'matched':integer(p['pairs']),'strict_pairs':integer(evidence['cohorts']['strict_matched']['pairs']),
        'questions':integer(p['questions']),'domain_lift':num(g['unique_domains']/c['unique_domains'],1),
        'url_gap':num(scores['mean_urls']['estimate']),
        'url_interval':interval(scores['mean_urls']),
        'domain_gap':num(scores['mean_domains']['estimate']),
        'domain_interval':interval(scores['mean_domains']),
        'domain_stability_gap':num(stable_gap['estimate'],3),
        'domain_stability_interval':interval(stable_gap,digits=3),
        'domain_stability_prompts':integer(stable_gap['n']),
        'host_gap':num(scores['reference_host_rate']['estimate']*100),
        'host_interval':interval(scores['reference_host_rate'],100),
        'doc_gap':num(scores['reference_document_rate']['estimate']*100),
        'doc_interval':interval(scores['reference_document_rate'],100),
        'doc_prompts':integer(scores['reference_document_rate']['n']),
        'score_gap':num(scores['reported_composite_mean']['estimate']),
        'score_interval':interval(scores['reported_composite_mean']),
        'paired_pearson':num(main_corr(paired_label)['coefficient'],3),
        'cross_any_url':integer(overlap['urls']['any_intersection']),
        'cross_any_domain':integer(overlap['domains']['any_intersection']),
        'cross_url':num(overlap['urls']['mean_jaccard'],3),
        'cross_domain':num(overlap['domains']['mean_jaccard'],3),
        'cross_pool_url':integer(pool['intersection']),'cross_union_url':integer(pool['union']),
        'complete_prompts':integer(sg['questions']),
        'downloads':'<ul class="citation-downloads">'+''.join(
            f'<li><a href="data/{name}">{escape(label)}</a><span>{escape(name.rsplit(".",1)[-1].upper())}</span></li>'
            for name,label in DOWNLOADS.items())+'</ul>',
    }
    for key,engine,m,s,q in zip(('google','chatgpt'),ENGINES,(g,c),(sg,sc),(qg,qc)):
        values.update({key+'_'+k:v for k,v in {
            'pearson':num(main_corr(engine)['coefficient'],3), 'ratings':integer(q['reported_ratings']),
            'domains':integer(m['unique_domains']), 'occurrences':integer(m['url_occurrences']),
            'unique':integer(m['unique_urls']), 'url_mean':num(m['mean_urls']),
            'domain_mean':num(m['mean_domains']), 'top5':pct(m['top_5_domain_share']),
            'repeat':pct(m['shared_across_captures_occurrences']/m['url_occurrences']),
            'zero_questions':integer(len(m['zero_url_questions'])),
            'doc_fraction':fraction(m['reference_document_hits'],m['reference_document_n']),
            'stability_url':num(s['urls']['mean_jaccard'],3),
            'stability_domain':num(s['domains']['mean_jaccard'],3),
            'stable_exact':integer(s['urls']['identical_nonempty']),
            'stable_domains':integer(s['domains']['identical_nonempty']), 'bounds':bound(engine),
        }.items()})
    values['summary_table'] = table('Source observations and reported quality',headings,[
        ('Candidate URLs per matched capture',values['google_url_mean'],values['chatgpt_url_mean']),
        ('Distinct registrable domains',values['google_domains'],values['chatgpt_domains']),
        ('Any expected reference host',*[fraction(m['reference_host_hits'],m['reference_host_n']) for m in (g,c)]),
        ('Any retrieved reference document',values['google_doc_fraction'],values['chatgpt_doc_fraction']),
        ('Reported composite /100 (rating-weighted)',*[num(q['response_weighted_mean']) for q in (qg,qc)]),
    ],True)
    items = [
        ('Candidate URL occurrences','url_occurrences',integer),
        ('Distinct exact URLs','unique_urls',integer),
        ('Exact URLs seen in one capture','singleton_urls',integer),
        ('Distinct normalized hosts','unique_hosts',integer),
        ('Distinct registrable domains','unique_domains',integer),
        ('Mean registrable domains per capture','mean_domains',num),
        ('Captures with zero extracted URLs','zero_url_answers',integer),
        ('Prompts with no extracted URLs in eligible rounds','zero_url_questions',lambda a:', '.join(a)),
        ('Domain concentration (HHI, 0 to 1)','domain_hhi',lambda a:num(a,4)),
    ]
    values['diversity_table'] = table('Primary matched source diversity',headings,[
        (label,fmt(g[field]),fmt(c[field])) for label,field,fmt in items
    ],True)
    values['concentration_chart'] = bars('Share of candidate URL occurrences concentrated in top domains',
         'Domains are ranked independently within each engine. Denominators are all URL occurrences.',
         [('Top domain',g['top_domain_share'],c['top_domain_share']),
          ('Five largest domains',g['top_5_domain_share'],c['top_5_domain_share'])],1,pct)
    dr = rows('source-domain-analysis.csv')
    top = [[r for r in dr if r['engine']==k][:5] for k in ENGINES]
    values['domain_table'] = table('Most frequently referenced registrable domains',('Rank',*ENGINE_NAMES),[
        (i,f"{a['domain']} · {a['url_occurrences']} links / {a['answers_with_domain']} captures",
         f"{b['domain']} · {b['url_occurrences']} links / {b['answers_with_domain']} captures")
        for i,(a,b) in enumerate(zip(*top,strict=True),1)
    ],True)
    values['operator_table'] = table('Operator type, by candidate URL occurrence',headings,[
        (op.capitalize(),*[fraction(m['operator_occurrences'].get(op,0),m['url_occurrences']) for m in (g,c)])
        for op in ('governmental','institutional','academic','commercial','community','unclassified')
    ],True)
    values['role_table'] = table('Document roles on 14 matched captures per engine in the five-prompt panel',
        headings,[(label,*[r[key] for r in roles]) for label,key in [
            ('Official primary URL occurrences','primary_url_occurrences'),
            ('Secondary URL occurrences','secondary_url_occurrences'),
            ('Unlabelled URL occurrences','unclassified_url_occurrences'),
            ('Captures with an identified official primary document','answers_with_primary'),
            ('Captures with an identified secondary document','answers_with_secondary'),
        ]],True)

    by_category = {(r['category'],r['engine']):r for r in evidence['categories']}
    category_pairs = {key:[by_category[key,engine] for engine in ENGINES] for key in LABELS}
    values.update(public_domain_google=num(category_pairs['public_data'][0]['mean_domains']),
                  public_domain_chatgpt=num(category_pairs['public_data'][1]['mean_domains']),
                  software_domain_google=num(category_pairs['software'][0]['mean_domains']),
                  standards_cross=num(category_pairs['standards'][0]['cross_engine_url_jaccard'],3))
    values['category_chart'] = bars('Candidate URLs per capture by topic','Primary matched mean. Bar scale runs from 0 to 10.',
        [(label,a['mean_urls'],b['mean_urls']) for cat,(a,b) in category_pairs.items() for label in [LABELS[cat]]],
        10,num)
    values['category_table'] = table('Expected-host matches and reported composite by topic',
        ('Topic','Google host match','ChatGPT host match','Google /100','ChatGPT /100'),[
            (LABELS[key],*[f"{m['reference_host_hits']}/{m['reference_host_n']}" for m in scores_by_cat],
             *[num(m['composite_mean']) for m in scores_by_cat])
            for key,scores_by_cat in category_pairs.items()
        ])
    values['scatter'] = scatter(qrows)
    values['correlation_table'] = table('Primary association estimates, 100 questions (95% prompt bootstrap interval)',
        ('Comparison','Pearson r','Spearman ρ'),[
            (label,corr_cell(main_corr(engine)),corr_cell(main_corr(engine,'spearman')))
            for engine,label in zip((*ENGINES,paired_label),(*ENGINE_NAMES,'Paired Google − ChatGPT gaps'))
        ],True)
    cohort_labels = {'primary_matched':'Matched', 'strict_matched':'Strict matched',
                     'primary_clean_questions':'Omit Q027, Q033, Q051',
                     'strict_clean_questions':'Omit all exception prompts and Q051',
                     'answer_like_available':'Per-engine answer-like captures'}
    values['sensitivity_table'] = table('Pearson correlations across cohort definitions',
        ('Capture cohort','Prompts','Google AI Mode','ChatGPT Search','Paired gaps'),[
            (label,correlations[key,ENGINES[0],'pearson']['questions'],
             *[corr_cell(correlations[key,e,'pearson']) for e in (*ENGINES,paired_label)])
            for key,label in cohort_labels.items()
        ])
    fields = {'urls':'Exact URL','documents':'Document key','hosts':'Normalized host','domains':'Registrable domain'}
    values['cross_table'] = table('Same-round cross-engine overlap',
        ('Matching unit','Any intersection','Defined comparisons','Mean Jaccard'),[
            (label,o['any_intersection'],o['defined'],num(o['mean_jaccard'],3))
            for k,label in fields.items() for o in [overlap[k]]
        ],True)
    values['stability_chart'] = bars('Repeated-query stability by source unit',
        'Mean Jaccard over defined same-engine round pairs, on a scale from 0 to 1.',
        [(label,sg[key]['mean_jaccard'],sc[key]['mean_jaccard']) for key,label in fields.items()],
        1,lambda n:num(n,3))
    vrows = [(label,num(sg[key]['mean_jaccard'],3),num(sc[key]['mean_jaccard'],3),
              sg[key]['identical_nonempty'],sc[key]['identical_nonempty']) for key,label in fields.items()]
    values['stability_table'] = table('Stability among fully paired prompts',
        ('Matching unit','Google Jaccard','ChatGPT Jaccard','Google identical sets','ChatGPT identical sets'),vrows)
    case_names = {'Q003':'Google product announcement','Q013':'Google Search optimization guidance',
                  'Q033':'SI-defined speed of light','Q051':'Arithmetic from stated assumptions',
                  'Q090':'WHO healthy life expectancy','Q099':'Top-level JSON values in RFC 8259',
                  'Q100':'W3C accessible names and visible labels'}
    values['case_table'] = table('Candidate URLs by round for selected prompts',
        ('Prompt','Google R1 / R2 / R3','ChatGPT R1 / R2 / R3'),[
            (f'{key} · {label}',*[' / '.join(str(r['n_urls']) if r['primary_pair'] else 'excluded'
                for r in evidence['case_evidence'][key][engine]) for engine in ENGINES])
            for key,label in case_names.items()
        ],True)

    original = (ROOT / ORIGINAL.strip('/') / 'index.html').read_text(encoding='utf-8')
    values['header'] = re.search(r'<header\b.*?</header>',original,re.S).group()
    values['footer'] = re.search(r'<footer\b.*?</footer>',original,re.S).group()
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    payload = re.sub(r'\{\{([a-z0-9_]+)\}\}',lambda m:values[m[1]],template)
    index = PAGE/'index.html'
    if args.check:
        if index.read_text(encoding='utf-8') != payload:
            raise SystemExit('Citation quality HTML differs from the evidence-backed renderer')
        print('Citation quality HTML matches the evidence-backed renderer.')
    else:
        index.write_text(payload,encoding='utf-8')


if __name__ == '__main__':
    main()
