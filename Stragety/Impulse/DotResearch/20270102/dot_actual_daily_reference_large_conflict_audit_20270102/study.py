from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_daily_reference_large_conflict_audit_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';A=np.load(U/'official_daily_safe.npz');L=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');Z=np.load(R/'dot_weekly_actual_market_20270102/weekly_verified_adjusted.npz')
ca=A['codes'].tolist();cl=L['codes'].tolist();d=A['dates'].tolist();ci={c:k for k,c in enumerate(ca)};pair=[(j,ci[c]) for j,c in enumerate(cl) if c in ci];li=np.array([x[0] for x in pair]);ai=np.array([x[1] for x in pair]);codes=[ca[k] for k in ai]
tr=A['trade'][:,ai];st=A['st'][:,ai];close=A['close'][:,ai];ar=A['preclose'][:,ai];lr=Z['ref'][:,li];local=L['valid'][:,li];vol=A['volume'][:,ai];v0=L['vol_raw'][:,li];q0=L['units'][:,li];lc=L['close'][:,li];ok=(tr==1)&local&np.isfinite(ar)&(ar>0)&np.isfinite(lr)&(lr>0)
delta=np.where(ok,ar/lr-1,np.nan);big=np.argwhere(abs(delta)>.05);status=np.argwhere((tr!=1)&local);assert len(big)==1895 and len(status)==6
basic=pd.read_csv(R/'dot_historical_listing_age_20270102/stock_basic.csv',dtype=str).set_index('code')
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
H=pq.read_table(R/'dot_tdx_gbbq_20270102/gbbq_latest.parquet').to_pandas();H['symbol']=np.where(H.market==1,'sh.','sz.')+H.code;H['date']=H.datetime.astype(str);events=H.groupby(['symbol','date']).category.apply(lambda x:','.join(map(str,sorted(set(x))))).to_dict()
rows=[]
for j,k in big:
 c=codes[k];dt=d[j];prior=np.flatnonzero((tr[:j,k]==1)&np.isfinite(close[:j,k])&(close[:j,k]>0));last=int(prior[-1]) if len(prior) else None;pc=float(close[last,k]) if last is not None else np.nan;cat=events.get((c,dt.replace('-','')),'');ipo=basic.loc[c,'ipoDate'] if c in basic.index and 'ipoDate' in basic and not isinstance(basic.loc[c,'ipoDate'],pd.Series) else ''
 first=(last is None);actual_move=float(close[j,k]/ar[j,k]-1);old_move=float(close[j,k]/lr[j,k]-1)
 if first:kind='first_known_trade'
 elif j-last>1:kind='return_after_gap'
 elif '1' in cat.split(','):kind='issuer_action_category1'
 elif abs(pc-ar[j,k])<.0051:kind='actual_ref_equals_prev_close'
 else:kind='other_reference_event'
 rows.append(dict(date=dt,code=c,kind=kind,ipo=ipo,last_trade=d[last] if last is not None else '',gap_sessions=j-last if last is not None else -1,category=cat,source_close=float(close[j,k]),actual_ref=float(ar[j,k]),previous_actual_close=pc,legacy_ref=float(lr[j,k]),relative_error=float(delta[j,k]),actual_return=actual_move,legacy_return=old_move,actual_extreme=abs(actual_move)>=.09,legacy_extreme=abs(old_move)>=.09,actual_st=int(st[j,k])))
Q=pd.DataFrame(rows);Q.to_csv(O/'large_conflicts.csv',index=False)
out=[]
for j,k in status:
 out.append(dict(date=d[j],code=codes[k],source_trade=int(tr[j,k]),source_close=float(close[j,k]),source_volume=float(vol[j,k]),tdx_close=float(lc[j,k]),tdx_volume=float(v0[j,k])*(100 if q0[j,k]==2 else 1),tdx_volume_flag=int(q0[j,k]),source_st=int(st[j,k])))
S=pd.DataFrame(out);S.to_csv(O/'status_conflicts.csv',index=False)
summ=Q.groupby('kind').agg(rows=('code','size'),codes=('code','nunique'),actual_extreme=('actual_extreme','sum'),legacy_extreme=('legacy_extreme','sum'),mean_abs_err=('relative_error',lambda v:abs(v).mean()),max_abs_err=('relative_error',lambda v:abs(v).max())).reset_index();summ.to_csv(O/'summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(large_reference_conflicts=len(big),trading_status_conflicts=len(status),actual_extreme=int(Q.actual_extreme.sum()),legacy_extreme=int(Q.legacy_extreme.sum()),extreme_classification_flips=int((Q.actual_extreme!=Q.legacy_extreme).sum()),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(summ.round(5).to_string(index=False),flush=True);print(S.to_string(index=False),flush=True)

