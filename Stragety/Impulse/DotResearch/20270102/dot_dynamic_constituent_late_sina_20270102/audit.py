from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np,pyarrow.parquet as pq
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_sina_20270102';P=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_historical_constituent_target_freeze_20270102';H=R/'research/dot_dynamic_constituent_independent_hf_20270102'
man=json.loads((O/'source_manifest.json').read_text());A=pd.read_csv(O/'tdx_window_daily.csv',dtype={'code':str}).set_index(['symbol','date']);B=pd.read_csv(O/'frozen_signal_reference_crosscheck.csv',dtype={'code':str});Q=pd.read_csv(P/'observed_rank.csv',dtype={'code':str});W=pd.read_csv(O/'frozen_windows.csv',dtype={'code':str});cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
# Frozen publicly retrieved vendor statuses only through Nov20, exact daily raw+ref support; no claim actual future point-in-time ST.
S=pq.read_table(H/'qtrade/historical_daily_2026.parquet',columns=['instrument','date','open','high','low','close','preclose','tradestatus','is_st','raw_valid','historical_pit_certified'],filters=[('instrument','in',W.symbol.unique().tolist())]).to_pandas();S['date']=pd.to_datetime(S.date).dt.strftime('%Y-%m-%d');S=S.set_index(['instrument','date']);status=[]
for (sym,d),a in A.iterrows():
 if (sym,d) in S.index:
  z=S.loc[sym,d];same=max(abs(z[k]-a[k]) for k in ['open','high','low','close'])<=.0051 and abs(z.preclose-a.reference)<=.0051;st=str(z.is_st);known=same and st in ['0','1'] and str(z.tradestatus)=='1';nonst=known and st=='0'
 else:known=False;nonst=False;st='unknown';same=False
 status.append(dict(symbol=sym,date=d,vendor_status_known=known,vendor_nonst=nonst,raw_ref_match=same,status=st,entry_original_verified=bool(((W.symbol==sym)&(W.date==d)).any())))
ST=pd.DataFrame(status);ST.to_csv(O/'status_advisory.csv',index=False)
rows=[];bars=[];signals=[];groups=[]
for m in man:
 sym=m['symbol'];scale=m['scale'];p=O/'raw'/f'{sym}_{scale}.json';b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==m['sha'];X=pd.DataFrame(json.loads(b));X['timestamp']=pd.to_datetime(X.day);X['date']=X.timestamp.dt.strftime('%Y-%m-%d');X['time']=X.timestamp.dt.strftime('%H:%M:%S')
 for k in ['open','high','low','close','volume','amount']:X[k]=pd.to_numeric(X[k],errors='coerce')
 expected=[x.strftime('%H:%M:%S') for x in pd.date_range('2026-01-01 09:30','2026-01-01 11:30',freq=f'{scale}min')[1:]]+[x.strftime('%H:%M:%S') for x in pd.date_range('2026-01-01 13:00','2026-01-01 15:00',freq=f'{scale}min')[1:]]
 Y=W[W.symbol==sym]
 if scale==5:Y=Y[Y.date=='2026-11-19']
 wanted=set()
 for a in Y.itertuples():wanted.update(cal[di[a.date]:di[a.last]+1])
 for d in sorted(wanted):
  T=X[X.date==d].sort_values('timestamp');a=A.loc[sym,d];full=T.time.tolist()==expected
  if not full or not a.active:
   rows.append(dict(symbol=sym,scale=scale,date=d,quality=False,quality_tick=False,full=full,ohlc=False,reason='missing or irregular grid'));continue
  z=np.array([T.open.iloc[0],T.high.max(),T.low.min(),T.close.iloc[-1]]);o=np.array([a.open,a.high,a.low,a.close]);diff=max(abs(z-o));vr=abs(T.volume.sum()/a.volume-1);ar=abs(T.amount.sum()/a.amount-1);logic=bool(((T.low>0)&(T.high>=T[['open','close']].max(axis=1))&(T.low<=T[['open','close']].min(axis=1))&(T.volume>=0)&(T.amount>=0)).all());good=bool(diff<=.0051 and vr<=.01 and ar<=.01 and logic and a.reference_verified);tick=bool(diff<=.0101 and vr<=.01 and ar<=.01 and logic and a.reference_verified);rows.append(dict(symbol=sym,scale=scale,date=d,quality=good,quality_tick=tick,full=True,ohlc=diff<=.0051,volume_rel=vr,amount_rel=ar,max_price_diff=diff,reason='ok' if good else 'reference/price/quantity mismatch'));T=T.copy();T['symbol']=sym;T['scale']=scale;T['quality']=good;T['quality_tick']=tick;bars.append(T[['symbol','scale','date','time','open','high','low','close','volume','amount','quality','quality_tick']])
  for a0 in Y[Y.date==d].itertuples():
   t0=T[T.time=='10:00:00'].iloc[0];q=Q[(Q.date==d)&(Q.group==a0.group)&(Q.code==a0.code)].iloc[0];br=B[(B.date==d)&(B.group==a0.group)&(B.code==a0.code)].iloc[0];vr0=abs(t0.volume/q.volume-1) if scale==5 else np.nan
   signals.append(dict(symbol=sym,scale=scale,date=d,group=a0.group,price_frozen=q.actual5m_price,price_actual=t0.close,price_diff=abs(q.actual5m_price-t0.close),volume_rel=vr0,ref_match=br.ref_match,signal_quality=bool(good and br.ref_match and abs(q.actual5m_price-t0.close)<=.0051 and (scale==15 or vr0<=.01)),signal_tick=bool(tick and br.ref_match and abs(q.actual5m_price-t0.close)<=.0101 and (scale==15 or vr0<=.01) and 3<=t0.close<=90 and abs(t0.close/br.ref-1)<.093)))
