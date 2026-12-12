#!/usr/bin/env python3
"""Verify the published SXF scores and reproduce the paired analysis. No API calls."""
import json, re, statistics
from pathlib import Path
from collections import defaultdict

def tokens(text):
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", text.lower().replace("’", "'").replace(",", ""))

def edits(a, b):
    p = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        q = [i]
        for j, y in enumerate(b, 1):
            q.append(min(p[j]+1, q[j-1]+1, p[j-1]+(x != y)))
        p = q
    return p[-1]

def quantile(values, p):
    s = sorted(values)
    i = (len(s)-1)*p
    k = int(i)
    return s[k]+(s[min(k+1,len(s)-1)]-s[k])*(i-k)

def main():
    data = json.loads(Path(__file__).with_name("results.json").read_text())
    rows = data["rows"]
    assert len(rows) == 120
    rules = data["secondary_rules"]
    secondary = lambda text: [x for w in tokens(text) for x in rules.get(w,w).split()]
    for r in rows:
        for m in ("offline","live"):
            for key, tokenize in (("score",tokens),("secondary_score",secondary)):
                if key not in r[m]:
                    continue
                a,b = tokenize(r["reference"]),tokenize(r[m]["text"])
                assert (len(a),edits(a,b)) == (r[m][key]["reference_words"],r[m][key]["errors"]), (r["id"],m,key)
    def group(rs, key="score"):
        w = sum(r["offline"][key]["reference_words"] for r in rs)
        e = [sum(r[m][key]["errors"] for r in rs) for m in ("offline","live")]
        return dict(samples=len(rs),words=w,offline_errors=e[0],live_errors=e[1],offline_wer=e[0]/w,live_wer=e[1]/w)
    a = [r for r in rows if r["category"]=="baseline"]
    n = [r for r in rows if r["category"]=="noise"]
    v = [r for r in rows if r["category"]=="accent"]
    lookup = {(r["config"],r["id"]):r for r in a}
    orig = [lookup[(r["config"],r["id"])] for r in n]
    for r,b in zip(n,orig):
        assert r["base_pcm_sha256"]==b["pcm_sha256"] and r["reference"]==b["reference"]
    c = defaultdict(lambda:[0,0])
    for r in a:
        c[r["speaker_id"]][0] += r["live"]["score"]["errors"]-r["offline"]["score"]["errors"]
        c[r["speaker_id"]][1] += r["offline"]["score"]["reference_words"]
    clusters=list(c.values())
    state=20261212
    boot=[]
    for _ in range(20000):
        e=w=0
        for _ in clusters:
            state=(1664525*state+1013904223)%2**32
            x=clusters[(state*len(clusters))//2**32]
            e+=x[0]; w+=x[1]
        boot.append(100*e/w)
    out={"baseline":group(a),"clean":group([r for r in a if r["config"]=="clean"]),"other":group([r for r in a if r["config"]=="other"]),"pilot":group([r for r in a if r["phase"]=="pilot"]),"expansion":group([r for r in a if r["phase"]=="expansion"]),"secondary":group(a,"secondary_score"),"noise_original":group(orig),"noise_added":group(n),"accent":group(v),"interval_pp":[quantile(boot,.025),quantile(boot,.975)]}
    for model,field in [("offline","elapsed_seconds"),("live","connection_seconds"),("live","first_text_seconds"),("live","last_final_minus_stream_end_seconds")]:
        values=[r[model][field] for r in a]
        out[field]={"mean":statistics.mean(values),"median":statistics.median(values),"p95":quantile(values,.95),"max":max(values)}
    out["offline_throughput"]=sum(r["audio_seconds"] for r in a)/sum(r["offline"]["elapsed_seconds"] for r in a)
    out["verified_transcripts"]=2*len(rows)
    print(json.dumps(out,indent=2))
if __name__=="__main__":
    main()
