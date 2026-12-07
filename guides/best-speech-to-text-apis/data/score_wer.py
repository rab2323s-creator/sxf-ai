import csv,json,sys
def edits(r,h):
    prev=list(range(len(h)+1))
    for i,w in enumerate(r,1):
        cur=[i]
        for j,v in enumerate(h,1):
            cur.append(min(prev[j]+1,cur[j-1]+1,prev[j-1]+(w!=v)))
        prev=cur
    return prev[-1]
def tokens(s): return s.lower().split()
if __name__=="__main__":
    assert edits(tokens("Send invoice 418 to Morgan on Friday"),tokens("Send invoice 480 to Morgan Friday"))==2
    groups={}
    with open(sys.argv[1],encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            key=tuple(row[k] for k in ("provider","model_id","mode","region","slice"))
            g=groups.setdefault(key,dict(trials=0,failed=0,empty=0,words=0,edits=0))
            g["trials"]+=1
            if row["status"].lower()!="ok":
                g["failed"]+=1
                continue
            r=tokens(row["reference_text"])
            if not r:
                g["empty"]+=1
                continue
            g["words"]+=len(r)
            g["edits"]+=edits(r,tokens(row["hypothesis_text"]))
    print(json.dumps([dict(configuration=k,**v,wer=v["edits"]/v["words"] if v["words"] else None) for k,v in groups.items()],indent=2))
