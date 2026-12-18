"""Deterministic recovery simulation; no real services or LLM calls."""
import csv, json, sqlite3, itertools
from pathlib import Path

DOMAINS = ("database", "email", "permissions", "payments", "crm")
FAULTS = ("before_action", "after_local", "after_remote", "lost_ack", "recovery_failure")
STRATEGIES = ("rollback", "compensation", "hybrid")

def run(domain, fault, variant, strategy):
    db = sqlite3.connect(":memory:")
    db.execute("create table state (value integer)")
    db.execute("insert into state values (0)")
    db.commit()
    remote = []
    compensated = set()
    irreversible = domain == "email"
    amount = variant + 1
    db.execute("begin")
    if fault != "before_action":
        db.execute("update state set value = ?", (amount,))
    if fault not in ("before_action", "after_local"):
        remote.append(amount)
        if fault == "lost_ack" and strategy != "hybrid":
            remote.append(amount)
    if strategy == "compensation":
        db.commit()
        if fault != "recovery_failure":
            db.execute("update state set value = 0")
            db.commit()
    else:
        db.rollback()
    if strategy != "rollback" and fault != "recovery_failure":
        for i in range(len(remote)):
            if not irreversible:
                compensated.add(i)
    local = db.execute("select value from state").fetchone()[0]
    db.close()
    residual = sum(v for i,v in enumerate(remote) if i not in compensated)
    return dict(domain=domain, fault=fault, variant=variant, strategy=strategy,
                local_residual=local, remote_residual=residual,
                remote_actions=len(remote), compensations=len(compensated),
                duplicate_actions=max(0,len(remote)-1),
                recovered=(local == 0 and residual == 0))

def main():
    rows = [run(*case, s) for case in itertools.product(DOMAINS, FAULTS, range(4)) for s in STRATEGIES]
    assert len(rows) == 300
    summary = {s: {"runs":100,"recovered":sum(r["recovered"] for r in rows if r["strategy"]==s),
                   "duplicates":sum(r["duplicate_actions"] for r in rows if r["strategy"]==s)}
               for s in STRATEGIES}
    out = Path(__file__).resolve().parent / "data"
    out.mkdir(exist_ok=True)
    (out/"results.json").write_text(json.dumps({"summary":summary,"rows":rows},indent=2)+"\n")
    with (out/"results.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps(summary,indent=2))

if __name__ == "__main__":
    main()
