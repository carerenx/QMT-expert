from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_semivariance_market_states_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_semivariance_market_states_20270102'
D=pd.DataFrame(hc);lr=np.log(D).diff();down=(lr.clip(upper=0)**2).rolling(20,min_periods=20).mean().shift(1).to_numpy();up=(lr.clip(lower=0)**2).rolling(20,min_periods=20).mean().shift(1).to_numpy();share=down/(down+up);r20=D.pct_change(20,fill_method=None).to_numpy();er20=etf.adj.pct_change(20).to_numpy()
T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(T['codes'])==C and list(T['dates'])==list(d.strftime('%Y-%m-%d'));cap=rawclose*T['total'];n=len(C);P=[];strows=[];anchor=d.searchsorted('2021-01-01')
for h in [20,40]:
 rt=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  e=j+1;v=buy[e];price=ho[e];filled[j]=v;out=np.full(n,np.nan)
  for k in range(e+h,e+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(e+h+5,e-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,price,out=np.zeros(n),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;rt[j,v]=rr[v]-.006
 for clock in [0,h//2]:
  for g in range(5):
   peer=G!=g;target=~peer
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);ix=np.flatnonzero(q&target&np.isfinite(share[j])&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(r20[j]))
    if p.sum()<300 or len(ix)<100:continue
    # Balance both size and total volatility: five size bins x two volatility halves. Ten equal seats.
    order=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));bins=[]
    for a in np.array_split(order,5):bins.extend(np.array_split(np.array(sorted(a,key=lambda k:(vol[j,k],C[k]))),2))
    take=lambda score,sg:np.array([sorted(a,key=lambda k:(sg*score[k],C[k]))[0] for a in bins])
    bv=np.array_split(order,10);pick=lambda score,sg:np.array([sorted(a,key=lambda k:(sg*score[k],C[k]))[0] for a in bv])
    arms=dict(high_downshare=take(share[j],-1),low_downshare=take(share[j],1),low_downvol=pick(down[j],1),low_upvol=pick(up[j],1),low_totalvol=pick(vol[j],1),high_totalvol=pick(vol[j],-1),whole=ix)
    bb=(r20[j,p]>0).mean();e=er20[j];state='bull' if e>0 and bb>=.6 else 'bear' if e<0 and bb<=.4 else 'mixed';ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
    for pol,a in arms.items():
     active=state!='bear';P.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=state,policy=pol,net=float(rt[j,a].mean()),etf=float(ef),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum()),n=len(a),risk=float(vol[j,a].mean()),cap=float(cap[j,a].mean()),share=float(share[j,a].mean()),invested=active))
P=pd.DataFrame(P);P.to_csv(O/'paths.csv',index=False);out=[]
for (h,clock,pol),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  for scope,Z in [('all',V),('nonbear',V[V.invested])]+list(V.groupby('state')):
   if Z.empty:continue
   A=Z.groupby('date')[['net','etf','risk','cap','share']].mean();a=A.net-A.etf;out.append(dict(h=h,clock=clock,policy=pol,period=per,state=scope,dates=len(A),net=A.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,risk=A.risk.mean(),cap=A.cap.mean(),downshare=A.share.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q=P.pivot(index=['h','clock','group','date','state'],columns='policy',values='net').reset_index();Q['share_delta']=Q.high_downshare-Q.low_downshare;Q['down_delta']=Q.low_downvol-Q.low_totalvol;Q['up_delta']=Q.low_upvol-Q.low_totalvol;Z=[]
for (h,clock),W in Q.groupby(['h','clock']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  for s,X in [('all',V),('nonbear',V[V.state!='bear'])]+list(V.groupby('state')):
   if X.empty:continue
   D=X.groupby('date')[['share_delta','down_delta','up_delta']].mean()
   for k in D:Z.append(dict(h=h,clock=clock,period=per,state=s,comparison=k,dates=len(D),mean=D[k].mean(),trim3=np.sort(D[k])[:-3].mean() if len(D)>3 else np.nan))
pd.DataFrame(Z).to_csv(O/'paired_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),dates=int(P.date.nunique()),groups=5),indent=2));print(S.query("period=='all' and state in ['all','nonbear']")[['h','clock','policy','state','dates','net','alpha','trim3','risk','downshare']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

