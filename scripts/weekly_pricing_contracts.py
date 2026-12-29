"""Price-only proposals for complete, source-scoped billing components.

Current observations do not imply a historical effective date. Dated Standard
periods are not rewritten; undated snapshots retain their earlier versions in
the existing append-only pricing evidence ledger (and tiered history for quotes).
"""
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import re
from pathlib import Path
from verify_official_expanded_prices import SOURCES, applicable

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def numeric(v):
    if isinstance(v,bool) or v is None:
        raise ValueError("Non-numeric rate")
    d=Decimal(str(v))
    if not d.is_finite() or d<0:
        raise ValueError("Invalid USD rate")
    n=int(d) if d==d.to_integral_value() else float(d)
    if Decimal(str(n))!=d:
        raise ValueError("Rate precision unsupported")
    return n

def require(ok, message):
    if not ok:raise ValueError(message)

def rate_set(old,new):
    require(set(old)<=set(new),"Official source did not establish all stored rates")
    return {k:numeric(new[k]) for k in old}

def active_standard(model,day):
    pricing=model["pricing"]
    observations=[o for o in pricing.get("standard_observations",[]) if o["observed_at"]<=day]
    if observations:return observations[-1]["rates"]
    period=[p for p in pricing.get("standard",[]) if p["start"]<=day and (not p["end"] or day<=p["end"])]
    require(len(period)==1,"No unique current Standard contract")
    return period[0].get("rates",{k:v for k,v in period[0].items() if k not in ("start","end")})

def date_of(report):
    return datetime.fromisoformat(report["observed_at"].replace("Z","+00:00")).astimezone(timezone.utc).date().isoformat()

def read_expanded(path, models, today):
    """Only the fixed official-source adapter can produce review evidence."""
    if not path or not path.exists():return {},[]
    data=json.loads(path.read_text())
    require(data.get("schema_version")=="1.0","Invalid expanded price evidence schema")
    allowed={(p,u):k for k,(p,u) in SOURCES.items()}
    out={}; failures=[]
    now=datetime.now(timezone.utc)
    for r in data["reports"]:
        key=allowed.get((r["provider"],r["source"]))
        if not key:raise ValueError("Unknown expanded evidence source")
        if r["state"]!="available":
            failures.append({"provider":r["provider"],"source":r["source"],"reason":r.get("error","unavailable")})
            continue
        stamp=datetime.fromisoformat(r["observed_at"].replace("Z","+00:00"))
        require(stamp.tzinfo is not None and timedelta(0)<=now-stamp<=timedelta(hours=24)
                and date_of(r) in (today.isoformat(),(today-timedelta(days=1)).isoformat())
                and re.fullmatch(r"[a-f0-9]{64}",r["source_sha256"]),"Stale or invalid expanded evidence")
        for row in r["models"]:
            mid=row["model_id"]
            if mid not in models or not applicable(key,models[mid]):continue
            require(mid not in out,"Duplicate scoped price observation")
            out[mid]=(r,row)
    return out,failures

def unit_kind(unit):
    unit=unit.lower()
    if "token" in unit:return "tokens"
    if "minute" in unit:return "minutes"
    if "page" in unit:return "pages"
    if "char" in unit:return "characters"
    if "image" in unit:return "images"
    return unit

