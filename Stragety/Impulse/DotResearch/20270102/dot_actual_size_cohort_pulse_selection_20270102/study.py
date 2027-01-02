from pathlib import Path
import time,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_pulse_selection_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_size_cohort_breadth_20270102';src=R/'dot_actual_constituent_pulse_stock_selection_20270102/study.py'
while not (P/'result.json').exists():time.sleep(30)
s=src.read_text(encoding='utf8').replace("O=R/'dot_actual_constituent_pulse_stock_selection_20270102'","O=R/'dot_actual_size_cohort_pulse_selection_20270102'").replace("P=R/'dot_actual_index_constituent_audit_20270102'","P=R/'dot_actual_size_cohort_breadth_20270102'").replace("membership_safe.npz","cohorts_safe_v2.npz").replace("P/'breadth.csv'","P/'cohort_breadth.csv'").replace("columns='index'","columns='cohort'").replace("'hs300'","'large'").replace("'zz500'","'mid'").replace("M['membership'][j-1,:,1]","M['membership'][j-1,:,0]").replace("M['membership'][j-1,:,2]","M['membership'][j-1,:,1]").replace('b5_300','b5_large').replace('b5_500','b5_mid').replace('b20_300','b20_large').replace('b20_500','b20_mid')
s=s.replace("historical fixed native105 stock pool with actual prior-month HS300/ZZ500 members","historical fixed native105 stock pool with transparent actual prior-month estimated-cap large300/mid-up-to500 cohorts, NOT official index membership").replace("Prior index membership monthly known.","Prior cohort membership monthly known, no external stale constituent archive.").replace("choose higher prior20 constituent breadth","choose higher prior20 cohort breadth")
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'actual_size_cohort_pulse','exec'),globals())



