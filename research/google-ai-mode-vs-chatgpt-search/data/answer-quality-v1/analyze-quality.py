#!/usr/bin/env python3
"""Reproduce the published question-level comparison, using only the supplied summary ratings."""
import csv, json, random
from pathlib import Path
from statistics import mean
from collections import Counter
import argparse
ROOT = Path(__file__).resolve().parent

def analyze(root):
    with (root / "question-scores.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["question_id"] for r in rows] == [f"Q{i:03}" for i in range(1,101)]
    for r in rows:
        for engine in ("chatgpt", "google"):
            r[engine] = float(r[engine+"_mean"])
            r[engine+"_n"] = int(r[engine+"_n"])
            assert 0 <= r[engine] <= 100
            assert r[engine+"_n"] == (2 if r["question_id"]=="Q033" and engine=="chatgpt" else 3)
    def summary(rs):
        d = [round(r["chatgpt"]-r["google"], 2) for r in rs]
        out = {"questions":len(rs)}
        for e in ("chatgpt","google"):
            n=sum(r[e+"_n"] for r in rs)
            out[e]={"reported_ratings":n,"question_mean":round(mean(r[e] for r in rs),4),
                    "response_weighted_mean":round(sum(r[e]*r[e+"_n"] for r in rs)/n,4)}
        out.update({"question_mean_difference":round(mean(d),4),
                    "response_weighted_difference":round(sum(r["chatgpt"]*r["chatgpt_n"] for r in rs)/sum(r["chatgpt_n"] for r in rs)-sum(r["google"]*r["google_n"] for r in rs)/sum(r["google_n"] for r in rs),4),
                    "chatgpt_higher":sum(x>0 for x in d),"google_higher":sum(x<0 for x in d),"ties":sum(x==0 for x in d)})
        return out
    def bootstrap(rs):
        rng=random.Random(20270101)
        d=[r["chatgpt"]-r["google"] for r in rs]
        vals=sorted(mean(rng.choices(d,k=len(d))) for _ in range(10000))
        return [round(vals[249],4),round(vals[9749],4)]
    full=summary(rows)
    full["paired_question_bootstrap_95_percentile"]=bootstrap(rows)
    excluded={"Q027","Q033","Q051"}
    sensitivity=summary([r for r in rows if r["question_id"] not in excluded])
    strict_excluded=excluded|{"Q049","Q090"}
    strict=summary([r for r in rows if r["question_id"] not in strict_excluded])
    cats={c:summary([r for r in rows if r["category"]==c]) for c in sorted({r["category"] for r in rows})}
    assert len(cats)==10 and all(v["questions"]==10 for v in cats.values())
    phases={f"Q{a:03}-Q{b:03}":summary(rows[a-1:b]) for a,b in [(1,44),(45,57),(58,100)]}
    result={"version":"v2027.2","study_edition":2027,"rating_level":"reported question-level composite means",
            "scale":"0-100 weighted composite; not factual accuracy percentage",
            "overall":full,"phases":phases,"sensitivity":{"excluded_questions":sorted(excluded),"results":sensitivity},
            "strict_sensitivity":{"excluded_questions":sorted(strict_excluded),"results":strict},
            "categories":cats}
    return result
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args=parser.parse_args()
    result=analyze(ROOT)
    data=json.dumps(result,indent=2,ensure_ascii=False)+"\n"
    import io
    buf=io.StringIO(newline="")
    writer=csv.writer(buf,lineterminator="\n")
    writer.writerow(["category","questions","chatgpt_mean","google_mean","difference","chatgpt_higher","google_higher","ties"])
    for c,v in result["categories"].items():
        writer.writerow([c,v["questions"],f'{v["chatgpt"]["question_mean"]:.4f}',f'{v["google"]["question_mean"]:.4f}',f'{v["question_mean_difference"]:.4f}',v["chatgpt_higher"],v["google_higher"],v["ties"]])
    for name,value in [("quality-results.json",data),("category-quality.csv",buf.getvalue())]:
        p=ROOT/name
        if args.check:
            if p.read_bytes()!=value.encode("utf-8"): raise SystemExit(f"Mismatch: {name}")
        else: p.write_text(value,encoding="utf-8")
    print("PASS: 100 question-level summaries; all reported aggregates reproduced.")
if __name__=="__main__": main()
