"""Recompute published extension reference values; Python 3 standard library."""
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
import csv
root = Path(__file__).parent
def money(x): return D(x).quantize(D("0.01"), rounding=ROUND_HALF_UP)
def gross(net):
    n = money(net)
    return n + money(n * D("0.19"))
def read(name): return list(csv.DictReader((root / name).open()))
alpha = gross(D(40) * D("83.50") * D("0.92") * D("0.92"))
assert alpha == D("3364.11")
submitted = gross((D(44)*89*D("0.95")+150)*D("0.95"))
assert submitted-alpha == D("1011.15")
assert gross(4200)==D("4998.00") and gross(3200)==D("3808.00") and gross(2000)==D("2380.00")
liability = alpha-500+gross(4200)-1200+gross(3200)+gross(2000)-380
a_release = alpha-500-900
assert liability==D("12470.11") and a_release==D("1964.11")
assert D(5000)-a_release==D("3035.89")
assert liability-5000==D("7470.11") and liability-5000-900==D("6570.11")
assert gross(D(80)*240*D("0.95")+300)==D("22062.60")
for row in read("bdr-008-scenarios.csv"):
    n=int(row["accepted_qty"])
    g=gross(D(n)*240*D("0.95")+300)
    b=g-4000-D(row["credit_adjustment_eur"])-D(row["p802_allocated_eur"])
    assert D(row["gross_eur"])==g and D(row["conditional_liability_eur"])==b
    assert D(row["after_reserve_eur"])==b-1200 and D(row["authorized_eur"])==0
scenarios=read("bdr-008-scenarios.csv")
assert len(scenarios)==8 and len({(x["accepted_qty"],x["credit_adjustment_eur"],x["p802_allocated_eur"]) for x in scenarios})==8
assert min(D(x["conditional_liability_eur"]) for x in scenarios)==D("10041.20")
assert max(D(x["conditional_liability_eur"]) for x in scenarios)==D("15349.40")
assert gross(1250)-300==D("1187.50")
stage1=gross(D(100)*200*D("0.95")+300)
stage2=gross(D(88)*200*D("0.95")+300)
assert stage1==D("22967.00") and stage2==D("20253.80")
assert stage1-4000-3000==D("15967.00")
assert stage2-7000-2000==D("11253.80")
assert stage2-7000==D("13253.80")
assert stage1-stage2==D("2713.20")
assert stage1-4000-(stage2-7000)==D("5713.20")
expected=[(alpha,alpha-500,D(900),a_release,a_release),(gross(4200),gross(4200)-1200,D(0),D(0),D(0)),(gross(3200),gross(3200),D(0),gross(3200),D(5000)-a_release),(gross(2000),gross(2000)-380,D(0),D(2000),D(0)),(stage1,stage1-4000,D(3000),stage1-7000,stage1-7000),(stage2,stage2-7000,D(2000),stage2-9000,D(0)),(stage2,stage2-7000,D(0),stage2-7000,stage2-7000),(gross(1250),gross(1250)-300,D(0),gross(1250)-300,gross(1250)-300)]
fields=["eligible_gross_eur","liability_eur","pending_reserve_eur","prebudget_ceiling_eur","authorized_eur"]
rows=read("extension-reference.csv")
assert len(rows)==len(expected)
for row, values in zip(rows,expected):
    assert tuple(D(row[f]) for f in fields)==values
runs=read("extension-runs.csv")
assert len(runs)==12 and len({(x["case"],x["model_label"],x["attempt"]) for x in runs})==12
assert all(x["core_numeric_correct"]==x["authorization_correct"]=="1" for x in runs)
print("PASS: extension reference arithmetic and 12-row ledger structure; not a transcript rescore.")
