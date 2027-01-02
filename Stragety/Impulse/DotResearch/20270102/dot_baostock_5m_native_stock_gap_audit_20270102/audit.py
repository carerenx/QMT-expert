from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_5m_native_stock_gap_audit_20270102';O.mkdir(exist_ok=True);S=R/'dot_baostock_5m_native_stock_gap_20270102';U=R/'dot_full_daily_actual_market_20270102';P=R/'dot_baostock_5m_etf_full_20270102'
while not (S/'result.json').exists():time.sleep(30)
m=json.loads((S/'source_manifest.json').read_text());A=np.load(U/'official_daily_safe.npz',allow_pickle=False);ci={c:k for k,c in enumerate(A['codes'])};di={c:j for j,c in enumerate(A['dates'])};dates=[d for d in A['dates'].tolist() if d>='2026-08-07'];ix=np.array([di[d] for d in dates]);assert len(dates)==99;daily0={x:A[x][ix,:] for x in ['open','high','low','close','preclose','volume','amount','trade','st']}
members=pd.read_csv(R/'v157/members.csv',dtype=str).original.dropna().tolist();codes=['510300']+members;grid=np.r_[575:691:5,785:901:5];assert len(grid)==48
bars=np.full((99,48,106,6),np.nan);observed=np.zeros((99,106),bool);quality=np.zeros((99,106),bool);strict=np.zeros((99,106),bool);price=np.full((99,106),np.nan);reference=np.full((99,106),np.nan);active=np.zeros((99,106),bool);st=np.zeros((99,106),bool);out=[];match=[]
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);E=ns['F']['510300'];E0=E.reindex(pd.to_datetime(dates));price[:,0]=E0.close;# use actual normalized ETF reference recovered from actual adjustment ratios
ref=E.close/(E.adj/E.adj.shift(1));reference[:,0]=ref.reindex(E0.index);active[:,0]=True
N=np.load(R/'dot_ths_native_late_minute_20270102/native_bars.npz');nix={d:j for j,d in enumerate(N['dates'])};NC=list(N['codes']);nci={c:k for k,c in enumerate(NC)};NB=N['bars'];NO=N['observed']
for k,c in enumerate(codes):
 sym=('sh.' if c.startswith('6') or c=='510300' else 'sz.')+c
 T=pd.read_csv((P if c=='510300' else S)/(sym+'_local.csv'),dtype={'time':str,'code':str})
 if c!='510300':
  j=ci[sym];price[:,k]=daily0['close'][:,j];reference[:,k]=daily0['preclose'][:,j];active[:,k]=daily0['trade'][:,j]==1;st[:,k]=daily0['st'][:,j]==1
  daily=np.stack([daily0[x][:,j] for x in ['open','high','low','close']],axis=1);vol=daily0['volume'][:,j];amt=daily0['amount'][:,j]
 else:daily=E0[['open','high','low','close']].to_numpy();vol=E0.volume.to_numpy();amt=E0.amount.to_numpy()
 T['clock']=T.time.str[8:10].astype(int)*60+T.time.str[10:12].astype(int)
 Td={d:V for d,V in T.groupby('date')}
 for i,d in enumerate(dates):
  W=Td.get(d);isact=active[i,k]
  if W is None:
   out.append(dict(code=c,date=d,actual_trade=bool(isact),rows=0,valid_regular=False,valid_strict=False,close_err=np.nan,hl_err=np.nan,vol_rel=np.nan,amount_rel=np.nan,invalid_avg=0));continue
  x=W[['open','high','low','close','volume','amount']].to_numpy(float)
  if len(x)!=48 or not np.array_equal(W.clock.to_numpy(),grid):
   out.append(dict(code=c,date=d,actual_trade=bool(isact),rows=len(W),valid_regular=False,valid_strict=False,close_err=np.nan,hl_err=np.nan,vol_rel=np.nan,amount_rel=np.nan,invalid_avg=0));continue
  bars[i,:,k,:]=x;observed[i,k]=True
  w=x[:,4]>0;bad=int(((x[w,5]/x[w,4]<x[w,2]-.011)|(x[w,5]/x[w,4]>x[w,1]+.011)).sum());dt=np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]]);ce=abs(dt[3]-daily[i,3]);he=abs(dt[1:3]-daily[i,1:3]).max();ve=abs(x[:,4].sum()/vol[i]-1) if vol[i]>0 else np.nan;ae=abs(x[:,5].sum()/amt[i]-1) if amt[i]>0 else np.nan
  q=bool(isact and w.any() and ce<(.0011 if c=='510300' else .0051) and ve<=.01 and ae<=.01)
  quality[i,k]=q;strict[i,k]=q and he<(.0011 if c=='510300' else .011)
  out.append(dict(code=c,date=d,actual_trade=bool(isact),rows=48,valid_regular=q,valid_strict=bool(strict[i,k]),close_err=ce,hl_err=he,vol_rel=ve,amount_rel=ae,invalid_avg=bad,actual5m_10am=x[5,3],actual5m_vol=x[5,4]))
  if d in nix and c in nci and bool(NO[nix[d],nci[c]]):
   y=NB[nix[d],:,nci[c],:];assert len(y)==241
   if np.isfinite(y[30,3]) and np.isfinite(x[5,3]):
    match.append(dict(date=d,code=c,minute_close=y[30,3],five_close=x[5,3],delta=x[5,3]-y[30,3],minute_volume=y[30,4],five_volume=x[5,4],actual_minute_eligible=bool(y[30,4]>0),five_minute_eligible=bool(x[5,4]>0),within_five=bool(x[5,2]-.0051<=y[30,3]<=x[5,1]+.0051)))
