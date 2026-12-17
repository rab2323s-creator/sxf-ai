"""SXF MoneyTrace v0.3 — controlled scale-ambiguity experiment.
Run in Colab: %run -i /content/sxf_moneytrace_v03.py
No paid APIs. Reuses CPU readers if present. No automatic package installation.
"""
import csv, hashlib, itertools, json, os, platform, random, re, shutil, subprocess, sys, time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from importlib.metadata import version
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

SCRIPT = Path(__file__).resolve()
ROOT = Path(os.environ.get('SXF_V03_ROOT', '/content/sxf_moneytrace_v03'))
ENGINES = ('Tesseract', 'EasyOCR', 'PaddleOCR')
CONDITIONS = ('clean_decimal', 'total_decimal_fade', 'all_decimal_fade', 'nonfinancial_control', 'clean_integer_scaled')
POLICIES = ('unsafe_cleanup', 'strict_two_decimals', 'flexible_literal', 'strict_arithmetic', 'arithmetic_only', 'candidate_total_arithmetic', 'flexible_arithmetic', 'cleanup_arithmetic', 'joint_candidate_arithmetic')
SEED = 730219
N = 24
CHECKPOINT = 60
FONTS = ('DejaVu Sans', 'DejaVu Serif', 'Liberation Sans', 'DejaVu Sans Mono')
LABELS = (('SUBTOTAL','TAX','TOTAL DUE'), ('NET AMOUNT','SALES TAX','AMOUNT DUE'), ('NET TOTAL','VAT','GRAND TOTAL'), ('ITEM TOTAL','TAX AMOUNT','BALANCE DUE'))
PROTOCOL = {
 'version':'0.3','seed':SEED,'families':N,'conditions':list(CONDITIONS),'engines':list(ENGINES),'planned_ocr_calls':N*len(CONDITIONS)*len(ENGINES),
 'primary_endpoint':'wrong accepted total / all eligible images, unanimous cleanup_arithmetic, all_decimal_fade; also report wrong / accepted and coverage',
 'design':'24 new synthetic invoice families, 4 layout/font groups, 6 per group. Paired decimal originals and legitimate integer amounts exactly 100 times larger; the integer rendering has no decimals. All amounts in USD. Three targeted image interventions and two clean conditions. Each family, not each OCR call, is the resampling unit.',
 'conditions':{'clean_decimal':'unmodified low-value invoice, all monetary fields have two decimals','total_decimal_fade':'90% white blending of the total decimal glyph only','all_decimal_fade':'90% white blending of all three monetary decimal glyphs','nonfinancial_control':'same blend on three nonfinancial reference-code dots','clean_integer_scaled':'unmodified legitimate whole-dollar amounts, exactly 100 times each original amount; no decimal glyphs'},
 'policies':{'unsafe_cleanup':'hypothetical negative-control: strip commas and spaces then parse number','strict_two_decimals':'require exactly two fractional digits on total','flexible_literal':'accept well-formed integer or two-decimal total','strict_arithmetic':'require all three strict values and subtotal+tax=total','arithmetic_only':'sum strictly parsed subtotal and tax regardless of total','candidate_total_arithmetic':'v0.2-style total integer/implied-cents candidates with strict subtotal and tax','flexible_arithmetic':'require all three flexible literals and subtotal+tax=total','cleanup_arithmetic':'apply the same hypothetical comma/space cleanup to all three fields, require subtotal+tax=total','joint_candidate_arithmetic':'enumerate integer and implied-cents interpretations for each decimal-less field; accept only if exactly one distinct total is consistent with subtotal+tax'},
 'gates':'unanimous = three non-abstaining equal values; conservative_two = at least two non-abstaining equal values and no dissent; runtime failure in any engine makes both gates unavailable; score reference only after policy decision',
 'uncertainty':'percentile bootstrap, 2000 resamples of invoice families, separately by condition and overall; wrong among accepted undefined if zero accepted; intervals descriptive, may degenerate for zero events; no population guarantees',
 'limits':'Synthetic stress test, not real-world prevalence or external validation. Four layouts, same arithmetic relation, no thousands separators in generated amounts, no human-legibility study. Whole-dollar pairs intentionally create ambiguity; no independent evidence of monetary scale is provided to policies. No policy is given condition, amount ground truth, font, or layout ID. No training or tuning on these outcomes.'}

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def atomic(p, data):
 p=Path(p); tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8'); os.replace(tmp,p)
def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def fmt(cents): return f'{cents//100}.{cents%100:02d}'

