from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sector_dispersion_regime_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_sector_dispersion_regime_20270102'
A=np.load(R/'dot_dynamic_industry_index_20270102'/'asof_membership.npz');T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(A['codes'])==C and list(A['dates'][:len(d)])==list(d.strftime('%Y-%m-%d')) and list(T['codes'])==C;ind=A['industry'][:len(d)];cap=rawclose*T['total'];r20=pd.DataFrame(hc).pct_change(20,fill_method=None).to_numpy();er20=etf.adj.pct_change(20).to_numpy();n=len(C)
# Sector dispersion (IQR of industry medians), computed solely from other four groups, rolling threshold known through prior session.
F={};features=[]
for g in range(5):
 peer=G!=g;disp=np.full(len(d),np.nan);sector=np.full(shape,np.nan,np.float32);breadth=np.full(len(d),np.nan);num=np.zeros(len(d),int);stockbreadth=np.full(len(d),np.nan)
 for j in range(40,len(d)):
  q=eligible[j]&peer&np.isfinite(r20[j])&(ind[j]>0)&~np.isin(ind[j]%100,[66,67,68,69]);ix=np.flatnonzero(q)
  if len(ix)<300:continue
  ss=pd.DataFrame(dict(ind=ind[j,ix],ret=r20[j,ix]));count=ss.groupby('ind').ret.size();med=ss.groupby('ind').ret.median().loc[count[count>=10].index]
  if len(med)<15:continue
  num[j]=len(med);disp[j]=med.quantile(.75)-med.quantile(.25);breadth[j]=(med>0).mean();stockbreadth[j]=(r20[j,ix]>0).mean()
  for k,v in med.items():sector[j,ind[j]==k]=v
 hi=pd.Series(disp).rolling(120,min_periods=100).quantile(.8).shift(1).to_numpy();lo=pd.Series(disp).rolling(120,min_periods=100).quantile(.2).shift(1).to_numpy()
 F[g]=(sector,disp,hi,lo,breadth,stockbreadth,num)
 for j in range(40,len(d)):
  if np.isfinite(disp[j]):features.append(dict(group=g,date=str(d[j].date()),disp=disp[j],hi=hi[j],lo=lo[j],sector_breadth=breadth[j],stock_breadth=stockbreadth[j],sectors=num[j],etf=er20[j]))
pd.DataFrame(features).to_csv(O/'feature_audit.csv',index=False)
P=[];anchor=d.searchsorted('2021-01-01')
for h in [20,40]:
 rt=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  e=j+1;v=buy[e];f=ho[e];filled[j]=v;out=np.full(n,np.nan)
  for k in range(e+h,e+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(e+h+5,e-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,f,out=np.zeros(n),where=v&np.isfinite(out)&np.isfinite(f)&(f>0))-1;rt[j,v]=rr[v]-.006
 for clock in [0,h//2]:
  for g in range(5):
   sector,disp,hi,lo,breadth,stockbreadth,num=F[g];target=G==g
   for j in range(anchor+clock,len(d)-h-6,h+1):
    if not np.isfinite([disp[j],hi[j],lo[j],breadth[j],stockbreadth[j],er20[j]]).all():continue
    ix=np.flatnonzero(eligible[j]&target&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(sector[j])&(ind[j]>0))
    if len(ix)<100:continue
    # Match size and total volatility rather than buying stocks in high-beta industries by construction.
    order=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));bins=[]
    for a in np.array_split(order,5):bins.extend(np.array_split(np.array(sorted(a,key=lambda k:(vol[j,k],C[k]))),2))
    pick=lambda sg:np.array([sorted(a,key=lambda k:(sg*sector[j,k],C[k]))[0] for a in bins])
    sizebins=np.array_split(order,10);low=np.array([sorted(a,key=lambda k:(vol[j,k],C[k]))[0] for a in sizebins])
    arms=dict(leader=pick(-1),laggard=pick(1),lowvol=low,whole=ix);e=er20[j];b=stockbreadth[j];st='bull' if e>0 and b>=.6 else 'bear' if e<0 and b<=.4 else 'mixed';dr='high' if disp[j]>=hi[j] else 'low' if disp[j]<=lo[j] else 'normal';ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
    for pol,a in arms.items():P.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,dispersion=dr,policy=pol,net=float(rt[j,a].mean()),etf=float(ef),seats=len(a),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum()),sector_ret=float(sector[j,a].mean()),vol=float(vol[j,a].mean()),cap=float(cap[j,a].mean())))
P=pd.DataFrame(P);P.to_csv(O/'paths.csv',index=False);out=[]
for (h,clock,pol),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  for scope,Z in [('all',V)]+list(V.groupby('dispersion'))+[(f'{a}_{b}',X) for (a,b),X in V.groupby(['state','dispersion'])]:
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','sector_ret','vol','cap']].mean();a=Q.net-Q.etf;out.append(dict(h=h,clock=clock,policy=pol,period=per,scope=scope,dates=len(Q),net=Q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,sector_ret=Q.sector_ret.mean(),vol=Q.vol.mean(),cap=Q.cap.mean(),filled=int(Z.filled.sum()),settled=int(Z.settled.sum()),seats=int(Z.seats.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q=P.pivot(index=['h','clock','group','date','state','dispersion'],columns='policy',values='net').reset_index();Q['lead_lag']=Q.leader-Q.laggard;Q['lead_whole']=Q.leader-Q.whole;out=[]
for (h,c),W in Q.groupby(['h','clock']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  for scope,Z in [('all',V)]+list(V.groupby('dispersion'))+[(f'{a}_{b}',X) for (a,b),X in V.groupby(['state','dispersion'])]:
   if Z.empty:continue
   Q2=Z.groupby('date')[['lead_lag','lead_whole']].mean()
   for k in Q2:out.append(dict(h=h,clock=c,period=per,scope=scope,comparator=k,dates=len(Q2),mean=Q2[k].mean(),trim3=np.sort(Q2[k])[:-3].mean() if len(Q2)>3 else np.nan))
pd.DataFrame(out).to_csv(O/'paired_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),dates=int(P.date.nunique()),feature_rows=len(features)),indent=2));print(S.query("period=='all' and scope in ['high','low','mixed_high']")[['h','clock','policy','scope','dates','net','alpha','trim3','vol']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

