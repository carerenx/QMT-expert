from pathlib import Path
import hashlib,json
import pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_prequential_jump_activation_20270102';O.mkdir(exist_ok=True);P=R/'dot_jump_margin_prequential_guard_20270102'
U=pd.read_csv(P/'prequential.csv');a=U[(U.min_prior==8)&U.skip].date.min();assert a=='2025-09-01'
s=(R/'dot_native_fixed_threshold_neighborhood_20270102/generated.py').read_text(encoding='utf8').replace("O=R/'dot_native_fixed_threshold_neighborhood_20270102'","O=R/'dot_native_prequential_jump_activation_20270102'")
j=s.index('def thresholds(day):');k=s.index('orig=rc.observe;',j)
s=s[:j]+f"""def thresholds(day):
 return -.04,(.026 if day>='{a}' else .025)
"""+s[k:]
j=s.index("for capital,profile in [");k=s.index(']:',j)+2
s=s[:j]+"for capital,profile in [(20000,'prequential'),(30000,'prequential'),(50000,'prequential')]:"+s[k:]
s=s.replace("planned=8,completed=8-len(issues)","planned=3,completed=3-len(issues)")
(O/'protocol.json').write_text(json.dumps(dict(scope='actual native 3 capital continuous simulation: prior-only eight mature edge dates rule from report212 first admits stricter threshold on 2025-09-01; use original threshold 2.5% before and 2.6% thereafter; keep dip and execution, original calendar. The entire candidate and evidence rule selected retrospectively; chronology avoids retroactive use, but not true prospective evidence. Compare exact original and constant stricter separately. No production changes.',activation=a,source_sha=hashlib.sha256((P/'prequential.csv').read_bytes()).hexdigest()),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'prequential_activation_historical','exec'),globals())

