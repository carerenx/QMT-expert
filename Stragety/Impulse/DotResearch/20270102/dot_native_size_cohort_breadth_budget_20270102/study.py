from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_size_cohort_breadth_budget_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_size_cohort_breadth_20270102';B=pd.read_csv(P/'cohort_breadth.csv');Q=B[B.h==5].pivot(index='date',columns='cohort',values='breadth');F=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].reset_index(drop=True);D=F.date.tolist();di={d:j for j,d in enumerate(D)};N=pd.read_csv(R/'dot_v193_breadth_extra_20270102/v193_breadth_map.csv');rows=[]
for z in N.itertuples():
 day=D[di[z.day]-1];v=Q.loc[day];assert np.isfinite(v).all()
 rows.append(dict(day=z.day,prior=day,full=bool(z.broad),large=float(v.large),mid=float(v.mid),both=bool(v.large<=.2 and v.mid<=.2),either=bool(v.large<=.2 or v.mid<=.2)))
M0=pd.DataFrame(rows);M0.to_csv(O/'breadth_map.csv',index=False);assert len(M0)==23;mp=M0.set_index('day').to_dict('index')
protocol=dict(scope='exact continuous native original historical 1m account, same clocks/targets/12-day exit/refill; only adjust cash budget on fresh dip by prior close transparent actual size cohort internal breadth. Both rule: full budget only if BOTH large300/mid<=500 prior5 breadth<=20%; either rule full if either <=20%, else half. Compare original full-market prior5 breadth half-narrow and uniform75. No threshold tuning; all 23 native dip events and 37 jumps unchanged. 3/5w. True original native source remains unchanged. Size cohorts are actual lagged market cap/liquidity pools, not official index.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
s=(R/'dot_v193_breadth_continuous_20270102/study.py').read_text(encoding='utf-8-sig').split("M=load('original',O).market;")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_size_cohort_breadth_budget_20270102'")
exec(compile(s,'native_in_memory_budget','exec'),globals())
def factor(day):
 v=mp[day]
 return .75 if policy=='uniform_75' else 1. if v[policy] else .5
M=load('original',O).market;records=[];BASE=R/'dot_pulse_capital_replay_20270102'
for capital in [30000,50000]:
 for policy in ['both','either','full','uniform_75']:
  out=O/f'{capital}_{policy}';out.mkdir(exist_ok=True)
  with tempfile.TemporaryDirectory(dir=out) as tmp:
   p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
  for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
  Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and len(Q)==1353 and N.day.tolist()==oldm.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
  rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
  for period,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
   v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];records.append(dict(capital=capital,policy=policy,period=period,days=len(z),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),missing=int(z.missing.sum()),end_nav=float(z.nav.iloc[-1]),orders=int(N.loc[mask,'orders'].sum())))
  pd.DataFrame(records).to_csv(O/'summary.csv',index=False);print(capital,policy,Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};(O/'result.json').write_text(json.dumps(dict(accounts=8,days=1353,both_broad=int(M0.both.sum()),either_broad=int(M0.either.sum()),full_broad=int(M0.full.sum()),cohort_sha=hashlib.sha256((P/'cohort_breadth.csv').read_bytes()).hexdigest(),sources=hashes),indent=2));print(pd.DataFrame(records).query("period=='all'").round(5).to_string(index=False),flush=True)

