from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_risk_decomposition_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
D=pd.DataFrame(hc);Y=np.log(D).diff();M=np.log(etf.adj).diff().to_numpy();X=pd.DataFrame(np.where(Y.notna(),M[:,None],np.nan))
# Sample moments estimated on prior 60 sessions, >=50 valid pairs, excluding decision day.
roll=lambda a:a.rolling(60,min_periods=50).mean().shift(1).to_numpy()
my=roll(Y);mx=roll(X);vy=np.maximum(roll(Y*Y)-my*my,0);vx=np.maximum(roll(X*X)-mx*mx,1e-12);cov=roll(X*Y)-mx*my
beta=(cov/vx).astype(np.float32);iv=np.sqrt(np.maximum(vy-cov*cov/vx,0)).astype(np.float32);tv=np.sqrt(vy).astype(np.float32);del X,Y,my,mx,vy,vx,cov
r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
for h in [20,40]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  entry=j+1;v=buy[entry];filled[j]=v;price=ho[entry];out=np.full(len(C),np.nan)
  for k in range(entry+h,entry+h+6):
   take=v&np.isnan(out)&sell[k];out[take]=ho[k,take];settled[j,take]=True
  miss=v&~settled[j]
  if miss.any():
   marks=np.full(len(C),np.nan)
   for k in range(entry+h+5,entry-1,-1):
    z=miss&np.isnan(marks)&np.isfinite(hc[k]);marks[z]=hc[k,z]
   out[miss]=marks[miss]
  r=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=r[v]-.006
 labels[h]=(ret,filled,settled)
paths=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for h in [20,40]:
 rt,filled,settled=labels[h]
 for clock in [0,h//2]:
  for j in range(anchor+clock,len(d)-h-6,h+1):
   for g in range(5):
    q=eligible[j]&np.isfinite(r20[j]);p=q&(G!=g);i=np.flatnonzero(q&(G==g)&np.isfinite(beta[j])&np.isfinite(iv[j])&np.isfinite(tv[j]))
    if len(i)<30 or p.sum()<300:continue
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    pick=lambda k,sg,a=i:np.array(sorted(a,key=lambda v:(sg*k[j,v],C[v]))[:10],dtype=int)
    mod=i[(beta[j,i]>=.8)&(beta[j,i]<=1.2)]
    A=dict(low_total=pick(tv,1),low_total20=pick(vol,1),low_iv=pick(iv,1),low_beta=pick(beta,1),high_iv=pick(iv,-1),high_beta=pick(beta,-1),moderate_iv=pick(iv,1,mod),whole=i)
    Rr={k:float(rt[j,a].mean())*(len(a)/10 if k=='moderate_iv' else 1) if len(a) else 0. for k,a in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in A};ch['etf']='etf';ch['regime']='moderate_iv' if st=='bull' else 'low_total' if st=='mixed' else 'cash';ch['regime_iv']='low_iv' if st!='bear' else 'cash';ch['filtered_total']='low_total' if st!='bear' else 'cash';ch['filtered_beta']='low_beta' if st!='bear' else 'cash';ch['filtered_etf']='etf' if st!='bear' else 'cash'
    for pol,arm in ch.items():
     a=A.get(arm,np.array([],dtype=int));exp=0. if arm=='cash' else len(a)/10 if arm=='moderate_iv' else 1.
     paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,arm=arm,invested=exp,net=Rr[arm],etf=ef*exp,whole=Rr['whole']*exp,n=len(a),beta=float(np.nanmean(beta[j,a])) if len(a) else np.nan,iv=float(np.nanmean(iv[j,a])) if len(a) else np.nan,filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean().sort_index();a=Q.net-Q.etf;eq=np.r_[1,np.cumprod(1+Q.net)]
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),avg_beta=Z.beta.mean(),avg_iv=Z.iv.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['low_total','low_iv','low_beta','high_iv','high_beta','regime','regime_iv','filtered_total','filtered_beta','filtered_etf']")[['h','clock','policy','period','dates','net','alpha','trim3','avg_beta','avg_iv']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),stocks=len(C),dates=len(d),lookback=60,min_pairs=50),indent=2))
