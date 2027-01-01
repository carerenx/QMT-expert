from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_pulse_risk_split_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
D=pd.DataFrame(hc);Y=np.log(D).diff();M=np.log(etf.adj).diff().to_numpy();X=pd.DataFrame(np.where(Y.notna(),M[:,None],np.nan))
roll=lambda a:a.rolling(60,min_periods=50).mean().shift(1).to_numpy()
my=roll(Y);mx=roll(X);vy=np.maximum(roll(Y*Y)-my*my,0);vx=np.maximum(roll(X*X)-mx*mx,1e-12);cov=roll(X*Y)-mx*my
beta=(cov/vx).astype(np.float32);iv=np.sqrt(np.maximum(vy-cov*cov/vx,0)).astype(np.float32);tv=np.sqrt(vy).astype(np.float32);sys=np.sqrt(np.maximum(vy-iv*iv,0)).astype(np.float32)*np.sign(beta);frac=(np.maximum(sys,0)**2/np.maximum(tv*tv,1e-12)).astype(np.float32);old=Y.rolling(10,min_periods=10).std().shift(11).to_numpy();del X,Y,my,mx,vy,vx,cov
er10=etf.adj.pct_change(10);er3=etf.adj.pct_change(3)
ev=[];j=next(k for k in range(len(d)) if d[k]>=pd.Timestamp('2021-01-01'))
while j<len(d)-18:
 if er10.iloc[j]<-.04:state='dip';h=12
 elif er3.iloc[j]>.025:state='jump';h=3
 else:j+=1;continue
 ev.append((j,state,h));j+=h
rows=[]
for j,st,h in ev:
 rt,filled,settled=labels[h];rank=vol[j] if st=='dip' else old[j];ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
 for g in range(5):
  ix=np.flatnonzero(eligible[j]&(G==g)&np.isfinite(rank)&np.isfinite(beta[j])&np.isfinite(iv[j])&np.isfinite(frac[j]))
  if len(ix)<40:continue
  order=np.array(sorted(ix,key=lambda k:(-rank[k],C[k])));top=order[:max(10,len(order)//4)]
  pick=lambda rank,sg,a=ix:np.array(sorted(a,key=lambda k:(sg*rank[k],C[k]))[:5])
  A=dict(base=order[:5],high_sys=pick(sys[j],-1),high_iv=pick(iv[j],-1),systemic_top=pick(frac[j],-1,top),idiosyncratic_top=pick(frac[j],1,top),low_iv_top=pick(iv[j],1,top),whole=ix)
  base=float(rt[j,A['base']].mean())
  for arm,a in A.items():
   r=float(rt[j,a].mean());rows.append(dict(group=g,date=str(d[j].date()),state=st,h=h,arm=arm,n=len(a),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum()),net=r,etf=ef,alpha=r-ef,base=base,delta=r-base,beta=float(beta[j,a].mean()),iv=float(iv[j,a].mean()),systemic_share=float(frac[j,a].mean()),base_overlap=len(set(a)&set(A['base']))))
P=pd.DataFrame(rows);P.to_csv(O/'paths.csv',index=False);out=[]
for (st,arm),W in P.groupby(['state','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','alpha','base','delta','beta','iv','systemic_share']].mean();a=Q.alpha;b=Q.delta
   out.append(dict(state=st,arm=arm,period=per,group=g,dates=len(Q),n=len(Z),net=Q.net.mean(),alpha=a.mean(),delta=b.mean(),trim3_alpha=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,trim3_delta=np.sort(b)[:-3].mean() if len(b)>3 else np.nan,trim3_net=np.sort(Q.net)[:-3].mean() if len(a)>3 else np.nan,beta=Q.beta.mean(),iv=Q.iv.mean(),systemic_share=Q.systemic_share.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("group=='ALL'")[['state','arm','period','dates','net','alpha','delta','trim3_delta','trim3_net','beta','systemic_share']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(events=len(ev),dip=sum(st=='dip' for _,st,_ in ev),jump=sum(st=='jump' for _,st,_ in ev),paths=len(P),dates=len(d),stocks=len(C)),indent=2))
