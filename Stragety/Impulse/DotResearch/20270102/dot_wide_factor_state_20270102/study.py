from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); SRC=R/'dot_wide_daily_20270102';O=R/'dot_wide_factor_state_20270102';O.mkdir(exist_ok=True)
s=(SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0]
exec(compile(s,'verified_wide_reader_and_daily_execution','exec'),globals());O=R/'dot_wide_factor_state_20270102'
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();r60=(D/D.shift(60)-1).to_numpy();er20=etf.adj.pct_change(20)
rt,filled,settled=labels[12];states=[];paths=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for g in range(5):
 peer=G!=g;target=G==g
 for clock in [0,6]:
  for j in range(anchor+clock,len(d)-18,13):
   q=eligible[j];p=q&peer&np.isfinite(r20[j]);t=q&target&np.isfinite(r60[j])&np.isfinite(r20[j]);ix=np.flatnonzero(t)
   if p.sum()<300 or len(ix)<20:continue
   bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
   rank_m=r60[j]/np.maximum(vol[j],1e-8);rank_r=r5[j]/np.maximum(vol[j],1e-8)
   mom=np.array(sorted(ix,key=lambda k:(-rank_m[k],C[k]))[:5]);rev=np.array(sorted(ix,key=lambda k:(rank_r[k],C[k]))[:5]);low=np.array(sorted(ix,key=lambda k:(vol[j,k],C[k]))[:5])
   A=dict(mom=mom,rev=rev,low=low,whole=ix);returns={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+13]/etf.adj_open.iloc[j+1]-1-.002;returns['etf']=ef;returns['cash']=0.
   active=st!='bear'
   choices={'momentum':'mom','reversal':'rev','lowvol':'low','regime_low':'mom' if st=='bull' else 'low' if st=='mixed' else 'cash','regime_rev':'mom' if st=='bull' else 'rev' if st=='mixed' else 'cash','filtered_low':'low' if active else 'cash','filtered_mom':'mom' if active else 'cash','filtered_rev':'rev' if active else 'cash','filtered_etf':'etf' if active else 'cash','whole':'whole','etf':'etf'}
   state=dict(group=g,clock=clock,date=str(d[j].date()),j=j,state=st,peer_n=int(p.sum()),target_n=len(ix),breadth=bb,etf20=e,mom=returns['mom'],rev=returns['rev'],low=returns['low'],whole=returns['whole'],etf=ef);states.append(state)
   for policy,arm in choices.items():
    ind=A.get(arm,np.array([],dtype=int));v=returns[arm];exp=arm!='cash'
    paths.append(dict(group=g,clock=clock,date=state['date'],j=j,state=st,policy=policy,arm=arm,invested=exp,net=v,matched_etf=ef*exp,matched_whole=returns['whole']*exp,n=len(ind),filled=int(filled[j,ind].sum()),settled=int(settled[j,ind].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (clock,policy),W in P.groupby(['clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','matched_etf','matched_whole','invested']].mean().sort_index();r=Q.net.to_numpy();a=Q.net-Q.matched_etf;eq=np.r_[1,np.cumprod(1+r)]
   out.append(dict(clock=clock,policy=policy,period=per,group=g,n=len(Z),dates=len(Q),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.matched_whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),n_seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("group=='ALL' and policy in ['momentum','reversal','lowvol','regime_low','regime_rev','filtered_low','filtered_etf']").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(stocks=len(C),states=len(states),paths=len(P))),encoding='utf8')
