from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_lottery_tail_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20);daily=D.pct_change(fill_method=None);max20=daily.rolling(20,min_periods=20).max().shift(1).to_numpy();min20=daily.rolling(20,min_periods=20).min().shift(1).to_numpy();mxnorm=max20/np.maximum(vol,1e-8)
# Near upper limit close proxy; historical rule and preclose not officially certified.
hit=ok&known&np.isfinite(pre)&(pre>0)&(rawclose>=np.round(pre*(1+limit),2)-.005);counts=pd.DataFrame(hit.astype(float)).rolling(20,min_periods=20).sum().shift(1).to_numpy()
for h in [20,40]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;out=np.full(len(C),np.nan)
  for k in range(entry+h,entry+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(entry+h+5,entry-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=rr[v]-.006
 labels[h]=(ret,filled,settled)
paths=[];states=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for g in range(5):
 peer=G!=g;target=G==g;vm=eligible[:,peer]&np.isfinite(counts[:,peer]);frac=np.divide(((counts[:,peer]>0)&vm).sum(1),vm.sum(1),out=np.full(len(d),np.nan),where=vm.sum(1)>300)
 high=pd.Series(frac).rolling(120,min_periods=100).quantile(.8).shift(1).to_numpy()
 for h in [20,40]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);ix=np.flatnonzero(q&target&np.isfinite(max20[j])&np.isfinite(counts[j]))
    if p.sum()<300 or len(ix)<100 or not np.isfinite([frac[j],high[j]]).all():continue
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.6 else 'bear' if e<0 and bb<=.4 else 'mixed';enthusiasm=frac[j]>=high[j]
    pick=lambda rank,sg,a=ix:np.array(sorted(a,key=lambda k:(sg*rank[j,k],C[k]))[:10])
    bins=np.array_split(np.array(sorted(ix,key=lambda k:(vol[j,k],C[k]))),10)
    lm=np.array([sorted(a,key=lambda k:(max20[j,k],C[k]))[0] for a in bins]);hm=np.array([sorted(a,key=lambda k:(-max20[j,k],C[k]))[0] for a in bins])
    ll=np.array([sorted(a,key=lambda k:(counts[j,k],max20[j,k],C[k]))[0] for a in bins]);hl=np.array([sorted(a,key=lambda k:(-counts[j,k],-max20[j,k],C[k]))[0] for a in bins])
    A=dict(low_max=pick(max20,1),high_max=pick(max20,-1),low_norm=pick(mxnorm,1),high_norm=pick(mxnorm,-1),riskmatched_low=lm,riskmatched_high=hm,limit_low=ll,limit_high=hl,lowvol=pick(vol,1),whole=ix)
    Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+h+1]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in A};ch.update(etf='etf',regime='riskmatched_low' if enthusiasm and st!='bear' else 'cash',nonbear_low='riskmatched_low' if st!='bear' else 'cash',nonbear_lowvol='lowvol' if st!='bear' else 'cash',regime_etf='etf' if enthusiasm and st!='bear' else 'cash',nonbear_etf='etf' if st!='bear' else 'cash')
    states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,enthusiasm=enthusiasm,peer_limit_fraction=frac[j],threshold=high[j]))
    for pol,arm in ch.items():
     a=A.get(arm,np.array([],int));exp=arm!='cash';paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,enthusiasm=enthusiasm,policy=pol,arm=arm,invested=exp,net=Rr[arm],etf=ef*exp,whole=Rr['whole']*exp,n=len(a),vol=float(np.mean(vol[j,a])) if len(a) else np.nan,max20=float(np.mean(max20[j,a])) if len(a) else np.nan,near_limit=float(np.mean(counts[j,a])) if len(a) else np.nan,filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,vol=Z.vol.mean(),max20=Z.max20.mean(),near_limit=Z.near_limit.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','enthusiasm','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state','enthusiasm']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['low_max','high_max','riskmatched_low','riskmatched_high','limit_low','limit_high','lowvol','regime','nonbear_low','regime_etf']")[['h','clock','policy','period','dates','invested','net','alpha','trim3','vol','max20']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
