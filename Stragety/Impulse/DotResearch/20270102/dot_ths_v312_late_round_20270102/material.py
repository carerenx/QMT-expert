from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_v312_late_round_20270102';O.mkdir(exist_ok=True);SRC=R/'dot_ths_native_late_minute_20270102';U=R/'dot_ths_late_daily_reference_20270102';REPO=R.parent.parent;S=REPO/'Stragety'/'Impulse'
P=np.load(SRC/'native_bars.npz');C=list(P['codes']);d0=pd.DatetimeIndex(pd.to_datetime(P['dates']));m0=P['bars'];obs=P['observed'];man=json.loads((U/'source_manifest.json').read_text());d=pd.DatetimeIndex(pd.to_datetime([x['date'] for x in man]));n=len(C);assert len(C)==106 and len(d)==55
protocol=dict(start='2026-11-16',reason='first date with all 106 actual grid data after 002129 official suspension, 20-day actual daily warmup; first signal determined by unchanged V312 timing',capital=[30000,50000],criteria='actual source OHLC and timestamps, all current signals legitimate, ETF 10am external coarse endpoint comparison only, no invented minutes, PAPER V312 unmodified, independent review and V314 joint stress; no real orders, report losses and missing as such',raw_source_sha=hashlib.sha256((SRC/'source_manifest.json').read_bytes()).hexdigest(),daily_source_sha=hashlib.sha256((U/'source_manifest.json').read_bytes()).hexdigest())
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));idx={c:k for k,c in enumerate(C)};close=np.full((len(d),n),np.nan);ref=close.copy();amount=close.copy();st=np.full((len(d),n),-1,np.int8);tr=np.zeros((len(d),n),bool);rows=[];A=np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz');C1=list(A['codes']);cm={c:k for k,c in enumerate(C1)};D=pd.DatetimeIndex(pd.to_datetime(A['dates']));raw={x:A[x] for x in ['open','high','low','close','valid','amount']};Y=np.full((len(d),241,n,6),np.nan);observed=np.zeros((len(d),n),bool)
for j,z in enumerate(man):
 p=U/'raw'/(z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str}).set_index('code');i=D.get_loc(d[j])
 for k,c in enumerate(C[1:],1):
  sym=('sh.' if c.startswith('6') else 'sz.')+c;a=Q.loc[sym];k1=cm[sym];actual=a.tradestatus=='1';tr[j,k]=actual;assert a.isST in ['0','1'];st[j,k]=int(a.isST);close[j,k]=float(a.close);ref[j,k]=float(a.preclose);amount[j,k]=float(a.amount) if actual else 0.
  if actual:
   z0=np.array([float(a[f]) for f in ['open','high','low','close']]);z1=np.array([raw[f][i,k1] for f in ['open','high','low','close']]);assert raw['valid'][i,k1] and np.max(abs(z0-z1))<.0051,(z['date'],c,z0,z1)
  else:
   assert not raw['valid'][i,k1] and close[j,k]>0 and ref[j,k]>0 and abs(close[j,k]/ref[j,k]-1)<1e-9
  rows.append(dict(date=z['date'],code=c,actual=actual,st=int(st[j,k]),daily_match=actual,reference=float(ref[j,k]),amount=float(amount[j,k])))
 if d[j] in d0:
  i0=d0.get_loc(d[j]);Y[j]=m0[i0];observed[j]=obs[i0]
ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);F=ns['F']['510300'];close[:,0]=F.close.reindex(d);ref[:,0]=(F.close*F.adj.shift(1)/F.adj).reindex(d);amount[:,0]=F.amount.reindex(d);tr[:,0]=True;st[:,0]=0
assert np.isfinite(close).all() and np.isfinite(ref).all() and np.isfinite(amount).all() and (close>0).all() and (ref>0).all();assert (abs(close/ref-1)<.12).all()
start=d.get_loc(pd.Timestamp(protocol['start']));assert start>=20 and observed[start:].all() and np.isfinite(Y[start:]).all() and observed[start-11:start,0].all()
# Validate true minute daily prices against actual daily provider. Native observation proceeds only after actual all-code grid.
for j in range(start,len(d)):
 assert np.max(abs(Y[j,-1,:,3]-close[j]))<.0051
 assert all(tr[j,:])
# Freeze first trigger rank based solely on actual known prices, not forward yield.
sys.path.insert(0,str(S));from observation_core import observe,VERSION
i=d.get_loc(pd.Timestamp('2026-11-19'));cal=list(d[i-20:i+1].strftime('%Y-%m-%d'));q=dict(codes=C,time=cal[-1]+'T10:00:00+08:00',complete=True,bar_times=[cal[-1]+'T10:00:00+08:00']*n,close=Y[i,30,:,3].tolist(),reference=ref[i].tolist(),volume=Y[i,30,:,4].tolist());orig=dict(codes=C,dates=cal[:-1],close=close[i-20:i].tolist(),reference=ref[i-20:i].tolist(),turnover=amount[i-20:i].tolist());state=dict(codes=C,date=cal[-2],version=VERSION,mode='cash',remaining=0,targets=[]);result=observe(C,cal,orig,state,q);assert result['state']['mode']=='dip' and len(result['state']['targets'])==5
names=result['state']['targets'];potential=[]
for j in range(i+1,len(d)):
 for c in names:
  k=idx[c]
  if abs(ref[j,k]-close[j-1,k])>.0051:potential.append(dict(date=str(d[j].date()),code=c,prior_close=float(close[j-1,k]),reference=float(ref[j,k])))
(O/'pretrade_signal.json').write_text(json.dumps(dict(date='2026-11-19',ranked_targets=names,eligible=result['eligible'],r10=result['long_move'],r3=result['short_move'],potential_actions=potential,prior=cal[:-1],only_actual=True),indent=2));pd.DataFrame(rows).to_csv(O/'daily_audit_local.csv',index=False)
np.savez_compressed(O/'material.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),close=close,reference=ref,amount=amount,bars=Y,observed=observed,st=st,trade=tr)
(O/'material_result.json').write_text(json.dumps(dict(daily_dates=len(d),stock_daily=len(rows),actual_traded=int(tr[:,1:].sum()),known_suspended=int((~tr[:,1:]).sum()),complete_days_from_start=int(observed[start:].all(1).sum()),start=protocol['start'],first_signal=result['state']['date'],eligible=result['eligible'],held_action_count=len(potential),material_sha=hashlib.sha256((O/'material.npz').read_bytes()).hexdigest()),indent=2));print('first actual native condition',result['state'], 'eligible',result['eligible'],'r10',result['long_move'],'corporate',potential,flush=True)

