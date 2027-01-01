from pathlib import Path
import numpy as np,pandas as pd,hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_industry_leadership_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
ip=R/'industry72'/'industries.csv';I=pd.read_csv(ip,encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
IND=np.array([I.get(c[3:],'') for c in C]);sectors=sorted(set(IND)-{''})
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();r60=(D/D.shift(60)-1).to_numpy();er20=etf.adj.pct_change(20)
pulse=(etf.adj.pct_change(10)<-.04)|(etf.adj.pct_change(3)>.025);no_pulse=~pulse.rolling(12,min_periods=12).max().astype(bool)
# Medium horizon: same conservative open/limit proxy, distinct 41-day clock.
h=40;ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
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
labels[40]=(ret,filled,settled)
paths=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for h in [12,40]:
 rt,filled,settled=labels[h]
 for clock in [0,h//2]:
  for j in range(anchor+clock,len(d)-h-6,h+1):
   for g in range(5):
    q=eligible[j]&np.isfinite(r20[j])&np.isfinite(r60[j]);peer=q&(G!=g);target=q&(G==g)&(IND!='')
    if peer.sum()<300 or target.sum()<30:continue
    bb=float((r20[j,peer]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    X=[]
    for k in sectors:
     p=np.flatnonzero(peer&(IND==k));t=np.flatnonzero(target&(IND==k))
     if len(p)<10 or len(t)<3:continue
     X.append((float(np.median(r20[j,p])),k,t))
    if len(X)<10:continue
    X.sort(key=lambda x:(-x[0],x[1]));lead=X[:5];lag=X[-5:]
    rn=r20[j]/np.maximum(vol[j],1e-8);long=r60[j]/np.maximum(vol[j],1e-8);rev=r5[j]/np.maximum(vol[j],1e-8)
    sel=lambda X,rank,sign:np.array([sorted(t,key=lambda i:(sign*rank[i],C[i]))[0] for _,_,t in X])
    A=dict(lead_mom=sel(lead,rn,-1),lead_rev=sel(lead,rev,1),lead_low=sel(lead,vol[j],1),lag_rev=sel(lag,rev,1),lag_low=sel(lag,vol[j],1))
    ix=np.flatnonzero(target);A.update(all_mom=np.array(sorted(ix,key=lambda i:(-long[i],C[i]))[:5]),all_rev=np.array(sorted(ix,key=lambda i:(rev[i],C[i]))[:5]),all_low=np.array(sorted(ix,key=lambda i:(vol[j,i],C[i]))[:5]),whole=ix)
    retu={k:float(rt[j,a].mean()) for k,a in A.items()};retu['cash']=0.;ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;retu['etf']=ef
    active=st!='bear';choices={k:k for k in A};choices['etf']='etf';choices['regime']='lead_mom' if st=='bull' else 'lead_rev' if st=='mixed' else 'cash';choices['regime_lag']='lead_mom' if st=='bull' else 'lag_rev' if st=='mixed' else 'cash';choices['filtered_low']='all_low' if active else 'cash';choices['filtered_lead_low']='lead_low' if active else 'cash';choices['filtered_etf']='etf' if active else 'cash'
    if h==12:
     choices.update({f'cash_{pol}':arm if no_pulse.iloc[j] else 'cash' for pol,arm in choices.items() if pol in ['regime','regime_lag','filtered_lead_low','filtered_low','filtered_etf']})
    for pol,arm in choices.items():
     a=A.get(arm,np.array([],int));exp=arm!='cash';net=retu[arm]
     paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,arm=arm,invested=exp,net=net,etf=ef*exp,whole=retu['whole']*exp,n=len(a),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum()),n_sectors=len(X)))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean().sort_index();a=Q.net-Q.etf;eq=np.r_[1,np.cumprod(1+Q.net)]
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['lead_mom','lead_low','lead_rev','lag_rev','regime','regime_lag','filtered_lead_low','filtered_low','filtered_etf','cash_regime','cash_filtered_etf']")[['h','clock','policy','period','dates','invested','net','alpha','whole_alpha','trim3']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),mapped=int((IND!='').sum()),industries=len(sectors),industry_sha256=hashlib.sha256(ip.read_bytes()).hexdigest()),indent=2))
