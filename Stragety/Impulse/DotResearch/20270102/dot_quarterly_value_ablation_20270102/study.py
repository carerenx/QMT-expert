from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_quarterly_value_ablation_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
F=R/'dot_tdx_fundamental_20270102';meta=json.loads((F/'parse_result.json').read_text());f=F/'financial_selected.parquet';assert hashlib.sha256(f.read_bytes()).hexdigest()==meta['selected_sha']
P=pq.read_table(f,columns=['instrument','report','announce','FN271','FN107','FN96']).to_pandas()
Cmap={c:i for i,c in enumerate(C)};p=P[(P.report.dt.month==12)&(P.report.dt.day==31)&(P.announce<=P.report+pd.DateOffset(months=5))&(P.FN271>0)].copy()
annual={}
for y,W in p.groupby(p.report.dt.year):
 a=W.set_index('instrument').reindex(C)
 annual[int(y)]=(a.FN271.to_numpy(),a.FN107.to_numpy(),a.FN96.to_numpy())
X=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');assert list(X['codes'])==C and list(X['dates'])==list(d.strftime('%Y-%m-%d'))
Z={k:X[k] for k in ['FN271','FN307','pa','dprofit','drev','dcf']};age=X['report'];T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(T['codes'])==C and list(T['dates'])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*T['total']
# Separate actual quarterly TTM earnings as of same report, not multiply ratio by future assets.
E=np.full(shape,np.nan,np.float32)
Q=pq.read_table(f,columns=['instrument','report','announce','FN308']).to_pandas()
for c,W in Q.groupby('instrument'):
 j=Cmap[c]
 for row in W.sort_values('report').itertuples():
  a=d.searchsorted(row.announce,side='right');b=d.searchsorted(row.report+pd.Timedelta(days=200),side='right')
  if a>=b:continue
  m=age[a:b,j]==int(row.report.strftime('%Y%m%d'));E[a:b,j][m]=row.FN308*10000
I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;ind=pd.Series([I.get(c[3:],None) for c in C])
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
for h in [12,20,40]:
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
 for h in [12,20,40]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    y=d[j].year-1 if d[j].month>=6 else d[j].year-2
    y=min(y,2025);old_y=min(y,2024)
    b,c,e0=annual[y];ob,oc,oe=annual[old_y]
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);m=q&target&np.isfinite(cap[j])&(cap[j]>0)&(age[j]>0)&np.isfinite(b)&np.isfinite(c)&np.isfinite(ob)&np.isfinite(oc)&np.isfinite(E[j])&ind.notna().to_numpy()&~ind.isin(['66','67','68','69']).to_numpy()&np.isfinite(r20[j])
    ix=np.flatnonzero(m)
    if p.sum()<300 or len(ix)<100:continue
    z=pd.DataFrame(dict(qb=Z['FN271'][j,ix]/cap[j,ix],qc=Z['FN307'][j,ix]/cap[j,ix],qe=E[j,ix]/cap[j,ix],ab=b[ix]/cap[j,ix],ac=c[ix]/cap[j,ix],ob=ob[ix]/cap[j,ix],oc=oc[ix]/cap[j,ix],ind=ind.iloc[ix].to_numpy()),index=ix)
    z=z[z.groupby('ind').ind.transform('size')>=5];ix=z.index.to_numpy()
    if len(ix)<100:continue
    ranks=z.groupby('ind')[['qb','qc','qe','ab','ac','ob','oc']].rank(pct=True)
    ranks['qvalue']=(ranks.qb+ranks.qc)/2;ranks['avalue']=(ranks.ab+ranks.ac)/2;ranks['oldvalue']=(ranks.ob+ranks.oc)/2
    cb=np.array_split(sorted(ix,key=lambda k:(cap[j,k],C[k])),5)
    pick=lambda v,sg:np.array([k for a in cb for k in sorted(a,key=lambda k:(sg*v[k],C[k]))[:2]])
    score={k:ranks[k].reindex(range(len(C))).to_numpy() for k in ranks}
    A={k:pick(v,-1) for k,v in score.items()};A.update(lowvol=pick(vol[j],1),whole=ix)
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    ch={k:k for k in A};ch['etf']='etf'
    for k in ['qvalue','avalue','oldvalue','lowvol','etf']:ch['nonbear_'+k]=k if st!='bear' else 'cash'
    states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,fy=y,n=len(ix)))
    for pol,a in ch.items():
     zz=A.get(a,np.array([],int));exp=a!='cash';paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,arm=a,invested=exp,net=Rr[a],etf=ef*exp,whole=Rr['whole']*exp,n=len(zz),mean_cap=float(np.mean(cap[j,zz])) if len(zz) else np.nan,quarter_value_rank=float(np.mean(score['qvalue'][zz])) if len(zz) else np.nan,filled=int(filled[j,zz].sum()),settled=int(settled[j,zz].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,mean_cap=Z.mean_cap.mean(),quarter_value_rank=Z.quarter_value_rank.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['qvalue','avalue','oldvalue','qb','qc','qe','ab','ac','nonbear_qvalue','nonbear_avalue','lowvol']")[['h','clock','policy','period','dates','net','alpha','trim3','mean_cap','quarter_value_rank']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))

V=P.pivot(index=['h','clock','group','date'],columns='policy',values='net').reset_index();rows=[]
for per,W in [('all',V),('early',V[V.date<'2024-01-01']),('recent',V[(V.date>='2024-01-01')&(V.date<='2026-08-06')]),('late',V[V.date>'2026-08-06'])]:
 for (h,clock),Q in W.groupby(['h','clock']):
  for a,b in [('qvalue','avalue'),('qvalue','oldvalue'),('qc','ac'),('qb','ab'),('nonbear_qvalue','nonbear_avalue')]:
   z=Q.groupby('date')[[a,b]].mean();delta=(z[a]-z[b]).to_numpy();rows.append(dict(period=per,h=h,clock=clock,arm=a,baseline=b,dates=len(z),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,wins=(delta>0).mean()))
pd.DataFrame(rows).to_csv(O/'paired_summary.csv',index=False)
