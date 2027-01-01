from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';FUND=R/'dot_fundamental_20270102';OUT=R/'dot_true_value_size_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=FUND
source=json.loads((O/'source.json').read_text());tables={};audit={}
for E in source['files']:
 p=O/Path(E['path']).name;sha=hashlib.sha256(p.read_bytes()).hexdigest();assert sha==E['lfs']['oid']
 Q=pq.read_table(p).to_pandas();Q['end_date']=pd.to_datetime(Q.end_date,format='%Y%m%d');Q['ann_date']=pd.to_datetime(Q.ann_date,format='%Y%m%d')
 Q['pub']=Q.ann_date
 if 'f_ann_date' in Q:Q['pub']=Q[['ann_date']].join(pd.to_datetime(Q.f_ann_date,format='%Y%m%d').rename('f_ann_date')).max(axis=1)
 assert not Q.duplicated(['ts_code','end_date','ann_date']).any();assert (Q.pub>=Q.end_date).all()
 audit[p.stem]=dict(rows=len(Q),codes=Q.ts_code.nunique(),first=str(Q.pub.min().date()),last=str(Q.pub.max().date()),sha256=sha)
 tables[p.stem]=Q
industry=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
tickers=pd.Index([x[3:]+'.'+x[:2].upper() for x in C]);assert tickers.is_unique
ind=pd.Series([industry.get(x[3:],None) for x in C],index=tickers)
def annual(name,y):
 Q=tables[name];assert y<=2024
 cutoff=pd.Timestamp(f'{y+1}-05-31');P=Q[(Q.end_date==pd.Timestamp(f'{y}-12-31'))&(Q.pub<=cutoff)].sort_values(['ts_code','pub','ann_date']).drop_duplicates('ts_code',keep='last')
 return P.set_index('ts_code')
O=OUT
X=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(X['codes'])==C and list(X['dates'])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*X['total'];funds={};coverage=[]
for y in range(2019,2025):
 B=annual('balance_sheet',y);P=annual('profit_sheet',y);CF=annual('cash_flow',y)
 Z=pd.DataFrame(index=tickers)
 Z['assets']=B.total_assets;Z['book']=B.total_hldr_eqy_exc_min_int;Z['profit']=P.n_income;Z['ocf']=CF.n_cashflow_act;Z['liab']=B.total_liab;Z['ind']=ind
 Z=Z[(Z.assets>0)&(Z.book>0)&Z[['assets','book','profit','ocf','liab']].notna().all(axis=1)&Z.ind.notna()&~Z.ind.isin(['66','67','68','69'])]
 Z=Z[np.isfinite(Z[['assets','book','profit','ocf','liab']]).all(axis=1)]
 Z['pa']=Z.profit/Z.assets;Z['ca']=Z.ocf/Z.assets;Z['solv']=1-Z.liab/Z.assets
 Z=Z[Z.groupby('ind').ind.transform('size')>=10]
 Z['quality']=Z.groupby('ind')[['pa','ca','solv']].rank(pct=True).mean(axis=1)
 funds[y]=Z.reindex(tickers);coverage.append(dict(fy=y,matched=len(Z),industries=Z.ind.nunique()))
pd.DataFrame(coverage).to_csv(O/'coverage.csv',index=False);(O/'audit.json').write_text(json.dumps(audit,indent=2))
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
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
 peer=G!=g;target=G==g
 for h in [20,40]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    y=min(d[j].year-1 if d[j].month>=6 else d[j].year-2,2024)
    Z=funds[y];q=eligible[j];p=q&peer&np.isfinite(r20[j]);m=q&target&np.isfinite(cap[j])&(cap[j]>0)&Z.quality.notna().to_numpy()&np.isfinite(r20[j])
    ix=np.flatnonzero(m)
    if p.sum()<300 or len(ix)<100:continue
    z=Z.iloc[ix].copy();z['v1']=z.book.to_numpy()/cap[j,ix];z['v2']=z.ocf.to_numpy()/cap[j,ix]
    z['v'] = z.groupby('ind')[['v1','v2']].rank(pct=True).mean(axis=1)
    # Match size within identical target stock pool, every candidate has verified value inputs.
    a=np.full(len(C),np.nan);a[ix]=z.v;quality=Z.quality.to_numpy();b=(a+quality)/2
    oc=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));cb=np.array_split(oc,10)
    pick=lambda score,sg:np.array([sorted(z,key=lambda k:(sg*score[k],C[k]))[0] for z in cb])
    A=dict(value=pick(a,-1),growth=pick(a,1),value_quality=pick(b,-1),quality=pick(quality,-1),lowvol=pick(vol[j],1),unmatched_value=np.array(sorted(ix,key=lambda k:(-a[k],C[k]))[:10]),whole=ix)
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    Rr={k:float(rt[j,a0].mean()) for k,a0 in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in A};ch.update(etf='etf',regime='quality' if st=='bull' else 'value' if st=='mixed' else 'cash')
    for k in ['value','value_quality','quality','lowvol','etf','whole']:ch['nonbear_'+k]=k if st!='bear' else 'cash'
    states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,fy=y,n=len(ix)))
    for pol,a0 in ch.items():
     zz=A.get(a0,np.array([],int));exp=a0!='cash';paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,fy=y,policy=pol,arm=a0,invested=exp,net=Rr[a0],etf=ef*exp,whole=Rr['whole']*exp,n=len(zz),mean_cap=float(np.mean(cap[j,zz])) if len(zz) else np.nan,value_rank=float(np.mean(a[zz])) if len(zz) else np.nan,filled=int(filled[j,zz].sum()),settled=int(settled[j,zz].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,mean_cap=Z.mean_cap.mean(),value_rank=Z.value_rank.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['value','growth','value_quality','quality','lowvol','regime','nonbear_value','nonbear_value_quality']")[['h','clock','policy','period','dates','net','alpha','trim3','mean_cap','value_rank']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
