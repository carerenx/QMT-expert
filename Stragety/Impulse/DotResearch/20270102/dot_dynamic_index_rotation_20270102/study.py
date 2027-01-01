from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_index_rotation_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_dynamic_index_rotation_20270102'
A=np.load(R/'dot_dynamic_industry_index_20270102'/'asof_membership.npz');assert list(A['codes'])==C and list(A['dates'][:len(d)])==list(d.strftime('%Y-%m-%d'));large=A['hs300'][:len(d)].astype(bool);small=A['zz500'][:len(d)].astype(bool);valid=A['valid'][:len(d)]
D=pd.DataFrame(hc);r20=D.pct_change(20,fill_method=None).to_numpy();e3=ns['F']['510300'].reindex(d);e5=ns['F']['510500'].reindex(d);assert e3.adj.notna().all() and e5.adj.notna().all()
e20=np.stack([e3.adj.pct_change(20),e5.adj.pct_change(20)],axis=1);broad=(e3.adj.pct_change(20)+e5.adj.pct_change(20))/2
features=[]
for j in range(40,len(d)):
 q=np.isfinite(r20[j]);a=q&large[j];b=q&small[j];sa=q&large[0];sb=q&small[0];n=[a.sum(),b.sum(),sa.sum(),sb.sum()]
 if min(n)<100 or not valid[j,1:].all():continue
 br=np.array([(r20[j,z]>0).mean() for z in [a,b,sa,sb]]);med=np.array([np.median(r20[j,z]) for z in [a,b,sa,sb]])
 state='bull' if broad.iloc[j]>0 and br[:2].mean()>=.6 else 'bear' if broad.iloc[j]<0 and br[:2].mean()<=.4 else 'mixed'
 features.append(dict(j=j,date=str(d[j].date()),nlarge=n[0],nsmall=n[1],nstaticlarge=n[2],nstaticsmall=n[3],brlarge=br[0],brsmall=br[1],staticlarge=br[2],staticsmall=br[3],medlarge=med[0],medsmall=med[1],staticmedlarge=med[2],staticmedsmall=med[3],etf_large=e20[j,0],etf_small=e20[j,1],state=state))
F=pd.DataFrame(features).set_index('j');F.to_csv(O/'feature_audit.csv',index=False);anchor=d.searchsorted('2021-01-01');paths=[]
for h in [5,20]:
 for clock in [0,h//2]:
  for j in range(anchor+clock,len(d)-h-1,h):
   if j not in F.index:continue
   a=F.loc[j];e=j+1;t=e+h;ret=np.array([e3.adj_open.iloc[t]/e3.adj_open.iloc[e]-1,e5.adj_open.iloc[t]/e5.adj_open.iloc[e]-1])
   # Signal observed close j. All arms hold fixed h, next open. Compare same dates; fixed 20bp round trip.
   weights={'large':[1,0],'small':[0,1],'equal':[.5,.5],'etf_momentum':[1,0] if a.etf_large>=a.etf_small else [0,1],'dynamic_breadth':[1,0] if a.brlarge>=a.brsmall else [0,1],'static_breadth':[1,0] if a.staticlarge>=a.staticsmall else [0,1],'dynamic_median':[1,0] if a.medlarge>=a.medsmall else [0,1],'static_median':[1,0] if a.staticmedlarge>=a.staticmedsmall else [0,1]}
   for name in ['equal','etf_momentum','dynamic_breadth','static_breadth']:
    weights['nonbear_'+name]=weights[name] if a.state!='bear' else [0,0]
   for name,w in weights.items():
    w=np.array(w);net=float((ret*w).sum()-.002*w.sum());eq=float(ret.mean()-.002)
    paths.append(dict(h=h,clock=clock,j=j,date=a.date,state=a.state,policy=name,net=net,equal=eq,alpha=net-eq,invested=w.sum(),large=w[0],small=w[1]))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False)
out=[]
for (h,clock,pol),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  if V.empty:continue
  z=V.sort_values('j');nav=np.r_[1,np.cumprod(1+z.net.to_numpy())];eq=np.r_[1,np.cumprod(1+z.equal.to_numpy())];n=len(z);out.append(dict(h=h,clock=clock,policy=pol,period=per,n=n,invested=z.invested.mean(),mean=z.net.mean(),alpha=z.alpha.mean(),trim3=np.sort(z.alpha)[:-3].mean() if n>3 else np.nan,total=nav[-1]-1,equal_total=eq[-1]-1,cycle_dd=(nav/np.maximum.accumulate(nav)-1).min()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
Q=P.groupby(['h','clock','state','policy']).agg(n=('net','size'),mean=('net','mean'),alpha=('alpha','mean')).reset_index();Q.to_csv(O/'state_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(dates=len(F),paths=len(P),same_dynamic_static_breadth=int(((F.brlarge>=F.brsmall)==(F.staticlarge>=F.staticsmall)).sum()),dynamic_static_diff=int(((F.brlarge>=F.brsmall)!=(F.staticlarge>=F.staticsmall)).sum()),min_mapped_large=int(F.nlarge.min()),min_mapped_small=int(F.nsmall.min())),indent=2))
print(S.query("period=='all' and policy in ['equal','etf_momentum','dynamic_breadth','static_breadth','dynamic_median','static_median','nonbear_dynamic_breadth','nonbear_equal']")[['h','clock','policy','n','mean','alpha','trim3','total','cycle_dd']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

