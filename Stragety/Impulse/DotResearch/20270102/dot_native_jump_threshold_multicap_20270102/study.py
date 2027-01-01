from pathlib import Path
import hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_jump_threshold_multicap_20270102';O.mkdir(exist_ok=True)
p=R/'dot_native_fixed_threshold_neighborhood_20270102/generated.py';s=p.read_text(encoding='utf8').replace("O=R/'dot_native_fixed_threshold_neighborhood_20270102'","O=R/'dot_native_jump_threshold_multicap_20270102'")
old="[(50000,'both_strict'),(50000,'both_loose'),(50000,'dip_strict'),(50000,'dip_loose'),(50000,'jump_strict'),(50000,'jump_loose'),(30000,'both_strict'),(30000,'both_loose')]";assert s.count(old)==1
s=s.replace(old,"[(30000,'jump_strict'),(30000,'jump_loose'),(20000,'jump_strict'),(20000,'jump_loose')]").replace("planned=8,completed=8-len(issues)","planned=4,completed=4-len(issues)")
(O/'protocol.json').write_text(json.dumps(dict(purpose='Exploratory follow-up selected AFTER seeing 5w +0.1pp jump threshold historical outcome, not new-time preregistration. Compare both directions 2.4%/2.6% at smaller capitals 2w/3w, dip unchanged -4%. Native actual minute; no production changes; evaluate all profiles without claiming independent date evidence.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');(O/'source.json').write_text(hashlib.sha256(p.read_bytes()).hexdigest());exec(compile(s,'jump_threshold_multicap','exec'),globals())

