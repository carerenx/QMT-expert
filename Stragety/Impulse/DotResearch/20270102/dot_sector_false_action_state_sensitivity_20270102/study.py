from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_sector_false_action_state_sensitivity_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'research/dot_sector_etf_actual_daily_source_20270102';A=R/'research/dot_sector_etf_continuous_allocation_20270102';N=pd.read_csv(P/'adjusted_daily.csv',dtype={'code':str});B=pd.read_csv(A/'benchmark_daily.csv',dtype={'code':str});Q=pd.concat([N[['code','date','signal_index','close','amount']],B[['code','date','signal_index','close','amount']]]);codes=['512000','512480','512170','512660','512690','512800','510300'];cal=sorted(B.date.unique());di={d:i for i,d in enumerate(cal)};n=len(cal);ix=di['2021-06-24'];c=3
protocol=dict(scope='Data-contamination sensitivity, deliberately FALSE vendor 512660 2021-06-24 1:4 rejected by actual issuer annual report no split and traded reference. Inject only this untrue factor into model signal path as counterexample, not real data or strategy performance. Count resulting frozen 5/20/60/120-day sector ranks, dispersion state and scheduled continuous target maps, and phantom valuations if blindly multiplying actual holdings. Original verified raw remains unchanged. Demonstrate fail-closed reference normalization and official disclosure verification, no new trades or future outcome optimization.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
px=Q.pivot(index='date',columns='code',values='signal_index').reindex(index=cal,columns=codes).to_numpy();bad=px.copy();bad[ix:,c]*=4;cl=Q.pivot(index='date',columns='code',values='close').reindex(index=cal,columns=codes).to_numpy();amount=Q.pivot(index='date',columns='code',values='amount').reindex(index=cal,columns=codes).to_numpy();br=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal);sets={'six':np.arange(6),'A':np.array([0,1,2]),'B':np.array([3,4,5])}
def fm(x,h):
 r=np.full((n,7),np.nan);v=r.copy()
 for j in range(h,n):
  ok=np.isfinite(x[j-h:j+1]).all(0);r[j,ok]=x[j,ok]/x[j-h,ok]-1;v[j,ok]=np.std(np.diff(np.log(x[j-h:j+1,ok]),axis=0),axis=0)*np.sqrt(252)
 return r,v
F={h:fm(px,h) for h in [5,20,60,120]};G={h:fm(bad,h) for h in [5,20,60,120]};rows=[]
for group,ii in sets.items():
 for h in (5,20,60,120):
  r,v=F[h];rb,vb=G[h]
  for j in range(ix,min(n,ix+h+125)):
   if not np.isfinite(np.r_[r[j,ii],rb[j,ii],v[j,ii],vb[j,ii]]).all():continue
   top=tuple(ii[np.argsort(-r[j,ii],kind='stable')[:2]]);topb=tuple(ii[np.argsort(-rb[j,ii],kind='stable')[:2]]);bot=tuple(ii[np.argsort(r[j,ii],kind='stable')[:2]]);botb=tuple(ii[np.argsort(rb[j,ii],kind='stable')[:2]]);toprisk=tuple(ii[np.argsort(-r[j,ii]/np.maximum(v[j,ii],.01),kind='stable')[:2]]);topriskb=tuple(ii[np.argsort(-rb[j,ii]/np.maximum(vb[j,ii],.01),kind='stable')[:2]])
   rows.append(dict(group=group,h=h,date=cal[j],changed_top=set(top)!=set(topb),changed_bottom=set(bot)!=set(botb),changed_riskmom=set(toprisk)!=set(topriskb),correct_top=' '.join(codes[k] for k in top),false_top=' '.join(codes[k] for k in topb),actual_r=float(r[j,c]),false_r=float(rb[j,c]),actual_vol=float(v[j,c]),false_vol=float(vb[j,c])))
T=pd.DataFrame(rows);T.to_csv(O/'rank_contamination.csv',index=False)
# State dispersion threshold computed from prior120 only. Show duration of contamination of rolling quantile itself.
Z=[]
for group,ii in sets.items():
 r=F[5][0];rb=G[5][0];d=np.std(r[:,ii],axis=1);db=np.std(rb[:,ii],axis=1);p=pd.Series(d).rolling(120,min_periods=100).quantile(.8).shift(1).to_numpy();pb=pd.Series(db).rolling(120,min_periods=100).quantile(.8).shift(1).to_numpy()
 for j in range(ix,min(n,ix+130)):
  if not np.isfinite([d[j],db[j],p[j],pb[j]]).all():continue
  Z.append(dict(group=group,date=cal[j],actual_disp=d[j],false_disp=db[j],actual_threshold=p[j],false_threshold=pb[j],changed_high=bool((d[j]>=p[j])!=(db[j]>=pb[j])),changed_threshold=abs(p[j]-pb[j])>1e-12))
pd.DataFrame(Z).to_csv(O/'dispersion_contamination.csv',index=False)
# Actual primary simulated share inventory on previous day from original recorded order paths, no fake order.
J=pd.read_csv(A/'primary_orders.csv',dtype={'code':str});J=J[(J.code=='512660')&(J.date<'2021-06-24')];acts=pd.read_csv(A/'primary_actions.csv',dtype={'code':str});assert acts[(acts.code=='512660')&(acts.date<'2021-06-24')].empty
val=[]
for key,W in J.groupby(['clock','scenario','arm']):
 qty=int((W.side*W.qty).sum());assert qty>=0
 if qty:val.append(dict(clock=key[0],scenario=key[1],arm=key[2],shares=qty,traded_close=cl[ix,c],original_mark=qty*cl[ix,c],false_mark=qty*4*cl[ix,c],phantom_pnl=qty*3*cl[ix,c],phantom_pct_initial=qty*3*cl[ix,c]/50000))
pd.DataFrame(val).to_csv(O/'phantom_inventory.csv',index=False)
U=T.groupby(['group','h']).agg(dates=('date','size'),changed_top=('changed_top','sum'),changed_bottom=('changed_bottom','sum'),changed_riskmom=('changed_riskmom','sum'),max_false_r=('false_r','max'),max_false_vol=('false_vol','max')).reset_index();U.to_csv(O/'rank_summary.csv',index=False);D0=pd.DataFrame(Z).groupby('group').agg(days=('date','size'),threshold_changed=('changed_threshold','sum'),state_changed=('changed_high','sum')).reset_index();D0.to_csv(O/'dispersion_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(false_action_date='2021-06-24',actual_open_gap=1.168/1.170-1,false_gap=1.168/(1.170/4)-1,rank_rows=len(T),phantom_accounts=len(val),max_phantom=float(max([x['phantom_pnl'] for x in val],default=0.))),indent=2));print(U.to_string(index=False));print(D0.to_string(index=False));print(pd.DataFrame(val).head(12).to_string(index=False),flush=True)

