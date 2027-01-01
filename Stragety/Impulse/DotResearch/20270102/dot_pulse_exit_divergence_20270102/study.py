from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_pulse_exit_divergence_20270102';O.mkdir(exist_ok=True)
s=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf-8-sig').split('allrows=[];sentinel={}')[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_pulse_exit_divergence_20270102"').replace('start=days.get_loc("2021-01-06"); sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','start=days.get_loc("2020-02-10"); sched=np.arange(start,len(days)-12);end=sched+12;N=len(sched)')
s=s.replace('return dict(r10=r10[sched]', '''ten=scale[sched]*p[sched,30];buy=scale[sched]*p[sched,41];add=scale[sched+3]*p[sched+3,41]
 raw10=ten/adj[sched-10]-1
 rec=adj[sched+2]/ten-1
 day5=adj[sched+4]/buy-1
 day5etf=adj[sched+4]/ten-1
 early=scale[sched+5]*p[sched+5,40]
 refill=(scale[end]*p[end,40])/add-1
 early_base=early/buy-1;early_add=early/add-1
 return dict(raw10=raw10,recovery=rec,day5=day5,day5etf=day5etf,refill=refill,early_base=early_base,early_add=early_add,r10=r10[sched]''')
exec(compile(s,'reader','exec'),globals())
D=pd.Index(days[sched].strftime('%Y-%m-%d')); raw=EF['raw10']<-.04
V=pd.read_csv(R/'v308'/'pairs.csv',dtype={'start':str});V['date']=pd.to_datetime(V.start).dt.strftime('%Y-%m-%d'); lookup={d:i for i,d in enumerate(D)};V['j']=V.date.map(lookup);assert V.j.notna().all()
assert np.max(abs(V.recovery-100*EF['recovery'][V.j]))<1e-6
raw_j=[];nextj=-1
for j in range(len(D)):
 if D[j]<'2021-01-06' or not raw[j] or j<nextj:continue
 raw_j.append(j);nextj=j+13
rows=[]
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cs)==n
 ac=actions(f);arr=[read(c,f,ac) for c in cs];A={k:np.stack([x[k] for x in arr],axis=1) for k in arr[0]};del arr
 for scope,js in [('strict_dates',V.j.tolist()),('raw_dates',raw_j)]:
  for j in js:
   ix=np.flatnonzero(A['qual'][j]); picks=sorted(ix,key=lambda k:(-A['vol'][j,k],cs[k]))[:5]; assert len(picks)==5
   confirmed=EF['recovery'][j]>0
   base=.5*(A['returns'][j,picks].mean()-.006)+(.5*(A['refill'][j,picks].mean()-.006) if confirmed else 0)
   early=.5*(A['early_base'][j,picks].mean()-.006)+(.5*(A['early_add'][j,picks].mean()-.006) if confirmed else 0)
   breadth=(A['day5'][j,picks]>0).mean();etf=EF['day5etf'][j];basket=A['day5'][j,picks].mean()
   fail=breadth<.5 and basket<0;efail=etf<=0
   rows.append(dict(group=g,scope=scope,date=D[j],j=j,confirmed=bool(confirmed),etf5=etf,breadth5=breadth,basket5=basket,stock_fail=bool(fail),etf_fail=bool(efail),base=base,early=early,delta=early-base,picks=' '.join(cs[k] for k in picks)))
 print(g,len(rows),flush=True)
B=pd.DataFrame(rows);B.to_csv(O/'paths.csv',index=False)
summary=[];conditions=[]
for sc,VV in B.groupby('scope'):
 for period,W in [('all',VV),('early',VV[VV.date<'2024-01-01']),('recent',VV[VV.date>='2024-01-01'])]:
  for g,Z in [('ALL',W)]+list(W.groupby('group')):
   if Z.empty:continue
   for (sf,ef),T in Z.groupby(['stock_fail','etf_fail']):
    Q=T.groupby('date')[['base','early','delta']].mean();conditions.append(dict(scope=sc,period=period,group=g,stock_fail=sf,etf_fail=ef,n=len(T),dates=len(Q),base=Q.base.mean(),early=Q.early.mean(),delta=Q.delta.mean()))
   for name,m in [('fixed',np.zeros(len(Z),bool)),('etf_fail',Z.etf_fail),('stock_fail',Z.stock_fail),('both_fail',Z.etf_fail&Z.stock_fail),('divergence',~Z.etf_fail&Z.stock_fail),('always_early',np.ones(len(Z),bool))]:
    T=Z.assign(exit=m,ret=Z.base+np.asarray(m)*Z.delta,improve=np.asarray(m)*Z.delta)
    # equal early-exit frequency by group/year, all dates eligible ex ante.
    ex=T.groupby(['group',T.date.str[:4]]).exit.transform('mean')
    T['matched']=T.base+ex*T.delta
    Q=T.groupby('date')[['ret','base','improve','matched']].mean()
    summary.append(dict(scope=sc,period=period,group=g,policy=name,n=len(T),dates=len(Q),exits=int(T.exit.sum()),exit_dates=T.loc[T.exit,'date'].nunique(),net=Q.ret.mean(),base=Q.base.mean(),delta=Q.improve.mean(),vs_matched=(Q.ret-Q.matched).mean(),trim3=np.sort(Q.improve)[:-3].mean() if len(Q)>3 else np.nan))
S=pd.DataFrame(summary);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(conditions).to_csv(O/'conditions.csv',index=False)
print(S.query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(pd.DataFrame(conditions).query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
result=dict(rows=len(B),raw_dates=len(raw_j),original_dates=len(V),stocks=972);(O/'result.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
