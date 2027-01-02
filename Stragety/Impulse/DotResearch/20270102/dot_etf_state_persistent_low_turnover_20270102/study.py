from pathlib import Path
import json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_state_persistent_low_turnover_20270102';O.mkdir(exist_ok=True);P=R/'dot_etf_size_rotation_true_5m_execution_20270102/study.py'
s=P.read_text(encoding='utf8').replace("O=R/'dot_etf_size_rotation_true_5m_execution_20270102'","O=R/'dot_etf_state_persistent_low_turnover_20270102'")
old="[(5,0),(5,2),(10,0),(10,5)]";assert s.count(old)==1;s=s.replace(old,"[(20,0),(20,10),(40,0),(40,20),(20,3),(20,5)]")
old="begin=len(orders)";assert s.count(old)==1;s=s.replace(old,"begin=len(orders);last_target_change=-10**6")
old="if j>=start+1+offset and (j-start-1-offset)%h==0:target=choose(s0,pol)";assert s.count(old)==1
s=s.replace(old,"""if h==20 and offset in [3,5]:
       if j>=start+1+offset:
        desired=[choose(state[k],pol) for k in range(j-offset,j)]
        if len(set(desired))==1 and desired[0]!=target and j-last_target_change>=20:
         target=desired[0];last_target_change=j
      elif j>=start+1+offset and (j-start-1-offset)%h==0:target=choose(s0,pol)""")
# Fixed 20/40 schedule and 3/5 consecutive-day same target confirmation, min20 since previous target change.
# No early data adjustment or chosen profitable clock, compare all fixed profiles.
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'frozen_low_turnover_etf_state','exec'),globals())
(O/'protocol.json').write_text(json.dumps(dict(scope='longer fixed 20/40 trading day rebalances with both offsets, plus state persistence (h=20 offset=3 or5 denotes 3/5 successive prior known close decisions agreeing on same target; at least20 sessions since previous target change). Same broad/repair/acute midcap, narrow large, range 300, bear cash; same controls, actual 5m execution/source guards/fees/normal/pressure as report230. Following failure due switching friction, preregistered six distinct lower-turnover clocks; no choice of outcome best.',source_sha=hashlib.sha256((R/'dot_etf_size_rotation_true_5m_execution_20270102/study.py').read_bytes()).hexdigest(),note='actual new 99-day independent time still limited and already inspected in predecessor; new lower turnover mechanism chosen without seeing its results.'),indent=2))

