from pathlib import Path
import pandas as pd,numpy as np,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_corporate_liquidity_regime_20270102';O.mkdir(exist_ok=True)
src=R/'dot_full_universe_regime_20270102'/'study.py';s=src.read_text(encoding='utf8').split('P=[];strows=[];')[0].replace("O=R/'dot_full_universe_regime_20270102'","O=R/'dot_corporate_liquidity_regime_20270102'").replace("Z=np.load(U/'adjusted_daily.npz')","Z=np.load(R/'dot_new_universe_reference_anomalies_20270102'/'adjusted_verified_combined.npz')")
exec(compile(s,'point_in_time_features','exec'),globals());W=np.load(R/'dot_working_capital_source_20270102'/'monthly_working_capital.npz');assert list(W['codes'])==C and pd.DatetimeIndex(pd.to_datetime(W['dates'])).equals(md)
names=['cash_ratio','net_st_cash','nwc_asset','profit','cfo','change_cash','release_wc','sales_growth','coverage_change'];F={k:W[k] for k in names};cap=raw[mi]*TC;states=[];paths=[]
for m,j in enumerate(mi):
 if j<61:continue
 e=j+1;date=str(md[m].date())
 elig=B['price_match'][m]&(B['st'][m]==0)&valid[j]&(raw[j]>=3)&(raw[j]<=90)&np.isfinite(vol[j])&(vol[j]>0)&(liq[j]>=1e8)&np.isfinite(r20[j])
 fin=elig&(W['report'][m]>0)&np.isfinite(cap[m])&(cap[m]>0)&(ind[m]>0)&~np.isin(ind[m]%100,[66,67,68,69])
 for g in range(5):
  peer=G!=g;pa=elig&peer;fp=fin&peer
  if pa.sum()<300 or fp.sum()<300:continue
  b=(r20[j,pa]>0).mean();ert=er20.iloc[j];equity='bull' if ert>0 and b>=.6 else 'bear' if ert<0 and b<=.4 else 'mixed'
  cash_b=(F['change_cash'][m,fp]>0).mean();wc_b=((F['release_wc'][m,fp]>0)&(F['sales_growth'][m,fp]>0)).mean();state='pressure' if cash_b<.4 else 'relief' if cash_b>.6 else 'balanced'
  states.append(dict(date=date,group=g,equity=equity,corporate=state,cash_breadth=cash_b,wc_breadth=wc_b,peer=int(fp.sum())))
  ix=np.flatnonzero(fin&~peer)
  if len(ix)<100:continue
  p=pd.DataFrame({k:F[k][m,ix] for k in names},index=ix);p['ind']=ind[m,ix];p=p[p.groupby('ind').ind.transform('size')>=5];ix=p.index.to_numpy()
  if len(ix)<100:continue
  rank=p.groupby('ind')[names].rank(pct=True)
  # Economic definitions fixed: stock liquidity buffer, improving cash position, working-capital release with sales not shrinking.
  p['buffer']=rank[['cash_ratio','net_st_cash','cfo']].mean(axis=1);p['improving']=rank[['change_cash','coverage_change']].mean(axis=1);p['release']=rank[['release_wc','sales_growth']].mean(axis=1);p.loc[p.sales_growth<=0,'release']=-1
  p['joint']=(p['buffer']+p['improving'])/2
  oc=np.array(sorted(ix,key=lambda k:(cap[m,k],C[k])));bins=np.array_split(oc,10);pick=lambda x,sg:np.array([sorted(a,key=lambda k:(sg*x[k],C[k]))[0] for a in bins]);v={k:p[k].reindex(range(n)).to_numpy() for k in ['buffer','improving','release','joint']}
  arms=dict(buffer=pick(v['buffer'],-1),weak_buffer=pick(v['buffer'],1),improving=pick(v['improving'],-1),release=pick(v['release'],-1),joint=pick(v['joint'],-1),lowvol=pick(vol[j],1),whole=ix)
  for h in [20,40]:
   t=e+h
   if t>=len(d):continue
   end=min(len(d)-1,t+5);clock=m%2 if h==40 else 0;fill=buy[e];settle=np.zeros(n,bool);pr=np.full(n,np.nan);seg0=seg[e]
   for k in range(t,end+1):
    q=fill&~settle&sell[k]&(seg[k]==seg0);pr[q]=AO[k,q];settle[q]=True
   for k in range(end,e-1,-1):
    q=fill&~settle&np.isnan(pr)&np.isfinite(AC[k])&(seg[k]==seg0);pr[q]=AC[k,q]
   ret=np.zeros(n);ret[fill]=pr[fill]/AO[e,fill]-1-.006;assert np.isfinite(ret[fill]).all();ef=float(etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002)
   for name,a in arms.items():paths.append(dict(h=h,clock=clock,date=date,group=g,equity=equity,corporate=state,policy=name,net=float(ret[a].mean()),etf=ef,filled=int(fill[a].sum()),settled=int(settle[a].sum()),seats=len(a),nonpositive_sales=int((F['sales_growth'][m,a]<=0).sum())))
