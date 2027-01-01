from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sina_1m_probe_20270102';U=R/'dot_sina_15m_source_20270102';X=R/'dot_baostock_new_channels_20270102';E=R/'dot_etf_new_time_20270102';ns={};exec(compile((E/'study.py').read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns)
M=json.loads((O/'result.json').read_text());A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C=list(A['codes']);rows=[];bar=[];source=[];F=ns['F']['510300'];print('ETF columns',F.columns.tolist())
for x in M:
 c=x['code'];p=O/(c+'.json');b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==x['sha256'];q=pd.DataFrame(json.loads(b));q.day=pd.to_datetime(q.day);q[['open','high','low','close','volume','amount']]=q[['open','high','low','close','volume','amount']].astype(float);assert not q.day.duplicated().any();q['date']=q.day.dt.normalize();q['minute']=q.day.dt.hour*60+q.day.dt.minute
 if c in ['sh510300','sh600519']:
  expected=list(range(571,691))+list(range(781,898))+[900]
  p0=U/'raw'/(c+'.json');q15=pd.DataFrame(json.loads(json.loads(p0.read_text())['body']));q15.day=pd.to_datetime(q15.day);J=q.set_index('day')[['close']].join(q15.set_index('day')[['close']].astype(float),lsuffix='_1',rsuffix='_15',how='inner');delta=abs(J.close_1-J.close_15);source.append(dict(code=c,source='sina15',common=len(J),within_half_tick=int((delta<(0.00051 if c=='sh510300' else .0051)).sum()),max=float(delta.max())))
 else:expected=list(range(571,691))+list(range(781,931))
 for day,z in q.groupby('date'):
  if sorted(z.minute)!=expected:continue
  z=z.sort_values('minute');o=z.open.iloc[0];h=z.high.max();l=z.low.min();cl=z.close.iloc[-1];v=z.volume.sum();am=z.amount.sum();row=dict(code=c,date=str(day.date()),bars=len(z),open=o,high=h,low=l,close=cl,volume=v,amount=am)
  if c=='sh600519':
   i=d.get_loc(day);k=C.index('sh.600519');off=[float(A[k0][i,k]) for k0 in ['open','high','low','close']];row.update(official_open=off[0],official_high=off[1],official_low=off[2],official_close=off[3],ohlc_match=max(abs(np.array([o,h,l,cl])-off))<.005,amount_ratio=am/A['amount'][i,k]);row['official_volume']=float(A['vol_raw'][i,k]*(100 if A['units'][i,k]==2 else 1));row['volume_ratio']=v/row['official_volume']
  if c=='sh510300':
   z0=F.loc[day];row.update(official_close=float(z0.raw_close) if 'raw_close' in z0 else float(z0.close),ten=float(z[z.minute==600].close.iloc[0]));row['close_match']=abs(cl-row['official_close'])<.00051;row.update(official_open=z0.open,official_high=z0.high,official_low=z0.low,ohlc_match=max(abs(np.array([o,h,l,cl])-np.array([z0.open,z0.high,z0.low,z0.close])))<.00051,amount_ratio=am/z0.amount,official_volume=z0.volume,volume_ratio=v/z0.volume)
   fi=F.index.get_loc(day);ten_adj=row['ten']*float(z0.adj)/row['official_close'];r10=ten_adj/F.adj.iloc[fi-10]-1;r3=ten_adj/F.adj.iloc[fi-3]-1
   bar.append(dict(date=str(day.date()),actual_10=row['ten'],r10=r10,r3=r3,raw_dip=r10<-.04,raw_jump=r3>.025))
  rows.append(row)
Q=pd.DataFrame(rows);Q.to_csv(O/'daily_audit.csv',index=False);pd.DataFrame(source).to_csv(O/'endpoint_audit.csv',index=False);pd.DataFrame(bar).to_csv(O/'exact_10_signal.csv',index=False);print(Q.to_string(index=False));print(pd.DataFrame(source).to_string(index=False));print(pd.DataFrame(bar).to_string(index=False));(O/'audit_result.json').write_text(json.dumps(dict(complete_equity_days=int((Q.code=='sh510300').sum()),complete_stock_days=int((Q.code=='sh600519').sum()),complete_repo_days=int((Q.code=='sz131810').sum()),signal_count=int(sum(x['raw_dip'] or x['raw_jump'] for x in bar)),actual_schema='238 equity bars: no separate 09:30, absent 14:58/59 as closing auction aggregation; real10:00, not 241-bar exact engine tape'),indent=2))

