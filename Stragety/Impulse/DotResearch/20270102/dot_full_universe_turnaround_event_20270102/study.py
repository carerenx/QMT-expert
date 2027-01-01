from pathlib import Path
import pandas as pd,numpy as np,sys,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_full_universe_turnaround_event_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(U/'raw_daily.npz');M=np.load(U/'monthly.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:i for i,c in enumerate(C)};fixed=A['fixed'];d=pd.DatetimeIndex(pd.to_datetime(A['dates']));md=pd.DatetimeIndex(pd.to_datetime(M['dates']));mi=d.get_indexer(md);n=len(C);shape=(len(d),n);rc=A['close'];ra=A['amount'];valid=A['valid'];ro=A['open'];AC=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];Q=pd.DataFrame(np.where(valid,AC,np.nan));r1=Q.pct_change(fill_method=None).to_numpy();r20=Q.pct_change(20,fill_method=None).to_numpy();vol=np.log(Q).diff().rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(np.where(valid,ra,np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy()
# Historical latest actual monthly status known strictly prior to decision, not today's ST. Added group cannot claim daily ST verified.
st=M['st'];present=M['present'];known=np.zeros(shape,bool);age=np.full(len(d),999,int)
for i,j in enumerate(mi):
 end=mi[i+1] if i+1<len(mi) else len(d)-1;known[j+1:end+1]=present[i]&(st[i]==0);age[j+1:end+1]=np.arange(1,end-j+1)
elig=known&valid&(rc>=3)&(rc<=90)&np.isfinite(vol)&(vol>0)&(liq>=1e8)&np.isfinite(r20)&np.isfinite(r1)
buy=valid&np.isfinite(ref)&(ref>0)&(abs(ro/ref-1)<.047)&np.isfinite(AO);sell=buy.copy()
# Actual historical quarterly industry, conservative effective next trading day.
D0=R/'dot_dynamic_industry_index_20270102';m=json.loads((D0/'source_manifest.json').read_text());ind=np.zeros(shape,np.int16)
for i,dd in enumerate(m['dates']):
 j0=d.searchsorted(dd,side='right');j1=d.searchsorted(m['dates'][i+1],side='right') if i+1<len(m['dates']) else len(d);q=pd.read_csv(D0/'raw'/f'industry_{dd}.csv',dtype=str).fillna('');q=q[q.code.isin(cm)];q['ind']=q.industry.str.extract(r'^([A-Z][0-9]{2})',expand=False);q=q[q.ind.notna()]
 for z in q.itertuples():ind[j0:j1,cm[z.code]]=(ord(z.ind[0])-64)*100+int(z.ind[1:])
# 120-day lagged size available at decision.
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(cm)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])]
GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);T=np.full(shape,np.nan,np.float32)
for c,W in GB.groupby('instrument'):
 ix=pd.DatetimeIndex(W.date+pd.Timedelta(days=120)).searchsorted(d,side='right')-1;q=ix>=0;T[q,cm[c]]=W.total.to_numpy()[ix[q]]
cap=rc*T;G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);etf=ns['F']['510300'].reindex(d);er20=etf.adj.pct_change(20).to_numpy();er1=etf.adj.pct_change().to_numpy()
F=R/'dot_full_universe_forecast_20270102'/'forecast_signals.parquet';P=pq.read_table(F).to_pandas();Q=pq.read_table(R/'dot_full_universe_financial_20270102'/'full_selected.parquet',columns=['instrument','report','announce','FN96','FN40']).to_pandas();prior=Q.rename(columns={'report':'prior_report','announce':'prior_announce','FN96':'prior_profit','FN40':'prior_asset'});P['prior_report']=P.target-pd.DateOffset(years=1);P=P.merge(prior,on=['instrument','prior_report'],how='left',validate='many_to_one').merge(Q[['instrument','report','announce']].rename(columns={'report':'target','announce':'actual_ann'}),on=['instrument','target'],how='left',validate='many_to_one')
P=P[P.forecast_valid&(P.FN317>0)&(P.prior_profit<0)&(P.prior_announce<P.forecast_date)&(P.prior_asset>1e6)].copy();P['j']=d.searchsorted(pd.DatetimeIndex(P.forecast_date),side='right');P['k']=P.instrument.map(cm)
P=P[P.k.notna()&(P.j>=61)&(P.j<len(d)-18)].copy();P.k=P.k.astype(int)
# All contemporaneous announcements must be excluded from no-news comparison, not only qualifying ones.
all_known={};F0=pq.read_table(F).to_pandas()
for W0,datecol in [(F0[F0.forecast_valid],'forecast_date'),(F0[F0.flash_valid],'flash_date'),(Q,'announce')]:
 for z in W0[['instrument',datecol]].itertuples(index=False):
  k=cm.get(z[0]);j=d.searchsorted(z[1],side='right')
  if k is not None and j<len(d):all_known.setdefault(j,set()).add(k)
