from pathlib import Path
import json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_2020_original_true_5m_pulse_calibration_20270102';O.mkdir(exist_ok=True)
P=R/'dot_native_old_5m_breadth_budget_20270102/generated.py';s=P.read_text(encoding='utf8').replace("O=R/'dot_native_old_5m_breadth_budget_20270102'","O=R/'dot_2020_original_true_5m_pulse_calibration_20270102'")
a=s.index('X=pd.read_csv(R/');b=s.index("C=['510300']",a)
s=s[:a]+"""Q=pd.read_csv(R/'dot_actual_breadth_2020_minute_budget_20270102/rounds.csv');Q=Q[(Q.group=='original')&(Q.variant=='base')&(Q.capital==50000)&(Q.pressure=='strict')];assert len(Q)==16
P0=Q[['start','mode','picks']].rename(columns={'start':'date'}).copy();P0.to_csv(O/'plans.csv',index=False);"""+s[b:]
s=s.replace("listing={","listing={('002084','2020-06-05'):(1,'2020-06-05'),")
s=s.replace("['base','half_narrow','all_half','residual_narrow','all_residual_half']","['base']")
s=s[:s.index('D0=pd.DataFrame(results)')]
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'2020_true_5m_original','exec'),globals())
P0=pd.DataFrame(results);(O/'result.json').write_text(json.dumps(dict(paths=len(P0),settled=int(P0.settled.sum()),fills=len(orders),issues=len(issues),source_sha=hashlib.sha256((R/'dot_native_old_5m_breadth_budget_20270102/generated.py').read_bytes()).hexdigest()),indent=2));(O/'protocol.json').write_text(json.dumps(dict(scope='2020 independent extra original 16 exact1m event dates with same known historical original105 frozen stock picks, actual native 1m aggregated true5m, normal/joint 3/5w exact integer conservative executor from prior calibration. Source actual daily reference, known 002084 issuer verified effective listing 0.1 actual transfer, no synthetic bars. Compare dynamic index source on same 2020 event clocks and same 5m model; not original exact1m.'),indent=2));print(P0[['date','mode','capital','scenario','ret','settled','corp']].round(5).to_string(index=False),flush=True);print(pd.DataFrame(issues).to_string(index=False),flush=True)

