from pathlib import Path
import json,lzma,hashlib,io
import numpy as np,pandas as pd
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_nav_anchored_pulse_state_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='New market-state mechanism: underlying ETF official NAV prior-path anchor, not intraday NAV/IOPV. At observed 10:00 reconstruct adjusted market level from original exact 3/10-day trigger values and independently verified market daily chain; hybrid replaces historical part of return with issuer NAV total return up to last known lag1/2 close, then actual market return since that date. Original -4%/2.5% thresholds, 12/3 hold and dip priority remain fixed. Also compare pure past anchor denominator and 2.6 comparator as diagnostic, no new parameter tune. 2020 exact complete 223 clock dates original 2.5 arm; no new stock outcome synthesis for changed event dates. Old/2020 known actual jump episode values from report point-in-time audit, preserve original clock for gate-only paired return diagnostic, not independent continuous account; fixed original skipped rows cash, new events not credited. All 1697 official daily data close-price clock proxy only for broader comparison; NAV known late, not used at same-day morning. No claim current NAV estimate, current premium remains unobserved. Separate exact threshold day and close-date proxy. Lag2 primary; lag1 sensitivity.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));Q=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});Q=Q[Q.code=='510300'].sort_values('date').reset_index(drop=True);dates=Q.date.tolist();di={d:j for j,d in enumerate(dates)};price=Q.market_adj.to_numpy();nav=Q.nav_adj.to_numpy();prem=Q.premium.to_numpy();op=Q.market_adj_open.to_numpy();man=[]
def read(n,f):
 p=D/n/f
 if p.exists():b=p.read_bytes()
 else:
  m=json.loads((p.parent/(f+'.manifest.json')).read_text());a=[]
  for x in m['parts']:
   z=(p.parent/x['name']).read_bytes();assert hashlib.sha256(z).hexdigest()==x['sha256'];a.append(z)
  b=lzma.decompress(b''.join(a));assert hashlib.sha256(b).hexdigest()==m['sha256']
 man.append(dict(source=n,file=f,bytes=len(b),sha=hashlib.sha256(b).hexdigest()));return pd.read_csv(io.BytesIO(b))
def hybrid(j,h,orig,lag):
 t=j-lag;anchor=j-h;p0=price[anchor]*(1+orig);return nav[t]/nav[anchor]*p0/price[t]-1
def direction(long,short,thr=.025):return 'dip' if long<-.04 else 'jump' if short>thr else 'cash'
C=read('dot_jump_threshold_2020_verified_entitlement_20270102','clock_aggregate.csv');C=C[np.isclose(C.threshold,.025)].sort_values('date');assert len(C)==223 and C.date.is_unique;rows=[];intra_err=[]
for x in C.itertuples():
 j=di[x.date];pa=price[j-3]*(1+x.etf_short);pb=price[j-10]*(1+x.etf_long);intra_err.append(abs(pa/pb-1))
 for lag in [1,2]:
  s=hybrid(j,3,x.etf_short,lag);l=hybrid(j,10,x.etf_long,lag)
  rows.append(dict(date=x.date,lag=lag,original_mode=x.mode,original_left=x.left,original_action=x.action,raw_short=x.etf_short,raw_long=x.etf_long,hybrid_short=s,hybrid_long=l,delta_short=s-x.etf_short,delta_long=l-x.etf_long,anchor_short=(1+x.etf_short)*(1+prem[j-3])-1,anchor_long=(1+x.etf_long)*(1+prem[j-10])-1,raw_direction=direction(x.etf_long,x.etf_short),hybrid_direction=direction(l,s),intraday_reconstruction_error=abs(pa/pb-1)))
X=pd.DataFrame(rows);X.to_csv(O/'exact_2020_signals.csv',index=False);clocks=[]
for lag in [1,2]:
 Y=X[X.lag==lag];old_rem=0;new_rem=0;oldmode='cash';newmode='cash'
 for z in Y.itertuples():
  def step(rem,mode,dr):
   if rem>0:return mode,rem-1,False
   return dr,11 if dr=='dip' else 2 if dr=='jump' else 0,dr!='cash'
  oldmode,old_rem,f0=step(old_rem,oldmode,z.raw_direction);newmode,new_rem,f1=step(new_rem,newmode,z.hybrid_direction)
  clocks.append(dict(date=z.date,lag=lag,original=z.original_mode,original_left=z.original_left,reconstructed=oldmode,reconstructed_left=old_rem,reconstruction_match=oldmode==z.original_mode and old_rem==z.original_left,old_fresh=f0,new_mode=newmode,new_left=new_rem,new_fresh=f1,new_clock_diff=newmode!=oldmode or new_rem!=old_rem,old_direction=z.raw_direction,new_direction=z.hybrid_direction))