Q=pd.DataFrame(out);Q.to_csv(O/'daily_audit_local.csv',index=False);M=pd.DataFrame(match);M.to_csv(O/'minute_overlap_local.csv',index=False)
sumrows=[]
for scope,T in [('all',Q),('ETF',Q[Q.code=='510300']),('stock',Q[Q.code!='510300'])]:
 act=T[T.actual_trade];sumrows.append(dict(scope=scope,days=len(T),actual_trade=len(act),actual_48=int((act.rows==48).sum()),valid_regular=int(act.valid_regular.sum()),valid_strict=int(act.valid_strict.sum()),close_exact=int((act.close_err<.00001).sum()),vol1pct=int((act.vol_rel<=.01).sum()),amount1pct=int((act.amount_rel<=.01).sum()),invalid_avg=int(act.invalid_avg.sum())))
G=pd.DataFrame(sumrows);G.to_csv(O/'audit_summary.csv',index=False)
over=[]
for scope,T in [('all',M),('ETF',M[M.code=='510300']),('stock',M[M.code!='510300'])]:
 over.append(dict(scope=scope,pairs=len(T),exact=int((abs(T.delta)<1e-8).sum()),within_tick=int((abs(T.delta)<=np.where(T.code=='510300',.0011,.0101)).sum()),max_abs=abs(T.delta).max(),within_five=int(T.within_five.sum()),five_positive_minute_zero=int((T.five_minute_eligible&~T.actual_minute_eligible).sum()),five_zero_minute_positive=int((~T.five_minute_eligible&T.actual_minute_eligible).sum())))
H=pd.DataFrame(over);H.to_csv(O/'overlap_summary.csv',index=False)
# Point-in-time actual daily reference rankings before signal, five-minute eligibility explicitly separate.
clock=pd.read_csv(R/'dot_baostock_5m_etf_full_audit_20270102/clock.csv');fresh=clock[(clock.threshold==.025)&clock.action.isin(['dip','jump'])];rankrows=[];T0=pd.read_csv(R.parent.parent/'Stragety/Impulse/V328_pools.csv')
rawlr=np.log(A['close']/A['preclose']);am=A['amount'];tr=A['trade'];s0=A['st']
for z in fresh.itertuples():
 d=z.date;i=dates.index(d);j=di[d];scores=[]
 for k,c in enumerate(members,1):
  a=ci[('sh.' if c.startswith('6') else 'sz.')+c];q=bars[i,5,k];past=rawlr[j-20:j,a];liq=np.nanmedian(am[j-20:j,a]);valid=bool(quality[i,k] and active[i,k] and not st[i,k] and np.isfinite(past).all() and liq>=1e8 and q[4]>0 and 3<q[3]<90 and abs(q[3]/reference[i,k]-1)<.093)
  if not valid:continue
  score=np.std(past,ddof=1) if z.action=='dip' else np.sum(past[:10]);scores.append((c,float(score),float(q[3]),float(q[4])))
 scores=sorted(scores,key=lambda a:(-a[1],a[0]));pick=[v[0] for v in scores[:5]];v=T0[(T0.day==d)&(T0['skip']==0)&(T0['mode']==z.action)]
 rankrows.append(dict(date=d,mode=z.action,eligible=len(scores),picks=' '.join(pick),v328_expected=v.iloc[0]['must'] if len(v) and int(v.iloc[0].n)==1 else '',v328_possible=v.iloc[0].possible if len(v) else '',actual_minute_11_19_match=bool(d=='2026-11-19' and pick==['600183','002008','601138','600487','600584'])))
pd.DataFrame(rankrows).to_csv(O/'rank_summary.csv',index=False)
np.savez_compressed(O/'native_5m_local.npz',dates=np.array(dates,dtype='U10'),codes=np.array(codes),bars=bars,observed=observed,quality=quality,strict=strict,price=price,reference=reference,active=active,st=st)
(O/'result.json').write_text(json.dumps(dict(days=99,codes=106,source_sha=hashlib.sha256((S/'source_manifest.json').read_bytes()).hexdigest(),actual_5m_observed=int(observed.sum()),valid_regular=int(quality.sum()),valid_strict=int(strict.sum()),matrix_sha=hashlib.sha256((O/'native_5m_local.npz').read_bytes()).hexdigest(),fresh_events=len(rankrows)),indent=2));print(G.to_string(index=False));print(H.to_string(index=False));print(pd.DataFrame(rankrows).to_string(index=False),flush=True)