def compare_component(model,component,observed,day,source,sha,previous):
    """Return a component-specific price patch and exact numeric differences."""
    pricing=deepcopy(model["pricing"])
    media=deepcopy(model.get("media_billing"))
    changes=[]
    def diff(old,new,path):
        for k,v in new.items():
            if Decimal(str(old[k]))!=Decimal(str(v)):
                changes.append({"dimension":path+k,"catalog_amount":old[k],"observed_usd":v,"status":"difference"})
    if component=="standard":
        old=active_standard(model,day)
        basis=model["pricing_basis"]
        require(observed["meter"]==basis["meter"] and observed["quantity"]==basis["quantity"],"Standard unit mismatch")
        blocked={r["dimension"] for r in model.get("rate_reviews",[]) if r["observed_at"]<=day}
        require(not blocked.intersection(old),"Existing unresolved rate evidence")
        new=rate_set(old,observed["rates"])
        if pricing.get("long_context"):
            long=observed.get("long")
            rule=pricing["long_context"]
            require(long and long["min_input_tokens"]==rule["threshold_input_tokens"]+(0 if "at or above" in rule["condition"] else 1),"Long-context threshold unconfirmed")
            require(set(old)<=set(long["rates"]),"Missing long-context fields")
            for k,v in new.items():
                require(Decimal(str(v))*Decimal(str(rule["multipliers"][k]))==Decimal(str(long["rates"][k])),"Long-context multiplier changed; preserve historical rule")
        diff(old,new,"standard.")
        if changes:
            periods=pricing.get("standard",[])
            require(periods and periods[-1]["end"] is None and periods[-1]["start"]<=day,"Known scheduled transition conflicts with undated price")
            old_bound=max(previous,periods[-1]["start"],pricing.get("standard_observations",[{}])[-1].get("observed_at",""))
            require(old_bound<=day,"Future baseline")
            pricing.setdefault("standard_observations",[]).append({"observed_at":day,"previous_verified_at":old_bound,
                "effective_from":None,"scope":observed["scope"],"source_url":source,"source_sha256":sha,"rates":new})
    elif component=="tiered":
        snapshot=pricing.get("tiered")
        if not snapshot:
            require(model["provider"] in ("Z.ai","MiniMax") and not pricing.get("standard") and not model["calculator_eligible"],"No existing comparable tiered contract")
            require(len(observed)==1 and observed[0]["scope"]=="Global","New observed price must be Global")
            bands=observed[0]["bands"]
            # Use canonical official source URL even when the adapter fetched its Markdown version.
            snapshot={"basis":"input_tokens_per_request","verified_at":day,"source_url":source,"scopes":[{"scope":"Global","regions":["Global Standard API"],"tiers":[{"min_input_tokens":b["min_input_tokens"],"max_input_tokens":b["max_input_tokens"],**{k:numeric(v) for k,v in b["rates"].items()}} for b in bands]}]}
            pricing["tiered"]=snapshot
            for b in snapshot["scopes"][0]["tiers"]:
                for k,v in b.items():
                    if k not in ("min_input_tokens","max_input_tokens"):
                        changes.append({"dimension":"tiered.Global."+str(b["min_input_tokens"])+"."+k,"catalog_amount":None,"observed_usd":v,"status":"new_published_rate"})
        else:
            revised=deepcopy(snapshot)
            actual={s["scope"]:s["bands"] for s in observed}
            require(len(actual)==len(observed),"Duplicate tier scope")
            # Update only explicitly established scopes; never relabel other endpoints.
            for s in revised["scopes"]:
                if s["scope"] not in actual:continue
                bands=actual[s["scope"]]
                require(len(bands)==len(s["tiers"]),"Tier band count changed")
                for b,ob in zip(s["tiers"],bands):
                    require(all(b[k]==ob[k] for k in ("min_input_tokens","max_input_tokens")),"Tier thresholds changed")
                    old={k:v for k,v in b.items() if k not in ("min_input_tokens","max_input_tokens")}
                    new=rate_set(old,ob["rates"]);diff(old,new,"tiered."+s["scope"]+"."+str(b["min_input_tokens"])+".")
                    b.update(new)
            require(actual and set(actual)=={s["scope"] for s in revised["scopes"]},"Incomplete or unknown tier scope")
            if changes:
                # The earlier snapshots remain available at their recorded dates.
                if pricing.get("previous_tiered"):
                    pricing.setdefault("tiered_history",[]).append(pricing["previous_tiered"])
                pricing["previous_tiered"]=deepcopy(snapshot)
                revised["verified_at"]=day
                revised["source_url"]=source
                pricing["tiered"]=revised
    elif component=="regional":
        revised=deepcopy(pricing["regional"])
        orig=revised["contracts"]
        require(len(orig)==len(observed),"Incomplete endpoint set")
        for c,o in zip(orig,observed):
            require(c["scope"]==o["scope"] and c["regions"]==o["regions"],"Region scope changed")
            if "bands" in c:
                require(len(c["bands"])==len(o["bands"]),"Regional band count changed")
                for b,ob in zip(c["bands"],o["bands"]):
                    require(all(b[k]==ob[k] for k in ("min_input_tokens","max_input_tokens")),"Regional band changed")
                    new=rate_set(b["rates"],ob["rates"])
                    diff(b["rates"],new,"regional."+c["scope"]+"."+str(b["min_input_tokens"])+".")
                    b["rates"]=new
            else:
                new=rate_set(c["rates"],o["rates"])
                diff(c["rates"],new,"regional."+c["scope"]+".");c["rates"]=new
        if changes:
            pricing.setdefault("regional_history",[]).append(deepcopy(pricing["regional"]))
            revised["observed_at"]=day
            pricing["regional"]=revised
    elif component=="media":
        require(media and set(observed)>={d["id"] for d in media["dimensions"]},"Missing media billing dimension")
        for d in media["dimensions"]:
            obs=observed[d["id"]]
            require(obs["quantity"]==d["quantity"] and unit_kind(obs["unit"])==unit_kind(d["unit"]),"Media billing unit mismatch")
            value=numeric(obs["rate"])
            diff({d["id"]:d["rate"]},{d["id"]:value},"media.")
            d["rate"]=value
        if changes:media.update(observed_at=day,source_url=source)
    elif component=="variable":
        old=pricing["variable"]
        require(model["provider"]=="DeepSeek" and old["currency"]=="USD" and old["unit"]=="per 1 million tokens" and "Chinese public holidays" in old["schedule"],"Variable billing policy mismatch")
        new=deepcopy(old)
        for band in ("peak","off_peak"):
            rates=rate_set(old[band],observed[band]);diff(old[band],rates,"variable."+band+".");new[band]=rates
        if changes:
            pricing.setdefault("variable_history",[]).append(deepcopy(old))
            # The historic schedule start is not an effective date for the replacement.
            new.update(observed_at=day,effective_from=None)
            pricing["variable"]=new
    else:raise ValueError("Unknown billing component")
    return pricing,media,changes

