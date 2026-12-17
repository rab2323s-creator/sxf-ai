"""SXF MoneyTrace final validation. CPU only, no paid inference.
Colab: unzip bundle to /content/sxf_final_bundle; %run -i .../run_final.py
"""
import csv, hashlib, importlib.util, itertools, json, os, platform, random, re, shutil, subprocess, sys, time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from importlib.metadata import version
from PIL import Image
BASE=Path(__file__).resolve().parent
ROOT=Path('/content/sxf_moneytrace_final')
ENGINES=('Tesseract','EasyOCR','PaddleOCR')
SEED=731217
DATASET='jsdnrs/ICDAR2019-SROIE'
REV='bffe40c26759f3376ec2b3ae9031dbba54cd587c'
POLICIES=('unsafe_cleanup','strict_two_decimals','flexible_literal','strict_arithmetic','arithmetic_only','candidate_total_arithmetic','flexible_arithmetic','cleanup_arithmetic','joint_candidate_arithmetic')
spec=importlib.util.spec_from_file_location('v03',BASE/'v03_original.py'); old=importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
sha=old.sha; atomic=old.atomic; load=old.load; write_csv=old.write_csv
PROTOCOL={'version':'final-1.0','dataset':DATASET,'revision':REV,'split':'test','seed':SEED,'real_documents':100,'repeat_images':20,'planned_calls':360,'primary_real':'unanimous flexible_literal vs joint_candidate_arithmetic, wrong/all eligible, wrong/accepted, coverage; also compare all other policies','real_design':'New document indices from same public SROIE test split, exclude earlier 30 indices and duplicate RGB pixel hashes; original unmodified images. No reference labels, annotated words or boxes used by extraction. Same-dataset holdout, not cross-dataset validation. No tuning on these 100 outcomes. Invalid reference totals are explicitly unscorable, not dropped from manifest.','real_extraction':'OCR geometry only; group tokens by vertical center, join left to right. Exact anchored total/subtotal/tax labels; label tail must consist of a numeric run (spaces retained for parser comparison). Strong total labels take priority over plain TOTAL. Conflicting candidates abstain. No tax assumed zero, no rounding correction, no cash/change inference. Arithmetic policies use extracted subtotal, tax and total where available. Adaptation for real receipts, not identical extractor to v0.3.','repeat_design':'20 existing v0.3 images, 4 per condition, spanning four layouts per condition, fixed random seed; 3 engines, identical original image bytes and recognition configuration, compare raw text and nine decisions. A repeat is not independent new evidence.','gate':'unanimous or conservative_two (at least two agree and no dissent); any engine error makes gate unavailable.','limits':'SROIE supplies total but not structured subtotal/tax references; arithmetic input accuracy not independently validated. Original receipts only; no estimate of real-world scale-error prevalence beyond this sample. Selection before recognition. No API calls to paid inference services.'}

def pixel_hash(im):
 im=im.convert('RGB'); return hashlib.sha256(f'{im.width}x{im.height}:'.encode()+im.tobytes()).hexdigest()

def prep():
 from datasets import load_dataset
 ds=load_dataset(DATASET,revision=REV,split='test')
 if len(ds)!=361:raise RuntimeError(f'Unexpected test split size {len(ds)}')
 exclusion=load(BASE/'excluded.json'); seen=set(exclusion['pixel_hashes']); used=set()
 order=list(range(len(ds))); random.Random(SEED).shuffle(order)
 data=[]; skipped=[]; (ROOT/'images').mkdir(exist_ok=True)
 for i in order:
  if i in exclusion['indices']:continue
  r=ds[i]; im=r['image'].convert('RGB'); h=pixel_hash(im); key=str(r['key'])
  if h in seen or key in used:skipped.append({'index':i,'key':key,'reason':'duplicate'});continue
  seen.add(h);used.add(key)
  path=f'images/real_{i:03d}.png'; im.save(ROOT/path)
  ref=str(r['entities']['total']); norm=old.flexible(ref.strip())
  data.append({'kind':'real','id':f'R{i:03d}','source_index':i,'source_key':key,'image':path,'sha256':sha(ROOT/path),'pixel_sha256':h,'reference_raw':ref,'reference_total':str(norm) if norm is not None else ''})
  if len(data)==100:break
 if len(data)!=100:raise RuntimeError('Insufficient unique documents')
 for x in load(BASE/'repeat_manifest.json'):
  dest=ROOT/x['image']; shutil.copyfile(BASE/x['image'],dest);assert sha(dest)==x['sha256'];data.append(x)
 atomic(ROOT/'selection_skipped.json',skipped);atomic(ROOT/'dataset.json',data);return data

