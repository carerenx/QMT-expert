from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_activity_price_regime_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
ar=np.log(np.where(ok&(amt>0)&(liq>0),amt/np.maximum(liq,1),np.nan));a5=pd.DataFrame(ar).rolling(5,min_periods=5).mean().to_numpy()
h=5;ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
for j in range(21,len(d)-h-6):
 entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;out=np.full(len(C),np.nan)
 for k in range(entry+h,entry+h+6):
  q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
 miss=v&~settled[j]
 for k in range(entry+h+5,entry-1,-1):
  q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
 rr=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=rr[v]-.006
labels[5]=(ret,filled,settled)
paths=[];states=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for g in range(5):
 peer=G!=g;target=G==g;market=np.nanmedian(np.where(eligible[:,peer],ar[:,peer],np.nan),axis=1);lo=pd.Series(market).rolling(60,min_periods=50).quantile(.2).shift(1).to_numpy();hi=pd.Series(market).rolling(60,min_periods=50).quantile(.8).shift(1).to_numpy()
 for h in [5,12]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);i=np.flatnonzero(q&target&np.isfinite(a5[j]))
    if p.sum()<300 or len(i)<30 or not np.isfinite([market[j],lo[j],hi[j]]).all():continue
    bb=(r20[j,p]>0).mean();e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    act='high' if market[j]>=hi[j] else 'low' if market[j]<=lo[j] else 'normal'
    order=np.array(sorted(i,key=lambda k:(a5[j,k],C[k])));low=order[:len(order)//3];high=order[-len(order)//3:];rank=r5[j]/np.maximum(vol[j],1e-8)
    pick=lambda ix,sg:np.array(sorted(ix,key=lambda k:(sg*rank[k],C[k]))[:5])
    A=dict(high_loser=pick(high,1),high_winner=pick(high,-1),low_loser=pick(low,1),low_winner=pick(low,-1),all_loser=pick(i,1),all_winner=pick(i,-1),lowvol=np.array(sorted(i,key=lambda k:(vol[j,k],C[k]))[:5]),whole=i)
    Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+h+1]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    arm='high_winner' if st=='bull' and act=='high' else 'high_loser' if st=='bear' and act=='high' else 'low_loser' if st=='mixed' and act!='high' else 'cash'
    ch={k:k for k in A};ch.update(etf='etf',regime=arm,capitulation='high_loser' if st=='bear' and act=='high' else 'cash',quiet_reversal='low_loser' if st!='bear' and act=='low' else 'cash',regime_etf='etf' if arm!='cash' else 'cash')
    states.append(dict(group=g,h=h,clock=clock,date=str(d[j].date()),state=st,activity=act,market_log_amount_ratio=market[j],threshold_low=lo[j],threshold_high=hi[j],breadth=bb))
    for pol,v in ch.items():
     a=A.get(v,np.array([],dtype=int));exp=v!='cash'
     paths.append(dict(group=g,h=h,clock=clock,date=str(d[j].date()),state=st,activity=act,policy=pol,arm=v,invested=exp,net=Rr[v],etf=ef*exp,whole=Rr['whole']*exp,n=len(a),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,trim3_net=np.sort(Q.net)[:-3].mean() if len(a)>3 else np.nan,seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','activity','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state','activity']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['high_loser','low_loser','high_winner','low_winner','regime','capitulation','quiet_reversal','regime_etf']")[['h','clock','policy','period','dates','invested','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
