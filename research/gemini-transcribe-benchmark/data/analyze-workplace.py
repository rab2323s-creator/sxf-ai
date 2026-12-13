#!/usr/bin/env python3
"""Verify the ten-workplace-clip SXF v1.1 extension. Standard library only, no API."""
import json
from pathlib import Path
from analyze import tokens, edits
def main():
    data=json.loads(Path(__file__).with_name("workplace-v1.1.json").read_text())
    rows=data["rows"]
    assert len(rows)==10 and len({r["id"] for r in rows})==10
    expected=json.loads(Path(__file__).with_name("summary-v1.1.json").read_text())["workplace"]
    out={}
    for m in ("offline","live"):
        a=c=aw=cw=n=x=u=0
        for r in rows:
            h=r[m]["text"]
            assert r[m]["status"]=="ok"
            for ref,key in (("reference","score"),("canonical_reference","canonical_score")):
                rt,ht=tokens(r[ref]),tokens(h)
                d=edits(rt,ht)
                assert (len(rt),d)==(r[m][key]["reference_words"],r[m][key]["errors"])
                if key=="score":
                    a+=d; aw+=len(rt)
                else:
                    c+=d; cw+=len(rt)
            assert len(r["entities"])==len(r[m]["entity_diagnostic"])
            for e,v in zip(r["entities"],r[m]["entity_diagnostic"]):
                exact=e["canonical"] in h
                acoustic=(" "+" ".join(tokens(e["acoustic"]))+" ") in (" "+" ".join(tokens(h))+" ")
                assert (e["id"],exact,acoustic)==(v["id"],v["canonical_exact"],v["acoustic_token_match"])
                n+=1; x+=exact; u+=exact or acoustic
        assert (aw,cw,n)==(expected["acoustic_words"],expected["canonical_words"],expected["entities"])
        out[m]=dict(acoustic_errors=a,acoustic_wer=a/aw,canonical_errors=c,canonical_wer=c/cw,exact=x,exact_or_acoustic=u)
        assert out[m]==expected["models"][m]
    assert sum(tokens(r["offline"]["text"])==tokens(r["live"]["text"]) for r in rows)==expected["normalized_agreement"]
    print(json.dumps(out,indent=2))
if __name__=="__main__":
    main()
