from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,math,io
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_skew_term_20270102';O.mkdir(exist_ok=True);s=(R/'dot_cffex_market_features_20270102'/'study.py').read_text(encoding='utf-8-sig').split('rows=[];termrows=[];')[0].replace("O=R/'dot_cffex_market_features_20270102'","O=R/'dot_cffex_skew_term_20270102'");exec(compile(s,'verified_contract_reader','exec'),globals())
def interpolated(t,metric,h):
 t=sorted([x for x in t if np.isfinite(x.get(metric,np.nan))],key=lambda x:x['days']);lo=[x for x in t if x['days']<=h];hi=[x for x in t if x['days']>=h]
 if not lo or not hi:return np.nan
 a=lo[-1];b=hi[0];da=a['days'];db=b['days'];v1=a[metric]**2;v2=b[metric]**2
 v=v1 if da==db else (da*v1*(db-h)+db*v2*(h-da))/((db-da)*h)
 return math.sqrt(v) if v>0 else np.nan
out=[];terms=[]
for m in sorted(man,key=lambda x:x['date']):
 dd=pd.Timestamp(m['date']);file=U/'raw'/(m['date']+'.csv');b=file.read_bytes();assert hashlib.sha256(b).hexdigest()==m['sha256'];Q=pd.read_csv(io.StringIO(b.decode('gb18030')),dtype=str);Q.columns=['contract','open','high','low','volume','amount','oi','oi_change','close','settle','pre_settle','chg1','chg2','delta'];Q.contract=Q.contract.str.strip()
 for c in Q.columns[1:]:Q[c]=pd.to_numeric(Q[c],errors='coerce')
 W=Q[Q.contract.str.match(r'^IO\d{4}-[CP]-\d+$',na=False)].copy();W[['month','side','strike']]=W.contract.str.extract(r'^IO(\d{4})-([CP])-(\d+)$');W.strike=W.strike.astype(float);W['days']=[(expiry(x)-dd).days for x in W.month]
 f=dict(date=str(dd.date()))
 for key in ['settle','close']:
  ts=[]
  for mo,A in W[(W.days>=7)&(W.days<=120)].groupby('month'):
   days=int(A.days.iloc[0]);x=term(A,key,.02,days/365)
   if x is None:continue
   x.update(date=str(dd.date()),month=mo,days=days,key=key)
   for side,target in [('C',.25),('P',-.25)]:
    B=A[(A.side==side)&A.delta.notna()&A[key].notna()&(A[key]>0)].copy()
    if key=='close':B=B[B.volume>0]
    B['distance']=abs(B.delta-target);B=B.sort_values(['distance','strike'])
    if B.empty or B.distance.iloc[0]>.08:x[side+'_iv25']=np.nan;continue
    z=B.iloc[0];x[side+'_iv25']=iv(x['forward'],float(z.strike),days/365,.02,float(z[key]),side=='C');x[side+'_delta']=float(z.delta);x[side+'_strike']=float(z.strike)
   ts.append(x);terms.append(x)
  for h in [30,60]:
   for k in ['atm','C_iv25','P_iv25']:f[f'{key}_{k}_{h}']=interpolated(ts,k,h)
  f[key+'_inversion']=f[key+'_atm_30']-f[key+'_atm_60'];f[key+'_skew30']=f[key+'_P_iv25_30']-f[key+'_C_iv25_30']
 out.append(f)
F=pd.DataFrame(out);F.to_csv(O/(mode+'_features.csv'),index=False);T=pd.DataFrame(terms);T.to_csv(O/(mode+'_terms.csv'),index=False)
S={k:int(F[k].notna().sum()) for k in F.columns if k!='date'}
for k in ['inversion','skew30']:
 q=F[['settle_'+k,'close_'+k]].dropna();S[k+'_pairs']=len(q);S[k+'_median_abs_dist']=float(abs(q.iloc[:,0]-q.iloc[:,1]).median());S[k+'_sign_agree']=int(((q.iloc[:,0]>0)==(q.iloc[:,1]>0)).sum())
(O/(mode+'_result.json')).write_text(json.dumps(dict(dates=len(F),terms=len(T),coverage=S,definition='actual CFFEX delta nearest +/-0.25 within .08; Black-76 parity; 30/60 natural-day bracket; no quote interpolation through missing terms'),indent=2));print(json.dumps(S,indent=2),flush=True)