A0=pd.DataFrame(rows);Z=pd.DataFrame(signals);A0.to_csv(O/'daily_audit.csv',index=False);Z.to_csv(O/'signal_audit.csv',index=False);pd.concat(bars,ignore_index=True).to_csv(O/'intraday_windows.csv',index=False)
for (d,g),T in W.groupby(['date','group']):
 for sc in [15]+([5] if d=='2026-11-19' else []):
  strict=[];ticks=[];vendor=[]
  for a in T.itertuples():
   end=cal[di[a.date]+a.hold];V=A0[(A0.symbol==a.symbol)&(A0.scale==sc)&(A0.date>=d)&(A0.date<=end)];Y=Z[(Z.symbol==a.symbol)&(Z.scale==sc)&(Z.date==d)&(Z.group==g)];strict.append(bool(len(V)==a.hold+1 and V.quality.all() and len(Y)==1 and Y.signal_quality.all()));ticks.append(bool(len(V)==a.hold+1 and V.quality_tick.all() and len(Y)==1 and Y.signal_tick.all()));S0=ST[(ST.symbol==a.symbol)&(ST.date>=d)&(ST.date<=end)];vendor.append(bool(len(S0)==a.hold+1 and S0.vendor_nonst.all()))
  groups.append(dict(date=d,group=g,scale=sc,mode=T['mode'].iloc[0],strict_seats=sum(strict),tick_seats=sum(ticks),strict=all(strict),tick=all(ticks),vendor_all=all(vendor),vendor_seats=sum(vendor)))
G=pd.DataFrame(groups);G.to_csv(O/'group_audit.csv',index=False);(O/'audit_result.json').write_text(json.dumps(dict(files=len(man),daily_rows=len(A0),quality=int(A0.quality.sum()),signal_rows=len(Z),signal_quality=int(Z.signal_quality.sum()),group_rows=len(G),strict_groups=int(G.strict.sum()),tick_groups=int(G.tick.sum()),vendor_all=int(G.vendor_all.sum())),indent=2));print(G.to_string(index=False),flush=True)