out=[]
for j,W in P.groupby('j'):
 pool=elig[j]&np.isfinite(cap[j])&(cap[j]>0)&(ind[j]>0);pool[list(all_known.get(j,set()))]=False;bb={}
 for g in range(5):
  p=elig[j]&(G!=g);bb[g]=float((r20[j,p]>0).mean()) if p.sum()>=300 else np.nan
 for z in W.itertuples():
  k=z.k;g=G[k]
  if pd.notna(z.actual_ann) and z.actual_ann<=d[j]:continue
  if not elig[j,k] or not np.isfinite(cap[j,k]) or cap[j,k]<=0 or ind[j,k]==0 or not np.isfinite(bb[g]):continue
  state='bull' if er20[j]>0 and bb[g]>=.6 else 'bear' if er20[j]<0 and bb[g]<=.4 else 'mixed';reaction=r1[j,k]-er1[j]
  # Same fixed original candidate gate, not adjusted after viewing new data.
  if state!='bear' or reaction<.01:continue
  ix=np.flatnonzero(pool&(G==g)&(ind[j]==ind[j,k])&(fixed==fixed[k]));c=-1
  if len(ix)>=3:
   nn=sorted(ix,key=lambda a:(abs(np.log(cap[j,a]/cap[j,k])),C[a]))[:10];vs=np.nanstd(vol[j,ix]);rs=np.nanstd(r20[j,ix]);c=min(nn,key=lambda a:(abs(vol[j,a]-vol[j,k])/max(vs,.002)+abs(r20[j,a]-r20[j,k])/max(rs,.02),C[a]))
  for h in [5,12]:
   e=j+1;t=e+h;end=min(t+5,len(d)-1)
   if t>=len(d):continue
   def ret(a):
    if not buy[e,a]:return 0.,False,False
    ix=next((i for i in range(t,end+1) if sell[i,a] and seg[i,a]==seg[e,a]),None)
    if ix is not None:return AO[ix,a]/AO[e,a]-1-.006,True,True
    ix=next((i for i in range(end,e-1,-1) if np.isfinite(AC[i,a]) and seg[i,a]==seg[e,a]),None);return (AC[ix,a]/AO[e,a]-1-.006 if ix is not None else np.nan),True,False
   n,f,s=ret(k);cn,cf,cs=ret(c) if c>=0 else (np.nan,False,False);ef=etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002
   out.append(dict(date=str(d[j].date()),announcement=str(z.forecast_date.date()),stock=C[k],scope='fixed' if fixed[k] else 'added',group=int(g),h=h,net=n,control=cn,etf=ef,matched=C[c] if c>=0 else '',filled=f,settled=s,control_filled=cf,control_settled=cs,st_age=int(age[j])))
P=pd.DataFrame(out);P.to_csv(O/'paths_local.csv',index=False);rows=[]
for (h,scope),W in P.groupby(['h','scope']):
 for per,V in [('2020',W[W.date<'2021-01-01']),('early',W[(W.date>='2021-01-01')&(W.date<'2024-01-01')]),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06']),('all',W[W.date>='2021-01-01'])]:
  if V.empty:continue
  Q=V.groupby('date')[['net','etf']].mean();X=V[V.matched!=''].groupby('date')[['net','control']].mean();a=X.net-X.control;rows.append(dict(h=h,scope=scope,period=per,events=len(V),dates=len(Q),net=Q.net.mean(),etf_alpha=(Q.net-Q.etf).mean(),matched_dates=len(X),matched_alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,unfilled=int((~V.filled).sum()),unsettled=int((V.filled&~V.settled).sum()),max_status_age=int(V.st_age.max())))
S=pd.DataFrame(rows);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),candidate_dates=int(P.date.nunique()),source_sha=hashlib.sha256(F.read_bytes()).hexdigest(),status='last known real month-end nonST only, prior observed; may stale, not exact daily'),indent=2));print(S.to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

