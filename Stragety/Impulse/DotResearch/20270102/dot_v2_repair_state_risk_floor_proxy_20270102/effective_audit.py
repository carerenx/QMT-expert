"""Ex-post diagnostic only: exact paired decision opportunities; no strategy fitting."""
from pathlib import Path
import pandas as pd
import numpy as np
r=Path(__file__).resolve().parent
d=pd.read_csv(r/'decisions.csv')
key=['source','offset','capital','slip','date','signal_date']
a=d[d.policy=='repair'].merge(d[d.policy=='vanilla'],on=key,suffixes=('_r','_v'),validate='one_to_one')
a['effective']=(a.desired_equity_r-a.desired_equity_v)>1e-12
a['different_trigger']=a.trigger_r!=a.trigger_v
a['effective_and_trigger_r']=a.effective&a.trigger_r
a['effective_and_trigger_v']=a.effective&a.trigger_v
assert (a.effective== (a.repair_state_r & (a.ewma_vol_r>.20/.75))).all()
s=a.groupby('source').agg(decisions=('effective','size'),repair=('repair_state_r','sum'),effective=('effective','sum'),different_trigger=('different_trigger','sum'),effective_trigger_r=('effective_and_trigger_r','sum'),effective_trigger_v=('effective_and_trigger_v','sum')).reset_index()
u=a[a.effective].groupby('source').signal_date.nunique()
s['unique_effective_dates']=s.source.map(u)
s.to_csv(r/'effective_audit.csv',index=False)
p=pd.read_csv(r/'paired.csv');p=p[p.window=='all'].copy()
p['positive']=p.log_alpha>1e-10;p['ci_positive']=p.lo>0;p['trim_positive']=p.trim3>0
p.groupby(['source','control']).agg(paths=('log_alpha','size'),median_log_alpha=('log_alpha','median'),positive=('positive','sum'),ci_positive=('ci_positive','sum'),trim_positive=('trim_positive','sum')).to_csv(r/'paired_audit.csv')
print(s.to_string(index=False))
