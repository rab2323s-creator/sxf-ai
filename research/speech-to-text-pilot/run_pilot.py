#!/usr/bin/env python3
"""SXF paired audio robustness pilot. No paid endpoints or API credentials."""
import argparse, csv, hashlib, io, json, os, platform, re, statistics, subprocess, tarfile, time
from pathlib import Path
from datetime import datetime, timezone

MODELS = ("tiny.en", "base.en", "small.en")
CONDITIONS = ("clean", "white_noise_10db", "telephone_band_simulation")
MD5 = "32fa31d27d2e1cad72775fee3f4849a9"
SOURCE = "https://www.openslr.org/resources/12/test-clean.tar.gz"
REPEATS = 3

def digest(data):
    return hashlib.sha256(data).hexdigest()

def norm(text):
    # Frozen policy: casefold, normalize curly apostrophes, preserve internal apostrophes.
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", text.casefold().replace("’","'"))

def edit_distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):
            curr.append(min(prev[j]+1,curr[j-1]+1,prev[j-1]+(x!=y)))
        prev=curr
    return prev[-1]

def selftest():
    assert norm("Don't, STOP!") == ["don't","stop"]
    assert edit_distance(["a","b"],["a","c"])==1
    assert edit_distance([],["a"])==1
    assert edit_distance(["a"],[])==1