P0=pd.DataFrame(paths);P0.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
R0=[]
for keys,X in P0.groupby(['h','clock','policy']):
 for per,V in [('2020',X[X.date<'2021-01-01']),('early',X[(X.date>='2021-01-01')&(X.date<'2024-01-01')]),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06']),('all',X)]:
  for state,W0 in [('all',V)]+list(V.groupby('corporate')):
   if W0.empty:continue
   q=W0.groupby('date')[['net','etf']].mean();a=q.net-q.etf;R0.append(dict(zip(['h','clock','policy'],keys),period=per,state=state,dates=len(q),net=q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,net_trim3=np.sort(q.net)[:-3].mean() if len(q)>3 else np.nan,filled=W0.filled.sum(),settled=W0.settled.sum(),seats=W0.seats.sum()))
S=pd.DataFrame(R0);S.to_csv(O/'summary.csv',index=False)
M=P0.pivot(index=['h','clock','date','group','equity','corporate'],columns='policy',values='net').reset_index();M=M.merge(P0.groupby(['h','clock','date','group','equity','corporate']).etf.first().reset_index(),validate='one_to_one')
pols={'market_etf':M.etf,'nonbear_lowvol':M.lowvol.where(M.equity!='bear',0),'nonbear_buffer':M.buffer.where(M.equity!='bear',0),'pressure_buffer':M.buffer.where(M.corporate=='pressure',0),'relief_release':M.release.where(M.corporate=='relief',0),'state_mix':np.select([M.corporate=='pressure',M.corporate=='relief'],[M.buffer,M.release],0),'state_mix_neutral_lowvol':np.select([M.corporate=='pressure',M.corporate=='relief'],[M.buffer,M.release],M.lowvol.where(M.equity!='bear',0))}
for k,v in pols.items():M[k]=v
Y=[]
for (h,c),X in M.groupby(['h','clock']):
 for per,V in [('early',X[(X.date>='2021-01-01')&(X.date<'2024-01-01')]),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('all',X)]:
  D=V.groupby('date')[list(pols)].mean()
  for k in pols:
   delta=D[k]-D.nonbear_lowvol;Y.append(dict(h=h,clock=c,period=per,policy=k,dates=len(D),net=D[k].mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,net_trim3=np.sort(D[k])[:-3].mean() if len(delta)>3 else np.nan))
pd.DataFrame(Y).to_csv(O/'policy_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(states=len(states),paths=len(P0),dates=int(P0.date.nunique()),corporate_counts=pd.DataFrame(states).corporate.value_counts().to_dict(),price_sha=hashlib.sha256((R/'dot_new_universe_reference_anomalies_20270102'/'adjusted_verified_combined.npz').read_bytes()).hexdigest(),method='actual disclosure monthly financial data, full known reference corrections, independent four-group cash breadth'),indent=2))
print(pd.DataFrame(Y).query("period=='all'").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(S.query("period=='all' and state!='all' and h==40")[['clock','policy','state','dates','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

