from pathlib import Path
import hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_fixed_threshold_neighborhood_20270102';O.mkdir(exist_ok=True)
p=R/'dot_native_adaptive_trigger_20270102/study.py';s=p.read_text(encoding='utf-8-sig').replace("O=R/'dot_native_adaptive_trigger_20270102'","O=R/'dot_native_fixed_threshold_neighborhood_20270102'")
a=s.index("T=pd.read_csv(O/'thresholds.csv')");b=s.index("orig=rc.observe;",a)
s=s[:a]+"""import listing_core as lc
lc.LISTINGS[('000625','2021-07-01')]=(4,'2021-07-01')
profile='both_strict'
def thresholds(day):
 return {'both_strict':(-.041,.026),'both_loose':(-.039,.024),'dip_strict':(-.041,.025),'dip_loose':(-.039,.025),'jump_strict':(-.04,.026),'jump_loose':(-.04,.024)}[profile]
"""+s[b:]
old="[(50000,'quantile_both'),(50000,'vol_both'),(50000,'quantile_dip'),(50000,'quantile_jump'),(30000,'quantile_both'),(30000,'vol_both')]";assert s.count(old)==1
s=s.replace(old,"[(50000,'both_strict'),(50000,'both_loose'),(50000,'dip_strict'),(50000,'dip_loose'),(50000,'jump_strict'),(50000,'jump_loose'),(30000,'both_strict'),(30000,'both_loose')]")
s=s.replace("planned=6,completed=6-len(issues)","planned=8,completed=8-len(issues)").replace("isolated_adaptive_observation","isolated_threshold_neighborhood")
(O/'protocol.json').write_text(json.dumps(dict(purpose='fixed local threshold neighborhood ±0.1 percentage point around original 10d -4% acute decline and 3d +2.5% acute rise. Not optimization, no selection of best; sensitivity to threshold placement and event-clock discontinuities.',profiles='both strict/loose at 3w and 5w, dip only strict/loose and jump only strict/loose at 5w; same real source native selection/execution and hold mechanics. Document blocked issuer events. 000625 listing previously verified.',evaluation='historical annual, max daily drawdown, new/removed trigger clocks, early/recent, exact account and holdings; follow-up minute risk if materially different.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');(O/'source.json').write_text(hashlib.sha256(p.read_bytes()).hexdigest());exec(compile(s,'frozen_threshold_sensitivity','exec'),globals())

