from pathlib import Path
import sys, json, hashlib
import numpy as np, pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse')
O=R/'dot_industry_shock_20270102'; O.mkdir(exist_ok=True)
# Reuse previously audited adjusted minute reader, freeze timing.
source=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf-8-sig').split('allrows=[];sentinel={}')[0]
source=source.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_industry_shock_20270102"')
source=source.replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','sched=np.arange(start,len(days)-12);end=sched+12;N=len(sched)')
source=source.replace('return dict(r10=r10[sched]', '''ten=scale[sched]*p[sched,30]
 r10am=ten/adj[sched-10]-1
 r3am=ten/adj[sched-3]-1
 ret3=(scale[sched+3]*p[sched+3,40])/(scale[sched]*p[sched,41])-1
 return dict(r10am=r10am,r3am=r3am,ret3=ret3,r10=r10[sched]''')
exec(compile(source,'verified_reader','exec'),globals())
I=pd.read_csv(R/'industry72/industries.csv',dtype={'code':str,'industry':str})
assert hashlib.sha256((R/'industry72/industries.csv').read_bytes()).hexdigest()=='791cf5af1f789fd8d2576aaf73f893400e47be7f27c8615fbad7347dc160e18c'
ind=dict(zip(I.code,I.industry)); labels=dict(zip(I.industry,I.label))
codes=[]; group=[]; arr=[]
for g,path,n in folders:
 f=R/path; au=pd.read_csv(f/'audit.csv',dtype={'code':str}); cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300'); assert len(cs)==n and not set(cs)&set(codes) and all(c in ind for c in cs)
 ac=actions(f)
 for k,c in enumerate(cs):
  arr.append(read(c,f,ac));codes.append(c);group.append(g)
 print(g,len(cs),flush=True)
assert len(codes)==972
A={key:np.stack([x[key] for x in arr],axis=1) for key in arr[0]}
del arr
G=np.array(group); C=np.array(codes); IN=np.array([ind[c] for c in C])
D=pd.Index(days[sched].strftime('%Y-%m-%d'))
S=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day').reindex(D)
assert S.eligible.notna().all()
raw_dip=EF['r10am']<-.04; raw_jump=EF['r3am']>.025
print('raw overlap vs existing',np.sum(raw_dip!=S.raw_dip.to_numpy()),np.sum(raw_jump!=S.raw_jump.to_numpy()),flush=True)
data=[]; choices=[]
for g,path,n in folders:
 target=G==g; peer=~target
 sector_cache={}
 for sec in sorted(set(IN)):
  pi=np.flatnonzero(peer&(IN==sec)); ti=np.flatnonzero(target&(IN==sec))
  if len(pi)<5 or len(ti)<2:continue
  pqual=A['qual'][:,pi]; tqual=A['qual'][:,ti]
  pn=pqual.sum(1); tn=tqual.sum(1)
  pr=np.where(pqual,A['r10am'][:,pi],np.nan)
  with np.errstate(invalid='ignore'):
   import warnings
   with warnings.catch_warnings():
    warnings.simplefilter('ignore',RuntimeWarning)
    med=np.nanmedian(pr,axis=1)
   rel=med-EF['r10am']; under=((pr<EF['r10am'][:,None])&pqual).sum(1)/np.maximum(pn,1)
   valid=(pn>=5)&(tn>=2); raw=(pn>=5)&(med<-.04)&(rel<-.04)&(under>=.60)
   fresh=raw&~np.r_[False,raw[:-1]]
   ret12=(np.where(tqual,A['returns'][:,ti],0).sum(1)/np.maximum(tn,1))
   ret3=(np.where(tqual,A['ret3'][:,ti],0).sum(1)/np.maximum(tn,1))
   cap=(np.where(tqual,A['cap'][:,ti],0).sum(1)/np.maximum(tn,1))
  sector_cache[sec]=dict(pi=pi,ti=ti,pn=pn,tn=tn,med=med,rel=rel,under=under,valid=valid,raw=raw,fresh=fresh,r12=ret12,r3=ret3,cap=cap)
 # Two distinct scopes, primary cash and secondary systemic comparison: independently lock after entry.
 lock={s:-1 for s in ['cash','systemic','local_all']}
 for j,t in enumerate(sched):
  eligible=[sec for sec,z in sector_cache.items() if z['valid'][j]]
  if not eligible:continue
  tq=A['qual'][j]&target
  broad12=A['returns'][j,tq].mean();broad3=A['ret3'][j,tq].mean()
  ra=[sec for sec in eligible if sector_cache[sec]['raw'][j]]
  fr=[sec for sec in eligible if sector_cache[sec]['fresh'][j]]
  if not ra:continue
  for sec in ra:
   z=sector_cache[sec]
   data.append(dict(group=g,date=D[j],j=j,sector=sec,label=labels[sec],raw=True,fresh=bool(z['fresh'][j]),cash=bool(S.eligible.iloc[j]) and not(raw_dip[j] or raw_jump[j]),systemic=bool(raw_dip[j]),pn=int(z['pn'][j]),tn=int(z['tn'][j]),r10=z['med'][j],relative=z['rel'][j],under=z['under'][j],r12=z['r12'][j],r3=z['r3'][j],broad12=broad12,broad3=broad3,etf12=EF['returns'][j],etf3=EF['ret3'][j],cap=z['cap'][j]))
  if not fr:continue
  sec=min(fr,key=lambda x:(sector_cache[x]['rel'][j],x));z=sector_cache[sec]
  # Random sector benchmark uniform same-date eligible sector excluding chosen; no future eligibility.
  alt=[x for x in eligible if x!=sec]
  if not alt:continue
  scope=[]
  if not (raw_dip[j] or raw_jump[j]):
   scope.append('local_all')
   if bool(S.eligible.iloc[j]):scope.append('cash')
  if raw_dip[j]:scope.append('systemic')
  for sc in scope:
   if j<lock[sc]:continue
   lock[sc]=j+13
   ti=z['ti']; ix=ti[A['qual'][j,ti]]
   choices.append(dict(group=g,date=D[j],exit=str(days[end[j]].date()),j=j,sector=sec,label=labels[sec],scope=sc,pn=int(z['pn'][j]),tn=int(z['tn'][j]),n_alt=len(alt),r10=z['med'][j],relative=z['rel'][j],under=z['under'][j],r12=z['r12'][j],r3=z['r3'][j],broad12=broad12,broad3=broad3,random12=np.mean([sector_cache[x]['r12'][j] for x in alt]),random3=np.mean([sector_cache[x]['r3'][j] for x in alt]),etf12=EF['returns'][j],etf3=EF['ret3'][j],cap=z['cap'][j],codes=' '.join(C[ix])))
 print(g,'choices',len(choices),flush=True)
