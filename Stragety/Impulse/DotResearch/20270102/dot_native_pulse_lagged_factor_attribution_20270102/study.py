from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_pulse_lagged_factor_attribution_20270102';O.mkdir(exist_ok=True);P=R/'dot_native_matched_market_attribution_20270102';S=R/'dot_etf_expansion_20270102'
protocol=dict(scope='Diagnostic, not trade rule: corrected six native accounts, actual matched trade FIFO lots from report276. Estimate each selected stock lagged pre-event 60/120 daily exposures to 510300 and style factors 510500-510300, 159915-510300, using actual daily reference return, no same-event or future observations. Single-factor OLS and three-factor ridge (fixed .1*mean covariance diagonal), intercept used only to center fit, excluded from market profit. Map actual identical minute ETF holding returns to predicted market payoff; deduct stock fees identically. Separate unexplained residual from causal alpha; nonlinear beta/illiquidity/market timing/portfolio weighting not fully controlled. Compare mode, capital, threshold, time split, best3 residual removal and 60-session date blocks. No orders or new strategy.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');D=A['dates'].tolist();di={d:j for j,d in enumerate(D)};ci={c:k for k,c in enumerate(A['codes'].tolist())};close=A['close'];ref=A['preclose'];trade=A['trade'];L=pd.read_csv(P/'lots_local.csv',dtype={'stock':str});C=['510300','510500','159915'];L=L.rename(columns={c+'_market_gross':'market_'+c+'_gross' for c in C});AC=pd.read_csv(S/'actions_effective.csv',dtype={'code':str});full=np.full((len(D),3),np.nan)
for k,c in enumerate(C):
 T=pq.ParquetFile(S/(c+'.parquet')).read(columns=['timestamp','close']).to_pandas();T['date']=T.timestamp.dt.strftime('%Y-%m-%d');Q=T.groupby('date').close.last().reindex(D);cl=Q.to_numpy();ca=np.zeros(len(D));sp=np.ones(len(D))
 for a in AC[AC.code==c].itertuples():
  if a.effective in di:ca[di[a.effective]]=a.cash;sp[di[a.effective]]=a.split
 prev=(np.r_[np.nan,cl[:-1]]-ca)/sp;full[:,k]=np.log(cl/prev)
F=np.column_stack([full[:,0],full[:,1]-full[:,0],full[:,2]-full[:,0]])
cache={};betas=[];fail=[]
for x in L[['entry_date','stock']].drop_duplicates().itertuples(index=False):
 j=di[x.entry_date];k=ci[('sh.' if x.stock.startswith('6') else 'sz.')+x.stock]
 for h in [60,120]:
  q=close[j-h:j,k];p=ref[j-h:j,k];s=trade[j-h:j,k];f=F[j-h:j];valid=np.isfinite(q)&np.isfinite(p)&(q>0)&(p>0)&((s==1)|((s==0)&(abs(q/p-1)<1e-7)))&np.isfinite(f).all(1)
  if valid.sum()<int(.9*h):
   fail.append(dict(entry_date=x.entry_date,stock=x.stock,lookback=h,observations=int(valid.sum())));continue
  y=np.log(q[valid].astype(float)/p[valid].astype(float));u=f[valid].copy();yc=y-y.mean();uc=u-u.mean(0);v=uc.T@uc;lam=.1*np.trace(v)/3;beta1=float(np.dot(uc[:,0],yc)/v[0,0]);beta3=np.linalg.solve(v+lam*np.eye(3),uc.T@yc);y1=uc[:,0]*beta1;y3=uc@beta3
  row=dict(entry_date=x.entry_date,stock=x.stock,lookback=h,n=int(valid.sum()),beta300=beta1,beta_common=beta3[0],beta_size=beta3[1],beta_growth=beta3[2],r2_1=1-float(np.sum((yc-y1)**2)/np.sum(yc**2)),r2_3=1-float(np.sum((yc-y3)**2)/np.sum(yc**2)),lagged_sigma=float(np.std(y,ddof=1)),ridge_lambda=lam,prior_last=D[j-1]);betas.append(row);cache[x.entry_date,x.stock,h]=row