# A token has text and rectangular OCR coordinates. No ground truth is passed in.
def geometry(engine,path):
 tokens=[]
 def emit(text,box):
  if not str(text).strip():return
  x0,y0,x1,y1=map(float,box)
  if x1>x0 and y1>y0:tokens.append({'text':str(text),'box':[x0,y0,x1,y1]})
 def poly(text,p):
  xs=[float(q[0]) for q in p];ys=[float(q[1]) for q in p];emit(text,[min(xs),min(ys),max(xs),max(ys)])
 if engine=='Tesseract':
  tsv=subprocess.check_output(['tesseract',str(path),'stdout','-l','eng','--psm','6','tsv'],text=True,stderr=subprocess.DEVNULL)
  for r in csv.DictReader(tsv.splitlines(),delimiter='\t'):
   if r.get('level')=='5' and r.get('text'):
    x,y,w,h=[int(r[k]) for k in ('left','top','width','height')];emit(r['text'],[x,y,x+w,y+h])
 elif engine=='EasyOCR':
  for p,t,conf in old.reader.readtext(str(path),detail=1):poly(t,p)
 else:
  for page in old.ocr.predict(str(path)):
   for p,t in zip(page['rec_polys'],page['rec_texts']):poly(t,p)
 return tokens

def lines(tokens):
 groups=[]
 for t in sorted(tokens,key=lambda t:((t['box'][1]+t['box'][3])/2,t['box'][0])):
  x,y,X,Y=t['box'];cy=(y+Y)/2;h=Y-y
  candidates=[(abs(cy-g['cy']),g) for g in groups if abs(cy-g['cy'])<=.45*min(h,g['h'])]
  if candidates:
   g=min(candidates,key=lambda x:x[0])[1];g['tokens'].append(t)
  else:groups.append({'cy':cy,'h':h,'tokens':[t]})
 return [' '.join(t['text'] for t in sorted(g['tokens'],key=lambda t:t['box'][0])) for g in sorted(groups,key=lambda g:g['cy'])]

LABELS={'total_strong':r'GRAND\s+TOTAL|TOTAL\s+(?:AMT\s+|AMOUNT\s+)?PAYABLE|TOTAL\s+DUE|AMOUNT\s+DUE|BALANCE\s+DUE|NET\s+PAYABLE|TOTAL\s+AMOUNT|TOTAL\s+AMT|AMOUNT\s+PAYABLE|NET\s+TOTAL','total_plain':r'TOTAL','subtotal':r'SUB\s*TOTAL|NET\s+AMOUNT|TOTAL\s+BEFORE\s+(?:GST|TAX|VAT)','tax':r'SALES\s+TAX|TAX\s+AMOUNT|GST\s+AMOUNT|VAT\s+AMOUNT|TAX|GST|VAT'}
def extract(rows):
 found=defaultdict(list)
 for text in rows:
  s=' '.join(text.upper().split())
  for role,pattern in LABELS.items():
   m=re.fullmatch(r'(?:'+pattern+r')\s*[:=]?\s*(?:RM\s*|MYR\s*|\$\s*)?([0-9][0-9., ]*)\s*(?:RM|MYR)?',s)
   if m:found[role].append(m[1].strip());break
 def pick(k):
  vals=set(found[k]);return next(iter(vals)) if len(vals)==1 else ''
 total=pick('total_strong') if found['total_strong'] else pick('total_plain')
 return [pick('subtotal'),pick('tax'),total],dict(found)

def policy(ss):
 a,b,t=map(old.strict,ss); fa,fb,ft=map(old.flexible,ss); ua,ub,ut=map(old.unsafe,ss)
 expected=old.add(a,b);fs=old.add(fa,fb);us=old.add(ua,ub)
 ca,cb,ct=map(old.candidates,ss); sols={z for x,y,z in itertools.product(ca,cb,ct) if x+y==z}
 return {'unsafe_cleanup':ut,'strict_two_decimals':t,'flexible_literal':ft,'strict_arithmetic':t if t is not None and t==expected else None,'arithmetic_only':expected,'candidate_total_arithmetic':old.unique({z for z in ct if z==expected}),'flexible_arithmetic':ft if ft is not None and ft==fs else None,'cleanup_arithmetic':ut if ut is not None and ut==us else None,'joint_candidate_arithmetic':old.unique(sols)}

