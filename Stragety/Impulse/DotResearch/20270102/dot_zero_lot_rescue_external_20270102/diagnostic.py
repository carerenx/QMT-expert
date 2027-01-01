from pathlib import Path
import pandas as pd,numpy as np,json
O=Path(__file__).parent;d=pd.read_csv(O/'rounds.csv');bad=pd.read_csv(O/'invalid_quotes.csv');badids=set(bad.runid);d['valid']=d.settled&~d.runid.isin(badids);keys=['group','capital','start','pressure'];a=d[d.variant=='base'].set_index(keys);b=d[d.variant=='zero_rescue'].set_index(keys);assert a.index.equals(b.index)
x=pd.DataFrame({'valid':a.valid&b.valid,'rescued':b.rescue_used.fillna(False),'base':a.ret_mark,'rescue':b.ret_mark,'delta':b.ret_mark-a.ret_mark,'base_dd':a.dd,'rescue_dd':b.dd,'dd_delta':b.dd-a.dd,'base_seats':a.firstseats,'rescue_seats':b.firstseats,'fee_delta':b.fees-a.fees}).reset_index()
assert (abs(x.loc[~x.rescued,'delta'])<1e-10).all() and (abs(x.loc[~x.rescued,'dd_delta'])<1e-10).all()
def stats(z):
 r=z[z.rescued];ev=z.groupby('start').delta.mean();return dict(pairs=len(z),dates=z.start.nunique(),triggered=len(r),trigger_dates=r.start.nunique(),all_delta=z.delta.mean(),trigger_delta=r.delta.mean(),trigger_win=(r.delta>0).mean(),trigger_dd_delta=r.dd_delta.mean(),date_delta=ev.mean(),trim_best_date=ev.sort_values().iloc[:-1].mean() if len(ev)>1 else None,positive_dates=int((ev>1e-12).sum()),negative_dates=int((ev< -1e-12).sum()))
valid=x[x.valid].copy();rows=[]
for (cap,pr),z in valid.groupby(['capital','pressure']):
 for label,w in [('original',z[z.group=='original']),('external',z[z.group!='original']),('all',z)]:
  rows.append(dict(capital=cap,pressure=pr,scope=label,**stats(w)))
pd.DataFrame(rows).to_csv(O/'summary.csv',index=False)
x.to_csv(O/'paired_aggregate.csv',index=False)
x.groupby(['capital','pressure','start']).agg(pairs=('delta','size'),valid=('valid','sum'),rescues=('rescued','sum'),delta=('delta','mean')).reset_index().to_csv(O/'date_aggregate.csv',index=False)
print(pd.DataFrame(rows).round(5).to_string(index=False));print(x[x.rescued].groupby(['capital','pressure','group']).agg(n=('delta','size'),delta=('delta','mean'),dd=('dd_delta','mean'),valid=('valid','sum')).to_string());print('valid',len(valid),'invalid',len(x)-len(valid),'rescues',int(x.rescued.sum()))