def csvwrite(path, rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def write_json(path, obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

def prepare(archive,out):
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter,sosfilt,resample_poly
    md5=hashlib.md5()
    sha=hashlib.sha256()
    with archive.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            md5.update(chunk); sha.update(chunk)
    if md5.hexdigest()!=MD5:
        raise RuntimeError("LibriSpeech archive checksum mismatch")
    clips=[]
    (out/"audio").mkdir(exist_ok=True)
    with tarfile.open(archive,"r:gz") as tar:
        members={m.name:m for m in tar.getmembers() if m.isfile()}
        transcripts={}
        for name in sorted(members):
            if name.endswith(".trans.txt"):
                for line in tar.extractfile(members[name]).read().decode().splitlines():
                    key,txt=line.split(" ",1)
                    transcripts[key]=txt
        groups={}
        for name,m in members.items():
            if name.endswith(".flac") and "/test-clean/" in name:
                key=Path(name).stem
                if key in transcripts and 8<=len(norm(transcripts[key]))<=40:
                    groups.setdefault(key.split("-")[0],[]).append((key,name))
        selected=[]
        # Hash ordering fixed before inference; select eight different readers.
        for speaker in sorted(groups,key=lambda s:digest(("SXF-pilot-v1:"+s).encode())):
            for key,name in sorted(groups[speaker],key=lambda q:digest(("SXF-pilot-v1:"+q[0]).encode())):
                raw=tar.extractfile(members[name]).read()
                x,sr=sf.read(io.BytesIO(raw),dtype="float32")
                if sr==16000 and x.ndim==1 and 4<=len(x)/sr<=15:
                    selected.append((key,name,x,digest(raw),speaker)); break
            if len(selected)==8: break
        assert len(selected)==8
        for key,name,x,source_sha,speaker in selected:
            rng=np.random.default_rng(int(digest(key.encode())[:8],16))
            noise=rng.standard_normal(len(x))
            noise*=np.sqrt(np.mean(x.astype("float64")**2)/(10*np.mean(noise**2)))
            noisy=x+noise
            # Common gain preserves the signal-to-noise ratio and avoids clipping.
            noisy=noisy*min(1.0,0.98/max(np.max(np.abs(noisy)),1e-9))
            band=sosfilt(butter(4,[300,3400],btype="bandpass",fs=16000,output="sos"),x)
            band=resample_poly(resample_poly(band,1,2),2,1)[:len(x)]
            band=band*min(1.0,0.98/max(np.max(np.abs(band)),1e-9))
            for condition,signal in zip(CONDITIONS,(x,noisy,band)):
                case=key+"__"+condition
                path=out/"audio"/(case+".wav")
                sf.write(path,signal,16000,subtype="PCM_16")
                clips.append(dict(case_id=case,source_id=key,speaker_id=speaker,condition=condition,reference=transcripts[key],duration_s=round(len(signal)/16000,6),audio_sha256=digest(path.read_bytes()),source_flac_sha256=source_sha,source_member=name,audio_file="audio/"+path.name))
    assert len(clips)==24
    csvwrite(out/"manifest.csv",clips)
    return clips,sha.hexdigest()

def run(archive,out):
    from faster_whisper import WhisperModel
    from huggingface_hub import HfApi,snapshot_download
    import importlib.metadata as md
    out.mkdir(parents=True,exist_ok=True)
    clips,archive_sha=prepare(archive,out)
    api=HfApi()
    revisions={}
    rows=[]
    threads=min(4,os.cpu_count() or 1)
    for name in MODELS:
        repo="Systran/faster-whisper-"+name
        revision=api.model_info(repo).sha
        if not revision: raise RuntimeError("Model revision missing")
        revisions[name]=dict(repo=repo,revision=revision)
        local=snapshot_download(repo,revision=revision,allow_patterns=["*.json","*.bin","*.txt"])
        model=WhisperModel(local,device="cpu",compute_type="int8",cpu_threads=threads,num_workers=1)
        def transcribe(clip):
            segments,_=model.transcribe(str(out/clip["audio_file"]),language="en",task="transcribe",beam_size=5,temperature=0,condition_on_previous_text=False,vad_filter=False,word_timestamps=False)
            return " ".join(s.text.strip() for s in segments).strip()
        # Untimed warm-up, one identical clip for each model.
        transcribe(clips[0])
        for repeat in range(1,REPEATS+1):
            for clip in clips:
                start=time.perf_counter()
                status="ok"; error=""
                try:
                    hypothesis=transcribe(clip)
                except Exception as exc:
                    status="failed"; hypothesis=""; error=type(exc).__name__+": "+str(exc)[:300]
                elapsed=time.perf_counter()-start
                r=norm(clip["reference"]); h=norm(hypothesis)
                rc=list(" ".join(r)); hc=list(" ".join(h))
                rows.append(dict(model=name,revision=revision,repeat=repeat,case_id=clip["case_id"],source_id=clip["source_id"],condition=clip["condition"],reference=clip["reference"],hypothesis=hypothesis,reference_words=len(r),word_edits=edit_distance(r,h) if status=="ok" else "",reference_chars=len(rc),char_edits=edit_distance(rc,hc) if status=="ok" else "",duration_s=clip["duration_s"],inference_s=round(elapsed,6),rtf=round(elapsed/clip["duration_s"],6),status=status,error=error))
            print(name,"repeat",repeat,"completed",flush=True)
        del model
    csvwrite(out/"trials.csv",rows)
    expected={(m,c["case_id"],r) for m in MODELS for c in clips for r in range(1,REPEATS+1)}
    assert len(rows)==len(expected)==216
    assert {(r["model"],r["case_id"],r["repeat"]) for r in rows}==expected
    summary=[]
    for name in MODELS:
        for condition in ("all",*CONDITIONS):
            subset=[r for r in rows if r["model"]==name and (condition=="all" or r["condition"]==condition)]
            # Accuracy uses repeat 1 only: repeats are timing observations, not independent utterances.
            first=[r for r in subset if r["repeat"]==1 and r["status"]=="ok"]
            successes=[r for r in subset if r["status"]=="ok"]
            words=sum(r["reference_words"] for r in first); chars=sum(r["reference_chars"] for r in first)
            summary.append(dict(model=name,condition=condition,unique_cases=len(subset)//REPEATS,accuracy_cases=len(first),trials=len(subset),failures=len(subset)-len(successes),reference_words=words,word_edits=sum(r["word_edits"] for r in first),wer_pct=round(100*sum(r["word_edits"] for r in first)/words,4) if words else None,cer_pct=round(100*sum(r["char_edits"] for r in first)/chars,4) if chars else None,median_rtf=round(statistics.median(r["rtf"] for r in successes),6) if successes else None,total_audio_s=round(sum(r["duration_s"] for r in first),3)))
    csvwrite(out/"summary.csv",summary)
    meta=dict(study="SXF speech-to-text robustness pilot v1",generated_utc=datetime.now(timezone.utc).isoformat(),git_sha=os.getenv("GITHUB_SHA"),run_id=os.getenv("GITHUB_RUN_ID"),source=SOURCE,source_license="CC BY 4.0",source_archive_md5=MD5,source_archive_sha256=archive_sha,models=revisions,environment=dict(platform=platform.platform(),cpu_model=next((x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),"unknown") if Path("/proc/cpuinfo").exists() else platform.processor(),threads=threads,python=platform.python_version(),packages={p:md.version(p) for p in ("faster-whisper","ctranslate2","numpy","scipy","soundfile","huggingface-hub","av")}),settings=dict(device="cpu",compute_type="int8",beam_size=5,temperature=0,language="en",vad_filter=False,repeats=REPEATS),limitations=["Eight distinct human read-speech recordings; three paired conditions per recording, not 24 independent speakers.","Synthetic white noise at target 10 dB SNR; simulated telephone band, not actual telephone calls.","English-only Whisper variants; public corpus may overlap training data.","RTF is warm offline file inference, not streaming latency.","No cloud API, no measured cloud cost; no global model ranking."])
    write_json(out/"metadata.json",meta)
    write_json(out/"summary.json",summary)
    (out/"pip-freeze.txt").write_text(subprocess.check_output([os.sys.executable,"-m","pip","freeze"],text=True))
    (out/"ATTRIBUTION.txt").write_text("LibriSpeech ASR corpus: Vassil Panayotov, Guoguo Chen, Daniel Povey, Sanjeev Khudanpur. https://www.openslr.org/12/ . CC BY 4.0: https://creativecommons.org/licenses/by/4.0/ . SXF selected utterances and generated noise and telephone-band derivatives; source IDs and hashes in manifest.csv.\n")
    print(json.dumps(summary,indent=2))
    if any(r["status"]!="ok" for r in rows):
        raise RuntimeError("One or more trials failed: preserve evidence, do not claim a complete pilot")
    write_json(out/"validation.json",dict(status="complete",unique_source_recordings=8,audio_conditions=24,model_configurations=3,trials=216,failures=0))
if __name__=="__main__":
    selftest()
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--out",type=Path)
    a=parser.parse_args()
    if not a.self_test:
        if not a.archive or not a.out: parser.error("--archive and --out are required")
        run(a.archive,a.out)
