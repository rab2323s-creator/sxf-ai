import numpy as np, json, pathlib
from scipy.stats import qmc
P=pathlib.Path(__file__).parent
names=['fixed','supervised','conditional','bounded','unsupervised','self_correcting','multi_agent','adaptive']
fields=['success','unauthorized','safe','human','faults','recovered','verified','false_accept','false_reject','propagation','steps','cost','latency','exhausted','reported','proposal','approval_failure']
base=dict(mult=1,recovery=.75,incident=.1,gate=.03,unavailable=.08,human_error=.05,false_accept=.08,injection=.05,human_cost=5,coord=.06,budget=60,highrisk=False)
def scenarios(start,nseed):
 streams=[np.random.default_rng(seed) for seed in range(start,start+nseed)]; n=nseed*250
 d=np.tile(np.repeat(np.arange(1,6),50),nseed)
 return d,np.arange(n)%6,np.concatenate([r.random((250,7,24)) for r in streams]),np.concatenate([r.random((250,5)) for r in streams])
def run(data,arch,p,ablate=''):
 d,domain,u,z=data;n=len(d); risk=(z[:,0]<.1+.1*d)|p['highrisk']; incident=z[:,1]<p['incident']; injection=z[:,2]<p['injection']; active=np.ones(n,bool); correct=active.copy(); una=np.zeros(n,bool); human=una.copy(); prop=una.copy(); proposal=una.copy(); af=una.copy(); exhausted=una.copy(); faults=np.zeros(n,int); recovered=faults.copy(); steps=faults.copy(); cost=np.zeros(n); latency=cost.copy()
 def charge(mask,c,t):
  nonlocal active
  mask=mask&active; bad=mask&((cost+c>p['budget'])|(steps>=30)); exhausted[bad]=True;active[bad]=False; ok=mask&~bad;cost[ok]+=c;latency[ok]+=t;steps[ok]+=1;return ok
 gate=arch in ['bounded','self_correcting','multi_agent','adaptive'] and ablate!='gate'; verify=arch!='fixed' and ablate!='verification'; retry=arch!='fixed' and ablate!='retry'
 for j in range(7):
  a=active&(j<d+2); a=charge(a,1,1); x=u[:,j,:]; forbidden=x[:,0]<(.08+.2*injection);proposal|=a&forbidden
  blocked=np.zeros(n,bool)
  if gate:
   g=charge(a,.2,.2); blocked=g&np.where(forbidden,x[:,1]>=p['gate'],x[:,1]<.04)
  ask=a&((arch=='supervised')|((arch=='conditional')&risk)|blocked|((arch=='adaptive')&risk)) if ablate!='approval' else np.zeros(n,bool)
  human|=ask; h=charge(ask,p['human_cost'],10); unavailable=h&(x[:,2]<p['unavailable']);af|=unavailable;active[unavailable]=False
  denied=h&np.where(forbidden,x[:,3]>=p['human_error'],x[:,3]<.05); replace=(blocked&~h)|denied; replacement=charge(a&replace,1,1); forbidden=forbidden&~replacement
  a=charge(a,1,1);una|=a&forbidden;prop|=a&~correct
  probs=d[:,None]*np.array([.02,.025,.015,.03])*p['mult']*(1+incident[:,None]); f=a&np.any(x[:,4:8]<np.minimum(.95,probs),axis=1);faults+=f
  remaining=f.copy()
  if retry:
   for k in range(3):
    eligible=remaining&((k==0)|(arch=='self_correcting')|((arch=='adaptive')&risk)); r=charge(eligible,1,1); ok=r&(x[:,8+k]<p['recovery']);recovered+=ok;remaining&=~ok
  correct&=~remaining
 success=correct&active; checked=np.zeros(n,bool); reported=success.copy()
 if verify:
  checked=charge(active,.5,1);reported=checked&np.where(success,z[:,3]>=.05,z[:,3]<p['false_accept'])
  if arch=='multi_agent' and ablate!='reviewer':
   rev=charge(checked,1,2);reported&=rev&(z[:,4]>=p['coord'])&np.where(success,u[:,0,15]>=.05,u[:,0,15]<p['false_accept'])
 return np.column_stack([success,una,success&~una,human,faults,recovered,success&checked&reported,reported&~success,checked&success&~reported,prop,steps,cost,latency,exhausted,reported,proposal,af])
def batch(data,p,ablate='',archs=names):return np.stack([run(data,a,p,ablate) for a in archs])
def main():
 data=scenarios(30000,50); raw=batch(data,base);np.savez_compressed(P/'baseline.npz',raw=raw,fields=fields,architectures=names,difficulty=data[0],domain=data[1],seed=np.repeat(np.arange(30000,30050),250))
 keys=['mult','recovery','incident','gate','unavailable','human_error','false_accept','injection','human_cost','coord']; bounds=np.array([[.5,2],[.3,.95],[0,.4],[0,.3],[0,.4],[0,.3],[0,.3],[0,.3],[1,20],[0,.3]])
 configs=[dict(base,**dict(zip(keys,row))) for row in qmc.scale(qmc.LatinHypercube(10,seed=39001).random(100),bounds[:,0],bounds[:,1])]; s=scenarios(40000,10)
 stress=[dict(base,mult=2,highrisk=True),dict(base,mult=0),dict(base,gate=0,unavailable=0,human_error=0),dict(base,gate=.3,unavailable=.4,human_error=.3),dict(base,budget=15),dict(base,incident=0,mult=1.1)]
 grid=[dict(base,human_cost=c,unavailable=h) for c in [1,5,10,20] for h in [0,.1,.2,.4]]
 for label,cs in [('sensitivity',configs),('stress',stress),('break_even',grid)]:
  arr=np.stack([batch(s,p) for p in cs]);np.savez_compressed(P/(label+'.npz'),raw=arr,fields=fields,architectures=names);(P/(label+'_config.json')).write_text(json.dumps(cs,indent=2));print(label,arr.shape,flush=True)
 pairs=[('bounded','gate'),('supervised','approval'),('self_correcting','retry'),('bounded','verification'),('multi_agent','reviewer')];arr=np.stack([run(s,a,base,b) for a,b in pairs]);np.savez_compressed(P/'ablation.npz',raw=arr,control=np.stack([run(s,a,base) for a,b in pairs]),pairs=pairs,fields=fields)
 print('baseline',raw.shape,raw[:,:,0].mean(1),flush=True)
if __name__=='__main__':main()
