from pathlib import Path
import json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_afternoon_adaptive_state_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_afternoon_intraday_market_state_20270102/study.py'
s=P.read_text(encoding='utf8').replace("O=R/'dot_actual_afternoon_intraday_market_state_20270102'","O=R/'dot_actual_afternoon_adaptive_state_20270102'")
old="rows=[];states=[];prior={};lock={};picks=[]";assert s.count(old)==1
s=s.replace(old,"""m0=pd.Series(rel10[:,0]-1).shift(1).rolling(252,min_periods=126);a0=pd.Series(intra[:,0]).shift(1).rolling(252,min_periods=126);mlo=m0.quantile(.2).to_numpy();mhi=m0.quantile(.8).to_numpy();alo=a0.quantile(.2).to_numpy();ahi=a0.quantile(.8).to_numpy()
rows=[];states=[];prior={};lock={};picks=[]""")
s=s.replace("if not quote[j,0]:continue","if not quote[j,0] or not np.isfinite([mlo[j],mhi[j],alo[j],ahi[j]]).all():continue")
a=s.index("  sta='repair' if etf10");b=s.index("\n  fresh=",a)
s=s[:a]+"""  sta='repair' if etf10<=mlo[j] and after>=max(0.,ahi[j]) and b14-b10>=.20 and b14>=.5 else 'breakout' if etf10>mlo[j] and after>=max(0.,ahi[j]) and b14>=.60 else 'fade' if etf10>=mhi[j] and after<=min(0.,alo[j]) and b10-b14>=.20 and b14<=.5 else 'persistent_down' if etf10<=mlo[j] and after<=0 and b14<=.35 else 'none'"""+s[b:]
s=s.replace("A0.all(1)","A0.all(axis=1)")
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'adaptive_afternoon_state','exec'),globals())
(O/'protocol.json').write_text(json.dumps(dict(scope='same actual 14:00 state strategy, order guard, same stock and ETF candidate rank and h1/3/5 actual 14:10 price proxy as prior report. Fixed prior252-session empirical 20/80 quantile thresholds, min126 fully known dates; never on forward return. Repair = morning among lower20%, afternoon upper20%, breadth improves>=20pp to >=50%; breakout = no lower20% morning, upper20% afternoon, b14>=60%; fade symmetric, persistent down morning lower20% with afternoon nonpositive and breadth<=35%. Pair same dates and groups, no parameters tuned. This is a new hypothesis after sparse fixed magnitude repair; no implication out-of-time if same source used. Late99 separate.',source_sha=hashlib.sha256((R/'dot_actual_afternoon_intraday_market_state_20270102/study.py').read_bytes()).hexdigest()),indent=2))

