from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,zipfile,io,re,math,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_market_features_20270102';O.mkdir(exist_ok=True);U=R/'dot_cffex_daily_market_20270102';mode=sys.argv[1] if len(sys.argv)>1 else 'pulse';assert mode in ['pulse','full'];Mf=U/('pulse_source_manifest.json' if mode=='pulse' else 'source_manifest.json');man=json.loads(Mf.read_text());assert len(man)==(76 if mode=='pulse' else 1697)
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));typ=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')]);spot={}
with zipfile.ZipFile(R/'dot_tdx_daily_20270102'/'hsjday.zip') as z:
 for name,c in {'IF':'000300','IH':'000016','IC':'000905','IM':'000852'}.items():
  a=np.frombuffer(z.read('sh/lday/sh'+c+'.day'),typ);dt=pd.to_datetime(a['date'].astype(str),format='%Y%m%d');spot[name]=pd.Series(a['close']/100,index=dt).reindex(d)
def expiry(yymm):
 y=2000+int(yymm[:2]);m=int(yymm[2:]);t=pd.Timestamp(y,m,1);first=t+pd.Timedelta(days=(4-t.weekday())%7);x=first+pd.Timedelta(days=14)
 if x<=d[-1]:return d[d.searchsorted(x)]
 return x # beyond the historical data window, nominal contract expiry; no fabricated trading day
def phi(x):return .5*(1+math.erf(x/math.sqrt(2)))
def B76(F,K,T,r,vol,call):
 a=vol*math.sqrt(T);d1=(math.log(F/K)+.5*a*a)/a;d2=d1-a;disc=math.exp(-r*T)
 return disc*(F*phi(d1)-K*phi(d2)) if call else disc*(K*phi(-d2)-F*phi(-d1))
def iv(F,K,T,r,price,call):
 lo=1e-4;hi=4.
 if not np.isfinite(price) or price<=max(0,math.exp(-r*T)*(F-K if call else K-F))+1e-7 or B76(F,K,T,r,hi,call)<price:return np.nan
 for _ in range(50):
  mid=(lo+hi)/2
  if B76(F,K,T,r,mid,call)<price:lo=mid
  else:hi=mid
 return (lo+hi)/2
def term(Q,key,r,T):
 # Match both call and put per genuine strike. Traded close only if both have actual trading.
 Q=Q[Q[key].notna()&(Q[key]>0)].copy()
 if key=='close':Q=Q[Q.volume>0]
 V=Q.pivot(index='strike',columns='side',values=key)
 if not {'C','P'}<=set(V.columns):return None
 V=V.dropna(subset=['C','P'])
 if len(V)<5:return None
 x=V.assign(gap=abs(V.C-V.P)).sort_values('gap').head(3)
 forwards=x.index.to_numpy()+math.exp(r*T)*(x.C-x.P).to_numpy();F=float(np.median(forwards));spread=float((max(forwards)-min(forwards))/F)
 if F<=0 or spread>.01:return None
 k=float(V.index[np.argmin(abs(V.index.to_numpy()-F))]);pair=V.loc[k];c=iv(F,k,T,r,float(pair.C),True);p=iv(F,k,T,r,float(pair.P),False)
 if not np.isfinite([c,p]).all() or max(c,p)>2:return None
 # Restricted listed-strike variance estimate (not official VIX): OTM price positive, no bid/ask data.
 strikes=V.index.to_numpy(float);k0s=strikes[strikes<=F]
 if not len(k0s):return None
 k0=float(k0s[-1]);q=np.where(strikes<k0,V.P.to_numpy(),np.where(strikes>k0,V.C.to_numpy(),(V.C+V.P).to_numpy()/2));dk=np.r_[strikes[1]-strikes[0],(strikes[2:]-strikes[:-2])/2,strikes[-1]-strikes[-2]]
 variance=2/T*np.sum(dk*q/strikes**2)*math.exp(r*T)-((F/k0-1)**2)/T
 return dict(forward=F,parity_spread=spread,atm=(c+p)/2,atm_side_gap=abs(c-p),variance=variance,strikes=len(V),k0=k0)
def interp(terms,metric):
 t=sorted(terms,key=lambda x:x['days']);lo=[x for x in t if x['days']<=30];hi=[x for x in t if x['days']>=30]
 if not lo or not hi:return None
 a=lo[-1];b=hi[0];da=a['days'];db=b['days'];v1=a[metric]**2 if metric=='atm' else a[metric];v2=b[metric]**2 if metric=='atm' else b[metric]
 if da==db:v=v1
 else:v=(da*v1*(db-30)+db*v2*(30-da))/((db-da)*30)
 return math.sqrt(v) if v>0 else np.nan,da,db
