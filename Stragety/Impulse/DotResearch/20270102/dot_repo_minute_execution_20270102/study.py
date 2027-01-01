from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_minute_execution_20270102';O.mkdir(exist_ok=True);U=R/'dot_repo_minute_source_20270102';M=json.loads((U/'source_manifest.json').read_text());D=pd.read_csv(R/'dot_repo_cash_overlay_20270102'/'R001_daily.csv',index_col=0,parse_dates=[0]);dates=D.index;src=pd.read_csv(U/'daily_compare.csv',parse_dates=['date']);base=pd.read_csv(R/'dot_pulse_capital_replay_20270102'/'50000'/'daily.csv',parse_dates=['day']).set_index('day');rows=[]
for e in M:
 c=e['code'];scale=e['scale'];p=U/f'{c}_{scale}.json';b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==e['sha256'];P=pd.DataFrame(json.loads(b));P.day=pd.to_datetime(P.day);P[['open','high','low','close','volume']]=P[['open','high','low','close','volume']].astype(float);P['date']=P.day.dt.normalize();P['minute']=P.day.dt.hour*60+P.day.dt.minute
 valid=set(src[(src.code==c)&(src.scale==scale)].date)
 for day,Q in P.groupby('date'):
  if day not in valid:continue
  j=dates.get_loc(day)
  if j+2>=len(dates):continue
  nday=(dates[j+2]-dates[j+1]).days;assert nday>=1
  post=Q[Q.minute>900].sort_values('minute');assert len(post)==30//scale
  # Price after first finished bar; next full bar modeled conservative fill at limit only if *entire* bar traded at rate >= limit.
  current=post.iloc[0];future=post.iloc[1];flat=day in base.index and base.loc[day,'targets']==0 and base.loc[day,'due']==0
  for capital in [20000,30000,50000]:
   for mode in ['fixed','native_flat_50k']:
    if mode=='native_flat_50k' and (capital!=50000 or not flat):continue
    available=capital if mode=='fixed' else float(base.loc[day,'cash']);a=np.floor((available-5)/1000)*1000
    for fee,minfee in [(1e-5,0),(2e-5,0),(1e-5,5)]:
     f=max(a*fee,minfee);breakeven=f/a*365/nday*100
     for haircut in [.05,.2]:
      limit=float(np.ceil(max(breakeven+.05,current.close-haircut)*1000)/1000);placed=current.close>=limit;fill=placed and future.low>=limit and future.volume*1000*.00001>=a
      profit=a*limit/100*nday/365-f if fill else 0.
      rows.append(dict(code=c,scale=scale,date=str(day.date()),mode=mode,capital=capital,fee=fee,minfee=minfee,haircut=haircut,interest_days=nday,amount=a if fill else 0.,quote=current.close,limit=limit,next_low=future.low,next_high=future.high,placed=placed,filled=fill,net=profit,day_low=float(D.loc[day,'low']) if c=='sz131810' else np.nan))
P=pd.DataFrame(rows);P.to_csv(O/'paths.csv',index=False)
S=P.groupby(['code','scale','mode','capital','fee','minfee','haircut']).agg(days=('date','size'),placed=('placed','sum'),filled=('filled','sum'),principal=('amount','sum'),net=('net','sum'),interest_days=('interest_days','sum')).reset_index();S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),accounts=len(S),price='actual completed 5/15m post-stock-close bar; conservative next full bar low >= observed quote minus haircut, volume cap 0.001%; not actual fills'),indent=2));print(S.query("code=='sz131810' and capital==50000 and fee==.00001 and minfee==0")[['scale','mode','haircut','days','placed','filled','net']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

