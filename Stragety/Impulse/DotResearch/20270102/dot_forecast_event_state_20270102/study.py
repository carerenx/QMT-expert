from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_forecast_event_state_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
F=R/'dot_tdx_fundamental_20270102';P0=R/'dot_forecast_disclosure_20270102'/'forecast_signals.parquet';P=pq.read_table(P0).to_pandas();assert len(P)==36797
Q=pq.read_table(F/'financial_selected.parquet',columns=['instrument','report','announce','FN96','FN40']).to_pandas();old=Q.rename(columns={'report':'prior_report','announce':'prior_announce','FN96':'prior_profit','FN40':'prior_asset'})
P['prior_report']=P.target-pd.DateOffset(years=1);P=P.merge(old,on=['instrument','prior_report'],how='left',validate='many_to_one')
present=Q[['instrument','report','announce']].rename(columns={'report':'target','announce':'target_ann'});P=P.merge(present,on=['instrument','target'],how='left',validate='many_to_one')
I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;ind=np.array([I.get(c[3:],'unknown') for c in C]);Cmap={c:i for i,c in enumerate(C)}
T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(T['codes'])==C and list(T['dates'])==list(d.strftime('%Y-%m-%d'));cap=rawclose*T['total']
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();r1=(D/D.shift(1)-1).to_numpy();er20=etf.adj.pct_change(20).to_numpy();er1=etf.adj.pct_change().to_numpy()
events=[];skip={}
def add(row,kind,date,category,width,impact):
 j=d.searchsorted(date,side='right')
 if j>=len(d)-26 or j<d.searchsorted('2021-01-01'):return
 # Formal report already known by this signal means the forecast/flash has no anticipation value.
 if pd.notna(row.target_ann) and row.target_ann<=d[j]:return
 if pd.isna(row.prior_announce) or row.prior_announce>=date or not np.isfinite(row.prior_asset) or row.prior_asset<=1e6:return
 k=Cmap.get(row.instrument)
 if k is None or not eligible[j,k] or ind[k]=='unknown' or not np.isfinite([cap[j,k],r20[j,k],r1[j,k],vol[j,k]]).all() or cap[j,k]<=0:return
 events.append(dict(j=j,k=k,kind=kind,announcement=str(date.date()),category=category,width=width,impact=impact))
for z in P.itertuples():
 if z.forecast_valid:
  lo=z.FN317*1e4;hi=z.FN318*1e4;prior=z.prior_profit;a=z.prior_asset
  if np.isfinite([prior,a]).all() and a>0:
   cat='turnaround' if prior<0 and lo>0 else 'persistent_loss' if prior<0 and hi<0 else 'strong_positive' if lo>prior+.02*a and lo>0 else 'strong_negative' if hi<prior-.02*a or (prior>=0 and hi<0) else 'other'
   add(z,'forecast',z.forecast_date,cat,'narrow' if (hi-lo)/a<=.01 else 'wide',((lo+hi)/2-prior)/a)
 if z.flash_valid:
  actual=z.FN287;has=z.forecast_valid and z.forecast_date<z.flash_date
  if has:
   lo=z.FN317*1e4;hi=z.FN318*1e4
   cat='above_range' if actual>hi else 'below_range' if actual<lo else 'inside_range';impact=(actual-(lo+hi)/2)/z.prior_asset if z.prior_asset>0 else np.nan
  else:cat='no_prior_forecast';impact=(actual-z.prior_profit)/z.prior_asset if z.prior_asset>0 else np.nan
  add(z,'flash',z.flash_date,cat,'na',impact)
E=pd.DataFrame(events)
# Control exclusion uses every known published forecast, flash or actual report, including events that failed our candidate data filters.
all_known={}
for z in P.itertuples():
 for flag,date in [(z.forecast_valid,z.forecast_date),(z.flash_valid,z.flash_date)]:
  if flag and z.instrument in Cmap:
   jj=d.searchsorted(date,side='right')
   if jj<len(d):all_known.setdefault(jj,set()).add(Cmap[z.instrument])