K=pd.DataFrame(clocks);K.to_csv(O/'exact_2020_clock.csv',index=False)
# Close-price daily proxy for all calendar; no actual 10am claim.
daily=[]
for j in range(20,len(dates)-12):
 l=price[j]/price[j-10]-1;s=price[j]/price[j-3]-1
 for lag in [1,2]:
  ll=hybrid(j,10,l,lag);ss=hybrid(j,3,s,lag);d0=direction(l,s);d1=direction(ll,ss);dn=direction(nav[j]/nav[j-10]-1,nav[j]/nav[j-3]-1)
  daily.append(dict(date=dates[j],lag=lag,raw_short=s,raw_long=l,hybrid_short=ss,hybrid_long=ll,raw_direction=d0,hybrid_direction=d1,nav_close_direction=dn,premium=prem[j],lag_premium=prem[j-lag],raw_ret3=op[j+4]/op[j+1]-1-.002,raw_ret10=op[j+11]/op[j+1]-1-.002))
J=pd.DataFrame(daily);J.to_csv(O/'close_proxy.csv',index=False)
# Exact old + 2020 original clock qualifying jump returns; this is a frozen-clock gating diagnostic only.
A=read('dot_jump_threshold_point_in_time_st_ref_20270102','date_aggregate.csv');A=A[(A.group=='original')&A.valid&A.band.isin(['kept','removed'])];assert A.groupby('start').etf_short.nunique().max()==1
out=[]
for x in A.itertuples():
 j=di[x.start]
 for lag in [1,2]:
  s=hybrid(j,3,x.etf_short,lag);out.append(dict(date=x.start,capital=x.capital,pressure=x.pressure,band=x.band,lag=lag,raw_short=x.etf_short,hybrid_short=s,delta_short=s-x.etf_short,anchor_premium=prem[j-3],last_known_premium=prem[j-lag],base=x.ret_mark,guard25=x.ret_mark if s>.025 else 0.,guard26=x.ret_mark if s>.026 else 0.,base26=x.ret_mark if x.etf_short>.026 else 0.,dd=x.dd,skipped25=s<=.025,skipped26=s<=.026))
E=pd.DataFrame(out);E.to_csv(O/'exact_jump_paired.csv',index=False);summ=[]
for key,W in E.groupby(['capital','pressure','lag']):
 for per,Y in [('all',W),('2020',W[W.date<'2021-01-01']),('early',W[(W.date>='2021-01-01')&(W.date<'2024-01-01')]),('recent',W[W.date>='2024-01-01'])]:
  if Y.empty:continue
  for p in ['guard25','guard26','base26']:
   q=(Y[p]-Y.base).to_numpy();summ.append(dict(capital=key[0],pressure=key[1],lag=key[2],period=per,policy=p,dates=len(Y),base=Y.base.mean(),candidate=Y[p].mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,skipped=int((Y[p]==0).sum()),skipped_pnl=Y.loc[Y[p]==0,'base'].sum()))
S=pd.DataFrame(summ);S.to_csv(O/'exact_jump_summary.csv',index=False)
summary=[]
for lag,W in X.groupby('lag'):
 V=K[K.lag==lag];summary.append(dict(kind='exact2020',lag=lag,days=len(W),raw_direction_diff=int((W.raw_direction!=W.hybrid_direction).sum()),raw_clock_reconstruction_failures=int((~V.reconstruction_match).sum()),state_clock_diff=int(V.new_clock_diff.sum()),old_fresh=int(V.old_fresh.sum()),new_fresh=int(V.new_fresh.sum()),old_dip=int(((V.reconstructed=='dip')&V.old_fresh).sum()),new_dip=int(((V.new_mode=='dip')&V.new_fresh).sum()),old_jump=int(((V.reconstructed=='jump')&V.old_fresh).sum()),new_jump=int(((V.new_mode=='jump')&V.new_fresh).sum()),max_abs_short=float(W.delta_short.abs().max()),max_abs_long=float(W.delta_long.abs().max())))
for lag,W in J.groupby('lag'):summary.append(dict(kind='close_proxy',lag=lag,days=len(W),raw_direction_diff=int((W.raw_direction!=W.hybrid_direction).sum()),nav_close_diff=int((W.raw_direction!=W.nav_close_direction).sum()),max_abs_short=float(abs(W.hybrid_short-W.raw_short).max()),max_abs_long=float(abs(W.hybrid_long-W.raw_long).max())))
pd.DataFrame(summary).to_csv(O/'signal_summary.csv',index=False);pd.DataFrame(man).to_csv(O/'source_manifest.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(exact_2020_dates=C.date.nunique(),intraday_reconstruction_max_error=max(intra_err),exact_jump_dates=E.date.nunique(),close_proxy_dates=J.date.nunique(),source_nav_sha=hashlib.sha256((R/'data/nav_daily.csv').read_bytes()).hexdigest()),indent=2))
print(pd.DataFrame(summary).round(6).to_string(index=False));print(S.query("capital==50000 and pressure=='strict' and period=='all'").round(5).to_string(index=False));print(E[(E.capital==50000)&(E.pressure=='strict')&E.skipped25][['date','lag','raw_short','hybrid_short','base']].round(5).to_string(index=False),flush=True)