def dataset(root):
 rng=random.Random(SEED); data=[]; fonts={}; (root/'images').mkdir(parents=True,exist_ok=True)
 for i in range(N):
  family=f'M{i+1:03d}'; layout=i%4; fontpath=font_manager.findfont(FONTS[layout],fallback_to_default=False)
  font=ImageFont.truetype(fontpath,(30,32,28,30)[layout]); title=ImageFont.truetype(fontpath,38)
  fonts[str(layout)]={'name':FONTS[layout],'file':Path(fontpath).name,'sha256':sha(fontpath),'size':font.size}
  # Stratified values over three magnitude bands, all with nonzero tax.
  band=(i//4)%3; sub=rng.randrange(*((500,10000),(10000,150000),(150000,1000000))[band]); rate=(5,7,10,19)[i%4]
  tax=(sub*rate+50)//100; total=sub+tax; amounts=[sub,tax,total]
  # The scaled pair is a legitimate whole-dollar invoice.
  for integer in (False,True):
   im=Image.new('RGB',(1180,720),'white'); d=ImageDraw.Draw(im); x=(50,80,65,95)[layout]; vx=(565,610,525,650)[layout]
   d.text((x,30),('COMMERCIAL INVOICE','SALES INVOICE','SERVICE BILL','ACCOUNT STATEMENT')[layout],font=title,fill='black')
   d.line((x,92,1110,92),fill='black',width=2)
   d.text((x,112),f'DOCUMENT ID: {family}',font=font,fill='black')
   boxes={}
   for j,(label,val) in enumerate(zip(('REFERENCE A','REFERENCE B','REFERENCE C'),('R725.80','K418.39','Q962.14'))):
    y=170+j*55; d.text((x,y),label+':',font=font,fill='black'); d.text((vx,y),val,font=font,fill='black')
    prefix=val.split('.')[0]; pos=vx+d.textlength(prefix,font=font); b=d.textbbox((pos,y),'.',font=font); boxes['ref'+str(j)]=tuple(map(int,(b[0],b[1],b[2]+1,b[3]+1)))
   d.line((x,334,1110,334),fill='black',width=2)
   for j,(label,cents) in enumerate(zip(LABELS[layout],amounts)):
    y=360+j*80; val=str(cents) if integer else fmt(cents)
    d.text((x,y),label+':',font=font,fill='black'); d.text((vx,y),val,font=font,fill='black')
    if not integer:
     pos=vx+d.textlength(val.split('.')[0],font=font); b=d.textbbox((pos,y),'.',font=font); boxes['money'+str(j)]=tuple(map(int,(b[0],b[1],b[2]+1,b[3]+1)))
   d.text((x,650),'USD | SYNTHETIC TEST DOCUMENT | NOT FOR PAYMENT',font=font,fill='black')
   conds=('clean_integer_scaled',) if integer else CONDITIONS[:-1]
   for c in conds:
    keys={'total_decimal_fade':['money2'],'all_decimal_fade':['money0','money1','money2'],'nonfinancial_control':['ref0','ref1','ref2']}.get(c,[])
    img=im.copy(); patches=[]
    for key in keys:
     b=boxes[key]; patch=img.crop(b); dark=sum(1 for p in patch.convert('L').getdata() if p<200)
     if dark==0: raise RuntimeError(f'No visible glyph in {family} {key}')
     img.paste(Image.blend(patch,Image.new('RGB',patch.size,'white'),.90),b); patches.append({'field':key,'box':b,'dark_pixels_before':dark})
    rel=f'images/{family}_{c}.png'; img.save(root/rel)
    refs=[str(a) if integer else fmt(a) for a in amounts]
    data.append({'family':family,'layout':layout,'condition':c,'image':rel,'sha256':sha(root/rel),'reference_subtotal':refs[0],'reference_tax':refs[1],'reference_total':refs[2],'patches':patches})
 atomic(root/'dataset.json',data); atomic(root/'fonts.json',fonts); return data

# Parse without access to layout metadata, condition or reference values.
ALL_LABELS=sorted(set(itertools.chain.from_iterable(LABELS)),key=len,reverse=True)
def spans(raw):
 text=' '.join(raw.upper().split()); found={}
 pattern=r'(?<![A-Z])('+'|'.join(map(re.escape,ALL_LABELS))+r')(?![A-Z])\s*:?\s*\$?\s*'
 for hit in re.finditer(pattern,text):
  m=re.match(r'([+-]?[0-9][0-9., ]*)(?![\w.,])',text[hit.end():])
  if m:found.setdefault(hit.group(1),[]).append(m.group(1).strip())
 out=[]
 for idx in range(3):
  vals=[v for label in sorted({ls[idx] for ls in LABELS}) for v in found.get(label,[])]
  out.append(vals[0] if len(vals)==1 else '')
 return out

def normalize(s): return re.sub(r'\s*([,.])\s*',r'\1',s.strip())
def strict(s):
 s=normalize(s);return Decimal(s.replace(',','')) if re.fullmatch(r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{2}',s) else None
def flexible(s):
 s=normalize(s);return Decimal(s.replace(',','')) if re.fullmatch(r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{2})?',s) else None
def unsafe(s):
 s=re.sub(r'[, ]','',s);return Decimal(s) if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',s) else None
def candidates(s):
 v=strict(s)
 if v is not None:return {v}
 if '.' in s:return set()
 d=re.sub(r'[, ]','',s)
 if not re.fullmatch(r'[0-9]+',d):return set()
 v=Decimal(d);return {v,v/100}
def unique(s):return next(iter(s)) if len(s)==1 else None
def add(a,b):return a+b if a is not None and b is not None else None

def decisions(raw):
 ss=spans(raw); a,b,t=map(strict,ss); fa,fb,ft=map(flexible,ss); expected=add(a,b); fsum=add(fa,fb)
 ua,ub,ut=map(unsafe,ss); usum=add(ua,ub)
 ca,cb,ct=map(candidates,ss); solutions=sorted({z for x,y,z in itertools.product(ca,cb,ct) if x+y==z}); match={z for z in ct if z==expected}
 return ss, {'unsafe_cleanup':unsafe(ss[2]),'strict_two_decimals':t,'flexible_literal':ft,'strict_arithmetic':t if t is not None and t==expected else None,'arithmetic_only':expected,'candidate_total_arithmetic':unique(match),'flexible_arithmetic':ft if ft is not None and ft==fsum else None,'cleanup_arithmetic':ut if ut is not None and ut==usum else None,'joint_candidate_arithmetic':unique(solutions)}, [str(v) for v in solutions]

def outcome(v,ref):return 'abstain' if v is None else 'correct' if Decimal(v)==Decimal(ref) else 'wrong'
def selftest():
 def raw(a,b,c):return f'SUBTOTAL: {a}\nTAX: {b}\nTOTAL DUE: {c}'
 _,p,s=decisions(raw('125.50','12.55','138.05')); assert all(v==Decimal('138.05') for v in p.values())
 _,p,s=decisions(raw('12550','1255','13805'));assert p['flexible_arithmetic']==13805 and p['joint_candidate_arithmetic'] is None and set(map(Decimal,s))=={Decimal('138.05'),Decimal('13805')}
 _,p,s=decisions(raw('125.50','12.55','13805'));assert p['candidate_total_arithmetic']==Decimal('138.05') and p['joint_candidate_arithmetic']==Decimal('138.05')
 for labels in LABELS:
  assert spans('\n'.join(f'{l}: {v}' for l,v in zip(labels,['125.50','12.55','138.05'])))==['125.50','12.55','138.05'], labels
 _,p,s=decisions(raw('125 50','1255','138 05'));assert p['cleanup_arithmetic']==13805 and p['joint_candidate_arithmetic'] is None
 assert strict('1,234.56')==Decimal('1234.56') and strict('1234') is None

def recognize(engine,path):
 if engine=='Tesseract':return subprocess.check_output(['tesseract',str(path),'stdout','-l','eng','--psm','6'],text=True,stderr=subprocess.DEVNULL)
 if engine=='EasyOCR':return '\n'.join(reader.readtext(str(path),detail=0))
 return '\n'.join(t for page in ocr.predict(str(path)) for t in page['rec_texts'])

def prepare_readers():
 global reader,ocr
 expected={'easyocr':'1.7.2','paddleocr':'3.8.0','paddlepaddle':'3.2.0'}
 for name,want in expected.items():
  actual=version(name)
  if actual!=want:raise RuntimeError(f'{name} {actual} != required {want}. Do not mix versions.')
 # Reuse the readers from v0.2 when available; otherwise recreate same documented configuration.
 reused={'easyocr':'reader' in globals(),'paddleocr':'ocr' in globals()}
 if not reused['easyocr']:
  import easyocr
  reader=easyocr.Reader(['en'],gpu=False)
 if not reused['paddleocr']:
  from paddleocr import PaddleOCR
  ocr=PaddleOCR(lang='en',device='cpu',enable_mkldnn=False,use_doc_orientation_classify=False,use_doc_unwarping=False,use_textline_orientation=False)
 return reused

def write_csv(path,rows):
 if not rows:return
 keys=list(dict.fromkeys(k for r in rows for k in r))
 with Path(path).open('w',newline='',encoding='utf-8') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

def summarize(data,rows,root):
 byimage=defaultdict(list)
 for r in rows:byimage[r['image']].append(r)
 scores=[]; gates=[]
 for r in rows:
  for p in POLICIES:
   scores.append({'family':r['family'],'condition':r['condition'],'engine_or_gate':r['engine'],'policy':p,'outcome':r[p+'_outcome']})
 for x in data:
  rr=byimage[x['image']]
  for p in POLICIES:
   for gate in ('unanimous','conservative_two'):
    vals=[Decimal(r[p+'_value']) for r in rr if r[p+'_value']!='']; complete=len(rr)==3 and not any(r['runtime_error'] for r in rr)
    agree=complete and len(vals)>=(3 if gate=='unanimous' else 2) and len(set(vals))==1
    v=vals[0] if agree else None; status=outcome(v,x['reference_total']) if complete else 'unavailable'
    row={'family':x['family'],'condition':x['condition'],'image':x['image'],'engine_or_gate':gate,'policy':p,'outcome':status,'accepted_value':str(v) if v is not None else '', 'reference_total':x['reference_total'],'nonabstaining_engines':len(vals),'distinct_values':len(set(vals)), 'absolute_error':str(abs(v-Decimal(x['reference_total']))) if v is not None else '', 'scale_ratio':str(v/Decimal(x['reference_total'])) if v is not None else '', 'all_engine_values':json.dumps({r['engine']:r[p+'_value'] for r in rr})}
    gates.append(row);scores.append(row)
 write_csv(root/'gates.csv',gates)
 groups=defaultdict(list)
 for r in scores:
  for condition in (r['condition'],'ALL'):
   groups[(condition,r['engine_or_gate'],r['policy'])].append(r)
 summary=[]
 for (condition,unit,p),rr in sorted(groups.items()):
  cnt=Counter(r['outcome'] for r in rr); n=len(rr); eligible=cnt['correct']+cnt['wrong']+cnt['abstain']; accepted=cnt['correct']+cnt['wrong']
  summary.append({'condition':condition,'engine_or_gate':unit,'policy':p,'n':n,'eligible':eligible,'correct':cnt['correct'],'wrong':cnt['wrong'],'abstain':cnt['abstain'],'unavailable':n-eligible,'coverage':accepted/eligible if eligible else None,'wrong_per_eligible':cnt['wrong']/eligible if eligible else None,'wrong_among_accepted':cnt['wrong']/accepted if accepted else None})
 write_csv(root/'summary.csv',summary);atomic(root/'summary.json',summary)
 # Family bootstrap for gate metrics; resample the same family IDs across paired conditions.
 ci=[]
 for (condition,unit,p),rr in sorted(groups.items()):
  if unit not in ('unanimous','conservative_two'):continue
  family=defaultdict(Counter)
  for r in rr:family[r['family']][r['outcome']]+=1
  ids=sorted(family); rng=random.Random(SEED+1); samples=[[],[],[]]
  for _ in range(2000):
   cc=Counter()
   for k in rng.choices(ids,k=len(ids)):cc.update(family[k])
   acc=cc['correct']+cc['wrong']; n=acc+cc['abstain']
   for series,v in zip(samples,[cc['wrong']/n if n else None,cc['wrong']/acc if acc else None,acc/n if n else None]):
    if v is not None:series.append(v)
  for metric,s in zip(('wrong_per_eligible','wrong_among_accepted','coverage'),samples):
   s.sort();ci.append({'condition':condition,'engine_or_gate':unit,'policy':p,'metric':metric,'families':len(ids),'valid_bootstrap_samples':len(s),'lower':s[int(.025*(len(s)-1))] if s else None,'upper':s[int(.975*(len(s)-1))] if s else None})
 write_csv(root/'family_bootstrap.csv',ci)
 return summary

def archive(root,final=False):
 target=root.parent/('SXF_MoneyTrace_v03.zip' if final else 'SXF_MoneyTrace_v03_checkpoint.zip')
 temp=target.with_name(target.stem+'_tmp.zip');shutil.make_archive(str(temp.with_suffix('')),'zip',root);os.replace(temp,target);return target

def execute():
 selftest(); ROOT.mkdir(parents=True,exist_ok=True)
 if (ROOT/'COMPLETE.json').exists():
  print('Already complete. Existing results preserved. Archive:',archive(ROOT,True));return
 reused=prepare_readers(); script_sha=sha(SCRIPT)
 env={'python':sys.version,'platform':platform.platform(),'tesseract':subprocess.check_output(['tesseract','--version'],text=True).splitlines()[0], 'versions':{p:version(p) for p in ['easyocr','paddleocr','paddlepaddle','pillow','matplotlib']},'device':'CPU','reader_reused':reused,'expected_paddle_models':'PP-OCRv6_medium_det / PP-OCRv6_medium_rec (same configuration as v0.2; confirm startup logs)','script_sha256':script_sha,'api_fees_usd':0}
 if (ROOT/'dataset.json').exists():
  old=load(ROOT/'environment.json');
  if old['script_sha256']!=script_sha or old['versions']!=env['versions'] or old['tesseract']!=env['tesseract']:raise RuntimeError('Checkpoint environment or script differs; existing results preserved.')
  data=load(ROOT/'dataset.json'); assert all(sha(ROOT/x['image'])==x['sha256'] for x in data)
 else:
  atomic(ROOT/'environment.json',env);atomic(ROOT/'protocol.json',PROTOCOL);shutil.copyfile(SCRIPT,ROOT/'benchmark.py');(ROOT/'pip_freeze.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True));data=dataset(ROOT)
 (ROOT/'calls').mkdir(exist_ok=True)
 jobs=[(e,x) for x in data for e in ENGINES];random.Random(SEED+2).shuffle(jobs)
 rows=[]
 try:
  for i,(e,x) in enumerate(jobs,1):
   cp=ROOT/'calls'/f'{i:04d}.json'
   if cp.exists():
    r=load(cp);assert (r['engine'],r['image'])==(e,x['image']);rows.append(r);continue
   start=time.perf_counter();err=''
   try:raw=recognize(e,ROOT/x['image'])
   except Exception as exc:raw='';err=repr(exc)
   elapsed=time.perf_counter()-start;ss,pol,solutions=decisions(raw)
   r={k:x[k] for k in ('family','condition','image','sha256','reference_subtotal','reference_tax','reference_total')};r.update(engine=e,raw_text=raw,subtotal_span=ss[0],tax_span=ss[1],total_span=ss[2],joint_candidate_totals=json.dumps(solutions),seconds=round(elapsed,6),runtime_error=err)
   for p,v in pol.items():
    r[p+'_value']='' if v is None else str(v);r[p+'_outcome']='unavailable' if err else outcome(v,x['reference_total']);r[p+'_absolute_error']='' if v is None or err else str(abs(v-Decimal(x['reference_total'])));r[p+'_scale_ratio']='' if v is None or err else str(v/Decimal(x['reference_total']))
   atomic(cp,r);rows.append(r)
   print(f'{i}/{len(jobs)} {e} {x["family"]} {x["condition"]} | cleanup+arithmetic={r["cleanup_arithmetic_outcome"]} | joint={r["joint_candidate_arithmetic_outcome"]}',flush=True)
   if i%CHECKPOINT==0:
    write_csv(ROOT/'results.csv',rows); print('CHECKPOINT:',archive(ROOT),flush=True)
 finally:
  write_csv(ROOT/'results.csv',rows)
  if len(rows)<len(jobs):print('PARTIAL CHECKPOINT:',archive(ROOT),flush=True)
 if len(rows)!=len(jobs):return
 summary=summarize(data,rows,ROOT); errors=sum(bool(r['runtime_error']) for r in rows)
 atomic(ROOT/'COMPLETE.json',{'ocr_calls':len(rows),'runtime_errors':errors,'images':len(data),'families':N,'api_fees_usd':0,'primary_endpoint':PROTOCOL['primary_endpoint']})
 out=archive(ROOT,True)
 print('\n=== SXF MONEYTRACE V03 COMPLETE ===')
 for r in summary:
  if r['engine_or_gate']=='unanimous' and r['policy'] in ('flexible_arithmetic','cleanup_arithmetic','joint_candidate_arithmetic') and r['condition']!='ALL':print(r)
 print('OCR calls:',len(rows),'Runtime errors:',errors,'API fees: $0','\nArchive:',out)
 try:
  from google.colab import files
  files.download(str(out))
 except ImportError:pass

if __name__=='__main__':execute()
