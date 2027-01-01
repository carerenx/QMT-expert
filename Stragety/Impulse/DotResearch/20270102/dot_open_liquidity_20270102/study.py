from pathlib import Path
import sys, json, hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_open_liquidity_20270102';O.mkdir(exist_ok=True)
source=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf-8-sig').split('allrows=[];sentinel={}')[0]
source=source.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_open_liquidity_20270102"')
source=source.replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','sched=np.arange(start,len(days)-12);end=sched+12;N=len(sched)')
source=source.replace('return dict(r10=r10[sched]', '''op=p[sched,0]/ref[sched]-1
 morning=p[sched,30]/p[sched,0]-1
 op5=p[sched,35]/p[sched,0]-1
 ext={}
 for clock,m in [(0,30),(5,35)]:
  for h in [1,3,12]:
   ext[f'r_{clock}_{h}']=(scale[sched+h]*p[sched+h,m+10])/(scale[sched]*p[sched,m+11])-1
  ext[f'qual_{clock}']=(liq[sched]>=1e8)&(p[sched,m]>3)&(p[sched,m]<90)&(v[sched,m]>0)&(np.abs(p[sched,m]/ref[sched]-1)<.093)&np.isfinite(vol[sched])&(vol[sched]>0)
  ext[f'cap_{clock}']=(np.floor(10000/p[sched,m+11]/100)*100<=np.minimum(v[sched,m+10],v[sched,m+11])*.01)&(np.floor(10000/p[sched,m+11]/100)*100>=100)&(np.floor(10000/p[sched,m+11]/100)*100<=np.minimum(v[sched+3,m+9],v[sched+3,m+10])*.01)&(np.abs(p[sched+3,m+10]/ref[sched+3]-1)<.093)
  ext[f'morning_{clock}']=p[sched,m]/p[sched,0]-1
 return dict(**ext,op=op,r10=r10[sched]''')
exec(compile(source,'reader','exec'),globals())
D=pd.Index(days[sched].strftime('%Y-%m-%d')); S=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day').reindex(D);assert S.eligible.notna().all()
codes=[];group=[];arr=[]
for g,fpath,n in folders:
 f=R/fpath;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cs)==n and not set(cs)&set(codes)
 ac=actions(f)
 for c in cs:arr.append(read(c,f,ac));codes.append(c);group.append(g)
 print(g,len(cs),flush=True)
G=np.array(group);C=np.array(codes);A={k:np.stack([x[k] for x in arr],axis=1) for k in arr[0]};del arr
rows=[]
for g,fpath,n in folders:
 target=G==g;peer=~target
 for clock in [0,5]:
  for j in range(len(D)):
   q=A[f'qual_{clock}'][j];pq=q&peer;tq=q&target
   if tq.sum()<10 or pq.sum()<100:continue
   m=EF[f'morning_{clock}'][j];gap=EF['op'][j];breadth=(A[f'morning_{clock}'][j,pq]>0).mean()
   # Fixed mechanism (not fit): negative gap and coherent reversal by 10/10:05; control is other negative gaps.
   neg=gap<=-.005;repair=neg and m>=.003 and breadth>=.60
   # Distinguish continued selloff from mixed breadth without assuming shorting.
   selloff=neg and m<=-.003 and breadth<=.40
   positive=gap>=.005;fade=positive and m<=-.003 and breadth<=.40
   state='repair' if repair else 'selloff' if selloff else 'neg_mixed' if neg else 'fade' if fade else 'other'
   if state=='other':continue
   ix=np.flatnonzero(tq); order=sorted(ix,key=lambda k:(-A[f'morning_{clock}'][j,k],C[k])); highvol=sorted(ix,key=lambda k:(-A['vol'][j,k],C[k]))[:5];strong=order[:5];weak=order[-5:]
   row=dict(group=g,clock=clock,j=j,date=D[j],state=state,cash=bool(S.eligible.iloc[j]),raw_dip=bool(S.raw_dip.iloc[j]),raw_jump=bool(S.raw_jump.iloc[j]),gap=gap,morning=m,breadth=breadth,n_peer=int(pq.sum()),n_target=int(tq.sum()),strong_codes=' '.join(C[strong]),weak_codes=' '.join(C[weak]),vol_codes=' '.join(C[highvol]),strong_cap=A[f'cap_{clock}'][j,strong].sum(),weak_cap=A[f'cap_{clock}'][j,weak].sum(),vol_cap=A[f'cap_{clock}'][j,highvol].sum())
   for h in [1,3,12]:
    rr=A[f'r_{clock}_{h}'][j];row.update({f'etf{h}':EF[f'r_{clock}_{h}'][j],f'whole{h}':rr[ix].mean(),f'strong{h}':rr[strong].mean(),f'weak{h}':rr[weak].mean(),f'vol{h}':rr[highvol].mean()})
   rows.append(row)
