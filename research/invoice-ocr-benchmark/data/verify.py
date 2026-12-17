"""Recompute published numeric decisions and agreement gates without running OCR.
Dependencies: Pillow and matplotlib (imports of the original run scripts only).
Real receipt geometry is not included in the public package; replay begins at
published extracted spans. Synthetic replay begins at the original OCR text.
"""
import csv, hashlib, json
from collections import defaultdict, Counter
from decimal import Decimal
from pathlib import Path
import run_final as final

HERE=Path(__file__).resolve().parent
P=final.POLICIES

def rows(name):
    with (HERE/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def load(name):return json.loads((HERE/name).read_text())
def same(a,b):return (a is None and b=='') or (a is not None and b!='' and Decimal(a)==Decimal(b))
def audit():
    final.selftest(); reports={}
    for stage,file,gatefile in [('v03','v03_results.csv','v03_gates.csv'),('final','final_results_numeric.csv','final_gates.csv')]:
        rr=rows(file); assert len(rr)==360
        keyed=defaultdict(list); seen=set(); decisions=0
        for r in rr:
            ident=r.get('id',r['image']); assert (ident,r['engine']) not in seen; seen.add((ident,r['engine']))
            assert not r['runtime_error']
            ss=[r[k+'_span'] for k in ('subtotal','tax','total')]
            if stage=='v03':spans,policies,_=final.old.decisions(r['raw_text']);assert spans==ss
            else:policies=final.policy(ss)
            for k,v in policies.items():
                assert same(v,r[k+'_value']), (stage,ident,k,v,r[k+'_value'])
                assert final.out(v,r['reference_total'])==r[k+'_outcome'];decisions+=1
            keyed[ident].append(r)
        n=0
        for r in rows(gatefile):
            key=r.get('id',r.get('image'));gate=r.get('gate',r.get('engine_or_gate'));k=r['policy']; assert len(keyed[key])==3
            vv=[Decimal(x[k+'_value']) for x in keyed[key] if x[k+'_value']!=''];v=vv[0] if len(vv)>=(3 if gate=='unanimous' else 2) and len(set(vv))==1 else None
            assert same(v,r.get('value',r.get('accepted_value')));assert final.out(v,r['reference_total'])==r['outcome'];n+=1
        reports[stage]={'calls':len(rr),'policy_decisions':decisions,'gate_decisions':n}
    assert reports['v03']=={'calls':360,'policy_decisions':3240,'gate_decisions':2160}
    assert reports['final']=={'calls':360,'policy_decisions':3240,'gate_decisions':1800}
    original={(Path(r['image']).stem,r['engine']):r for r in rows('v03_results.csv')}
    repeats=[r for r in rows('final_results_numeric.csv') if r['kind']=='repeat']; assert len(repeats)==60
    for r in repeats:
        o=original[r['id'],r['engine']]; assert hashlib.sha256(o['raw_text'].encode()).hexdigest()==r['raw_sha256'];assert all(o[k+'_value']==r[k+'_value'] for k in P)
    gates=rows('v03_gates.csv'); primary=[r for r in gates if r['condition']=='all_decimal_fade' and r['engine_or_gate']=='unanimous' and r['policy']=='cleanup_arithmetic']
    assert Counter(r['outcome'] for r in primary)=={'wrong':4,'abstain':20}
    assert all(Decimal(r['scale_ratio'])==100 for r in primary if r['outcome']=='wrong')
    real=[r for r in load('final_manifest.json') if r['kind']=='real']; previous=load('excluded.json'); assert len(real)==100 and len({r['pixel_sha256'] for r in real})==100
    assert not {r['source_index'] for r in real}&set(previous['indices']); assert not {r['pixel_sha256'] for r in real}&set(previous['pixel_hashes'])
    reports['repeat']={'raw_hash_equal':60,'all_policy_values_equal':60};reports['primary']={'wrong':4,'eligible':24,'wrong_scale':100};print(json.dumps(reports,indent=2));return reports
if __name__=='__main__':audit()
