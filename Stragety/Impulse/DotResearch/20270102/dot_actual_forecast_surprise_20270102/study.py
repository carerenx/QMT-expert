from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_forecast_surprise_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_actual_forecast_surprise_20270102'
F=R/'dot_tdx_fundamental_20270102';P0=R/'dot_forecast_disclosure_20270102'/'forecast_signals.parquet';P=pq.read_table(P0).to_pandas();Q=pq.read_table(F/'financial_selected.parquet',columns=['instrument','report','announce','FN96','FN40']).to_pandas();assert len(P)==36797
actual=Q.rename(columns={'report':'target','announce':'actual_date','FN96':'actual_profit','FN40':'actual_asset'})
P=P.merge(actual,on=['instrument','target'],how='left',validate='many_to_one')
P=P[P.forecast_valid&P.actual_date.notna()&(P.forecast_date+pd.Timedelta(days=5)<=P.actual_date)&(~P.flash_valid|P.flash_date.isna()|(P.flash_date>=P.actual_date))].copy()
P['lo']=P.FN317*1e4;P['hi']=P.FN318*1e4;P['mid']=(P.lo+P.hi)/2;P['scl']=np.maximum(abs(P.mid)*.1,1e6)
P['category']=np.where(P.actual_profit>P.hi+P.scl,'material_beat',np.where(P.actual_profit<P.lo-P.scl,'material_miss',np.where((P.actual_profit>=P.lo)&(P.actual_profit<=P.hi),'inside','small_outside')))
P=P[np.isfinite(P[['lo','hi','actual_profit','mid','scl']]).all(axis=1)&(P.lo<=P.hi)].copy()
# Earliest possible knowledge after actual report day. No prior verified flash earlier. Avoid same-day public-to-close timing assumptions.
T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');A=np.load(R/'dot_dynamic_industry_index_20270102'/'asof_membership.npz');assert list(T['codes'])==C and list(A['codes'])==C;cap=rawclose*T['total'];ind=A['industry'][:len(d)];D=pd.DataFrame(hc);r20=D.pct_change(20,fill_method=None).to_numpy();r1=D.pct_change(1,fill_method=None).to_numpy();er20=etf.adj.pct_change(20).to_numpy();er1=etf.adj.pct_change().to_numpy();cm={c:i for i,c in enumerate(C)}
P['j']=d.searchsorted(pd.DatetimeIndex(P.actual_date),side='right');P['k']=P.instrument.map(cm);P=P[P.k.notna()&(P.j>=d.searchsorted('2021-01-01'))&(P.j<len(d)-26)].copy();P.k=P.k.astype(int);E=[]
for z in P.itertuples():
 j=z.j;k=z.k
 if not eligible[j,k] or ind[j,k]==0 or not np.isfinite([cap[j,k],r20[j,k],r1[j,k],vol[j,k]]).all() or cap[j,k]<=0:continue
 E.append(dict(j=j,k=k,category=z.category,announcement=str(z.actual_date.date()),forecast=str(z.forecast_date.date()),surprise=(z.actual_profit-z.mid)/max(abs(z.mid),1e6),forecast_sign=int(np.sign(z.mid)),target=str(z.target.date())))
E=pd.DataFrame(E);assert not E.duplicated(['j','k','target']).any()
# Compare material beat/miss to within-range reports of same date, same sign/proximate sector and similar pre-event market risk/size.
labels={}
for h in [5,12,20]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  e=j+1;v=buy[e];price=ho[e];filled[j]=v;out=np.full(len(C),np.nan)
  for k in range(e+h,e+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(e+h+5,e-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=rr[v]-.006
 labels[h]=(ret,filled,settled)
paths=[];pairs=[]
for j,W in E.groupby('j'):
 p0=eligible[j]&np.isfinite(r20[j]);bb={}
 for g in range(5):
  q=p0&(G!=g);bb[g]=float((r20[j,q]>0).mean()) if q.sum()>=300 else np.nan
 inside=W[W.category=='inside'];used=set()
 for z in W.sort_values(['category','k','target']).itertuples():
  k=z.k;g=G[k];b=bb[g];e=er20[j]
  if not np.isfinite([b,e]).all():continue
  st='bull' if e>0 and b>=.6 else 'bear' if e<0 and b<=.4 else 'mixed';react='positive' if r1[j,k]-er1[j]>=.01 else 'negative' if r1[j,k]-er1[j]<=-.01 else 'neutral'
  # Control is another contemporaneous report with known prior range. No selection on control future returns.
  cand=inside[(inside.forecast_sign==z.forecast_sign)&(inside.k!=k)&(inside.target==z.target)].k.unique()
  sector=ind[j,k]//100;exact=np.array([a for a in cand if ind[j,a]==ind[j,k]],dtype=int);coarse=np.array([a for a in cand if ind[j,a]//100==sector],dtype=int)
  ids=exact if len(exact) else coarse;match='industry' if len(exact) else 'sector' if len(coarse) else 'none';c=-1
  if len(ids):
   c=min(ids,key=lambda a:(abs(np.log(cap[j,a]/cap[j,k]))+abs(vol[j,a]-vol[j,k])/.02+abs(r20[j,a]-r20[j,k])/.2,C[a]))
  for h in [5,12,20]:
   rt,fill,settle=labels[h];ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
   paths.append(dict(date=str(d[j].date()),announcement=z.announcement,forecast=z.forecast,target=z.target,group=int(g),stock=C[k],category=z.category,state=st,reaction=react,h=h,net=float(rt[j,k]),etf=float(ef),match=match,control=float(rt[j,c]) if c>=0 else np.nan,matched_stock=C[c] if c>=0 else '',filled=int(fill[j,k]),settled=int(settle[j,k]),control_filled=int(fill[j,c]) if c>=0 else 0,control_settled=int(settle[j,c]) if c>=0 else 0))
P=pd.DataFrame(paths);P.to_csv(O/'paths_local.csv',index=False);out=[]
for per,V in [('all',P),('early',P[P.date<'2024-01-01']),('recent',P[(P.date>='2024-01-01')&(P.date<='2026-08-06')]),('late',P[P.date>'2026-08-06'])]:
 for scope,keys in [('category',['h','category']),('state',['h','category','state']),('state_reaction',['h','category','state','reaction'])]:
  for key,W in V.groupby(keys):
   Q=W.groupby('date')[['net','etf']].mean();M=W[W.match!='none'].groupby('date')[['net','control']].mean();a=M.net-M.control
   out.append(dict(zip(keys,key),scope=scope,period=per,events=len(W),dates=len(Q),net=Q.net.mean(),etf_alpha=(Q.net-Q.etf).mean(),matched_events=int((W.match!='none').sum()),matched_dates=len(M),matched_net=M.net.mean(),matched_alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,unfilled=int(len(W)-W.filled.sum()),unsettled=int(W.filled.sum()-W.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(all_candidates=len(E),paths=len(P),dates=int(P.date.nunique()),matched_paths=int((P.match!='none').sum()),category=E.category.value_counts().to_dict(),source_sha=hashlib.sha256(P0.read_bytes()).hexdigest()),indent=2));print(S.query("scope=='category' and period in ['all','recent']")[['h','category','period','events','dates','net','etf_alpha','matched_dates','matched_alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True);print(S.query("scope=='state' and period=='all' and h==12")[['category','state','dates','net','matched_dates','matched_alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

