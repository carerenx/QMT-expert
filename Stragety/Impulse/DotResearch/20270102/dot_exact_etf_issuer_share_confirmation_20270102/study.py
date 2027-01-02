from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
R=Path.cwd();O=R/'research/dot_exact_etf_issuer_share_confirmation_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'research/dot_sse_etf_share_history_20270102';SZ=R/'research/dot_szse_etf_share_history_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102'
protocol=dict(scope='Exact direct official SSE post-clearing fund shares from existing cloud source 126 dated first-page snapshots; 510300/510330 and 510500/512500 same underlying index different issuers, plus exact SZSE159915 growth. Complete endpoint pairs only, no estimated shares or imputed missing. Coverage subset determined by source availability (2023-25), before inspecting outcomes; not a truly independent new time sample. No splits in covered dates for these four. Fixed share5>0.5% and share20>1% or symmetric outflow, lag1/2; compare primary one-fund index signs vs both issuers agree; growth single exact source. Test original same-date actual5m reset events only, proportional half-redemption or only-creation diagnostics, not exact lot simulation. Different issuers are related underlying and not independent time samples.',source='https://www.sse.com.cn/market/funddata/volumn/etfvolumn/ ; https://www.szse.cn/market/fund/volume/etf/index.html')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:j for j,d in enumerate(cal)};codes=['510300','510330','510500','512500'];data={};man=[]
for p in sorted((P/'raw').glob('*.json')):
 b=p.read_bytes();s=b.decode();z=json.loads(s[s.index('{'):s.rindex('}')+1]);date=p.stem;v={q['SEC_CODE']:float(q['TOT_VOL'])*10000 for q in z['result'] if q['SEC_CODE'] in codes};assert all(q['STAT_DATE']==date for q in z['result']);data[date]=v;man.append(dict(date=date,rows=len(z['result']),selected=len(v),sha=hashlib.sha256(b).hexdigest()))
pd.DataFrame(man).to_csv(O/'source_manifest.csv',index=False);G=pd.read_csv(SZ/'159915_daily.csv').set_index('date').shares
F=pd.read_csv(R/'data/pulse_events.csv');rows=[];missing=[]
for z in F.itertuples():
 j=di[z.date]
 for lag in [1,2]:
  for h,thr in [(5,.005),(20,.01)]:
   if j<lag+h:continue
   t=cal[j-lag];s=cal[j-lag-h];a=data.get(t,{});b=data.get(s,{})
   if set(a)!=set(codes) or set(b)!=set(codes):
    missing.append(dict(date=z.date,mode=z.mode,cohort=z.cohort,lag=lag,h=h,endpoint=t,start=s,end_codes=len(a),start_codes=len(b)));continue
   # Same accounting unit in covered 2023 onward.
   assert s>'2022-08-29';f=np.array([a[c]/b[c]-1 for c in codes]);growth=float(G.loc[t]/G.loc[s]-1);p0=np.array([f[0],f[2],growth]);p1=np.array([f[1],f[3],growth]);cp=int((p0>thr).sum());cn=int((p0<-thr).sum());cp2=int(((p0>thr)&(p1>thr)).sum());cn2=int(((p0<-thr)&(p1<-thr)).sum());rows.append(dict(date=z.date,mode=z.mode,cohort=z.cohort,lag=lag,h=h,start=s,endpoint=t,flow300=f[0],flow300_other=f[1],flow500=f[2],flow500_other=f[3],flowgrowth=growth,large_sign_agree=(f[0]>0)==(f[1]>0),mid_sign_agree=(f[2]>0)==(f[3]>0),primary_creation=cp>=2,primary_redemption=cn>=2,confirmed_creation=cp2>=2,confirmed_redemption=cn2>=2,primary_pos=cp,primary_neg=cn,confirmed_pos=cp2,confirmed_neg=cn2))
X=pd.DataFrame(rows);X.to_csv(O/'event_features.csv',index=False);pd.DataFrame(missing).to_csv(O/'excluded_dates.csv',index=False)
orig=[]
for co,fn in [('2020_extra','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old_exact','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv'),('late_5m','dot_native_late_true_5m_rounds_20270102/summary.csv')]:
 W=pd.read_csv(D/fn);W['cohort']=co;orig.append(W[['date','mode','capital','scenario','ret','marked_dd','settled','cohort']])
B=pd.concat(orig);assert B.settled.all();J=X.merge(B,on=['date','mode','cohort'],validate='many_to_many');J['primary_half']=np.where(J.primary_redemption,.5*J.ret,J.ret);J['confirmed_half']=np.where(J.confirmed_redemption,.5*J.ret,J.ret);J['primary_creation_only']=np.where(J.primary_creation,J.ret,0.);J['confirmed_creation_only']=np.where(J.confirmed_creation,J.ret,0.);J.to_csv(O/'paired.csv',index=False)
out=[];diag=[];availability=[]
for key,W in X.groupby(['lag','h']):
 diag.append(dict(lag=key[0],h=key[1],dates=len(W),dip=int((W['mode']=='dip').sum()),jump=int((W['mode']=='jump').sum()),large_sign_agree=int(W.large_sign_agree.sum()),mid_sign_agree=int(W.mid_sign_agree.sum()),large_corr=W.flow300.corr(W.flow300_other),mid_corr=W.flow500.corr(W.flow500_other),primary_creation=int(W.primary_creation.sum()),confirmed_creation=int(W.confirmed_creation.sum()),primary_redemption=int(W.primary_redemption.sum()),confirmed_redemption=int(W.confirmed_redemption.sum()),creation_flips=int((W.primary_creation!=W.confirmed_creation).sum()),redemption_flips=int((W.primary_redemption!=W.confirmed_redemption).sum())))
 E=B[(B.date>='2023-10-01')&(B.date<='2026-01-05')].copy();E['covered']=E.date.isin(W.date)
 for (m,cap,sc,covered),Y in E.groupby(['mode','capital','scenario','covered']):availability.append(dict(lag=key[0],h=key[1],mode=m,capital=cap,scenario=sc,covered=covered,dates=len(Y),baseline=Y.ret.mean()))
for key,W in J.groupby(['lag','h','mode','capital','scenario']):
 for arm,base in [('confirmed_half','primary_half'),('confirmed_creation_only','primary_creation_only'),('primary_half','ret'),('primary_creation_only','ret')]:
  q=(W[arm]-W[base]).to_numpy();out.append(dict(lag=key[0],h=key[1],mode=key[2],capital=key[3],scenario=key[4],comparison=arm+'-'+base,dates=len(W),base=W[base].mean(),candidate=W[arm].mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,changed=int((abs(q)>1e-12).sum())))
pd.DataFrame(out).to_csv(O/'summary.csv',index=False);pd.DataFrame(diag).to_csv(O/'issuer_agreement.csv',index=False);pd.DataFrame(availability).to_csv(O/'coverage_bias.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_snapshots=len(data),complete_feature_rows=len(X),unique_dates=X.date.nunique(),actual_paired_paths=len(J),excluded_endpoint_rows=len(missing)),indent=2));print(pd.DataFrame(diag).round(5).to_string(index=False));print(pd.DataFrame(out).query("lag==2 and h==5 and capital==50000 and scenario=='joint'").round(5).to_string(index=False),flush=True)

