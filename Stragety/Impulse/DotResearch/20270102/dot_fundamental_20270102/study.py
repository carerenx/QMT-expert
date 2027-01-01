from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';FUND=R/'dot_fundamental_20270102'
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
quality={};coverage=[]
for y in range(2019,2025):
 B=annual('balance_sheet',y);P=annual('profit_sheet',y);CF=annual('cash_flow',y)
 X=pd.DataFrame(index=tickers)
 X['assets']=B.total_assets;X['profit']=P.n_income;X['ocf']=CF.n_cashflow_act;X['liab']=B.total_liab;X['ind']=ind
 X=X[(X.assets>0)&X[['assets','profit','ocf','liab']].notna().all(axis=1)&X.ind.notna()&~X.ind.isin(['66','67','68','69'])]
 X=X[np.isfinite(X[['assets','profit','ocf','liab']]).all(axis=1)]
 X['pa']=X.profit/X.assets;X['ca']=X.ocf/X.assets;X['solv']=1-X.liab/X.assets
 X=X[X.groupby('ind').ind.transform('size')>=10]
 X['quality']=X.groupby('ind')[['pa','ca','solv']].rank(pct=True).mean(axis=1)
 quality[y]=X.quality.reindex(tickers).to_numpy();coverage.append(dict(fy=y,balance=len(B),profit=len(P),cashflow=len(CF),matched=len(X),industry_n=X.ind.nunique()))
pd.DataFrame(coverage).to_csv(O/'coverage.csv',index=False);(O/'audit.json').write_text(json.dumps(audit,indent=2))
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
rt,filled,settled=labels[12];paths=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for g in range(5):
 peer=G!=g;target=G==g
 for clock in [0,6]:
  for j in range(anchor+clock,len(d)-18,13):
   y=min(d[j].year-1 if d[j].month>=6 else d[j].year-2,2024)
   Q=quality[y];q=eligible[j];p=q&peer&np.isfinite(r20[j]);t=q&target&np.isfinite(Q)&np.isfinite(r20[j]);ix=np.flatnonzero(t)
   if p.sum()<300 or len(ix)<30:continue
   bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
   rank_r=r20[j]/np.maximum(vol[j],1e-8)
   order=np.array(sorted(ix,key=lambda k:(-Q[k],C[k])));high=order[:len(order)//2];qrev=np.array(sorted(high,key=lambda k:(rank_r[k],C[k]))[:5])
   A=dict(quality=order[:5],bottom=order[-5:],qrev=qrev,rev=np.array(sorted(ix,key=lambda k:(rank_r[k],C[k]))[:5]),low=np.array(sorted(ix,key=lambda k:(vol[j,k],C[k]))[:5]),whole=ix,all=np.flatnonzero(q&target))
   returns={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+13]/etf.adj_open.iloc[j+1]-1-.002;returns['etf']=ef;returns['cash']=0.
   active=st!='bear'
   choices={k:k for k in ['quality','bottom','qrev','rev','low','whole','all','etf']}
   choices.update(regime='quality' if st=='bull' else 'qrev' if st=='mixed' else 'cash')
   for k in ['quality','qrev','rev','low','whole','etf']:choices['filtered_'+k]=k if active else 'cash'
   for policy,arm in choices.items():
    a=A.get(arm,np.array([],dtype=int));exp=arm!='cash'
    paths.append(dict(group=g,clock=clock,date=str(d[j].date()),fy=y,state=st,policy=policy,arm=arm,invested=exp,net=returns[arm],matched_etf=ef*exp,matched_whole=returns['whole']*exp,n=len(a),filled=int(filled[j,a].sum()),settled=int(settled[j,a].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);out=[]
for (clock,policy),W in P.groupby(['clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','matched_etf','matched_whole','invested']].mean().sort_index();r=Q.net.to_numpy();a=Q.net-Q.matched_etf;eq=np.r_[1,np.cumprod(1+r)]
   out.append(dict(clock=clock,policy=policy,period=per,group=g,n=len(Z),dates=len(Q),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.matched_whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,compound=eq[-1]-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),n_seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
print(pd.DataFrame(coverage).to_string(index=False));print(S.query("group=='ALL' and policy in ['quality','bottom','qrev','rev','low','regime','filtered_quality','filtered_etf']")[['clock','policy','period','dates','net','alpha','whole_alpha','trim3']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
state=P.groupby(['clock','policy','state','date'])[['net','matched_etf','matched_whole','invested']].mean().reset_index().groupby(['clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('matched_etf','mean'),whole=('matched_whole','mean')).reset_index();state.to_csv(O/'state_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(stocks=len(C),paths=len(P),fy_latest=2024,coverage=coverage)),encoding='utf8')