for z in Q.itertuples():
 if z.instrument in Cmap:
  jj=d.searchsorted(z.announce,side='right')
  if jj<len(d):all_known.setdefault(jj,set()).add(Cmap[z.instrument])

for h in [5,12,20]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;out=np.full(len(C),np.nan)
  for k in range(entry+h,entry+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(entry+h+5,entry-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=rr[v]-.006
 labels[h]=(ret,filled,settled)
paths=[];matched=0
for j,Z0 in E.groupby('j'):
 p0=eligible[j]&np.isfinite(r20[j]);bb={}
 for g in range(5):
  x=p0&(G!=g);bb[g]=float((r20[j,x]>0).mean()) if x.sum()>=300 else np.nan
 pool=eligible[j]&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(vol[j])&np.isfinite(r20[j])
 pool[list(all_known.get(j,set()))]=False
 for z in Z0.itertuples():
  k=z.k;g=G[k];b=bb[g];e=er20[j]
  if not np.isfinite([b,e]).all():continue
  ix=np.flatnonzero(pool&(G==g)&(ind==ind[k]))
  if len(ix)<3:continue
  nn=sorted(ix,key=lambda a:(abs(np.log(cap[j,a]/cap[j,k])),C[a]))[:10]
  vs=np.nanstd(vol[j,ix]);rs=np.nanstd(r20[j,ix])
  c=min(nn,key=lambda a:(abs(vol[j,a]-vol[j,k])/max(vs,.002)+abs(r20[j,a]-r20[j,k])/max(rs,.02),C[a]))
  state='bull' if e>0 and b>=.6 else 'bear' if e<0 and b<=.4 else 'mixed';reaction=r1[j,k]-er1[j];react='positive' if reaction>=.01 else 'negative' if reaction<=-.01 else 'neutral'
  matched+=1
  for h in [5,12,20]:
   rt,filled,settled=labels[h];ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
   paths.append(dict(kind=z.kind,category=z.category,width=z.width,impact=z.impact,state=state,reaction=react,date=str(d[j].date()),announcement=z.announcement,group=int(g),h=h,net=float(rt[j,k]),control=float(rt[j,c]),etf=float(ef),delta=float(rt[j,k]-rt[j,c]),stock=C[k],matched_stock=C[c],filled=int(filled[j,k]),settled=int(settled[j,k]),control_filled=int(filled[j,c]),control_settled=int(settled[j,c])))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);rows=[]
for per,V in [('all',P),('early',P[P.date<'2024-01-01']),('recent',P[(P.date>='2024-01-01')&(P.date<='2026-08-06')]),('late',P[P.date>'2026-08-06'])]:
 for scope,keys in [('category',['h','kind','category']),('state',['h','kind','category','state']),('reaction',['h','kind','category','reaction']),('state_reaction',['h','kind','category','state','reaction']),('width',['h','kind','category','width'])]:
  for k,W in V.groupby(keys,dropna=False):
   Q=W.groupby('date')[['net','control','etf','delta']].mean();a=Q.delta.to_numpy();r=Q.net.to_numpy();rows.append(dict(zip(keys,k),scope=scope,period=per,events=len(W),dates=len(Q),net=r.mean(),control=Q.control.mean(),alpha=a.mean(),etf_alpha=(Q.net-Q.etf).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,win=(a>0).mean(),unfilled=int(len(W)-W.filled.sum()),unsettled=int(W.filled.sum()-W.settled.sum())))
S=pd.DataFrame(rows);S.to_csv(O/'summary.csv',index=False)
print(S.query("scope=='category' and period in ['all','recent']")[['h','kind','category','period','events','dates','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(candidate_events=len(E),matched_events=matched,paths=len(P),dates=P.date.nunique(),source_sha=hashlib.sha256(P0.read_bytes()).hexdigest()),indent=2))
