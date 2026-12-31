#!/usr/bin/env python3
"""SXF benchmark v2. Reproduce capture metrics from the published sanitized corpus.
Requires Python 3.10+ and the standard library only. Does not perform independent fact scoring."""
import csv, json, zipfile, collections, statistics as st, itertools, random, re, hashlib, argparse
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
TOOLS=('google-ai-mode','chatgpt-search')
def load(root=ROOT):
    with zipfile.ZipFile(root/'response-corpus.zip') as z:
        records=[json.loads(line) for line in z.read('responses.jsonl').decode().splitlines()]
    assert len(records)==600 and len({r['slot'] for r in records})==600
    assert len({(r['question_id'],r['tool'],r['round']) for r in records})==600
    for r in records:
        if r['answer_text'] is not None:assert hashlib.sha256(r['answer_text'].encode()).hexdigest()==r['public_text_sha256']
    return records
def mean(x):return st.mean(x) if x else None
def overall(rs):
    c=[len(r['candidate_urls']) for r in rs]
    return dict(n=len(rs),candidate_urls_total=sum(c),mean_urls=mean(c),median_urls=st.median(c) if c else None,
                no_url=sum(n==0 for n in c),median_words=st.median([r['word_count'] for r in rs]) if rs else None,
                with_reference_host=sum(r['source_reference_host_match'] for r in rs if r['question_id']!='Q051'),
                reference_host_denominator=sum(r['question_id']!='Q051' for r in rs))
def paired(records,strict=False):
    by=collections.defaultdict(dict)
    for r in records:by[r['question_id'],r['round']][r['tool']]=r
    result=[]
    for k,v in sorted(by.items()):
        a,b=[v[t] for t in TOOLS]
        if any(r['status']!='direct_capture' or (strict and r['flags']) for r in(a,b)):continue
        result.append((a,b))
    return result
def bootstrap(values,n=10000,seed=20270101):
    rng=random.Random(seed); xs=list(values);dist=sorted(mean([rng.choice(xs) for _ in xs]) for i in range(n))
    return [dist[int(.025*n)],dist[int(.975*n)-1]]
def paired_summary(p):
    q=collections.defaultdict(list);qh=collections.defaultdict(list)
    for a,b in p:
        q[a['question_id']].append(len(a['candidate_urls'])-len(b['candidate_urls']))
        if a['question_id']!='Q051':
            qh[a['question_id']].append(int(a['source_reference_host_match'])-int(b['source_reference_host_match']))
    d=[mean(v) for v in q.values()]
    h=[mean(v) for v in qh.values()]
    return dict(pairs=len(p),questions=len(q),tools={t:overall([r[i] for r in p]) for i,t in enumerate(TOOLS)},
                prompt_mean_difference_urls=mean(d),prompt_bootstrap_95_urls=bootstrap(d),
                prompt_mean_difference_refhost=mean(h),prompt_bootstrap_95_refhost=bootstrap(h))
def main():
    records=load()
    p=paired(records);sp=paired(records,True)
    groups=collections.defaultdict(list)
    for a,b in p:groups[a['category']].append((a,b))
    summary=dict(scheduled=600,questions=100,rounds=3,
                 direct_complete=sum(r['status']=='direct_capture' for r in records),
                 answer_like=sum(r['answer_text'] is not None for r in records),
                 primary_paired=paired_summary(p),strict_paired=paired_summary(sp),categories=[],round_metrics=[],stability={},core={})
    for cat,v in sorted(groups.items()):
        summary['categories'].append(dict(category=cat,pairs=len(v),google=overall([a for a,b in v]),chatgpt=overall([b for a,b in v])))
    for rep in (1,2,3):
        v=[(a,b) for a,b in p if a['round']==rep]
        summary['round_metrics'].append(dict(round=rep,pairs=len(v),google=overall([a for a,b in v]),chatgpt=overall([b for a,b in v])))
    byq=collections.defaultdict(list)
    for a,b in p:byq[a['question_id']].append((a,b))
    complete=[v for v in byq.values() if len(v)==3]
    for i,t in enumerate(TOOLS):
        vals=[];undefined=0;identical=0;perprompt=[]
        for v in complete:
            sets=[set(pair[i]['candidate_urls']) for pair in v]
            x=[]
            for a,b in itertools.combinations(sets,2):
                if not a|b:undefined+=1;continue
                j=len(a&b)/len(a|b);vals.append(j);x.append(j)
            if x:perprompt.append(mean(x))
            if sets[0] and sets[0]==sets[1]==sets[2]:identical+=1
        summary['stability'][t]=dict(questions=len(complete),defined_pairs=len(vals),undefined_both_empty=undefined,
                                  mean_jaccard=mean(vals),prompt_mean_jaccard=mean(perprompt),identical_nonempty_three_round_sets=identical)
    rules=json.loads((ROOT/'core-check-rules.json').read_text())
    def normal(t):
        t=re.sub(r'https?://[^\s<>\[\]"`]+',' ',t)
        return t.replace('−','-').replace('–','-').replace('—','-').replace('\\,',' ').replace('\\%','%').replace('\\$','$').replace('\\','').replace('**','').replace('⁠','')
    for t in TOOLS:
        rr=[r for r in records if r['tool']==t and r['question_id'] in rules and r['status']=='direct_capture']
        matched=[r for r in rr if all(re.search(x,normal(r['answer_text']),re.I) for x in rules[r['question_id']]['patterns'])]
        summary['core'][t]=dict(eligible=len(rr),all_markers_present=len(matched),not_all_markers_present=len(rr)-len(matched),
                                scheduled=3*len(rules),questions=len(rules))
    summary['core']['matched_pairs']=sum(a['question_id'] in rules for a,b in p)
    summary['core']['complete_paired_three_round_questions']=sum(q in rules and len(v)==3 for q,v in byq.items())
    summary['core']['interpretation']='Selected, post-collection marker screen with contextual editorial inspection; NOT independently scored all-claim accuracy.'
    summary['top_hosts']={}
    for i,t in enumerate(TOOLS):
        counts=collections.Counter()
        for pair in p:
            counts.update(set((urlsplit(u).hostname or '').removeprefix('www.') for u in pair[i]['candidate_urls']))
        summary['top_hosts'][t]=counts.most_common(15)
    out=ROOT/'results.json';out.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('categories','round_metrics','top_hosts')},indent=2))
    rows=[]
    for g in summary['categories']:
        for tool,key in zip(TOOLS,('google','chatgpt')):
            rows.append({'category':g['category'],'tool':tool,'matched_pairs':g['pairs'],**g[key]})
    with (ROOT/'category-results.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    rows=[]
    for g in summary['round_metrics']:
        for tool,key in zip(TOOLS,('google','chatgpt')):
            rows.append({'round':g['round'],'tool':tool,'matched_pairs':g['pairs'],**g[key]})
    with (ROOT/'round-results.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':main()