def selftest():
 old.selftest()
 ss,_=extract(['SUB TOTAL: 125.50','GST 12.55','GRAND TOTAL RM 13805','CASH 200.00']);p=policy(ss);assert p['joint_candidate_arithmetic']==Decimal('138.05') and p['cleanup_arithmetic'] is None
 ss,_=extract(['SUBTOTAL 12550','TAX 1255','TOTAL 13805']);p=policy(ss);assert p['joint_candidate_arithmetic'] is None and p['cleanup_arithmetic']==13805
 assert extract(['TOTAL 12.50','TOTAL 14.50'])[0][2]==''
 assert extract(['TOTAL ITEMS 4','TOTAL 12.50','GRAND TOTAL 14.50'])[0][2]=='14.50'
 assert lines([{'text':'TOTAL','box':[0,0,50,12]},{'text':'12.50','box':[70,1,100,13]}])==['TOTAL 12.50']

def out(v,ref,err=False):return 'unavailable' if err else 'unscorable' if ref=='' else old.outcome(v,ref)
def summarize(data,rows):
 groups=defaultdict(list); byid=defaultdict(list); gates=[]; repeat=[]; baseline=load(BASE/'repeat_baseline.json')
 for r in rows:
  byid[r['id']].append(r)
  if r['kind']=='repeat':
   b=baseline[r['id']+'|'+r['engine']];repeat.append({'id':r['id'],'engine':r['engine'],'condition':r['condition'],'runtime_error':r['runtime_error'],'raw_equal':not r['runtime_error'] and r['raw_text']==b['raw_text'],'all_policy_values_equal':not r['runtime_error'] and all(r[p+'_value']==b[p+'_value'] for p in POLICIES),'different_policies':json.dumps([p for p in POLICIES if r[p+'_value']!=b[p+'_value']])})
  else:
   for p in POLICIES:groups[(r['engine'],p)].append(r[p+'_outcome'])
 for x in data:
  rr=byid[x['id']]
  if x['kind']!='real':continue
  for p in POLICIES:
   for gate,n in [('unanimous',3),('conservative_two',2)]:
    vals=[Decimal(r[p+'_value']) for r in rr if r[p+'_value']!=''];err=len(rr)!=3 or any(r['runtime_error'] for r in rr);v=vals[0] if not err and len(vals)>=n and len(set(vals))==1 else None
    status=out(v,x['reference_total'],err);groups[(gate,p)].append(status);gates.append({'id':x['id'],'gate':gate,'policy':p,'value':str(v) if v is not None else '', 'reference_total':x['reference_total'],'outcome':status,'engine_values':json.dumps({r['engine']:r[p+'_value'] for r in rr})})
 summary=[]
 for (unit,p),v in sorted(groups.items()):
  c=Counter(v);eligible=c['correct']+c['wrong']+c['abstain'];accepted=c['correct']+c['wrong'];summary.append({'unit':unit,'policy':p,'n':len(v),'eligible':eligible,'correct':c['correct'],'wrong':c['wrong'],'abstain':c['abstain'],'unavailable':c['unavailable'],'unscorable':c['unscorable'],'coverage':accepted/eligible if eligible else None,'wrong_per_eligible':c['wrong']/eligible if eligible else None,'wrong_among_accepted':c['wrong']/accepted if accepted else None})
 write_csv(ROOT/'gates.csv',gates);write_csv(ROOT/'summary.csv',summary);write_csv(ROOT/'repeat_comparison.csv',repeat);atomic(ROOT/'summary.json',summary)
 return summary,repeat

def archive(final=False):
 path=ROOT.parent/('SXF_MoneyTrace_Final.zip' if final else 'SXF_MoneyTrace_Final_checkpoint.zip');tmp=path.with_name(path.stem+'_tmp.zip');shutil.make_archive(str(tmp.with_suffix('')),'zip',ROOT);os.replace(tmp,path);return path

