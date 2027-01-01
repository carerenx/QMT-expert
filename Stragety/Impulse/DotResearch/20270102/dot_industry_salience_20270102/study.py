from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_industry_salience_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
ip=R/'industry72'/'industries.csv';I=pd.read_csv(ip,encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;IND=np.array([I.get(c[3:],'') for c in C]);sectors=sorted(set(IND)-{''})
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20);daily=np.log(D).diff().to_numpy()
h=5;ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
for j in range(21,len(d)-h-6):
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
labels[5]=(ret,filled,settled)
paths=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for g in range(5):
 tgt=np.flatnonzero((G==g)&(IND!=''));res=np.full((len(d),len(tgt)),np.nan);sal=res.copy()
 for k in sectors:
  p=np.flatnonzero((G!=g)&(IND==k));q=np.flatnonzero(IND[tgt]==k)
  if len(p)<10 or not len(q):continue
  X=np.where(eligible[:,p],daily[:,p],np.nan);n=np.isfinite(X).sum(axis=1);med=np.nanmedian(X,axis=1);mad=np.nanmedian(np.abs(X-med[:,None]),axis=1)
  # Floor 0.5% prevents numerical exaggeration during quiet market days.
  rr=daily[:,tgt[q]]-med[:,None];rr[n<10,:]=np.nan;res[:,q]=rr;sal[:,q]=np.abs(rr)/np.maximum(mad[:,None],.005)
 sm=pd.DataFrame(sal).rolling(20,min_periods=15).mean().to_numpy();res20=pd.DataFrame(res).rolling(20,min_periods=15).sum().to_numpy()
 for h in [5,12]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j,tgt]&np.isfinite(sm[j])&np.isfinite(res20[j]);i=np.flatnonzero(q);peer=eligible[j]&(G!=g)&np.isfinite(r20[j])
    if len(i)<40 or peer.sum()<300:continue
    bb=(r20[j,peer]>0).mean();e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    order=i[np.argsort(sm[j,i],kind='stable')];lo=order[:len(order)//3];hi=order[-len(order)//3:]
    # Equal selection count within salience group, no future results used.
    choose=lambda ix,sign:tgt[np.array(sorted(ix,key=lambda k:(sign*res20[j,k],C[tgt[k]]))[:5])]
    Arm=dict(high_loser=choose(hi,1),high_winner=choose(hi,-1),low_loser=choose(lo,1),low_winner=choose(lo,-1),all_loser=choose(i,1),all_winner=choose(i,-1),raw_loser=np.array(sorted(tgt[i],key=lambda k:(r20[j,k],C[k]))[:5]),whole=tgt[i])
    Rr={k:float(rt[j,a].mean()) for k,a in Arm.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in Arm};ch.update(etf='etf',regime='low_winner' if st=='bull' else 'high_loser' if st=='mixed' else 'cash',filtered_high='high_loser' if st!='bear' else 'cash',filtered_all='all_loser' if st!='bear' else 'cash',filtered_etf='etf' if st!='bear' else 'cash')
    for pol,arm in ch.items():
     a=Arm.get(arm,np.array([],dtype=int));exp=arm!='cash'
     paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,arm=arm,invested=exp,net=Rr[arm],etf=ef*exp,whole=Rr['whole']*exp,n=len(a),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean().sort_index();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['high_loser','high_winner','low_loser','low_winner','all_loser','raw_loser','regime','filtered_high','filtered_all','filtered_etf']")[['h','clock','policy','period','dates','net','alpha','whole_alpha','trim3']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),mapped=int((IND!='').sum()),industries=len(sectors),industry_sha256=hashlib.sha256(ip.read_bytes()).hexdigest()),indent=2))