B=pd.DataFrame(rows);B.to_csv(O/'events.csv',index=False)
# Conditioned analysis and nonoverlapping schedule for each state: main 3 sessions, diagnostic 1/12.
out=[];delta=[]
for clock,X in B.groupby('clock'):
 for scope,Y in [('cash',X[X.cash]),('all',X),('dip',X[X.raw_dip])]:
  for per,W in [('all',Y),('early',Y[Y.date<'2024-01-01']),('recent',Y[Y.date>='2024-01-01'])]:
   for h in [1,3,12]:
    for st,Z in W.groupby('state'):
     for g,V in [('ALL',Z)]+list(Z.groupby('group')):
      if V.empty:continue
      # state-conditioned returns include overlaps; date-equal weights for pooled group diagnostics
      T=V.copy()
      for arm,cost in [('etf',.002),('whole',.006),('strong',.006),('weak',.006),('vol',.006)]:
       T['net']=T[f'{arm}{h}']-cost;T['alpha']=T.net-(T[f'etf{h}']-.002);T['stockalpha']=T.net-(T[f'whole{h}']-.006)
       Q=T.groupby(['j','date'])[['net','alpha','stockalpha']].mean().reset_index()
       out.append(dict(clock=clock,scope=scope,period=per,state=st,h=h,group=g,arm=arm,n=len(T),dates=len(Q),mean=Q.net.mean(),alpha=Q.alpha.mean(),stockalpha=Q.stockalpha.mean(),trim3=np.sort(Q.net)[:-3].mean() if len(Q)>3 else np.nan))
    # State repair vs other negative gap controls, date-clustered via 20-session strata.
    L=W[W.state.isin(['repair','selloff','neg_mixed'])].copy()
    if L.empty:continue
    for arm,cost in [('etf',.002),('whole',.006),('strong',.006),('weak',.006),('vol',.006)]:
     Q=L.assign(net=L[f'{arm}{h}']-cost,repaired=L.state=='repair').groupby(['j','date','repaired']).net.mean().reset_index(); Q['block']=Q.j//20
     # Some groups disagree at same date; not independent: block bootstrap jointly.
     agg=Q.groupby(['block','repaired']).net.agg(['sum','count']).unstack(fill_value=0).reindex(columns=pd.MultiIndex.from_product([['sum','count'],[False,True]]),fill_value=0)
     a=agg.values
     if len(a)==0 or a[:,2].sum()==0 or a[:,3].sum()==0:continue
     rng=np.random.default_rng(720+clock+h);ix=rng.integers(0,len(a),(5000,len(a)));v=a[ix].sum(axis=1);ok=(v[:,2]>0)&(v[:,3]>0);b=v[ok,1]/v[ok,3]-v[ok,0]/v[ok,2]
     tot=a.sum(axis=0);delta.append(dict(clock=clock,scope=scope,period=per,h=h,arm=arm,repair_dates=int(tot[3]),control_dates=int(tot[2]),repair=tot[1]/tot[3],control=tot[0]/tot[2],diff=tot[1]/tot[3]-tot[0]/tot[2],lo=np.quantile(b,.025) if len(b) else np.nan,hi=np.quantile(b,.975) if len(b) else np.nan))
pd.DataFrame(out).to_csv(O/'conditioned.csv',index=False);pd.DataFrame(delta).to_csv(O/'contrast.csv',index=False)
# Nonoverlap prospective policy per group/clock/scope: all negative gaps vs repair-only.
paths=[]; summaries=[]
for (g,clock),X in B.groupby(['group','clock']):
 for scope,Y in [('cash',X[X.cash]),('all',X)]:
  for policy,eligible in [('neg_gap',Y[Y.state.isin(['repair','selloff','neg_mixed'])]),('repair',Y[Y.state=='repair']),('selloff',Y[Y.state=='selloff'])]:
   jnext=-1
   for r in eligible.sort_values('j').itertuples():
    if r.j<jnext:continue
    jnext=r.j+4
    for arm,cost in [('etf',.002),('whole',.006),('strong',.006),('weak',.006),('vol',.006)]:
     net=getattr(r,f'{arm}3')-cost;etf=r.etf3-.002
     paths.append(dict(group=g,clock=clock,scope=scope,policy=policy,date=r.date,j=r.j,state=r.state,arm=arm,net=net,etf=etf,alpha=net-etf,stockalpha=net-(r.whole3-.006),cap=getattr(r,arm+'_cap',np.nan)))
P=pd.DataFrame(paths);P.to_csv(O/'policy_paths.csv',index=False)
for (clock,scope,policy,arm),Z in P.groupby(['clock','scope','policy','arm']):
 for per,V in [('all',Z),('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01'])]:
  for g,T in [('ALL',V)]+list(V.groupby('group')):
   if T.empty:continue
   Q=T.groupby('date')[['net','alpha','stockalpha']].mean();summaries.append(dict(clock=clock,scope=scope,policy=policy,arm=arm,period=per,group=g,n=len(T),dates=len(Q),net=Q.net.mean(),alpha=Q.alpha.mean(),stockalpha=Q.stockalpha.mean(),trim3=np.sort(Q.net)[:-3].mean() if len(Q)>3 else np.nan,cap=T.cap.mean()))
S1=pd.DataFrame(summaries);S1.to_csv(O/'policy_summary.csv',index=False)
D1=pd.DataFrame(delta);print(D1.query("scope=='cash' and period in ['early','recent'] and h==3").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(S1.query("group=='ALL' and scope=='cash' and period in ['early','recent'] and policy=='repair'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
res=dict(stocks=len(C),rows=len(B),paths=len(P),period=[D[0],D[-1]],states=B.groupby(['clock','state']).size().to_dict());res['states']={str(k):int(v) for k,v in res['states'].items()};(O/'result.json').write_text(json.dumps(res,indent=2),encoding='utf8');print(res)