def main():
 selftest();ROOT.mkdir(exist_ok=True);(ROOT/'calls').mkdir(exist_ok=True)
 if (ROOT/'COMPLETE.json').exists():print('Already complete:',archive(True));return
 # Reuse existing CPU objects if present in IPython; otherwise load same configuration.
 for name in ('reader','ocr'):
  if name in globals():setattr(old,name,globals()[name])
 env={'versions':{p:version(p) for p in ('easyocr','paddleocr','paddlepaddle','datasets','pillow')},'tesseract':subprocess.check_output(['tesseract','--version'],text=True).splitlines()[0],'python':sys.version,'platform':platform.platform(),'script_sha256':sha(__file__),'original_script_sha256':sha(BASE/'v03_original.py'),'device':'CPU','api_fees_usd':0,'v03_environment':load(BASE/'v03_environment.json')}
 if (ROOT/'environment.json').exists():
  before=load(ROOT/'environment.json');assert before==env,'Environment changed; checkpoint preserved.'
 else:
  atomic(ROOT/'environment.json',env);atomic(ROOT/'protocol.json',PROTOCOL);shutil.copyfile(__file__,ROOT/'run_final.py');shutil.copyfile(BASE/'v03_original.py',ROOT/'v03_original.py');shutil.copyfile(BASE/'repeat_baseline.json',ROOT/'repeat_baseline.json');shutil.copyfile(BASE/'excluded.json',ROOT/'excluded.json');shutil.copyfile(BASE/'repeat_manifest.json',ROOT/'repeat_manifest.json');shutil.copyfile(BASE/'v03_environment.json',ROOT/'v03_environment.json');(ROOT/'pip_freeze.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True))
 if env['tesseract']!=env['v03_environment']['tesseract']:print('WARNING: Tesseract version differs from v0.3; repeats are cross-version.',flush=True)
 old.prepare_readers();data=load(ROOT/'dataset.json') if (ROOT/'dataset.json').exists() else prep();assert len(data)==120 and all(sha(ROOT/x['image'])==x['sha256'] for x in data)
 jobs=[(e,x) for x in data for e in ENGINES];random.Random(SEED+1).shuffle(jobs);rows=[]
 try:
  for i,(e,x) in enumerate(jobs,1):
   cp=ROOT/'calls'/f'{i:04d}.json'
   if cp.exists():
    r=load(cp);assert (r['id'],r['engine'])==(x['id'],e);rows.append(r);continue
   start=time.perf_counter();err='';tokens=[];raw='';found={};ss=['','',''];p={k:None for k in POLICIES}
   try:
    if x['kind']=='repeat':raw=old.recognize(e,ROOT/x['image']);ss,p,_=old.decisions(raw)
    else:
     tokens=geometry(e,ROOT/x['image']);rr=lines(tokens);raw='\n'.join(rr);ss,found=extract(rr);p=policy(ss)
   except Exception as exc:err=repr(exc)
   r=dict(x,engine=e,raw_text=raw,ocr_tokens=json.dumps(tokens,ensure_ascii=False),label_candidates=json.dumps(found),subtotal_span=ss[0],tax_span=ss[1],total_span=ss[2],runtime_error=err,seconds=round(time.perf_counter()-start,6))
   for k,v in p.items():r[k+'_value']='' if v is None or err else str(v);r[k+'_outcome']=out(v,x['reference_total'],bool(err))
   atomic(cp,r);rows.append(r);print(f'{i}/360 {e} {x["id"]} {x["kind"]} | literal={r["flexible_literal_outcome"]} | joint={r["joint_candidate_arithmetic_outcome"]}',flush=True)
   if i%60==0:write_csv(ROOT/'results.csv',rows);print('CHECKPOINT:',archive(),flush=True)
 finally:
  write_csv(ROOT/'results.csv',rows)
  if len(rows)<360:print('PARTIAL:',archive(),flush=True)
 if len(rows)!=360:return
 summary,repeat=summarize(data,rows);atomic(ROOT/'COMPLETE.json',{'ocr_calls':len(rows),'real_calls':300,'repeat_calls':60,'runtime_errors':sum(bool(r['runtime_error']) for r in rows),'real_unscorable_documents':sum(x['kind']=='real' and x['reference_total']=='' for x in data),'repeat_raw_equal':sum(r['raw_equal'] for r in repeat),'repeat_all_policy_values_equal':sum(r['all_policy_values_equal'] for r in repeat),'api_fees_usd':0});path=archive(True)
 print('=== SXF MONEYTRACE FINAL COMPLETE ===');print(load(ROOT/'COMPLETE.json'));print(path)
 try:
  from google.colab import files
  files.download(str(path))
 except ImportError:pass
if __name__=='__main__':main()