def proposed(model,report,row,manifest):
    mid=model["model_id"];day=date_of(report)
    previous=model["provenance"]["verified_at"]
    prior=manifest.get("provenance",{}).get("pricing_contract_reviews",{}).get(mid,{})
    old_review=manifest.get("provenance",{}).get("standard_token_reviews",{}).get(mid,{})
    # Do not let a review of a different component move a historical boundary.
    verified=[];issues=[];diffs=[]
    revised=deepcopy(model)
    needed={k for k in ("standard","tiered","regional","variable") if model["pricing"].get(k)}
    if model["pricing"].get("regional"):needed.discard("tiered") # superseded, historical fallback
    if model.get("media_billing"):needed.add("media")
    seen=row.get("contracts",{})
    # Regional models with a legacy Standard/tiered representation should only
    # update those matching contracts independently, not substitute a region.
    for name in ("standard","tiered","regional","variable","media"):
        if name not in seen:continue
        obs=deepcopy(seen[name])
        if name=="standard" and "long" in seen:obs["long"]=seen["long"]
        # Price-only review date is scoped to the very component being checked.
        bound=max(previous,prior.get("components",{}).get(name,{}).get("verified_at",""))
        if name=="standard":bound=max(bound,old_review.get("verified_at",""))
        try:
            p,media,changes=compare_component(revised,name,obs,day,report["source"],report["source_sha256"],bound)
            revised["pricing"]=p
            if media:revised["media_billing"]=media
            verified.append(name);diffs+=changes
            if name=="tiered" and model["pricing"].get("tiered"):
                scopes={s["scope"] for s in model["pricing"]["tiered"]["scopes"]}
                if scopes!={s["scope"] for s in obs}:issues.append("other tier scopes not verified")
        except (ValueError,KeyError,TypeError,ArithmeticError) as exc:issues.append(name+": "+str(exc))
    missing=needed-set(verified)
    if missing:issues.append("missing contracts: "+", ".join(sorted(missing)))
    if not verified:return None,issues or [row.get("reason","No supported contract")]
    return {"model":revised,"verified":verified,"issues":issues,"differences":diffs,"prior":prior},issues

def prepare_expanded(catalog,manifest,rows):
    """Determine comparable rows before calling the existing legacy planner."""
    models={m["model_id"]:m for m in catalog["models"]}
    checked={};manual={}
    for mid,(report,row) in rows.items():
        try:
            p,issues=proposed(models[mid],report,row,manifest)
            if p:checked[mid]=(report,row,p)
            else:manual[mid]=issues
        except (KeyError,ValueError,TypeError,ArithmeticError) as exc:manual[mid]=[str(exc)]
    return checked,manual

