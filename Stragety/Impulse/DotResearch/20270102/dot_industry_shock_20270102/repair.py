from pathlib import Path
import json,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_industry_shock_20270102'
# Reuse precisely same validated data and computation; intercept loop after data matrices.
s=(O/'study.py').read_text(encoding='utf8').split('data=[]; choices=[]')[0]
exec(compile(s,'shock_common_inputs','exec'),globals())
events=[]; audit=[]
# A shock is identified at t. Hold a pending watch for 5 sessions.
# Only on t+1...t+5 when sector median 3-day relative turns >0 and >=60% outperform do we buy.
# Sector must still have peer>=5 target>=2. Broad cash at confirmation; no lookahead to labels.
for g,path,n in folders:
 target=G==g;peer=~target; cache={}
 for sec in sorted(set(IN)):
  pi=np.flatnonzero(peer&(IN==sec));ti=np.flatnonzero(target&(IN==sec))
  if len(pi)<5 or len(ti)<2:continue
  p=A['qual'][:,pi];t=A['qual'][:,ti];pn=p.sum(1);tn=t.sum(1)
  with __import__('warnings').catch_warnings():
   __import__('warnings').simplefilter('ignore',RuntimeWarning)
   r10=np.nanmedian(np.where(p,A['r10am'][:,pi],np.nan),axis=1)
   r3=np.nanmedian(np.where(p,A['r3am'][:,pi],np.nan),axis=1)
  lower=((A['r10am'][:,pi]<EF['r10am'][:,None])&p).sum(1)/np.maximum(pn,1)
  upper=((A['r3am'][:,pi]>EF['r3am'][:,None])&p).sum(1)/np.maximum(pn,1)
  raw=(pn>=5)&(r10<-.04)&(r10-EF['r10am']<-.04)&(lower>=.6)
  fresh=raw&~np.r_[False,raw[:-1]]
  recover=(pn>=5)&(r3-EF['r3am']>0)&(upper>=.6)
  x=dict(pi=pi,ti=ti,pn=pn,tn=tn,rel=r10-EF['r10am'],relative3=r3-EF['r3am'],upper=upper,raw=raw,fresh=fresh,recover=recover,valid=(pn>=5)&(tn>=2))
  for h,k in [(12,'returns'),(3,'ret3')]:
   x[f'r{h}']=np.where(t,A[k][:,ti],0).sum(1)/np.maximum(tn,1)
  x['cap']=np.where(t,A['cap'][:,ti],0).sum(1)/np.maximum(tn,1)
  cache[sec]=x
 pending={};lock=-1
 for j in range(len(D)):
  cash=bool(S.eligible.iloc[j]) and not(raw_dip[j] or raw_jump[j])
  for sec in list(pending):
   t=pending[sec];z=cache[sec]
   if j-t>5 or not cash:
    audit.append(dict(group=g,sector=sec,shock=D[t],resolve=D[j],status='expired' if j-t>5 else 'broad_priority'));del pending[sec]
  # prospectively confirm, all prior shocks observable
  ready=[sec for sec,t in pending.items() if j>t and cache[sec]['recover'][j] and cache[sec]['valid'][j]]
  if ready:
   sec=min(ready,key=lambda c:(cache[c]['rel'][pending[c]],c));t=pending[sec];z=cache[sec]
   for c in ready:
    audit.append(dict(group=g,sector=c,shock=D[pending[c]],resolve=D[j],status='confirmed' if j>=lock and c==sec else 'not_selected_or_locked'))
    del pending[c]
   alt=[c for c,a in cache.items() if c!=sec and a['valid'][j]]
   if j>=lock and len(alt)>0:
    lock=j+13;q=A['qual'][j]&target;ix=z['ti'][A['qual'][j,z['ti']]]
    events.append(dict(group=g,shock=D[t],date=D[j],j=j,lag=j-t,sector=sec,tn=int(z['tn'][j]),pn=int(z['pn'][j]),relative_at_shock=z['rel'][t],relative3=z['relative3'][j],outperform=z['upper'][j],r12=z['r12'][j],r3=z['r3'][j],random12=np.mean([cache[c]['r12'][j] for c in alt]),random3=np.mean([cache[c]['r3'][j] for c in alt]),broad12=A['returns'][j,q].mean(),broad3=A['ret3'][j,q].mean(),etf12=EF['returns'][j],etf3=EF['ret3'][j],cap=z['cap'][j],codes=' '.join(C[ix])))
  if cash:
   for sec,z in cache.items():
    if z['fresh'][j] and z['valid'][j] and sec not in pending:pending[sec]=j
 for sec,t in pending.items():audit.append(dict(group=g,sector=sec,shock=D[t],resolve=D[-1],status='right_censored'))
 print(g,len(events),flush=True)
E=pd.DataFrame(events);A0=pd.DataFrame(audit);E.to_csv(O/'repair_events.csv',index=False);A0.to_csv(O/'repair_resolution.csv',index=False)
out=[];cluster=[]
for per,V in [('all',E),('early',E[E.date<'2024-01-01']),('recent',E[E.date>='2024-01-01'])]:
 for g,Z in [('ALL',V)]+list(V.groupby('group')):
  if Z.empty:continue
  for h in [12,3]:
   r=Z[f'r{h}']-.006;rand=Z[f'random{h}']-.006; broad=Z[f'broad{h}']-.006; etf=Z[f'etf{h}']-.002
   out.append(dict(period=per,group=g,h=h,n=len(Z),dates=Z.date.nunique(),net=r.mean(),random=rand.mean(),broad=broad.mean(),etf=etf.mean(),alpha=(r-rand).mean(),broad_alpha=(r-broad).mean(),etf_alpha=(r-etf).mean(),trim3=np.sort(r-rand)[:-3].mean() if len(Z)>3 else np.nan,cap=Z.cap.mean(),lag=Z.lag.mean()))
 for h in [12,3]:
  if V.empty:continue
  Q=V.assign(delta=V[f'r{h}']-V[f'random{h}']).groupby(['j','date']).delta.mean().reset_index();Q['block']=Q.j//20
  block=Q.groupby('block').delta.agg(['sum','count']).values;rng=np.random.default_rng(330+h); ix=rng.integers(0,len(block),(10000,len(block)));v=block[ix].sum(axis=1);boot=v[:,0]/v[:,1]
  cluster.append(dict(period=per,h=h,dates=len(Q),blocks=len(block),mean=Q.delta.mean(),lo=np.quantile(boot,.025),hi=np.quantile(boot,.975),trim3=np.sort(Q.delta)[:-3].mean() if len(Q)>3 else np.nan))
pd.DataFrame(out).to_csv(O/'repair_summary.csv',index=False);pd.DataFrame(cluster).to_csv(O/'repair_cluster.csv',index=False)
result=dict(events=len(E),watches=len(A0),statuses=A0.status.value_counts().to_dict(),lag=E.lag.value_counts().sort_index().to_dict());(O/'repair_result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(result);print(pd.DataFrame(out).query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(pd.DataFrame(cluster).to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
