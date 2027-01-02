from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_ths_20270102';out=O/'aggregates';out.mkdir(exist_ok=True);P=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_historical_constituent_target_freeze_20270102'
M=json.loads((O/'source_manifest.json').read_text());files={x['symbol']:x for x in M if x['rows']>0};W=pd.read_csv(O/'frozen_windows.csv',dtype={'code':str});A=pd.read_csv(O/'tdx_window_daily.csv',dtype={'code':str}).set_index(['symbol','date']);S=pd.read_csv(O/'frozen_signal_reference_crosscheck.csv',dtype={'code':str});Q=pd.read_csv(P/'observed_rank.csv',dtype={'code':str});cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
expected=[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 09:30','2020-01-01 11:30',freq='min')]+[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 13:01','2020-01-01 15:00',freq='min')];assert len(expected)==241
end5=[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 09:35','2020-01-01 11:30',freq='5min')]+[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 13:05','2020-01-01 15:00',freq='5min')];grp=np.r_[0,np.arange(240)//5]
rows=[];signal=[];group=[];manifest=[]
for sym,W0 in W.groupby('symbol'):
 if sym not in files:continue
 m=files[sym];p=O/(sym+'.parquet');assert hashlib.file_digest((O/'raw'/(sym+'.json')).open('rb'),'sha256').hexdigest()==m['sha256'];m['window_sha']=hashlib.file_digest(p.open('rb'),'sha256').hexdigest();T=pd.read_parquet(p).rename(columns={'amount':'turnover'});T.timestamp=pd.to_datetime(T.timestamp);T['time']=T.timestamp.dt.strftime('%H:%M');outrows=[]
 wanted=set()
 for z in W0.itertuples():wanted.update(cal[di[z.date]:di[z.last]+1])
 for d in sorted(wanted):
  a=A.loc[sym,d];V=T[T.date==d].sort_values('timestamp')
  if not bool(a.active):
   valid=V.empty or (V.volume.fillna(0).sum()==0 and V.turnover.fillna(0).sum()==0)
   rows.append(dict(symbol=sym,date=d,active=False,minute_rows=len(V),quality=bool(valid),reference_verified=False,reason='known nontrading day' if valid else 'unexpected minute trade without daily',ohlc=False,volume_rel=np.nan,amount_rel=np.nan));continue
  if len(V)!=241 or V.time.tolist()!=expected:
   rows.append(dict(symbol=sym,date=d,active=True,minute_rows=len(V),quality=False,reference_verified=bool(a.reference_verified),reason='incomplete actual minute grid',ohlc=False,volume_rel=np.nan,amount_rel=np.nan));continue
  if not np.isfinite(V[['open','high','low','close','volume','turnover']]).all().all():
   rows.append(dict(symbol=sym,date=d,active=True,minute_rows=len(V),quality=False,reference_verified=bool(a.reference_verified),reason='nonfinite minute field',ohlc=False,volume_rel=np.nan,amount_rel=np.nan));continue
  o=np.array([V.open.iloc[0],V.high.max(),V.low.min(),V.close.iloc[-1]]);b=np.array([a.open,a.high,a.low,a.close]);ohlc=bool(np.max(abs(o-b))<=.0051);vr=abs(V.volume.sum()/a.volume-1);ar=abs(V.turnover.sum()/a.amount-1);logic=bool(((V.low>0)&(V.high>=V[['open','close']].max(axis=1)-1e-6)&(V.low<=V[['open','close']].min(axis=1)+1e-6)&(V.volume>=0)&(V.turnover>=0)).all());valid=ohlc and vr<=.01 and ar<=.01 and logic and bool(a.reference_verified)
  tickok=bool(np.max(abs(o-b))<=.0101 and vr<=.01 and ar<=.01 and logic and a.reference_verified)
  rows.append(dict(symbol=sym,date=d,active=True,minute_rows=len(V),quality=bool(valid),quality_tick=tickok,reference_verified=bool(a.reference_verified),reason='ok' if valid else 'OHLC/volume/amount/reference mismatch',ohlc=ohlc,volume_rel=vr,amount_rel=ar,max_price_diff=float(np.max(abs(o-b))),logic=logic))
  Z=V.groupby(grp).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),amount=('turnover','sum')).reset_index(drop=True);assert len(Z)==48;Z['date']=d;Z['time']=end5;Z['quality']=valid;Z['quality_tick']=tickok;outrows.append(Z)
  for z in W0[W0.date==d].itertuples():
   b0=Q[(Q.date==d)&(Q.group==z.group)&(Q.code==z.code)];assert len(b0)==1 and b0.valid.iloc[0]
   r=S[(S.date==d)&(S.group==z.group)&(S.code==z.code)].iloc[0];p0=float(b0.actual5m_price.iloc[0]);v0=float(b0.volume.iloc[0]);p1=Z.close.iloc[5];v1=Z.volume.iloc[5];vrel=abs(v1/v0-1) if v0>0 else np.inf
   signal.append(dict(symbol=sym,date=d,group=z.group,code=z.code,prior_reference_match=bool(r.ref_match),price_frozen=p0,price_actual_hf=p1,price_match=abs(p1-p0)<=.0051,vol_frozen=v0,vol_actual_hf=v1,volume_rel=vrel,signal_quality=bool(valid and r.ref_match and abs(p1-p0)<=.0051 and vrel<=.01),signal_quality_tick=bool(tickok and r.ref_match and abs(p1-p0)<=.0101 and vrel<=.01 and 3<=p1<=90 and abs(p1/r.ref-1)<.093)))
 if outrows:
  z=pd.concat(outrows);p0=out/(sym+'.parquet');z.to_parquet(p0,index=False);manifest.append(dict(symbol=sym,rows=len(z),sha=hashlib.file_digest(p0.open('rb'),'sha256').hexdigest(),source_window_sha=m['window_sha']))
