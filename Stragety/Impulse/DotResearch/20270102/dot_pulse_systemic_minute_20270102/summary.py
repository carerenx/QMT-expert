from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_systemic_minute_20270102';P=pd.read_csv(O/'rounds.csv');I=pd.read_csv(O/'invalid_quotes.csv');bad=set(I.runid);Q=P[P.variant=='base'][['group','pressure','start','ret_mark','ret','settled','dd','runid']].rename(columns={'ret_mark':'base','ret':'base_real','settled':'base_settled','dd':'base_dd','runid':'base_id'})
X=P.merge(Q,on=['group','pressure','start'],validate='many_to_one');X['delta']=X.ret_mark-X.base;X['delta_dd']=X.dd-X.base_dd;X['clean']=X.settled&X.base_settled&~X.runid.isin(bad)&~X.base_id.isin(bad);X['period']=np.where(X.start<'2024-01-01','early','recent');out=[]
for (pr,v),W in X.groupby(['pressure','variant']):
 for per,V in [('early',W[W.period=='early']),('recent',W[W.period=='recent']),('all',W)]:
  for scope,Z in [('all_mark',V),('clean_pair',V[V.clean])]:
   for g,S in [('ALL',Z),('EXTERNAL',Z[Z.group!='original'])]+list(Z.groupby('group')):
    if S.empty:continue
    D=S.groupby('start')[['ret_mark','base','delta','dd','base_dd','delta_dd','invested']].mean();a=D.delta
    out.append(dict(pressure=pr,variant=v,period=per,scope=scope,group=g,dates=len(D),pairs=len(S),net=D.ret_mark.mean(),base=D.base.mean(),delta=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,trim3_net=np.sort(D.ret_mark)[:-3].mean() if len(a)>3 else np.nan,positive_delta=(a>0).mean(),dd_mean=D.dd.mean(),dd_worst=D.dd.min(),dd_delta=D.delta_dd.mean(),invested=D.invested.mean(),settled=int(S.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("group=='ALL' and scope=='clean_pair'")[['pressure','variant','period','dates','pairs','net','base','delta','trim3','trim3_net','dd_mean','dd_delta']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
native=pd.read_csv(R/'v306'/'rounds.csv',dtype={'start':str});native=native[(native.qualified==1)&(native['mode']=='dip')];native.start=pd.to_datetime(native.start).dt.strftime('%Y-%m-%d')
B=P[(P.group=='original')&(P.variant=='base')&(P.pressure=='strict')].merge(native[['start','pct']],on='start')
(O/'native_compare.json').write_text(json.dumps(dict(n=len(B),max_abs=float(np.max(abs(B.ret_mark-B.pct/100))),mean=float(np.mean(B.ret_mark-B.pct/100)),exact=int(np.isclose(B.ret_mark,B.pct/100,atol=1e-9,rtol=0).sum())),indent=2))
P.groupby(['pressure','variant']).agg(n=('settled','size'),settled=('settled','sum'),fills=('fill_count','sum'),first_seats=('firstseats','mean'),fees=('fees','mean')).reset_index().to_csv(O/'execution_summary.csv',index=False)
