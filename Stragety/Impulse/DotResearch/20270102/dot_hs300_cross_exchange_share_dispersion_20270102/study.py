from pathlib import Path
import json,hashlib
import numpy as np,pandas as pd
R=Path.cwd();O=R/'research/dot_hs300_cross_exchange_share_dispersion_20270102';O.mkdir(parents=True,exist_ok=True)
SS=R/'research/dot_sse_etf_size_history_alt_20270102/estimated_shares.csv';SZ=R/'research/dot_szse_etf_share_history_20270102/159919_daily.csv';NAV=R/'data/nav_daily.csv'
protocol=dict(scope='Same benchmark different issuer and exchange, 510300 SSE rounded scale divided by close share estimate and 159919 exact SZSE listed clearing units. Relative log changes only; equal relative flows not pooled yuan demand. No 2020+ splits according to official action evidence. Calendar complete intersection never forward fill. Fixed lag2 shares, price lag1. 5 and 20 day share changes and fixed +/-0.5%/1% bands; common vs dispersion; report selected 2% prior price drawdown/upmove, no threshold scan. Annual expanding ridge alpha10 2022-26 forecast 5/20-day actual next-open return, absolute return and downside -3%, chronological labels matured before year, common/dispersed vs price-only and single-fund flow. Two no-overlap clocks and block bootstrap 60 sessions for matched return contrasts. Native real 5m pulse same-date budget gate arithmetic, not exact fills. Distinguish correlation and fund substitution evidence from causal investors.',availability='2020-12-18 earliest SSE plus 2020+ SZSE full; 2020 early unavailable. Existing report291 sparse alternative SSE issuers is not independent time sample.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=pd.read_csv(SS,dtype={'code':str});a=A[A.code=='510300'].set_index('date').estimated_shares
B=pd.read_csv(SZ,dtype={'code':str});b=B[B.code=='159919'].set_index('date').shares
N=pd.read_csv(NAV,dtype={'code':str});N=N[N.code=='510300'].set_index('date').sort_index();X=pd.DataFrame(index=N.index);X['a']=a;X['b']=b;X['open']=N.market_adj_open;X['close']=N.market_adj
assert A[A.code=='510300'].date.is_unique and B.date.is_unique and len(B)==len(X)
X['r1']=X.close.pct_change().shift(1);X['r5']=X.close.pct_change(5).shift(1);X['r20']=X.close.pct_change(20).shift(1);X['vol20']=X.close.pct_change().rolling(20).std().shift(1)
for h in (5,20):
 for k in ('a','b'):X[f'{k}{h}']=np.log(X[k]/X[k].shift(h)).shift(2)
 X[f'common{h}']=(X[f'a{h}']+X[f'b{h}'])/2;X[f'disp{h}']=(X[f'a{h}']-X[f'b{h}'])/2
for h in (5,20):
 X[f'fut{h}']=X.open.shift(-h-1)/X.open.shift(-1)-1;X[f'abs{h}']=X[f'fut{h}'].abs();X[f'tail{h}']=(X[f'fut{h}']<-.03).astype(float).where(X[f'fut{h}'].notna())
 X[f'year_label{h}']=pd.Series(X.index,index=X.index).shift(-h-1)
 X[f'state{h}']=np.select([(X[f'a{h}']>.005 if h==5 else X[f'a{h}']>.01)&(X[f'b{h}']>.005 if h==5 else X[f'b{h}']>.01),(X[f'a{h}']<-.005 if h==5 else X[f'a{h}']<-.01)&(X[f'b{h}']<-.005 if h==5 else X[f'b{h}']<-.01),X[f'a{h}']*X[f'b{h}']<0],['creation','redemption','opposed'],'neutral')
 X.loc[X[[f'a{h}',f'b{h}']].isna().any(axis=1),f'state{h}']='missing'
X['year']=X.index.str[:4]; X['seq']=np.arange(len(X))
rows=[];states=[]
for h in (5,20):
 for y,Y in [('all',X)]+list(X.groupby('year')):
  T=Y.dropna(subset=[f'a{h}',f'b{h}']); aa=T[f'a{h}'];bb=T[f'b{h}'];na=len(T)
  if not na:continue
  rows.append(dict(h=h,year=y,days=na,corr=aa.corr(bb),direction_agree=(aa*bb>0).mean(),opposed=(aa*bb<0).mean(),std_common=T[f'common{h}'].std(),std_disp=T[f'disp{h}'].std(),creation=(T[f'state{h}']=='creation').sum(),redemption=(T[f'state{h}']=='redemption').sum(),a_creation=(aa>(.005 if h==5 else .01)).sum(),a_redemption=(aa<-(.005 if h==5 else .01)).sum()))
 for off in (0,(h+6)//2):
  T=X[(X.seq-off)%(h+6)==0].dropna(subset=[f'a{h}',f'b{h}',f'fut{h}','r5'])
  for per,Y in [('all',T),('early',T[T.index<'2024-01-01']),('recent',T[T.index>='2024-01-01'])]:
   for price,V in [('all',Y),('drop',Y[Y.r5<-.02]),('up',Y[Y.r5>.02])]:
    for st,W in V.groupby(f'state{h}'):
     r=W[f'fut{h}'].to_numpy()-.002
     states.append(dict(h=h,offset=off,period=per,price=price,state=st,dates=len(W),net=r.mean(),matched_price=V[f'fut{h}'].mean()-.002,delta=r.mean()-(V[f'fut{h}'].mean()-.002),trim3=np.sort(r)[:-3].mean() if len(r)>3 else np.nan,down3=(r<-.03).mean()))
pd.DataFrame(rows).to_csv(O/'agreement.csv',index=False);pd.DataFrame(states).to_csv(O/'clock_state_returns.csv',index=False)
models={'price':['r1','r5','r20','vol20'],'single':['r1','r5','r20','vol20','a5','a20'],'common':['r1','r5','r20','vol20','common5','common20'],'common_disp':['r1','r5','r20','vol20','common5','common20','disp5','disp20']}
pred=[]
for h in (5,20):
 for target in [f'fut{h}',f'abs{h}',f'tail{h}']:
  T=X.dropna(subset=models['common_disp']+[target,f'year_label{h}'])
  for yr in range(2022,2027):
   train=T[(T.index<str(yr))&(T[f'year_label{h}']<str(yr))];test=T[T.year==str(yr)]
   if len(train)<180 or test.empty:continue
   mu=train[target].mean()
   for name,cols in models.items():
    x=train[cols].to_numpy(float);m=x.mean(0);st=x.std(0);st[st==0]=1;x=(x-m)/st;z=(test[cols].to_numpy(float)-m)/st
    beta=np.linalg.solve(x.T@x+np.eye(len(cols))*10,x.T@(train[target].to_numpy()-mu));yhat=mu+z@beta
    if 'tail' in target:yhat=np.clip(yhat,0,1)
    for i,d in enumerate(test.index):pred.append(dict(h=h,target=target,year=yr,date=d,model=name,y=test.iloc[i][target],pred=yhat[i],constant=mu))
P=pd.DataFrame(pred);P.to_csv(O/'predictions.csv',index=False);P['error']=(P.y-P.pred)**2;P['constant_error']=(P.y-P.constant)**2
Q=P.groupby(['h','target','model']).agg(dates=('date','size'),mse=('error','mean'),constant_mse=('constant_error','mean')).reset_index();Q['r2']=1-Q.mse/Q.constant_mse;Q.to_csv(O/'forecast_summary.csv',index=False)
ci=[]
for (h,target),V in P.groupby(['h','target']):
 U=V.pivot(index='date',columns='model',values='error');g=X.loc[U.index,'seq']//60
 for name in ['single','common','common_disp']:
  delta=U[name]-U.price;block=pd.DataFrame({'b':g,'d':delta}).groupby('b').d.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);z=block[rng.integers(0,len(block),(5000,len(block)))].sum(1);v=z[:,0]/z[:,1];ci.append(dict(h=h,target=target,model=name,days=len(U),mse_delta=delta.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
pd.DataFrame(ci).to_csv(O/'forecast_block_ci.csv',index=False)
D=R/'repo/Stragety/Impulse/DotResearch/20270102';Es=[]
for co,fn in [('2020','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv'),('late','dot_native_late_true_5m_rounds_20270102/summary.csv')]:
 E=pd.read_csv(D/fn);E['cohort']=co;Es.append(E)
E=pd.concat(Es)[['date','mode','capital','scenario','ret','cohort','settled']];assert E.settled.all() and E.date.nunique()==61;E=E.join(X[['a5','b5','state5']],on='date').query("state5!='missing'").copy()
E['half_a_red']=E.ret.where(E.a5>=-.005,E.ret*.5);E['half_both_red']=E.ret.where(E.state5!='redemption',E.ret*.5);E['half_opposed']=E.ret.where(E.state5!='opposed',E.ret*.5)
E.to_csv(O/'pulse_paths.csv',index=False)
records=[]
for key,T in E.groupby(['mode','capital','scenario']):
 for col in ['half_a_red','half_both_red','half_opposed']:
  d=T[col]-T.ret;records.append(dict(mode=key[0],capital=key[1],scenario=key[2],policy=col,dates=T.date.nunique(),base=T.ret.mean(),candidate=T[col].mean(),delta=d.mean(),trim3=np.sort(d)[:-3].mean(),affected=(d!=0).sum()))
pd.DataFrame(records).to_csv(O/'pulse_summary.csv',index=False)
X.to_csv(O/'daily.csv');(O/'source_manifest.json').write_text(json.dumps({str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (SS,SZ,NAV)},indent=2))
(O/'result.json').write_text(json.dumps(dict(sse_days=len(a),szse_days=len(b),overlap=len(X.dropna(subset=['a','b'])),prediction_rows=len(P),pulse_dates=E.date.nunique(),pulse_paths=len(E)),indent=2))
print(pd.DataFrame(rows).query("year=='all'").to_string(index=False));print(Q.to_string(index=False));print(pd.DataFrame(records).query("capital==50000 and scenario=='joint'").to_string(index=False))

