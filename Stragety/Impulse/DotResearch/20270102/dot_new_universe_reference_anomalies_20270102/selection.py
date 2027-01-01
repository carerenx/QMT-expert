from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_new_universe_reference_anomalies_20270102';U=R/'dot_all_monthly_universe_20270102';A=np.load(U/'raw_daily.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);d=pd.DatetimeIndex(pd.to_datetime(A['dates']));fixed=A['fixed'];valid=A['valid'];ref=Z['ref'];raw=A['close'];P=pd.read_csv(O/'suspects_local.csv');P=P[~P.fixed][['code','date']].assign(scope='outside_normal_limit')
# Independent samples: every actual inferred action reference differs from last traded price more than one tick;
# multi-session absence and ordinary known positive actual quote. No future stock eligibility selection beyond research data QA.
rows=[]
for k in np.flatnonzero(~fixed):
 ii=np.flatnonzero(valid[:,k]);i=ii[1:];prev=ii[:-1];r=ref[i,k];old=raw[prev,k];gap=i-prev;chg=abs(r-old)>.011
 for a,b,g,change in zip(i,prev,gap,chg):
  scope='inferred_action' if change else 'resume_gap' if g>=6 else 'ordinary'
  c=C[k];dd=str(d[a].date());h=hashlib.sha256((c+'/'+dd+'/'+scope).encode()).hexdigest();rows.append((c,dd,scope,h))
T=pd.DataFrame(rows,columns=['code','date','scope','hash']);T['year']=T.date.str[:4];T=T.merge(P[['code','date']].assign(known=True),on=['code','date'],how='left');T=T[T.known.isna()];S=T.sort_values('hash').groupby(['scope','year'],group_keys=False).head(10)
Q=pd.concat([P,S[['code','date','scope']]],ignore_index=True);assert not Q.duplicated(['code','date']).any();Q.to_csv(O/'selection.csv',index=False)
print(Q.groupby('scope').size().to_string());print('total',len(Q))

