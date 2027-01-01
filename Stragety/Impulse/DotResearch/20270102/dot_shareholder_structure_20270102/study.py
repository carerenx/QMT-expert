from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_shareholder_structure_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
F=R/'dot_tdx_fundamental_20270102';meta=json.loads((F/'parse_result.json').read_text());f=F/'financial_selected.parquet';assert hashlib.sha256(f.read_bytes()).hexdigest()==meta['selected_sha']
P=pq.read_table(f,columns=['instrument','report','announce','FN238','FN239','FN242','FN264','FN266']).to_pandas();assert len(P)==114164
U=P[(P.FN242>0)&(P.FN238>0)&(P.FN239>0)&(P.FN264>0)&(P.FN266>0)&(P.FN239<=1.01*P.FN238)&(P.FN264<=1.01*P.FN239)&(P.FN266<=1.01*P.FN239)].copy()
U['top']=U.FN264/U.FN239;U['free']=U.FN266/U.FN239;U['density']=U.FN242/U.FN266
U['old_report']=U.report-pd.offsets.QuarterEnd(1)
old=U[['instrument','report','announce','FN242','FN266','top','density']].rename(columns={'report':'old_report','announce':'old_announce','FN242':'old_holders','FN266':'old_freefloat','top':'old_top','density':'old_density'})
Q=U.merge(old,on=['instrument','old_report'],how='inner',validate='one_to_one')
Q=Q[Q.old_announce<=Q.announce].copy()
Q['holders']=-np.log(Q.FN242/Q.old_holders);Q['adjusted']=-np.log(Q.density/Q.old_density);Q['top_change']=Q.top-Q.old_top;Q['free_change']=np.log(Q.FN266/Q.old_freefloat)
features=['holders','adjusted','top_change','free','free_change'];Q=Q[np.isfinite(Q[features]).all(axis=1)]
Cmap={c:i for i,c in enumerate(C)};I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
ind=pd.Series([I.get(c[3:],None) for c in C])
Z={k:np.full(shape,np.nan,np.float32) for k in features};age=np.full(shape,-1,np.int32)
for c,W in Q.groupby('instrument'):
 j=Cmap[c]
 for row in W.sort_values('report').itertuples():
  a=d.searchsorted(row.announce,side='right');end=d.searchsorted(row.report+pd.Timedelta(days=200),side='right')
  if end<=a:continue
  for k in features:Z[k][a:end,j]=getattr(row,k)
  age[a:end,j]=int(row.report.strftime('%Y%m%d'))
np.savez_compressed(O/'asof_features.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),report=age,**Z)
audit=dict(source_rows=len(P),valid_structure=len(U),consecutive_quarter_pairs=len(Q),mapped=int(Q.instrument.nunique()),covered_feature_rows=int(np.isfinite(Z['holders']).sum()),latest_asof_2026q3=int((age[-1]==20260930).sum()),source_sha=meta['selected_sha'])
(O/'feature_audit.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True)
T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(T['codes'])==C and list(T['dates'])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*T['total'];D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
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
 peer=G!=g;target=G==g
 for h in [20,40]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);m=q&target&np.isfinite(cap[j])&(cap[j]>0)&(age[j]>0)&ind.notna().to_numpy()&np.isfinite(r20[j])
    ix=np.flatnonzero(m)
    if p.sum()<300 or len(ix)<100:continue
    z=pd.DataFrame({k:Z[k][j,ix] for k in features},index=ix);z['ind']=ind.iloc[ix].to_numpy()
    z=z[z.groupby('ind').ind.transform('size')>=5];ix=z.index.to_numpy()
    if len(ix)<100:continue
    ranks=z.groupby('ind')[features].rank(pct=True)
    z['accumulation']=ranks[['holders','adjusted','top_change']].mean(axis=1)
    oc=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));cb=np.array_split(oc,5)
    pick=lambda v,sg:np.array([k for a in cb for k in sorted(a,key=lambda k:(sg*v[k],C[k]))[:2]])
    score={k:z[k].reindex(range(len(C))).to_numpy() for k in ['holders','adjusted','top_change','free','free_change','accumulation']}
    A=dict(fewer_holders=pick(score['holders'],-1),more_holders=pick(score['holders'],1),density_decline=pick(score['adjusted'],-1),top_grow=pick(score['top_change'],-1),accumulation=pick(score['accumulation'],-1),distribution=pick(score['accumulation'],1),low_free=pick(score['free'],1),high_free=pick(score['free'],-1),free_growth=pick(score['free_change'],-1),lowvol=pick(vol[j],1),whole=ix)
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in A};ch.update(etf='etf',regime='accumulation' if st=='bull' else 'high_free' if st=='mixed' else 'cash')
    for k in ['accumulation','high_free','lowvol','etf','whole']:ch['nonbear_'+k]=k if st!='bear' else 'cash'
    states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,n=len(ix)))
    for pol,a in ch.items():
     zz=A.get(a,np.array([],int));exp=a!='cash';paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,arm=a,invested=exp,net=Rr[a],etf=ef*exp,whole=Rr['whole']*exp,n=len(zz),mean_cap=float(np.mean(cap[j,zz])) if len(zz) else np.nan,concentration_rank=float(np.mean(score['accumulation'][zz])) if len(zz) else np.nan,filled=int(filled[j,zz].sum()),settled=int(settled[j,zz].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,mean_cap=Z.mean_cap.mean(),concentration_rank=Z.concentration_rank.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['fewer_holders','more_holders','density_decline','top_grow','accumulation','distribution','low_free','high_free','free_growth','regime','nonbear_accumulation','nonbear_lowvol']")[['h','clock','policy','period','dates','net','alpha','trim3','mean_cap','concentration_rank']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
