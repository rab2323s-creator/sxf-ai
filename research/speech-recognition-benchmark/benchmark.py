#!/usr/bin/env python3
"""SXF / AI original ASR study v2. Public CPU, no paid API. See README."""
import argparse,csv,hashlib,io,json,os,platform,random,re,resource,statistics,subprocess,tarfile,time
from pathlib import Path
from datetime import datetime,timezone

MODELS={
"whisper-tiny-en":("Systran/faster-whisper-tiny.en","ct2"),
"whisper-base-en":("Systran/faster-whisper-base.en","ct2"),
"whisper-small-en":("Systran/faster-whisper-small.en","ct2"),
"distil-small-en":("Systran/faster-distil-whisper-small.en","ct2"),
"parakeet-v2":("csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8","parakeet"),
"moonshine-base":("csukuangfj/sherpa-onnx-moonshine-base-en-int8","moonshine")}
CONDS=("clean","noise_10db","noise_0db","telephone_band")
REPS=3
def sha(x): return hashlib.sha256(x).hexdigest()
def norm(s): return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*",s.casefold().replace("’","'"))
def align(a,b):
    # Unit-cost Levenshtein, deterministic tie break substitution then deletion then insertion.
    prev=[(j,0,0,j) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        curr=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            if x==y: curr.append(prev[j-1]);continue
            u=prev[j-1];v=prev[j];w=curr[j-1]
            curr.append(min([(u[0]+1,u[1]+1,u[2],u[3]),(v[0]+1,v[1],v[2]+1,v[3]),(w[0]+1,w[1],w[2],w[3]+1)],key=lambda z:z[0]))
        prev=curr
    return prev[-1]
def write_csv(p,rows):
    with p.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def read_csv(p):
    with p.open(encoding="utf-8",newline="") as f:return list(csv.DictReader(f))
def js(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+"\n")
def selftest():
    assert align(["a","b"],["a","c"])==(1,1,0,0)
    assert align([],["a"])==(1,0,0,1)
    assert align(["a"],[])==(1,0,1,0)
    assert norm("Don't STOP!") == ["don't","stop"]

def prepare(archives,out):
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter,sosfilt,resample_poly
    out.mkdir(parents=True,exist_ok=True);(out/"audio").mkdir(exist_ok=True)
    records=[];source_meta=[];seen=set()
    for subset,archive in zip(("test-clean","test-other"),archives):
        # Archive digest recorded; download job checks official MD5.
        with archive.open("rb") as f: archive_sha=hashlib.file_digest(f,"sha256").hexdigest()
        source_meta.append(dict(subset=subset,sha256=archive_sha,url="https://www.openslr.org/resources/12/"+subset+".tar.gz"))
        with tarfile.open(archive,"r:gz") as t:
            members={m.name:m for m in t.getmembers() if m.isfile()}
            refs={}
            for n in sorted(members):
                if n.endswith(".trans.txt"):
                    for line in t.extractfile(members[n]).read().decode().splitlines():
                        k,v=line.split(" ",1);refs[k]=v
            groups={}
            for n in members:
                if n.endswith(".flac") and "/"+subset+"/" in n:
                    k=Path(n).stem;sp=k.split("-")[0]
                    if k in refs and sp not in seen and 8<=len(norm(refs[k]))<=40:
                        groups.setdefault(sp,[]).append((k,n))
            selected=0
            for sp in sorted(groups,key=lambda s:sha(("SXF-v2-speaker:"+s).encode())):
                for k,n in sorted(groups[sp],key=lambda q:sha(("SXF-v2-utterance:"+q[0]).encode())):
                    raw=t.extractfile(members[n]).read()
                    x,sr=sf.read(io.BytesIO(raw),dtype="float32")
                    if sr!=16000 or x.ndim!=1 or not 4<=len(x)/sr<=15:continue
                    seen.add(sp);selected+=1
                    rng=np.random.default_rng(int(sha(k.encode())[:8],16))
                    white=rng.standard_normal(len(x))
                    power=np.mean(x.astype("float64")**2)
                    def noise(snr):
                        y=x+white*np.sqrt(power/(10**(snr/10)*np.mean(white**2)))
                        return y*min(1.0,.98/max(np.max(np.abs(y)),1e-9))
                    band=sosfilt(butter(4,[300,3400],btype="bandpass",fs=16000,output="sos"),x)
                    band=resample_poly(resample_poly(band,1,2),2,1)[:len(x)]
                    band*=min(1.0,.98/max(np.max(np.abs(band)),1e-9))
                    for cond,y in zip(CONDS,(x,noise(10),noise(0),band)):
                        case=k+"__"+cond;file="audio/"+case+".wav"
                        sf.write(out/file,y,16000,subtype="PCM_16")
                        records.append(dict(case_id=case,source_id=k,speaker_id=sp,subset=subset,condition=cond,reference=refs[k],duration_s=round(len(y)/16000,6),audio_file=file,audio_sha256=sha((out/file).read_bytes()),source_flac_sha256=sha(raw),source_member=n))
                    break
                if selected==20:break
            assert selected==20,(subset,selected)
    assert len(records)==160 and len(seen)==40
    write_csv(out/"manifest.csv",records)
    js(out/"dataset.json",dict(source=source_meta,license="CC BY 4.0",source_count=40,variants=160,selection_seed="SXF-v2-speaker / SXF-v2-utterance",conditions=list(CONDS),attribution="LibriSpeech: Vassil Panayotov, Guoguo Chen, Daniel Povey, Sanjeev Khudanpur. https://www.openslr.org/12/ . https://creativecommons.org/licenses/by/4.0/ . Derivatives by SXF / AI."))
    print("SXF corpus: 40 distinct readers, 160 variants",flush=True)

def setup_model(key):
    from huggingface_hub import HfApi,snapshot_download
    repo,engine=MODELS[key]
    info=HfApi().model_info(repo);rev=info.sha
    assert rev
    patterns=["*.onnx","*.txt","*.json","*.bin","LICENSE*","README.md"]
    local=Path(snapshot_download(repo,revision=rev,allow_patterns=patterns))
    # Record hashes for every runtime model file; network acquisition excluded from load time.
    filehashes={}
    for p in sorted(local.iterdir()):
        if p.is_file():
            with p.open("rb") as f:filehashes[p.name]=hashlib.file_digest(f,"sha256").hexdigest()
    begin=time.perf_counter()
    if engine=="ct2":
        from faster_whisper import WhisperModel
        model=WhisperModel(str(local),device="cpu",compute_type="int8",cpu_threads=4,num_workers=1)
        def decode(x):
            segments,_=model.transcribe(x,language="en",task="transcribe",beam_size=5,temperature=0,condition_on_previous_text=False,vad_filter=False,word_timestamps=False)
            return " ".join(s.text.strip() for s in segments).strip()
        cfg=dict(runtime="faster-whisper",precision="INT8 CPU",beam_size=5,temperature=0,language="en",vad=False)
    else:
        import sherpa_onnx
        if engine=="parakeet":
            model=sherpa_onnx.OfflineRecognizer.from_transducer(encoder=str(local/"encoder.int8.onnx"),decoder=str(local/"decoder.int8.onnx"),joiner=str(local/"joiner.int8.onnx"),tokens=str(local/"tokens.txt"),num_threads=4,provider="cpu",model_type="nemo_transducer",decoding_method="greedy_search")
        else:
            model=sherpa_onnx.OfflineRecognizer.from_moonshine(preprocessor=str(local/"preprocess.onnx"),encoder=str(local/"encode.int8.onnx"),uncached_decoder=str(local/"uncached_decode.int8.onnx"),cached_decoder=str(local/"cached_decode.int8.onnx"),tokens=str(local/"tokens.txt"),num_threads=4,provider="cpu")
        def decode(x):
            stream=model.create_stream();stream.accept_waveform(16000,x);model.decode_stream(stream);return stream.result.text
        cfg=dict(runtime="sherpa-onnx",precision="published INT8 ONNX package",decoding="runtime native")
    return decode,dict(repo=repo,revision=rev,model_file_sha256=filehashes,load_seconds=round(time.perf_counter()-begin,6),configuration=cfg)

def run(key,dataset,out):
    import soundfile as sf
    import importlib.metadata as md
    out.mkdir(parents=True,exist_ok=True)
    manifest=read_csv(dataset/"manifest.csv");assert len(manifest)==160
    audio={}
    for m in manifest:
        p=dataset/m["audio_file"];assert sha(p.read_bytes())==m["audio_sha256"]
        x,sr=sf.read(p,dtype="float32");assert sr==16000 and x.ndim==1;audio[m["case_id"]]=x
    decode,meta=setup_model(key)
    # First-run initialization separated from timed warm inference.
    decode(audio[manifest[0]["case_id"]])
    rows=[]
    for rep in range(1,REPS+1):
        order=list(manifest);random.Random(20261207+rep).shuffle(order)
        for m in order:
            x=audio[m["case_id"]];start=time.perf_counter();cpu=time.process_time()
            status="ok";error=""
            try:hyp=decode(x)
            except Exception as e:status="failed";hyp="";error=type(e).__name__+": "+str(e)[:250]
            wall=time.perf_counter()-start;cpu=time.process_time()-cpu
            ref=norm(m["reference"]);pred=norm(hyp);d,s,dels,ins=align(ref,pred)
            rc=list(" ".join(ref));hc=list(" ".join(pred))
            row=dict(model=key,repeat=rep,case_id=m["case_id"],source_id=m["source_id"],subset=m["subset"],condition=m["condition"],reference=m["reference"],hypothesis=hyp,status=status,error=error,words=len(ref),edits=d,substitutions=s,deletions=dels,insertions=ins,chars=len(rc),char_edits=align(rc,hc)[0],duration_s=m["duration_s"],wall_s=round(wall,6),cpu_s=round(cpu,6),rtf=round(wall/float(m["duration_s"]),6),peak_process_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,3))
            if status!="ok":
                for field in ("edits","substitutions","deletions","insertions","char_edits"):row[field]=""
            rows.append(row)
        write_csv(out/"trials.csv",rows)
        print(key,"repeat",rep,"complete",len(rows),"trials",flush=True)
    cpu_name=next((x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),"unknown")
    meta.update(dict(model=key,run_id=os.getenv("GITHUB_RUN_ID"),git_sha=os.getenv("GITHUB_SHA"),utc=datetime.now(timezone.utc).isoformat(),cpu_model=cpu_name,cpu_threads=4,platform=platform.platform(),python=platform.python_version(),peak_process_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,3),manifest_sha256=sha((dataset/"manifest.csv").read_bytes()),packages={p:md.version(p) for p in (("faster-whisper","ctranslate2") if MODELS[key][1]=="ct2" else ("sherpa-onnx",))+("numpy","soundfile","huggingface-hub","scipy")}))
    js(out/"metadata.json",meta)
    (out/"pip-freeze.txt").write_text(subprocess.check_output([os.sys.executable,"-m","pip","freeze"],text=True))
    assert len(rows)==480 and len({(r["case_id"],r["repeat"]) for r in rows})==480
    if any(r["status"]!="ok" for r in rows):raise RuntimeError("Failed inference; no complete result")