pd.DataFrame(betas).to_csv(O/'lagged_betas.csv',index=False);pd.DataFrame(fail,columns=['entry_date','stock','lookback','observations']).to_csv(O/'excluded.csv',index=False)
rows=[]
for x in L.itertuples():
 mt=np.array([np.log1p(getattr(x,'market_'+c+'_gross')/x.principal) for c in C]);f=np.array([mt[0],mt[1]-mt[0],mt[2]-mt[0]])
 for h in [60,120]:
  a=cache.get((x.entry_date,x.stock,h))
  if not a:continue
  p1=float(np.expm1(a['beta300']*f[0])*x.principal);p3=float(np.expm1(np.dot([a['beta_common'],a['beta_size'],a['beta_growth']],f))*x.principal);fee=x.buy_fee+x.sell_fee;rows.append(dict(capital=x.capital,case=x.case,mode=x.mode,episode=x.episode,entry_date=x.entry_date,stock=x.stock,lookback=h,principal=x.principal,actual_pnl=x.actual_pnl,stock_fees=fee,predicted_1=p1-fee,predicted_3=p3-fee,residual_1=x.actual_pnl-p1+fee,residual_3=x.actual_pnl-p3+fee,beta300=a['beta300'],beta_common=a['beta_common'],beta_size=a['beta_size'],beta_growth=a['beta_growth']))
Q=pd.DataFrame(rows);Q.to_csv(O/'lots_local.csv',index=False);cols=['principal','actual_pnl','stock_fees','predicted_1','predicted_3','residual_1','residual_3'];E=Q.groupby(['capital','case','mode','episode','entry_date','lookback'])[cols].sum().reset_index();E.to_csv(O/'episodes.csv',index=False);out=[];boot=[]
for key,X in E.groupby(['capital','case','mode','lookback']):
 for per,Y in [('all',X),('early',X[X.entry_date<'2024-01-01']),('recent',X[X.entry_date>='2024-01-01'])]:
  if Y.empty:continue
  for m in [1,3]:
   rr=Y['residual_'+str(m)];out.append(dict(capital=key[0],case=key[1],mode=key[2],lookback=key[3],period=per,factors=m,n=len(Y),principal=Y.principal.sum(),actual=Y.actual_pnl.sum(),predicted=Y['predicted_'+str(m)].sum(),residual=rr.sum(),residual_over_principal=rr.sum()/Y.principal.sum(),positive=int((rr>0).sum()),trim3=rr.sort_values().iloc[:-3].sum() if len(Y)>3 else np.nan))
   if len(Y)>=5:
    g=pd.DataFrame(dict(block=[di[d]//60 for d in Y.entry_date],r=rr.to_numpy(),p=Y.principal.to_numpy())).groupby('block')[['r','p']].sum().to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(g),(5000,len(g)));v=g[ix].sum(1);z=v[:,0]/v[:,1];boot.append(dict(capital=key[0],case=key[1],mode=key[2],lookback=key[3],period=per,factors=m,blocks=len(g),lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'block_ci.csv',index=False)
B=Q.assign(**{c+'_weighted':Q[c]*Q.principal for c in ['beta300','beta_common','beta_size','beta_growth']}).groupby(['capital','case','mode','lookback'])[['principal','beta300_weighted','beta_common_weighted','beta_size_weighted','beta_growth_weighted']].sum().reset_index()
for c in ['beta300','beta_common','beta_size','beta_growth']:B[c]=B[c+'_weighted']/B.principal
B.to_csv(O/'capital_weighted_betas.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_lots=len(L),fit_rows=len(betas),excluded_fits=len(fail),lot_models=len(Q),expected_lot_models=2*len(L),episode_rows=len(E),source_sha=hashlib.sha256((P/'lots_local.csv').read_bytes()).hexdigest()),indent=2));print(U.query("capital==50000 and period=='all'").round(4).to_string(index=False),flush=True);print(B.query("capital==50000")[['case','mode','lookback','beta300','beta_common','beta_size','beta_growth']].round(3).to_string(index=False),flush=True);print('excluded',len(fail),flush=True)

