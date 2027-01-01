from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_interim_acceptance_matrix_20270102';O.mkdir(exist_ok=True)
old=pd.read_csv(R/'v314/paths.csv',dtype={'start':str});new=pd.read_csv(R/'dot_ths_v312_late_round_20270102/v314_summary.csv',dtype={'start':str});external=pd.read_csv(R/'dot_ths_external_late_replay_20270102/paths_summary.csv');ext=external[(external.group!='original')&(external.variant=='base')&external.valid]
rows=[]
for sample,P in [('old_qualified_native',old),('actual_late_native',new),('actual_late_disjoint_pools',ext)]:
 for (cap,mode,sc),Q in P.groupby(['cash','mode','scenario']):
  z=Q[Q.settled.astype(bool)];rows.append(dict(sample=sample,capital=cap,mode=mode,scenario=sc,paths=len(Q),settled=len(z),mean_pct=z.pct.mean(),median_pct=z.pct.median(),worst_pct=z.pct.min(),positive=int((z.pct>0).sum()),negative=int((z.pct<0).sum()),zero=int((z.pct==0).sum()),worst_intraday_dd=z.dd.min()))
S=pd.DataFrame(rows);S.to_csv(O/'historical_round_summary.csv',index=False)
F=pd.read_csv(R/'dot_native_actual_minute_risk_20270102/summary.csv');A=F[F.period=='all'].copy();A['risk_abs']=-A.minute_dd
A['pareto']=False
for c,Z in A.groupby('capital'):
 for j,x in Z.iterrows():
  dominate=(Z.annual>=x.annual-1e-12)&(Z.risk_abs<=x.risk_abs+1e-12)&((Z.annual>x.annual+1e-12)|(Z.risk_abs<x.risk_abs-1e-12));A.loc[j,'pareto']=not dominate.any()
A[['account','capital','annual','minute_dd','daily_dd','worst_daily_intramin','pareto']].to_csv(O/'risk_frontier.csv',index=False)
tax=pd.read_csv(R/'dot_native_stock_bonus_tax_20270102/dynamic_summary.csv');tax=tax[tax.policy=='issuer_next_session'];base=A[A.account.str.contains('dot_pulse_capital_replay')].set_index('capital');T=tax.set_index('capital').join(base[['minute_dd','worst_daily_intramin']]);T.to_csv(O/'continuous_baseline.csv')
# Current evidence ledger: each criterion scoped, no promotion by high historical return alone.
criteria=[
('original old complete historical rounds','verified from source, actual bars and 8 pressure paths',str(len(old))+' paths / 41 time events per capital','v314/paths.csv'),
('original true new time after old cutoff','verified full 2026-11-19 to 12-07 3/5w, source actual minutes and ledger','16 paths 1 independent dip','dot_ths_v312_late_round_20270102/report.md'),
('six disjoint new stock groups','verified horizontal freeze and actual later source; one time event only','210 base+rescue scenarios all settled, external not universally profitable','dot_ths_external_late_replay_20270102/report.md'),
('native continuous actual drawdown','verified independent 40-account 241-minute marks, no live orders','25776 simulated fills; 5w minute DD17.009%','dot_native_actual_minute_risk_20270102/report.md'),
('corporate action entitlement and tax','new bonus tax and actual issuer payment correction isolated; old production unchanged','six corrected accounts, all stock fill records unchanged','dot_native_stock_bonus_tax_20270102/report.md'),
('small capital target viability','dynamic five-lot floor and zero-lot case verified','new 3w zero, 5w 5 target; rescue outside not robust','dot_native_capital_feasibility_20270102/report.md'),
('breadth state budget','historical 5w half narrow stronger, 3w and external weak','new true broad event validates full budget not narrow gate','dot_late_breadth_native_validation_20270102/report.md'),
('gap/unknown period','not verified, no synthetic minutes or inferred fills','ETF Aug21–Oct19 gap, original105 full from Nov16; 1 eligible new full time round','dot_ths_minute_probe_20270102/report.md'),
('production / broker readiness','not performed; user requested historical research only','no live account, order, or guarantee; retain unresolved boundaries','dot_ths_external_late_replay_20270102/report.md')]
pd.DataFrame(criteria,columns=['criterion','status','evidence','source']).to_csv(O/'acceptance_matrix.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(old_paths=len(old),old_settled=int(old.settled.astype(bool).sum()),old_time_events=int(old.start.nunique()),new_paths=len(new),new_settled=int(new.settled.astype(bool).sum()),external_actual_base_paths=len(ext),frontier_accounts=len(A),method='interim evidence, historical frontier not selection or investment recommendation'),indent=2));print(S[(S.scenario.isin(['base','joint']))&(S.capital==50000)].round(4).to_string(index=False));print(A[A.pareto][['account','capital','annual','minute_dd']].round(5).to_string(index=False),flush=True)

