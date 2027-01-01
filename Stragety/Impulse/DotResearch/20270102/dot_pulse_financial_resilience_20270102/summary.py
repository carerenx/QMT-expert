from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_financial_resilience_20270102'
P=pd.read_csv(O/'rounds.csv');I=pd.read_csv(O/'invalid_quotes.csv');P['guard']=P.runid.isin(set(I.runid));assert len(P)==1596
P['period']=np.where(P.start<'2024-01-01','early','recent')
V=pd.read_csv(R/'v306/rounds.csv',dtype={'start':str});V=V[(V['mode']=='dip')&(V.qualified==1)].copy();V['start']=pd.to_datetime(V.start,format='%Y%m%d').dt.strftime('%Y-%m-%d')
A=P[(P.group=='original')&(P.variant=='base')&(P.pressure=='strict')].merge(V[['start','pct']],on='start',validate='one_to_one');err=abs(A.ret-A.pct/100)
audit=dict(n=len(A),settled=int(A.settled.sum()),exact=int((err<1e-7).sum()),max_abs_error=float(err.max()),guard=int(A.guard.sum()))
(O/'native_compare.json').write_text(json.dumps(audit,indent=2));print(audit)
out=[]
for base in ['base','base_finance']:
 B=P[P.variant==base][['group','pressure','start','ret','ret_mark','dd','guard','settled']].rename(columns={'ret':'base','ret_mark':'base_mark','dd':'base_dd','guard':'base_guard','settled':'base_settled'})
 T=P.merge(B,on=['group','pressure','start'],validate='many_to_one')
 for scope,X in [('all_mark',T),('clean',T[T.settled&T.base_settled&~T.guard&~T.base_guard])]:
  X=X.copy();X['use']=X.ret_mark if scope=='all_mark' else X.ret;X['base_use']=X.base_mark if scope=='all_mark' else X.base;X['delta']=X.use-X.base_use;X['dddelta']=X.dd-X.base_dd
  for per,Y in [('all',X),('early',X[X.period=='early']),('recent',X[X.period=='recent'])]:
   for g,W in [('ALL',Y),('EXTERNAL',Y[Y.group!='original'])]+list(Y.groupby('group')):
    for (pressure,k),Z in W.groupby(['pressure','variant']):
     Q=Z.groupby('start')[['use','base_use','delta','dd','dddelta']].mean();d=Q.delta.to_numpy()
     out.append(dict(base_variant=base,scope=scope,period=per,group=g,pressure=pressure,variant=k,dates=len(Q),paths=len(Z),net=Q.use.mean(),base_net=Q.base_use.mean(),delta=d.mean(),trim3_delta=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,dd=Q.dd.mean(),dd_delta=Q.dddelta.mean(),seats=Z.firstseats.mean(),unsettled=int((~Z.settled).sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
print(S.query("base_variant=='base_finance' and scope=='clean' and group in ['ALL','original','EXTERNAL'] and period=='all'")[['group','pressure','variant','dates','net','base_net','delta','trim3_delta','dd_delta','seats']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(S.query("base_variant=='base_finance' and scope=='clean' and group=='EXTERNAL' and period!='all'")[['pressure','period','variant','dates','net','delta','trim3_delta']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
