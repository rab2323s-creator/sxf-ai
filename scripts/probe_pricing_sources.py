#!/usr/bin/env python3
"""Read-only public evidence connectivity test. Does not verify numeric amounts."""
import argparse,json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from pricing_integrity_monitor import observe_pricing_document
from validate_pricing_candidate_evidence import validate_observations
ROOT=Path(__file__).resolve().parents[1]


def observations_to_probe(queue, registry, candidate_dir):
    rows = validate_observations(queue, registry)
    if rows:
        return "active_queue", rows
    archives = [json.loads(path.read_text(encoding="utf-8")) for path in candidate_dir.glob("approved-*.json")]
    dated = sorted((item for item in archives if item.get("reviewed_at") and item.get("approved_candidates")),
                   key=lambda item: datetime.fromisoformat(item["reviewed_at"]), reverse=True)
    for archive in dated:
        approved = archive["approved_candidates"]
        new_ids = {row["observed_identity"]["provider_native_id"] for row in approved if row["change_type"] == "new_model"}
        prior = {**registry, "models": [row for row in registry["models"] if row["canonical_model_id"] not in new_ids]}
        rows = validate_observations({**queue, "candidates": approved}, prior)
        if rows:
            return "latest_approval", rows
    raise ValueError("No normalized primary-source observations in the queue or approval archives")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    candidate_dir=ROOT/"data/model-candidates"
    queue=json.loads((candidate_dir/"queue.json").read_text())
    registry=json.loads((ROOT/"data/model-identity/registry.json").read_text())
    selection,rows=observations_to_probe(queue,registry,candidate_dir)
    urls={}
    for c in rows:
        for e in c["evidence"]:
            urls.setdefault(e["url"],set()).add(c["provider"])
    ordered=sorted(urls)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(observe_pricing_document,ordered))
    records=[{"url":url,"providers":sorted(urls[url]),**result} for url,result in zip(ordered,results)]
    successful={p for r in records if r.get("sha256") for p in r["providers"]}
    expected={c["provider"] for c in rows}
    report={"checked_at":datetime.now(timezone.utc).isoformat(),"purpose":"Public document connectivity only; not numeric verification or authenticated inventory.",
            "selection":selection,
            "reachable_providers":sorted(successful),"unreachable_providers":sorted(expected-successful),"sources":records}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(f"Reachable documents: {sum(bool(r.get('sha256')) for r in records)}/{len(records)}; providers {len(successful)}/{len(expected)}")
    for p in sorted(expected-successful):
        print(f"::warning::No readable public evidence retrieved for {p}.")
    if not successful:
        raise SystemExit(1)
if __name__=="__main__":
    main()