def apply_expanded(catalog,manifest,ledger,price_updates,report,checked,manual,failures):
    """Extend the existing report, manifest and ledger, not the publishing path."""
    original={m["model_id"]:m for m in catalog["models"]}
    results={r["model_id"]:r for r in report["models"]}
    media_updates={}
    verified_models=[];complete_models=[];added=[]
    for mid,(source,row,proposal) in checked.items():
        model=original[mid];updated=proposal["model"];day=date_of(source)
        diffs=proposal["differences"];components=proposal["verified"]
        verified_models.append(mid)
        if not proposal["issues"]:complete_models.append(mid)
        entry=results[mid]
        entry.update(state="changed" if diffs else "manual_review" if proposal["issues"] else "unchanged",reason="expanded_price_change_proposed" if diffs else "expanded_contracts_match",expanded_verified_components=components,expanded_unresolved=proposal["issues"])
        entry["observations"].append({"source_url":source["source"],"observed_at":source["observed_at"],"source_sha256":source["source_sha256"],
            "row":{"model_id":mid,"status":"review_required" if diffs else "stored_values_match","fields":diffs},"canonical_basis":model["pricing_basis"],"reported_scope":"; ".join(components),"effective_from":None})
        contract_reviews=manifest.setdefault("provenance",{}).setdefault("pricing_contract_reviews",{})
        prior=deepcopy(contract_reviews.get(mid,{}));new=deepcopy(prior)
        groups=new.setdefault("components",{})
        for name in components:
            # Price-only renewal, no general model provenance changes. Avoid
            # noisy weekly commits when nothing changed.
            last=groups.get(name,{}).get("verified_at",model["provenance"]["verified_at"])
            if diffs or (date.fromisoformat(day)-date.fromisoformat(last)).days>=30:
                groups[name]={"verified_at":day,"source_url":source["source"],"source_sha256":source["source_sha256"]}
        # For fully matched scoped snapshots the calculators use the embedded
        # observation date, so renew stale snapshots as evidence (not effective
        # periods) while retaining their previous observation. A recent match
        # does not create weekly no-op commits.
        for kind, field in (("tiered","verified_at"),("regional","observed_at")):
            snapshot = updated["pricing"].get(kind)
            if kind not in components or not snapshot: continue
            if (date.fromisoformat(day)-date.fromisoformat(snapshot[field])).days < 30: continue
            if kind=="tiered":
                if updated["pricing"].get("previous_tiered"):
                    updated["pricing"].setdefault("tiered_history",[]).append(updated["pricing"]["previous_tiered"])
                updated["pricing"]["previous_tiered"]=deepcopy(snapshot)
            else:
                updated["pricing"].setdefault("regional_history",[]).append(deepcopy(snapshot))
            snapshot[field]=day
        if diffs:
            before={"pricing":model["pricing"],"media_billing":model.get("media_billing")}
            after={"pricing":updated["pricing"],"media_billing":updated.get("media_billing")}
            payload={"model_id":mid,"provider":model["provider"],"currency":"USD","source_url":source["source"],"effective_from":None,
                     "canonical_basis":model["pricing_basis"],"reported_scope":"; ".join(components),"comparison_status":"review_required",
                     "differences":diffs,"before":before,"after":after}
            identifier=digest(payload)
            if identifier not in {i["observation_id"] for i in ledger["observations"]}:
                ledger["observations"].append({"observation_id":identifier,**payload,"observed_at":source["observed_at"],"source_sha256":source["source_sha256"],"review_status":"pending","publication":"evidence_only"})
                added.append(identifier)
            if updated.get("media_billing")!=model.get("media_billing"):media_updates[mid]=updated["media_billing"]
            report["observed_price_changes_proposed"].append(mid)
        if updated["pricing"]!=model["pricing"]:
            price_updates[mid]=updated["pricing"]
            new["pricing_change"]={"verified_at":day,"source_url":source["source"],"before_sha256":digest(model["pricing"]),"after_sha256":digest(updated["pricing"])}
        # Keep the existing calculator token-review contract synchronized with
        # a fully verified Standard or tiered snapshot (without extending scope).
        token=manifest["provenance"].get("standard_token_reviews",{}).get(mid)
        if token and not updated["pricing"].get("regional") and ("standard" in components or "tiered" in components):
            if diffs or (date.fromisoformat(day)-date.fromisoformat(token["verified_at"])).days>=30 or token.get("tier_snapshot_at")!=updated["pricing"].get("tiered",{}).get("verified_at"):
                token.update(verified_at=day,source_url=source["source"],tier_snapshot_at=updated["pricing"].get("tiered",{}).get("verified_at"))
                manifest["source_verified"]=max(manifest["source_verified"],day)
        if new!=prior and groups:
            contract_reviews[mid]=new
            manifest["source_verified"]=max(manifest["source_verified"],day)
            if not diffs:report["price_only_reviews_proposed"].append(mid)
        if not contract_reviews:manifest["provenance"].pop("pricing_contract_reviews",None)
    for mid,issues in manual.items():results[mid]["expanded_unresolved"]=issues
    report["unavailable_sources"].extend(failures)
    report["new_difference_observations"].extend(added)
    report["summary"]=dict(Counter(r["state"] for r in report["models"]))
    report["expanded"]={"verified_models":sorted(verified_models),"complete_models":sorted(complete_models),
                        "changed_models":sorted(mid for mid in checked if checked[mid][2]["differences"]),
                        "source_or_contract_gaps":{**manual,**{mid:p["issues"] for mid,(_,_,p) in checked.items() if p["issues"]}}}
    return media_updates
