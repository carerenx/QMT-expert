from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_pulse_cluster_20270102';O.mkdir(exist_ok=True)
s=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf-8-sig').split('allrows=[];sentinel={}')[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_pulse_cluster_20270102"').replace('start=days.get_loc("2021-01-06"); sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','start=days.get_loc("2020-02-10"); sched=np.arange(start,len(days)-12);end=sched+12;N=len(sched)')
s=s.replace('return dict(r10=r10[sched]', '''ten=scale[sched]*p[sched,30]
 raw10=ten/adj[sched-10]-1
 rec=adj[sched+2]/ten-1
 refill=(scale[end]*p[end,40])/(scale[sched+3]*p[sched+3,41])-1
 addqty=np.floor(5000/p[sched+3,41]/100)*100
 addcap=(addqty>=100)&(addqty<=.01*np.minimum(v[sched+3,40],v[sched+3,41]))&(addqty<=.01*np.minimum(v[end,39],v[end,40]))
 return dict(raw10=raw10,recovery=rec,refill=refill,addcap=addcap,r10=r10[sched]''')
exec(compile(s,'reader','exec'),globals())
D=pd.Index(days[sched].strftime('%Y-%m-%d')); raw=EF['raw10']<-.04
prior=pd.Series(raw.astype(int)).rolling(20,min_periods=20).sum().shift(1).to_numpy()
fresh=raw&~np.r_[False,raw[:-1]]
# Strict historical V308 paired outcomes on the original fixed dates.
V=pd.read_csv(R/'v308'/'pairs.csv',dtype={'start':str}); V['date']=pd.to_datetime(V.start).dt.strftime('%Y-%m-%d')
lookup={d:i for i,d in enumerate(D)}
V['j']=V.date.map(lookup);assert V.j.notna().all()
V['j']=V.j.astype(int);V['prior_raw']=prior[V.j];V['cluster']=V.prior_raw>0
V['proxy_recovery']=100*EF['recovery'][V.j]
print('recovery max discrepancy',np.max(np.abs(V.recovery-V.proxy_recovery)),flush=True)
assert (V.confirmed==(V.proxy_recovery>0)).all()
V.to_csv(O/'strict_existing.csv',index=False)
# Independent non-overlap raw events, no use of future confirmation for selection.
raw_j=[];nextj=-1
for j in range(len(D)):
 if D[j]<'2021-01-06' or not raw[j] or j<nextj:continue
 raw_j.append(j);nextj=j+13
groups=[];paths=[]
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cs)==n
 ac=actions(f);arr=[read(c,f,ac) for c in cs];A={k:np.stack([x[k] for x in arr],axis=1) for k in arr[0]};del arr
 for scope,js in [('strict_dates',V.j.to_list()),('raw_nonoverlap',raw_j)]:
  for j in js:
   ix=np.flatnonzero(A['qual'][j]); assert len(ix)>=5
   picks=sorted(ix,key=lambda i:(-A['vol'][j,i],cs[i]))[:5]
   base=.5*(A['returns'][j,picks].mean()-.006);add=.5*(A['refill'][j,picks].mean()-.006)
   conf=bool(EF['recovery'][j]>0);cluster=bool(prior[j]>0)
   paths.append(dict(group=g,scope=scope,date=D[j],j=j,raw10=EF['raw10'][j],cluster=cluster,prior_raw=int(prior[j]),recovery=EF['recovery'][j],confirmed=conf,base=base,increment=add,base_cap=int(A['cap'][j,picks].sum()),addcap=int(A['addcap'][j,picks].sum()),picks=' '.join(cs[i] for i in picks)))
 print(g,len(paths),flush=True)
P=pd.DataFrame(paths);P.to_csv(O/'proxy_paths.csv',index=False)
# Policy evaluation: confirmed original vs add only in isolated or cluster, matched fixed reduced exposure,
# and random equal-count add among original confirmed dates within calendar year.
summary=[];conditional=[]
for sc,W in P.groupby('scope'):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby(['date','cluster','confirmed'],as_index=False)[['base','increment']].mean()
   for (cl,cf),T in Q.groupby(['cluster','confirmed']):
    conditional.append(dict(scope=sc,period=per,group=g,cluster=cl,confirmed=cf,n=len(T),base=T.base.mean(),increment=T.increment.mean(),sum=T.base.mean()+T.increment.mean()))
   for name,mask in [('conditional',Q.confirmed),('only_isolated',Q.confirmed&~Q.cluster),('only_cluster',Q.confirmed&Q.cluster),('always_half',np.zeros(len(Q),bool)),('always_full',np.ones(len(Q),bool))]:
    m=np.asarray(mask);rr=Q.base+Q.increment*m; orig=Q.base+Q.increment*Q.confirmed
    # comparison equal add count in original confirmed within year; always-full not meaningful here.
    bench=np.zeros(len(Q))
    for year,T in Q.groupby(Q.date.str[:4]):
     ix=T.index.to_numpy();ac=int(m[ix].sum());eligible=Q.confirmed.iloc[ix].to_numpy()
     if eligible.sum()>0:bench[ix]=Q.increment.iloc[ix]*eligible*min(ac/eligible.sum(),1)
    match=Q.base+bench
    summary.append(dict(scope=sc,period=per,group=g,policy=name,n=len(Q),add=int(m.sum()),mean=rr.mean(),vs_original=(rr-orig).mean(),vs_matched=(rr-match).mean(),trim3=np.sort(rr)[:-3].mean() if len(Q)>3 else np.nan,dd_proxy=(np.r_[1,np.cumprod(1+rr)]/np.maximum.accumulate(np.r_[1,np.cumprod(1+rr)])-1).min()))
S1=pd.DataFrame(summary);S1.to_csv(O/'proxy_summary.csv',index=False);pd.DataFrame(conditional).to_csv(O/'conditioned.csv',index=False)
# Actual strict V308 (add_net cash delta with fixed 50k account = add_pct in pct units).
Q=pd.read_csv(O/'strict_existing.csv')
strict=[]
for per,T in [('early',Q[Q.date<'2024-01-01']),('recent',Q[Q.date>='2024-01-01']),('all',Q)]:
 for name,m in [('conditional',T.confirmed>0),('only_isolated',(T.confirmed>0)&~T.cluster),('only_cluster',(T.confirmed>0)&T.cluster),('always_half',np.zeros(len(T),bool)),('always_full',np.ones(len(T),bool))]:
  r=T['half']+T.add_pct*m
  strict.append(dict(period=per,policy=name,n=len(T),added=int(np.sum(m)),mean=r.mean(),vs_original=(r-T.original).mean(),trim3=np.sort(r)[:-3].mean() if len(T)>3 else np.nan))
pd.DataFrame(strict).to_csv(O/'strict_summary.csv',index=False)
print(pd.DataFrame(strict).to_string(index=False))
print(S1.query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
res=dict(strict=len(Q),raw=len(raw_j),paths=len(P),strict_cluster=int(Q.cluster.sum()),strict_confirmed=int(Q.confirmed.sum()),strict_cluster_confirmed=int((Q.cluster&(Q.confirmed>0)).sum()),raw_cluster=int(sum(prior[j]>0 for j in raw_j)),recovery_max_delta=float(np.max(abs(Q.recovery-Q.proxy_recovery))))
(O/'result.json').write_text(json.dumps(res,indent=2),encoding='utf8');print(res)