def aggregate(dataset,inputs,out):
    import numpy as np
    out.mkdir(parents=True,exist_ok=True)
    manifest=read_csv(dataset/"manifest.csv");cases={m["case_id"]:m for m in manifest}
    assert len(cases)==160
    expected={(c,str(r)) for c in cases for r in range(1,4)}
    allrows=[];metadata={};summaries=[];firsts={}
    for key in MODELS:
        folder=inputs/("sxf-v2-"+key)
        rows=read_csv(folder/"trials.csv");meta=json.loads((folder/"metadata.json").read_text())
        assert len(rows)==480 and {(r["case_id"],r["repeat"]) for r in rows}==expected
        assert all(r["status"]=="ok" and r["model"]==key for r in rows)
        assert meta["manifest_sha256"]==sha((dataset/"manifest.csv").read_bytes())
        for r in rows:
            m=cases[r["case_id"]];assert r["reference"]==m["reference"] and r["source_id"]==m["source_id"] and r["condition"]==m["condition"]
            ref=norm(r["reference"]);hyp=norm(r["hypothesis"])
            assert tuple(int(r[k]) for k in ("edits","substitutions","deletions","insertions"))==align(ref,hyp)
            assert int(r["words"])==len(ref)
        allrows+=rows;metadata[key]=meta;firsts[key]=[r for r in rows if r["repeat"]=="1"]
        for condition in ("all",*CONDS):
            sub=[r for r in rows if condition=="all" or r["condition"]==condition]
            first=[r for r in sub if r["repeat"]=="1"]
            # Cluster bootstrap within source subset, retaining paired conditions.
            groups={}
            for r in first:
                a=groups.setdefault((r["subset"],r["source_id"]),[0,0]);a[0]+=int(r["edits"]);a[1]+=int(r["words"])
            rng=np.random.default_rng(20261207)
            totals=np.zeros((10000,2),dtype=np.int64)
            for subset in ("test-clean","test-other"):
                g=np.array([v for k,v in sorted(groups.items()) if k[0]==subset]);idx=rng.integers(0,len(g),(10000,len(g)));totals+=g[idx].sum(axis=1)
            boot=100*totals[:,0]/totals[:,1];lo,hi=np.percentile(boot,[2.5,97.5])
            words=sum(int(r["words"]) for r in first);edits=sum(int(r["edits"]) for r in first)
            summaries.append(dict(model=key,condition=condition,source_clusters=len(groups),variants=len(first),trials=len(sub),words=words,edits=edits,wer_pct=round(100*edits/words,4),wer_ci95_low=round(float(lo),4),wer_ci95_high=round(float(hi),4),cer_pct=round(100*sum(int(r["char_edits"]) for r in first)/sum(int(r["chars"]) for r in first),4),substitutions=sum(int(r["substitutions"]) for r in first),deletions=sum(int(r["deletions"]) for r in first),insertions=sum(int(r["insertions"]) for r in first),median_rtf=round(statistics.median(float(r["rtf"]) for r in sub),6),p95_rtf=round(float(np.percentile([float(r["rtf"]) for r in sub],95)),6),cpu_seconds_per_audio_hour=round(3600*sum(float(r["cpu_s"]) for r in sub)/sum(float(r["duration_s"]) for r in sub),3),peak_process_rss_mib=meta["peak_process_rss_mib"],load_s=meta["load_seconds"],cpu_model=meta["cpu_model"]))
    assert len(allrows)==2880
    write_csv(out/"summary.csv",summaries);write_csv(out/"trials.csv",allrows);js(out/"metadata.json",metadata)
    # Paired differences versus Whisper Small: same resampled source clusters, stratified.
    baseline="whisper-small-en";diff=[]
    def cluster(rs):
        d={}
        for r in rs:
            a=d.setdefault((r["subset"],r["source_id"]),[0,0]);a[0]+=int(r["edits"]);a[1]+=int(r["words"])
        return d
    for key in MODELS:
        if key==baseline:continue
        for cond in ("all",*CONDS):
            x=cluster([r for r in firsts[key] if cond=="all" or r["condition"]==cond])
            y=cluster([r for r in firsts[baseline] if cond=="all" or r["condition"]==cond])
            assert x.keys()==y.keys()
            rng=np.random.default_rng(20261207);t=np.zeros((10000,3),dtype=np.int64);actual=[]
            for subset in ("test-clean","test-other"):
                a=np.array([[x[k][0],y[k][0],x[k][1]] for k in sorted(x) if k[0]==subset])
                actual.extend(a.tolist());t+=a[rng.integers(0,len(a),(10000,len(a)))].sum(axis=1)
            q=np.array(actual).sum(axis=0);lo,hi=np.percentile(100*(t[:,0]-t[:,1])/t[:,2],[2.5,97.5])
            diff.append(dict(model=key,baseline=baseline,condition=cond,delta_wer_pp=round(100*(q[0]-q[1])/q[2],4),ci95_low=round(float(lo),4),ci95_high=round(float(hi),4)))
    write_csv(out/"paired_differences.csv",diff)
    # Accuracy and efficiency are configuration comparisons, not model architecture isolation.
    overall=[s for s in summaries if s["condition"]=="all"]
    front=[r["model"] for r in overall if not any(z["wer_pct"]<=r["wer_pct"] and z["median_rtf"]<=r["median_rtf"] and (z["wer_pct"]<r["wer_pct"] or z["median_rtf"]<r["median_rtf"]) for z in overall)]
    js(out/"analysis.json",dict(accuracy_best=min(overall,key=lambda x:x["wer_pct"])["model"],cpu_rtf_lowest=min(overall,key=lambda x:x["median_rtf"])["model"],descriptive_pareto_front=front,cpu_models=sorted({m["cpu_model"] for m in metadata.values()}),limitations=["Separate runners; hardware and shared-load variation may confound speed comparisons.","Model runtimes and decoding settings differ; whole-configuration comparison.","40 readers; read speech and synthetic perturbations; possible training overlap.","Bootstrap clusters are source readers; unadjusted exploratory intervals, not a population-wide ranking.","No commercial endpoints, no live latency."]))
    js(out/"validation.json",dict(status="complete",sources=40,variants=160,models=6,trials=2880,failures=0))
    print(json.dumps(overall,indent=2),flush=True)

if __name__=="__main__":
    selftest()
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("prepare");a.add_argument("clean",type=Path);a.add_argument("other",type=Path);a.add_argument("out",type=Path)
    a=sub.add_parser("run");a.add_argument("model",choices=MODELS);a.add_argument("dataset",type=Path);a.add_argument("out",type=Path)
    a=sub.add_parser("aggregate");a.add_argument("dataset",type=Path);a.add_argument("inputs",type=Path);a.add_argument("out",type=Path)
    sub.add_parser("selftest");a=p.parse_args()
    if a.cmd=="prepare":prepare((a.clean,a.other),a.out)
    elif a.cmd=="run":run(a.model,a.dataset,a.out)
    elif a.cmd=="aggregate":aggregate(a.dataset,a.inputs,a.out)