B=pd.DataFrame(data);E=pd.DataFrame(choices);B.to_csv(O/'raw_sector_shocks.csv',index=False);E.to_csv(O/'events.csv',index=False)
assert len(E)>0 and not E.duplicated(['group','scope','date']).any()
for key,z in E.groupby(['group','scope']):
 assert (z.j.sort_values().diff().dropna()>=13).all(),key
# Date-cluster aggregation avoids multiplying evidence across pools. Use contiguous 20-trading-day blocks.
def summary(z,h):
 r=z[f'r{h}']-.006; broad=z[f'broad{h}']-.006; rand=z[f'random{h}']-.006; etf=z[f'etf{h}']-.002
 return dict(n=len(z),dates=z.date.nunique(),sectors=z.sector.nunique(),net=r.mean(),broad=broad.mean(),random=rand.mean(),etf=etf.mean(),alpha=(r-rand).mean(),broad_alpha=(r-broad).mean(),etf_alpha=(r-etf).mean(),win=(r>0).mean(),trim3=np.sort((r-rand).to_numpy())[:-3].mean() if len(z)>3 else np.nan,cap=z.cap.mean())
out=[]; clocks=[]
for sc,W in E.groupby('scope'):
 for per,V in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01'])]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if not len(Z):continue
   for h in [12,3]:
    row=dict(scope=sc,period=per,group=g,h=h,**summary(Z,h));out.append(row)
  # pooled by unique date, robust block bootstrap on random sector alpha
  for h in [12,3]:
   if not len(V):continue
   Q=V.assign(delta=V[f'r{h}']-V[f'random{h}']).groupby(['j','date']).delta.mean().reset_index()
   Q['block']=Q.j//20
   block=Q.groupby('block').delta.agg(['sum','count']).values
   rng=np.random.default_rng(6420+h); ix=rng.integers(0,len(block),(10000,len(block)))
   v=block[ix].sum(axis=1);boot=v[:,0]/v[:,1]
   for shift in [0,5]:
    # Diagnostic subset by block phase, avoids a single clock taking all evidence.
    clocks.append(dict(scope=sc,period=per,h=h,dates=len(Q),blocks=len(block),mean=Q.delta.mean(),lo=np.quantile(boot,.025),hi=np.quantile(boot,.975),trim3=np.sort(Q.delta)[:-3].mean() if len(Q)>3 else np.nan,phase=shift,phase_mean=Q.loc[(Q.j+shift)%10<5,'delta'].mean()))
pd.DataFrame(out).to_csv(O/'summary.csv',index=False);pd.DataFrame(clocks).to_csv(O/'date_cluster.csv',index=False)
print(pd.DataFrame(out).query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(pd.DataFrame(clocks).to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
result={'rows':len(B),'events':len(E),'stocks':len(C),'sectors':int(pd.Series(IN).nunique()),'first':str(D[0]),'last':str(D[-1]),'raw_dip_count':int(raw_dip.sum()),'raw_jump_count':int(raw_jump.sum()),'raw_dip_existing_disagreement':int((raw_dip!=S.raw_dip.to_numpy()).sum()),'raw_jump_existing_disagreement':int((raw_jump!=S.raw_jump.to_numpy()).sum())}
(O/'result.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result,flush=True)
