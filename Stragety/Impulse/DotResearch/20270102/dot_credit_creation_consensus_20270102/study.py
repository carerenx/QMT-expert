from pathlib import Path
import json,hashlib,lzma
import numpy as np,pandas as pd
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_credit_creation_consensus_20270102';P=R/'research/dot_cross_index_etf_creation_confirmation_20270102'
protocol=dict(scope='Two economically different official balances: exchange margin financing (leveraged equity credit, not investor causality) and ETF listed-share creations (arbitrage/passive demand proxy). SSE raw retrieval same SHA as prior report, SZSE official 1696 of1697 exact published source. All lag2 before decision, no imputation or missing bridge for rolling 20d credit. Predeclared both financing 20d >1% or <-1%, and >=2 ETF 5d creations/redemptions (already fixed report300). Four joint states expansion, contraction, absorption (credit down + shares up), distribution (credit up + shares down) plus mixed. Both exact SZSE source and same-index cross-exchange confirmation; same dates not independent. Daily price breadth from actual archived files. Compare fixed 5/12/20day 2 nonoverlap clocks, 40bp stress, same-date equal and price-only control. Expansion long strongest 20d, absorption contrarian weakest5d if prior price down2%, contraction avoid vs always equal, one adaptive state map. Native priority only if actual previous day cash, later observed native start forces exit next open (1 session potential conflict, proxy only). Annual expanding regularized (alpha10) return/risk forecast on matured labels, no optimization or live orders. Actual native continuous event and true5m reset gate arithmetic only, not executable account rerun.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
p=O/'sse_summary_raw.json';raw=p.read_bytes();meta=json.loads((D/'dot_exchange_margin_20270102/source.json').read_text());assert hashlib.sha256(raw).hexdigest()==meta['sha256']
z=json.loads(raw);S=pd.DataFrame(z.get('result') or z['pageHelp']['data']);S['date']=pd.to_datetime(S.opDate,format='%Y%m%d').dt.strftime('%Y-%m-%d');assert S.date.is_unique;S=S.set_index('date').sort_index()
q=D/'dot_szse_margin_source_20270102/daily_summary.csv.manifest.json';m=json.loads(q.read_text());v=lzma.decompress(b''.join((q.parent/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(v).hexdigest()==m['sha256'];from io import BytesIO
Z=pd.read_csv(BytesIO(v)).set_index('date').sort_index();assert Z.index.is_unique
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});cal=sorted(N.date.unique());di={d:i for i,d in enumerate(cal)};codes=['510300','510500','159915'];op=N.pivot(index='date',columns='code',values='market_adj_open').reindex(index=cal,columns=codes).to_numpy();px=N.pivot(index='date',columns='code',values='market_adj').reindex(index=cal,columns=codes).to_numpy();n=len(cal)
C=pd.DataFrame(index=cal);C['sh']=S.rzye.astype(float);C['sz']=Z.finance_balance_100m*1e8
for k in ['sh','sz']:
 a=C[k].shift(2);C[k+'20']=a.pct_change(20,fill_method=None).where(a.rolling(21,min_periods=21).count()==21)
C['credit_up']=(C.sh20>.01)&(C.sz20>.01);C['credit_down']=(C.sh20<-.01)&(C.sz20<-.01);C['credit_valid']=C[['sh20','sz20']].notna().all(1)
B=pd.read_csv(R/'data/daily_breadth.csv').query("excluded_group==-1").set_index('date').reindex(cal);C['b5']=B.b5.shift(1);C['b20']=B.b20.shift(1)
X=pd.read_csv(P/'daily_states.csv');X=X[X.lag==2].copy();X=X.merge(C,left_on='date',right_index=True);X=X[X.credit_valid].copy();X['state_joint']=np.select([X.credit_up&(X.pos5>=2),X.credit_down&(X.neg5>=2),X.credit_down&(X.pos5>=2),X.credit_up&(X.neg5>=2)],['expansion','contraction','absorption','distribution'],'mixed')
X.to_csv(O/'daily_joint_states.csv',index=False);C.to_csv(O/'credit_daily.csv')
# Original active calendar: at close known current mode, next future trigger exits a later opened proxy (not funding native).
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual'");active=np.zeros(n,bool);pulses=[]
for a in E.itertuples():
 j=di[a.start];h=min(12 if a.mode=='dip' else 3,di[a.last]-j+1);active[j:j+h]=True;pulses.append(j)
pulses=np.array(sorted(pulses));first=di['2021-01-06'];last=di['2026-08-06'];out=[];cnt=[];models=[]
for panel,T in X.groupby('panel'):
 for a in T.itertuples():
  j=di[a.date];p0=j-1
  if p0<60 or j+21>=n:continue
  r5=px[p0]/px[p0-5]-1;r20=px[p0]/px[p0-20]-1;rv=int(np.argmin(r5));mo=int(np.argmax(r20));state=a.state_joint
  arms={'expansion_trend':mo if state=='expansion' else -1,'absorption_reversal':rv if state=='absorption' and r5[rv]<-.02 else -1,'state_policy':mo if state=='expansion' else rv if state=='absorption' and r5[rv]<-.02 else -1,'contraction_cash':-1 if state=='contraction' else 3,'price_trend':mo if r20[mo]>0 else -1,'price_reversal':rv if r5[rv]<-.02 else -1,'price_cash':-1 if np.mean(r20)<0 else 3,'equal':3,'contraction_reversal':rv if state=='contraction' and r5[rv]<-.02 else -1,'distribution_trend':mo if state=='distribution' else -1}
  for h in (5,12,20):
   e=j+1;t=e+h;ifoo=op[t]/op[e]-1
   for clock in (0,(h+6)//2):
    if (j-65-clock)%(h+6):continue
    scopes=[('unrestricted',t)]
    if first<=j and t<=last and not active[j]:
     hit=pulses[(pulses>=e)&(pulses<t)];scopes.append(('native_priority',int(hit[0])+1 if len(hit) else t))
    for scope,ex in scopes:
     r=op[ex]/op[e]-1-.004
     for arm,k in arms.items():
      w=np.zeros(3) if k<0 else np.ones(3)/3 if k==3 else np.eye(3)[k];net=float(w@r);b=float(w.sum()*r.mean())
      out.append(dict(panel=panel,date=a.date,h=h,clock=clock,scope=scope,arm=arm,state=state,active=bool(k>=0),net=net,matched_equal=b,delta=net-b,always_equal=r.mean(),interrupted=ex!=t))
  for h in (5,20):
   f=op[j+h+1]/op[j+1]-1;vol=np.std(np.diff(np.log(px[p0-20:p0+1]),axis=0),axis=0).mean()
   models.append(dict(panel=panel,date=a.date,year=int(a.date[:4]),h=h,label_date=cal[j+h+1],y=f.mean(),tail=float(f.mean()<-.03),r5=r5.mean(),r20=r20.mean(),disp5=np.std(r5),vol20=vol,b5=a.b5,b20=a.b20,sh20=a.sh20,sz20=a.sz20,flow5=(a.flow300+a.flow500+a.flowgrowth)/3,flow20=(a.flow20_300+a.flow20_500+a.flow20_growth)/3,exp=float(state=='expansion'),con=float(state=='contraction'),absorb=float(state=='absorption'),dist=float(state=='distribution')))
J=pd.DataFrame(out);J.to_csv(O/'paths.csv',index=False);sum0=[];boot=[]
for key,T in J.groupby(['panel','h','clock','scope','arm']):
 for period,W in [('all',T),('early',T[T.date<'2024-01-01']),('recent',T[(T.date>='2024-01-01')&(T.date<='2026-08-06')]),('late',T[T.date>'2026-08-06'])]:
  if W.empty:continue
  delta=W.delta.to_numpy();net=W.net.to_numpy();z=np.r_[1,np.cumprod(1+net)];sum0.append(dict(panel=key[0],h=key[1],clock=key[2],scope=key[3],arm=key[4],period=period,dates=len(W),active=W.active.sum(),net=net.mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(W)>3 else np.nan,vs_always_equal=(W.net-W.always_equal).mean(),compound=z[-1]-1,endpoint_dd=(z/np.maximum.accumulate(z)-1).min()))
  if len(W)>=8:
   for label,q0 in [('same_exposure',delta),('always_equal',(W.net-W.always_equal).to_numpy())]:
    g=pd.DataFrame({'b':W.date.map(di)//60,'d':q0}).groupby('b').d.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);a=g[rng.integers(0,len(g),(5000,len(g)))].sum(1);v=a[:,0]/a[:,1];boot.append(dict(panel=key[0],h=key[1],clock=key[2],scope=key[3],arm=key[4],period=period,benchmark=label,dates=len(W),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
U=pd.DataFrame(sum0);U.to_csv(O/'summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'block_ci.csv',index=False)
# Expanding annual evaluation: fixed ridge (linear probability clipped for Brier) and ordinary return.
F=pd.DataFrame(models);M0=['r5','r20','disp5','vol20','b5','b20'];M={'price_breadth':M0,'credit':M0+['sh20','sz20'],'flow':M0+['flow5','flow20'],'both':M0+['sh20','sz20','flow5','flow20'],'joint_state':M0+['sh20','sz20','flow5','flow20','exp','con','absorb','dist']};pred=[]
for key,T in F.groupby(['panel','h']):
 T=T.dropna(subset=M['joint_state'])
 for y in range(2022,2027):
  train=T[(T.year<y)&(T.label_date<str(y))];test=T[T.year==y]
  if len(train)<180 or test.empty:continue
  for tar in ['y','tail']:
   y0=train[tar].mean()
   for name,cols in M.items():
    a=train[cols].to_numpy();mu=a.mean(0);sd=a.std(0);sd[sd==0]=1;a=(a-mu)/sd;z=(test[cols].to_numpy()-mu)/sd;beta=np.linalg.solve(a.T@a+10*np.eye(len(cols)),a.T@(train[tar].to_numpy()-y0));v=y0+z@beta
    if tar=='tail':v=np.clip(v,0,1)
    for j,d in enumerate(test.date):pred.append(dict(panel=key[0],h=key[1],date=d,year=y,target=tar,model=name,actual=test.iloc[j][tar],pred=v[j],constant=y0))
Y=pd.DataFrame(pred);Y['err']=(Y.actual-Y.pred)**2;Y['base_err']=(Y.actual-Y.constant)**2;Y.to_csv(O/'forecast_predictions.csv',index=False);A=Y.groupby(['panel','h','target','model']).agg(dates=('date','size'),mse=('err','mean'),base_mse=('base_err','mean')).reset_index();A['r2']=1-A.mse/A.base_mse;A.to_csv(O/'forecast_summary.csv',index=False)
# Continuous original minute-clock episode outcomes and 5m reset outcomes same states.
V=pd.read_csv(R/'research/dot_creation_gate_actual_native_episode_transfer_20270102/native_episode_reproduction.csv');V['source']='continuous_original';V['scenario']='original';V=V[['date','mode','capital','ret','source','scenario']];W=pd.read_csv(P/'pulse_paired.csv');W=W[(W.panel=='szse_direct')&(W.lag==2)][['date','mode','capital','scenario','base']].rename(columns={'base':'ret'});W['source']='5m_reset';V=pd.concat([V,W],ignore_index=True)
V=V.merge(X[['panel','date','state_joint']],on='date');V['half_contraction']=V.ret.where(V.state_joint!='contraction',V.ret*.5);V['only_expansion']=V.ret.where(V.state_joint=='expansion',0);V['half_no_expansion']=V.ret.where(V.state_joint=='expansion',V.ret*.5);V.to_csv(O/'pulse_pairs.csv',index=False)
ps=[]
for key,T in V.groupby(['panel','source','capital','mode','scenario']):
 for arm in ['half_contraction','only_expansion','half_no_expansion']:
  v=T[arm]-T.ret;ps.append(dict(panel=key[0],source=key[1],capital=key[2],mode=key[3],scenario=key[4],arm=arm,dates=len(T),base=T.ret.mean(),candidate=T[arm].mean(),delta=v.mean(),trim3=np.sort(v)[:-3].mean() if len(v)>3 else np.nan,affected=(v!=0).sum()))
pd.DataFrame(ps).to_csv(O/'pulse_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(sse_dates=int(C.sh.notna().sum()),szse_dates=int(C.sz.notna().sum()),source_sha=hashlib.sha256(raw).hexdigest(),states=len(X),paths=len(J),forecast_rows=len(Y),pulse_paths=len(V),joint_states=X.groupby(['panel','state_joint']).size().unstack(fill_value=0).to_dict()),indent=2))
print(U.query("h==12 and scope=='unrestricted' and period=='all' and arm in ['state_policy','contraction_cash','expansion_trend','absorption_reversal']")[['panel','clock','arm','dates','active','net','delta','trim3','vs_always_equal']].round(5).to_string(index=False));print(A.query("model in ['price_breadth','joint_state']")[['panel','h','target','model','r2']].round(5).to_string(index=False));print(pd.DataFrame(ps).query("capital==50000 and mode=='jump' and arm=='only_expansion'").round(5).to_string(index=False),flush=True)

