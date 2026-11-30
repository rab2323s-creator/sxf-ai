#!/usr/bin/env python3
"""Check normalized primary-source observations without promoting candidates."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_model_candidates import validate_queue
def check(condition,message):
    if not condition:
        raise ValueError(message)
def as_date(value):
    parsed=date.fromisoformat(value)
    check(parsed.isoformat()==value,"Invalid date")
    return parsed
def amount(value):
    check(isinstance(value,str),"Rates must be decimal strings")
    try:
        n=Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid price") from exc
    check(n.is_finite() and n>=0,"Nonfinite or negative price")
    return n
def validate_observations(queue,registry):
    validate_queue(queue,registry)
    verified=[]
    for c in queue["candidates"]:
        o=c.get("diff",{}).get("pricing",{}).get("after")
        if not isinstance(o,dict) or "observed_at" not in o:
            continue
        label=c["candidate_id"]
        check(o["currency"]=="USD" and o["service_tier"]=="Standard",label+": billing scope")
        check(o["meter"]=="tokens" and o["quantity"]==1000000,label+": billing quantity")
        check(any(e["url"]==o["source_url"] and e["source_type"]=="official_pricing" for e in c["evidence"]),label+": missing primary price evidence")
        observed=as_date(o["observed_at"])
        check(o["observed_at"]==c["detected_at"][:10],label+": observation date mismatch")
        periods=o["periods"]
        check(bool(periods),label+": no rate periods")
        previous=None
        current=0
        for i,p in enumerate(periods):
            start=as_date(p["effective_from"]) if p["effective_from"] else None
            end=as_date(p["effective_through"]) if p["effective_through"] else None
            check(start is not None or i==0,label+": unknown start only allowed for first observation")
            check(start is None or end is None or start<=end,label+": reversed period")
            if i:
                check(previous is not None and start is not None and start>previous,label+": overlap or unknown transition")
            previous=end
            if (start is None or start<=observed) and (end is None or observed<=end):
                current+=1
            rates=p["rates"]
            check({"input","cached_input","output"}<=set(rates),label+": incomplete token prices")
            for value in rates.values(): amount(value)
        check(current==1,label+": ambiguous observed rate")
        check(c["review"]["status"]!="approved" or c["validation"]["status"]=="passed",label+": premature approval")
        verified.append(c)
    return verified
def main():
    queue=json.loads((ROOT/"data/model-candidates/queue.json").read_text())
    registry=json.loads((ROOT/"data/model-identity/registry.json").read_text())
    result=validate_observations(queue,registry)
    print(f"PASS: {len(result)} normalized primary-source price observations; no automatic publication")
if __name__=="__main__":
    main()
