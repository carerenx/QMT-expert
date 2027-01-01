from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,gzip
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_stock_margin_monthly_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
M=json.loads((O/'source_manifest.json').read_text());assert len(M)>=84
for z in M:
 p=O/'raw'/f"{z['date']}_{z['page']}.json.gz";b=gzip.decompress(p.read_bytes());assert hashlib.sha256(b).hexdigest()==z['raw_sha256']
Q=pd.read_csv(O/'stock_margin_monthly.csv',dtype={'stockCode':str,'opDate':str})
assert len(Q)==132150 and Q.opDate.nunique()==84 and not Q.duplicated(['opDate','stockCode']).any()
A=pd.read_csv(O/'download_audit.csv');assert len(A)==84 and A.rows.sum()==len(Q) and not A.coverage_ratio.isna().any()
Cmap={c:i for i,c in enumerate(C)}
Q['instrument']='sh.'+Q.stockCode;Q=Q[Q.instrument.isin(Cmap)].copy()
dates=sorted(Q.opDate.unique());assert len(dates)==84
T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(T['codes'])==C and list(T['dates'])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*T['total'];floatcap=rawclose*T['float_shares']
B={dd:q.set_index('instrument').rzye.reindex(C).to_numpy(dtype=float) for dd,q in Q.groupby('opDate')}
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
audit=dict(months=len(dates),all_rows=int(A.rows.sum()),mapped_rows=len(Q),mapped_stocks=Q.instrument.nunique(),min_coverage=float(A.coverage_ratio.min()),median_coverage=float(A.coverage_ratio.median()),max_coverage=float(A.coverage_ratio.max()),source_manifest_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest())
(O/'study_audit.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True)
for h in [12,20]:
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
paths=[];states=[]
for month in range(1,len(dates)):
 dd=dates[month];prev=dates[month-1];day=pd.Timestamp(dd);jend=d.searchsorted(day)
 if jend>=len(d) or d[jend]!=day or day<pd.Timestamp('2021-01-01'):continue
 j=jend+1
 bal=B[dd];old=B[prev];den=floatcap[jend]
 ratio=np.divide(bal,den,out=np.full(len(C),np.nan),where=(den>0)&np.isfinite(den))
 flow=np.divide(bal-old,den,out=np.full(len(C),np.nan),where=(den>0)&np.isfinite(den))
 for h in [12,20]:
  if j>=len(d)-h-6:continue
  rt,filled,settled=labels[h]
  for g in range(5):
   peer=G!=g;target=G==g;q=eligible[j];p=q&peer&np.isfinite(r20[j]);ix=np.flatnonzero(q&target&np.isfinite(ratio)&np.isfinite(flow)&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(r20[j]))
   if p.sum()<300 or len(ix)<50:continue
   bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
   oc=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));cb=np.array_split(oc,5);score=np.full(len(C),np.nan)
   for a in cb:score[a]=(pd.Series(ratio[a]).rank(pct=True).to_numpy()+pd.Series(flow[a]).rank(pct=True).to_numpy())/2
   pick=lambda v,sg:np.array([k for a in cb for k in sorted(a,key=lambda k:(sg*v[k],C[k]))[:2]])
   A=dict(low_balance=pick(ratio,1),high_balance=pick(ratio,-1),low_delta=pick(flow,1),high_delta=pick(flow,-1),low_crowd=pick(score,1),high_crowd=pick(score,-1),lowvol=pick(vol[j],1),whole=ix)
   Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
   ch={k:k for k in A};ch.update(etf='etf',regime='high_delta' if st=='bull' else 'low_crowd' if st=='mixed' else 'cash',nonbear_crowd='low_crowd' if st!='bear' else 'cash',nonbear_lowvol='lowvol' if st!='bear' else 'cash',nonbear_etf='etf' if st!='bear' else 'cash')
   arm=ch['regime'];ch['regime_etf']='etf' if arm!='cash' else 'cash'
   states.append(dict(h=h,clock=0,group=g,date=str(d[j].date()),state=st,month_end=dd,n=len(ix)))
   for pol,a in ch.items():
    zz=A.get(a,np.array([],int));exp=a!='cash';paths.append(dict(h=h,clock=0,group=g,date=str(d[j].date()),state=st,policy=pol,arm=a,invested=exp,net=Rr[a],etf=ef*exp,whole=Rr['whole']*exp,n=len(zz),mean_cap=float(np.mean(cap[j,zz])) if len(zz) else np.nan,balance_ratio=float(np.mean(ratio[zz])) if len(zz) else np.nan,filled=int(filled[j,zz].sum()),settled=int(settled[j,zz].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,mean_cap=Z.mean_cap.mean(),balance_ratio=Z.balance_ratio.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['low_balance','high_balance','low_delta','high_delta','low_crowd','high_crowd','regime','nonbear_crowd','nonbear_lowvol']")[['h','clock','policy','period','dates','net','alpha','trim3','mean_cap','balance_ratio']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
