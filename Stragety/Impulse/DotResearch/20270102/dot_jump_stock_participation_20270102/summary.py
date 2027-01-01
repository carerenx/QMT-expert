from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_stock_participation_20270102'
P=pd.read_csv(O/'rounds.csv');I=pd.read_csv(O/'invalid_quotes.csv');P['guard']=P.runid.isin(set(I.runid));assert len(P)==1540 and P.settled.all()
P['period']=np.where(P.start<'2024-01-01','early','recent')
V=pd.read_csv(R/'v306/rounds.csv',dtype={'start':str});V=V[(V['mode']=='jump')&(V.qualified==1)].copy();V['start']=pd.to_datetime(V.start,format='%Y%m%d').dt.strftime('%Y-%m-%d')
A=P[(P.group=='original')&(P.variant=='base')&(P.pressure=='strict')].merge(V[['start','pct']],on='start',validate='one_to_one');err=abs(A.ret-A.pct/100)
audit=dict(n=len(A),exact=int((err<1e-7).sum()),within_0_05pp=int((err<=.0005).sum()),max_abs_error=float(err.max()),guard=int(A.guard.sum()))
(O/'native_compare.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True)
B=P[P.variant=='base'][['group','pressure','start','ret','dd','guard']].rename(columns={'ret':'base','dd':'base_dd','guard':'base_guard'})
P=P.merge(B,on=['group','pressure','start'],validate='many_to_one');P['delta']=P.ret-P.base;P['dddelta']=P.dd-P.base_dd
out=[]
for scope,X in [('all_guarded',P),('clean',P[~P.guard&~P.base_guard])]:
 for per,Y in [('all',X),('early',X[X.period=='early']),('recent',X[X.period=='recent'])]:
  for g,W in [('ALL',Y),('EXTERNAL',Y[Y.group!='original'])]+list(Y.groupby('group')):
   for (pressure,k),Z in W.groupby(['pressure','variant']):
    Q=Z.groupby('start')[['ret','base','delta','dd','dddelta']].mean();d=Q.delta.to_numpy();r=Q.ret.to_numpy()
    out.append(dict(scope=scope,period=per,group=g,pressure=pressure,variant=k,dates=len(Q),paths=len(Z),mean_ret=r.mean(),base=Q.base.mean(),delta=d.mean(),trim3_delta=np.sort(d)[:-3].mean() if len(d)>3 else np.nan,median_delta=np.median(d),wins=int((d>0).sum()),dd=Q.dd.mean(),dd_delta=Q.dddelta.mean(),full_seats=(Z.firstseats==5).mean(),invested=Z.invested.mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
print(S.query("scope=='clean' and group in ['ALL','original','EXTERNAL'] and period=='all'")[['group','pressure','variant','dates','mean_ret','base','delta','trim3_delta','dd_delta','full_seats']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(S.query("scope=='clean' and group=='EXTERNAL' and period!='all'")[['pressure','period','variant','dates','mean_ret','delta','trim3_delta']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
