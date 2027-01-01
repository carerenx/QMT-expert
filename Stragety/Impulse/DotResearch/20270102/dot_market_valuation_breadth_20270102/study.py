from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_market_valuation_breadth_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
F=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');assert list(F['codes'])==C and list(F['dates'])==list(d.strftime('%Y-%m-%d'))
Z={k:F[k] for k in ['FN271','FN307','dprofit','dcf']};age=F['report'];T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(T['codes'])==C and list(T['dates'])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*T['total'];I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;ind=pd.Series([I.get(c[3:],None) for c in C]);fin=ind.notna().to_numpy()&~ind.isin(['66','67','68','69']).to_numpy()
m=eligible&fin[None,:]&(age>0)&np.isfinite(cap)&(cap>0)
b=Z['FN271']/cap;cf=Z['FN307']/cap;D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
features={}
for g in range(5):
 p=m&(G!=g)[None,:]
 n=p.sum(axis=1);bm=np.nanmedian(np.where(p,b,np.nan),axis=1);cm=np.nanmedian(np.where(p,cf,np.nan),axis=1)
 improve=np.divide((p&(Z['dprofit']>0)).sum(axis=1)+(p&(Z['dcf']>0)).sum(axis=1),2*n,out=np.full(len(d),np.nan),where=n>0)
 for v in [bm,cm,improve]:v[n<300]=np.nan
 bm0=pd.Series(bm).rolling(252,min_periods=180).median().shift(1).to_numpy();cm0=pd.Series(cm).rolling(252,min_periods=180).median().shift(1).to_numpy()
 known=np.isfinite(bm)&np.isfinite(cm)&np.isfinite(bm0)&np.isfinite(cm0)&np.isfinite(improve)
 value=np.where((bm>=bm0)&(cm>=cm0),'cheap',np.where((bm<bm0)&(cm<cm0),'expensive','neutral'))
 features[g]=dict(known=known,value=value,improve=improve,bm=bm,cm=cm,n=n)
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
paths=[];states=[];anchor=d.searchsorted('2021-01-01')
for g in range(5):
 peer=G!=g;target=G==g;f=features[g]
 for h in [20,40]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    if not f['known'][j]:continue
    p=eligible[j]&peer&np.isfinite(r20[j]);ix=np.flatnonzero(m[j]&target&np.isfinite(r20[j]))
    if p.sum()<300 or len(ix)<100:continue
    z=pd.DataFrame(dict(b=b[j,ix],cf=cf[j,ix],ind=ind.iloc[ix].to_numpy()),index=ix);z=z[z.groupby('ind').ind.transform('size')>=5];ix=z.index.to_numpy()
    if len(ix)<100:continue
    score=z.groupby('ind')[['b','cf']].rank(pct=True).mean(axis=1).reindex(range(len(C))).to_numpy()
    cb=np.array_split(sorted(ix,key=lambda k:(cap[j,k],C[k])),5)
    pick=lambda v,sg:np.array([k for a in cb for k in sorted(a,key=lambda k:(sg*v[k],C[k]))[:2]])
    A=dict(value=pick(score,-1),lowvol=pick(vol[j],1),whole=ix)
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed';val=f['value'][j];imp=f['improve'][j]>=.5;structure=val+('_improve' if imp else '_deteriorate')
    Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in A};ch.update(etf='etf',nonbear_value='value' if st!='bear' else 'cash',nonbear_lowvol='lowvol' if st!='bear' else 'cash',nonbear_etf='etf' if st!='bear' else 'cash',cheap_value='value' if val=='cheap' and st!='bear' else 'cash',structural='value' if val=='cheap' and imp and st!='bear' else 'etf' if val=='expensive' and imp and st=='bull' else 'cash',valuation_only='value' if val=='cheap' and st!='bear' else 'etf' if val=='expensive' and st=='bull' else 'cash')
    for k in ['cheap_value','structural','valuation_only']:ch[k+'_etf']='cash' if ch[k]=='cash' else 'etf'
    states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,activity=structure,improvement=f['improve'][j],market_bm=f['bm'][j],market_cf=f['cm'][j],peer_n=int(f['n'][j]),n=len(ix)))
    for pol,a in ch.items():
     zz=A.get(a,np.array([],int));exp=a!='cash';paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,activity=structure,policy=pol,arm=a,invested=exp,net=Rr[a],etf=ef*exp,whole=Rr['whole']*exp,n=len(zz),mean_cap=float(np.mean(cap[j,zz])) if len(zz) else np.nan,value_rank=float(np.mean(score[zz])) if len(zz) else np.nan,filled=int(filled[j,zz].sum()),settled=int(settled[j,zz].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,mean_cap=Z.mean_cap.mean(),value_rank=Z.value_rank.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','activity','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state','activity']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['value','lowvol','nonbear_value','nonbear_lowvol','cheap_value','structural','valuation_only']")[['h','clock','policy','period','dates','net','alpha','trim3','mean_cap','value_rank']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