rows=[];termrows=[];audit=[];futrows=[]
for m in sorted(man,key=lambda x:x['date']):
 dd=pd.Timestamp(m['date']);file=U/'raw'/(m['date']+'.csv');b=file.read_bytes();assert hashlib.sha256(b).hexdigest()==m['sha256'];Q=pd.read_csv(io.StringIO(b.decode('gb18030')),dtype=str);assert len(Q)==m['rows'];Q.columns=['contract','open','high','low','volume','amount','oi','oi_change','close','settle','pre_settle','chg1','chg2','delta'];Q.contract=Q.contract.str.strip()
 for c in Q.columns[1:]:Q[c]=pd.to_numeric(Q[c],errors='coerce')
 fut=Q[Q.contract.str.match(r'^(IF|IH|IC|IM)\d{4}$',na=False)].copy();fut['product']=fut.contract.str[:2];fut['month']=fut.contract.str[2:6]
 opt=Q[Q.contract.str.match(r'^(IO|HO|MO)\d{4}-[CP]-\d+$',na=False)].copy();opt[['product','month','side','strike']]=opt.contract.str.extract(r'^(IO|HO|MO)(\d{4})-([CP])-(\d+)$');opt.strike=opt.strike.astype(float)
 assert not fut.contract.duplicated().any() and not opt.contract.duplicated().any();assert len(fut)>=12 and len(opt)>=20
 combined=pd.concat([fut,opt]);live=combined[combined.volume>0];bounds=(live.close>=live.low-.0001)&(live.close<=live.high+.0001)&(live.high>=live.low);audit.append(dict(date=str(dd.date()),futures=len(fut),options=len(opt),traded=len(live),close_within_ohl=int(bounds.sum()),close_ohl_conflict=int((~bounds).sum())))
 f=dict(date=str(dd.date()))
 for name,W in fut.groupby('product'):
  W=W.copy();W['days']=[(expiry(x)-dd).days for x in W.month];valid=W[(W['days']>=5)&np.isfinite(W.close)&(W.close>0)&(W.volume>0)].sort_values('days')
  S=float(spot[name].loc[dd]);assert S>0
  for z in W.itertuples():futrows.append(dict(date=str(dd.date()),product=name,month=z.month,days=z.days,close=z.close,settle=z.settle,pre_settle=z.pre_settle,volume=z.volume,oi=z.oi,spot=S))
  if len(valid)>=2:
   a=valid.iloc[0];c=valid.iloc[1];f[name+'_front_basis']=a.close/S-1;f[name+'_front_days']=a['days'];f[name+'_slope_annual']=math.log(c.close/a.close)*365/(c['days']-a['days']);f[name+'_oi']=W.oi.sum()
  lo=valid[valid.days<=30];hi=valid[valid.days>=30]
  if len(lo) and len(hi):
   a=lo.iloc[-1];b0=hi.iloc[0];w=0 if a.days==b0.days else (30-a.days)/(b0.days-a.days);f[name+'_basis30']=math.exp((1-w)*math.log(a.close)+w*math.log(b0.close))/S-1
 for name,W in opt.groupby('product'):
  futname={'IO':'IF','HO':'IH','MO':'IM'}[name];W=W.copy();W['days']=[(expiry(x)-dd).days for x in W.month];f[name+'_vol_pcr']=float(W.loc[W.side=='P','volume'].sum()/W.loc[W.side=='C','volume'].sum());f[name+'_oi_pcr']=float(W.loc[W.side=='P','oi'].sum()/W.loc[W.side=='C','oi'].sum())
  for key in ['settle','close']:
   for rate in [.0,.02,.04] if key=='settle' else [.02]:
    allterms=[]
    for mo,Z in W[(W.days>=7)&(W.days<=75)].groupby('month'):
     days=int(Z.days.iloc[0]);x=term(Z,key,rate,days/365)
     if x is None:continue
     fc=fut[(fut['product']==futname)&(fut.month==mo)];parity_diff=np.nan
     if len(fc)==1 and float(fc.iloc[0][key])>0:parity_diff=float(x['forward']/fc.iloc[0][key]-1)
     x.update(days=days,month=mo,rate=rate,key=key,product=name,date=str(dd.date()),futures_parity_diff=parity_diff);termrows.append(x);allterms.append(x)
    for metric in ['atm','variance']:
     z=interp(allterms,metric)
     if z is not None:f[f'{name}_{key}_{rate:.2f}_{metric}30']=z[0]
 rows.append(f)
F=pd.DataFrame(rows);F.to_csv(O/(mode+'_features.csv'),index=False);T=pd.DataFrame(termrows);T.to_csv(O/(mode+'_term_diagnostics.csv'),index=False);A=pd.DataFrame(audit);A.to_csv(O/(mode+'_audit.csv'),index=False);pd.DataFrame(futrows).to_csv(O/(mode+'_futures_local.csv'),index=False)
s=dict(mode=mode,dates=len(F),futures=int(A.futures.sum()),options=int(A.options.sum()),actual_traded=int(A.traded.sum()),close_ohlc_conflict=int(A.close_ohl_conflict.sum()),terms=len(T),parity_pairs=int(T.futures_parity_diff.notna().sum()),parity_median_abs=float(T.futures_parity_diff.abs().median()),parity_within1pct=int((T.futures_parity_diff.abs()<=.01).sum()),feature_counts={c:int(F[c].notna().sum()) for c in F.columns if c.endswith('30')},source_sha=hashlib.sha256(Mf.read_bytes()).hexdigest(),definition='Black-76 forward parity ATM IV and restricted positive listed-strike variance estimate, actual exchange settlements or actual traded closes; no official volatility index or executable option quote')
(O/(mode+'_result.json')).write_text(json.dumps(s,indent=2));print(json.dumps(s,indent=2),flush=True)

