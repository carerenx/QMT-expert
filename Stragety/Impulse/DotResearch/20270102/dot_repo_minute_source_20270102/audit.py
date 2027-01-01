from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_minute_source_20270102';U=R/'dot_repo_cash_overlay_20270102';m=json.loads((O/'source_manifest.json').read_text());stats=[];rows=[];tables={}
for x in m:
 c=x['code'];n=x['scale'];p=O/f'{c}_{n}.json';b=p.read_bytes();assert x['sha256']==hashlib.sha256(b).hexdigest();P=pd.DataFrame(json.loads(b));P.day=pd.to_datetime(P.day);P[['open','high','low','close','volume']]=P[['open','high','low','close','volume']].astype(float);assert not P.day.duplicated().any();P['date']=P.day.dt.normalize();P['minute']=P.day.dt.hour*60+P.day.dt.minute;tables[c,n]=P
 expected=list(range(570+n,690+1,n))+list(range(780+n,930+1,n));D=pd.read_csv(U/('GC001_daily.csv' if c=='sh204001' else 'R001_daily.csv'),parse_dates=[0],index_col=0)
 for day,Q in P.groupby('date'):
  if sorted(Q.minute.tolist())!=expected:continue
  z=D.loc[day];post=Q[Q.minute>900];first=post.iloc[0];last=post.iloc[-1];full=Q.sort_values('day');vol=float(full.volume.sum());rows.append(dict(code=c,scale=n,date=str(day.date()),bars=len(Q),daily_open=z.open,daily_high=z.high,daily_low=z.low,daily_close=z.close,raw_open=full.open.iloc[0],raw_high=full.high.max(),raw_low=full.low.min(),last_trade=full.close.iloc[-1],vol_ratio=vol/z.volume,post_bars=len(post),post_vol=post.volume.sum(),post_low=post.low.min(),post_high=post.high.max(),post_first_close=first.close,post_last_close=last.close,post_first_time=first.minute,post_last_time=last.minute))
A=pd.DataFrame(rows);A.to_csv(O/'daily_compare.csv',index=False)
for (c,n),Q in A.groupby(['code','scale']):
 delta=Q.post_first_close-Q.daily_close;stats.append(dict(code=c,scale=n,dates=len(Q),first=Q.date.min(),last=Q.date.max(),open_match=int((abs(Q.daily_open-Q.raw_open)<.00051).sum()),high_match=int((abs(Q.daily_high-Q.raw_high)<.00051).sum()),low_match=int((abs(Q.daily_low-Q.raw_low)<.00051).sum()),last_equal_daily_vwap=int((abs(Q.daily_close-Q.last_trade)<.00051).sum()),post_first_below_vwap=int((delta<0).sum()),post_first_median_delta=float(delta.median()),post_first_min=float(Q.post_first_close.min()),post_low_median=float(Q.post_low.median()),post_first_median=float(Q.post_first_close.median()),vol_ratio_median=float(Q.vol_ratio.median()),min_post_vol=float(Q.post_vol.min())))
S=pd.DataFrame(stats);S.to_csv(O/'summary.csv',index=False);print(S.to_string(index=False));print(A.tail(2).to_string(index=False));cross=[]
for c in ['sh204001','sz131810']:
 P=tables[c,5].set_index('day');Q=tables[c,15].set_index('day');J=P[['close']].join(Q[['close']],lsuffix='_5',rsuffix='_15',how='inner');delta=abs(J.close_5-J.close_15);cross.append(dict(code=c,common_endpoints=len(J),within_half_tick=int((delta<.00051).sum()),maximum=delta.max()))
pd.DataFrame(cross).to_csv(O/'cross_resolution.csv',index=False);print(pd.DataFrame(cross).to_string(index=False))
