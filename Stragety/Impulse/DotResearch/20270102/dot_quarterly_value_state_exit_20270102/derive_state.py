from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_quarterly_value_state_exit_20270102';O=OUT
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date);assert d[:len(days)].equals(days)
folders=['v64/data','v73/E/data','v73/F/data','v73/C/data','v73/D/data','v84/data','audit72/peer/data'];loc=set()
for f in folders:
 a=pd.read_csv(R/f/'audit.csv',dtype={'code':str});loc.update(c for c in a.loc[a.accepted,'code'] if c!='510300')
peer=np.array([c[3:] not in loc for c in C]);assert peer.sum()==3592
r20=(pd.DataFrame(hc)/pd.DataFrame(hc).shift(20)-1).to_numpy();er20=etf.adj.pct_change(20).to_numpy();state=[];breadth=[];ns=[]
for j in range(len(days)):
 p=eligible[j]&peer&np.isfinite(r20[j]);e=er20[j];b=float((r20[j,p]>0).mean()) if p.sum() else np.nan
 st='bull' if e>0 and b>=.60 else 'bear' if e<0 and b<=.40 else 'mixed'
 if not np.isfinite([e,b]).all() or p.sum()<300:st='unknown'
 state.append(st);breadth.append(b);ns.append(int(p.sum()))
P=pd.DataFrame(dict(date=days.strftime('%Y-%m-%d'),state=state,breadth=breadth,etf20=er20[:len(days)],peer_n=ns));P.to_csv(O/'daily_state.csv',index=False)
Q=pd.read_csv(R/'dot_quarterly_value_minute_20270102/plans.csv');Q=Q[Q.h==40];X=Q.merge(P,left_on='signal',right_on='date',validate='many_to_one');assert len(X)==len(Q) and (X.state_x==X.state_y).all() and np.max(abs(X.breadth_x-X.breadth_y))<1e-12
(O/'state_audit.json').write_text(json.dumps(dict(dates=len(P),plans=len(Q),matches=int((X.state_x==X.state_y).sum()),state_counts=P.state.value_counts().to_dict(),sha256=hashlib.sha256((O/'daily_state.csv').read_bytes()).hexdigest()),indent=2));print('state matched',len(Q),flush=True)
