from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_participation_20270102';O.mkdir(exist_ok=True)
s=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf-8-sig').split('allrows=[];sentinel={}')[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_participation_20270102"').replace('start=days.get_loc("2021-01-06"); sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','start=days.get_loc("2020-02-10"); sched=np.arange(start,len(days)-10);end=sched+10;N=len(sched)')
s=s.replace('return dict(r10=r10[sched]', '''rr=scale[sched]*p[sched,30]/adj[sched-10]-1
 return dict(r10am=rr,liq=liq[sched],r3f=(scale[sched+3]*p[sched+3,40])/(scale[sched]*p[sched,41])-1,r10=r10[sched]''')
exec(compile(s,'reader','exec'),globals())
D=pd.Index(days[sched].strftime('%Y-%m-%d')); S=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day').reindex(D)
codes=[];group=[];arr=[]
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cs)==n and not set(cs)&set(codes)
 ac=actions(f)
 for c in cs:arr.append(read(c,f,ac));codes.append(c);group.append(g)
 print(g,len(cs),flush=True)
G=np.array(group);C=np.array(codes);A={k:np.stack([x[k] for x in arr],axis=1) for k in arr[0]};del arr
rows=[]
for g,fp,n in folders:
 peer=G!=g;target=~peer
 q=A['qual'];qpeer=q[:,peer];rr=A['r10am'][:,peer]
 med=np.nanmedian(np.where(qpeer,rr,np.nan),axis=1)
 breadth=((rr>0)&qpeer).sum(1)/np.maximum(qpeer.sum(1),1)
 gap=EF['r10am']-med
 lo=pd.Series(gap).rolling(120,min_periods=120).quantile(.2).shift(1).to_numpy()
 hi=pd.Series(gap).rolling(120,min_periods=120).quantile(.8).shift(1).to_numpy()
 for j in range(len(D)):
  if D[j]<'2021-01-06' or not np.isfinite(lo[j]) or not np.isfinite(hi[j]):continue
  # freeze dislocation states; sign determines mechanism; median relative lag by upper/lower quintile.
  state='index_led' if gap[j]>hi[j] and gap[j]>0 and EF['r10am'][j]>0 and breadth[j]<.5 else 'stocks_led' if gap[j]<lo[j] and gap[j]<0 and EF['r10am'][j]<0 and breadth[j]>.5 else 'other'
  ix=np.flatnonzero(q[j]&target)
  if len(ix)<10:continue
  # Fixed broad/ETF, liquidity quintiles to capture size-proxy channel; high/low turnover only known prior day.
  k=max(5,len(ix)//5);order=sorted(ix,key=lambda i:(A['liq'][j,i],C[i]));low=np.array(order[:k]);high=np.array(order[-k:])
  row=dict(group=g,date=D[j],j=j,state=state,cash=bool(S.eligible.iloc[j]),etf_r10=EF['r10am'][j],peer_median=med[j],breadth=breadth[j],gap=gap[j],q20=lo[j],q80=hi[j],n=len(ix),low_n=k,high_n=k,low_cap=A['cap'][j,low].mean(),high_cap=A['cap'][j,high].mean(),low_codes=' '.join(C[low]),high_codes=' '.join(C[high]))
  for h,key in [(10,'returns'),(3,'r3f')]:
   rr0=A[key][j]
   row.update({f'etf{h}':EF[key][j],f'whole{h}':rr0[ix].mean(),f'low{h}':rr0[low].mean(),f'high{h}':rr0[high].mean()})
  rows.append(row)
B=pd.DataFrame(rows);B.to_csv(O/'daily_panel.csv',index=False)
# Primary test: difference of net stock vs ETF in index-led and stock-led; controls with same sign of ETF trend.
out=[]; contrast=[]
for scope,W in [('cash',B[B.cash]),('all',B)]:
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
  for h in [10,3]:
   for g,X in [('ALL',V)]+list(V.groupby('group')):
    for st,Y in X.groupby('state'):
     for arm,cost in [('etf',.002),('whole',.006),('low',.006),('high',.006)]:
      Q=Y.assign(net=Y[f'{arm}{h}']-cost,alpha=Y[f'{arm}{h}']-cost-Y[f'etf{h}']+.002,rel=Y[f'{arm}{h}']-Y[f'whole{h}']-cost+.006).groupby('date')[['net','alpha','rel']].mean()
      out.append(dict(scope=scope,period=per,h=h,group=g,state=st,arm=arm,n=len(Y),dates=len(Q),net=Q.net.mean(),alpha=Q.alpha.mean(),rel=Q.rel.mean(),trim3=np.sort(Q.alpha)[:-3].mean() if len(Q)>3 else np.nan))
   for st,sign in [('index_led',1),('stocks_led',-1)]:
    X=V[(V.etf_r10*sign>0)&V.state.isin([st,'other'])].copy()
    for arm in ['whole','low','high']:
     Q=X.assign(a=X[f'{arm}{h}']-.006-X[f'etf{h}']+.002,signal=X.state==st).groupby(['j','date','signal']).a.mean().reset_index();Q['block']=Q.j//20
     z=Q.groupby(['block','signal']).a.agg(['sum','count']).unstack(fill_value=0).reindex(columns=pd.MultiIndex.from_product([['sum','count'],[False,True]]),fill_value=0).values
     if not len(z) or z[:,2].sum()==0 or z[:,3].sum()==0:continue
     rng=np.random.default_rng(904+h);idx=rng.integers(0,len(z),(5000,len(z)));v=z[idx].sum(1);ok=(v[:,2]>0)&(v[:,3]>0);boot=v[ok,1]/v[ok,3]-v[ok,0]/v[ok,2];t=z.sum(0)
     contrast.append(dict(scope=scope,period=per,h=h,state=st,arm=arm,signal_dates=int(t[3]),control_dates=int(t[2]),signal=t[1]/t[3],control=t[0]/t[2],diff=t[1]/t[3]-t[0]/t[2],lo=np.quantile(boot,.025),hi=np.quantile(boot,.975)))
pd.DataFrame(out).to_csv(O/'conditioned.csv',index=False);pd.DataFrame(contrast).to_csv(O/'contrast.csv',index=False)
# fixed nonoverlap two calendar clocks anchored at 2021-01-06, cash if state not present or pulse priority.
paths=[];startj=int(B.j.min())
for (g,),X in []:pass
for g,X in B.groupby('group'):
 for clock in [0,5]:
  Y=X[(X.j-startj-clock)%10==0]
  for scope,V in [('cash',Y[Y.cash]),('all',Y)]:
   for r in V.itertuples():
    for policy in ['catchup','continuation','size_catchup','size_continuation']:
     if r.state=='other':arm='cash'
     elif policy=='catchup':arm='whole' if r.state=='index_led' else 'etf'
     elif policy=='continuation':arm='etf' if r.state=='index_led' else 'whole'
     elif policy=='size_catchup':arm='low' if r.state=='index_led' else 'etf'
     else:arm='etf' if r.state=='index_led' else 'low'
     cost=0 if arm=='cash' else .002 if arm=='etf' else .006
     net=0 if arm=='cash' else getattr(r,f'{arm}10')-cost
     paths.append(dict(group=g,clock=clock,scope=scope,policy=policy,date=r.date,j=r.j,state=r.state,arm=arm,net=net,matched_etf=0 if arm=='cash' else r.etf10-.002,matched_whole=0 if arm=='cash' else r.whole10-.006,cap=getattr(r,arm+'_cap',np.nan)))
P=pd.DataFrame(paths);P.to_csv(O/'policy_paths.csv',index=False)
summ=[]
for (scope,clock,policy),Z in P.groupby(['scope','clock','policy']):
 for per,V in [('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01']),('all',Z)]:
  for g,Y in [('ALL',V)]+list(V.groupby('group')):
   Y=Y[Y.arm!='cash']
   if Y.empty:continue
   Q=Y.assign(a=Y.net-Y.matched_etf,b=Y.net-Y.matched_whole).groupby('date')[['net','a','b']].mean()
   summ.append(dict(scope=scope,clock=clock,policy=policy,period=per,group=g,n=len(Y),dates=len(Q),net=Q.net.mean(),etf_alpha=Q.a.mean(),whole_alpha=Q.b.mean(),trim3=np.sort(Q.net)[:-3].mean() if len(Q)>3 else np.nan,cap=Y.cap.mean()))
SS=pd.DataFrame(summ);SS.to_csv(O/'policy_summary.csv',index=False)
print(pd.DataFrame(contrast).query("scope=='cash' and h==10").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(SS.query("scope=='cash' and group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
result=dict(stocks=len(C),rows=len(B),paths=len(P),states=B.state.value_counts().to_dict(),first=B.date.min(),last=B.date.max());(O/'result.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result)