D=pd.DataFrame(rows);K=pd.DataFrame(signal);D.to_csv(O/'hf_daily_audit.csv',index=False);K.to_csv(O/'hf_signal_crosscheck.csv',index=False)
for key,T in W.groupby(['date','group']):
 d,g=key;avail=int(T.symbol.isin(files).sum());quality=[];scheduled=[];scheduled_tick=[];bad=[];missing=0;nontrading=0
 for a in T.itertuples():
  if a.symbol not in files:missing+=1;bad.append(a.symbol+':not downloaded');continue
  V=D[(D.symbol==a.symbol)&(D.date>=a.date)&(D.date<=a.last)]
  S0=K[(K.symbol==a.symbol)&(K.date==a.date)&(K.group==g)]
  needed=di[a.last]-di[a.date]+1;good=len(V)==needed and V.quality.all() and len(S0)==1 and S0.signal_quality.all()
  if not good:bad.append(a.symbol+':audit')
  last0=cal[min(di[a.date]+a.hold,di[a.last])];Z0=V[V.date<=last0];n0=di[last0]-di[a.date]+1;scheduled.append(bool(len(Z0)==n0 and Z0.quality.all() and len(S0)==1 and S0.signal_quality.all()));scheduled_tick.append(bool(len(Z0)==n0 and Z0.quality_tick.fillna(False).all() and len(S0)==1 and S0.signal_quality_tick.all()))
  nontrading+=int((~V.active).sum());quality.append(bool(good))
 group.append(dict(date=d,group=g,mode=T['mode'].iloc[0],downloaded_seats=avail,quality_seats=sum(quality),fully_verified=avail==5 and sum(quality)==5,scheduled_verified=avail==5 and sum(scheduled)==5,scheduled_tick_verified=avail==5 and sum(scheduled_tick)==5,missing=missing,nontrading_days=nontrading,reasons=';'.join(bad)))
G0=pd.DataFrame(group);G0.to_csv(O/'hf_group_audit.csv',index=False);(O/'aggregate_manifest.json').write_text(json.dumps(manifest,indent=2));res=dict(downloaded_codes=len(files),daily_rows=len(D),active_days=int(D.active.sum()),quality_days=int(D.quality.sum()),signal_checks=len(K),signal_price_exact=int(K.price_match.sum()) if len(K) else 0,signal_volume_within1pct=int((K.volume_rel<=.01).sum()) if len(K) else 0,signal_full_quality=int(K.signal_quality.sum()) if len(K) else 0,complete_groups=int((G0.downloaded_seats==5).sum()),fully_verified_groups=int(G0.fully_verified.sum()),scheduled_verified_groups=int(G0.scheduled_verified.sum()),scheduled_tick_verified_groups=int(G0.scheduled_tick_verified.sum()),frozen_groups=len(G0),unique_fully_verified_dates=G0[G0.fully_verified].date.nunique())
(O/'hf_audit_result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)

