from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_capital_minimum_viability_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_afternoon_state_native_source_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='diagnostic only; actual native 60 historical fresh events with same original target list from exact continuous 5w replay, plus 16 earlier 2020 and4 late true5m. Real completed pre-order 10am historical quote (actual old1m aggregate5m, late real5m). Estimate minimum capital for one round lot (100 shares) at conservative quote-price cap, commission minimum5 and pressure notional friction .00252. Dip initial total 50% capital split five; narrow half candidate total25%; jump full split5. Threshold for kth affordable seat uses kth smallest cost; no re-ranking or selection, no actual trade guarantee, no inference of future returns. Small capital diagnostics, not optimization or advice to fund account.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
A=np.load(P/'actual_afternoon_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};bars=A['bars'];ref=A['reference'];q=A['quality'];F=pd.read_csv(U/'daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].set_index('date')
N=pd.read_csv(R/'dot_pulse_capital_replay_20270102/50000/minutes.csv');N=N[((N['mode']=='dip')&(N.left==11))|((N['mode']=='jump')&(N.left==2))];assert len(N)==60;events=[dict(date=z.day,mode=z.mode,cohort='native60',picks=z.picks) for z in N.itertuples()]
B=pd.read_csv(R/'dot_actual_breadth_2020_minute_budget_20270102/rounds.csv');B=B[(B.group=='original')&(B.variant=='base')&(B.capital==50000)&(B.pressure=='strict')];events.extend(dict(date=z.start,mode=z.mode,cohort='2020_extra',picks=z.picks) for z in B.itertuples())
B=pd.read_csv(R/'dot_baostock_5m_native_stock_gap_audit_20270102/rank_summary.csv');events.extend(dict(date=z.date,mode=z.mode,cohort='late_5m',picks=z.picks) for z in B.itertuples());assert len(events)==80
rows=[];seats=[];missing=[]
for z in events:
 day=z['date'];j=di[day];mode=z['mode'];prior=D[j-1];broad=F.loc[prior,'b5']<=.2
 if not isinstance(z['picks'],str) or len(z['picks'].split())!=5:missing.append(dict(date=day,reason='native_target_missing'));continue
 ix=[ci[c] for c in z['picks'].split()];cost=[];prices=[]
 for k in ix:
  p=float(bars[j,0,k,3]);r=float(ref[j,k]); 
  if not q[j,k] or not np.isfinite([p,r]).all() or p<=0 or r<=0:cost.append(np.inf);prices.append(np.nan);continue
  lim=math.floor(min(p*1.01,r*1.095)*100+1e-8)/100;gross=100*lim;c0=gross+max(5.,gross*.0003)+gross*.00252;cost.append(c0);prices.append(p);seats.append(dict(date=day,mode=mode,cohort=z['cohort'],code=C[k],price=p,reference=r,limit=lim,one_lot_cost=c0))
 if not np.isfinite(cost).all():missing.append(dict(date=day,reason='true_quote_quality'));continue
 c=np.sort(cost)
 for policy,factor in [('base',.5 if mode=='dip' else 1.),('half_narrow',(.5 if broad else .25) if mode=='dip' else 1.)]:
  th=c*5/factor;rec=dict(date=day,mode=mode,cohort=z['cohort'],prior_b5=F.loc[prior,'b5'],broad=broad,policy=policy,total_budget_factor=factor,min_1=th[0],min_3=th[2],min_5=th[4],mean_price=float(np.mean(prices)))
  for cap0 in [20000,30000,40000,50000,60000,80000,100000]:rec['seats_'+str(cap0)]=int((th<=cap0).sum())
  rows.append(rec)
T=pd.DataFrame(rows);T.to_csv(O/'event_thresholds.csv',index=False);pd.DataFrame(seats).to_csv(O/'lot_cost_local.csv',index=False);pd.DataFrame(missing,columns=['date','reason']).to_csv(O/'missing.csv',index=False);out=[]
for (co,mode,policy),W in T.groupby(['cohort','mode','policy']):
 for scope,Q in [('all',W),('broad',W[W.broad]),('narrow',W[~W.broad])]:
  if Q.empty:continue
  row=dict(cohort=co,mode=mode,policy=policy,scope=scope,dates=len(Q))
  for k in [1,3,5]:
   for p in [.5,.8,.95,1]:row['min'+str(k)+'_p'+str(round(p*100))]=Q['min_'+str(k)].quantile(p)
  for cap0 in [20000,30000,40000,50000,60000,80000,100000]:
   v=Q['seats_'+str(cap0)];row['mean_seats_'+str(cap0)]=v.mean();row['zero_'+str(cap0)]=int((v==0).sum());row['atleast3_'+str(cap0)]=int((v>=3).sum())
  out.append(row)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(events=len(events),eligible=T.date.nunique(),missing=len(missing),source_sha=hashlib.sha256((P/'actual_afternoon_safe.npz').read_bytes()).hexdigest()),indent=2));print(S[(S.scope=='all')&(S.cohort=='native60')][['mode','policy','dates','min1_p50','min3_p50','min3_p80','min5_p50','min5_p80','mean_seats_20000','mean_seats_30000','mean_seats_50000','zero_30000','atleast3_30000','atleast3_50000']].round(1).to_string(index=False),flush=True);print(T[T.date=='2026-11-19'].round(2).to_string(index=False),flush=True)

