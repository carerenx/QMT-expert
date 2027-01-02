from pathlib import Path
import json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_etf_true_5m_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_constituent_etf_true_5m_20270102/generated.py'
s=P.read_text(encoding='utf8').replace("O=R/'dot_actual_constituent_etf_true_5m_20270102'","O=R/'dot_actual_size_cohort_etf_true_5m_20270102'")
a=s.index("S0=pd.read_csv(R/");b=s.index('\ngrid=',a)
s=s[:a]+"""S0=pd.read_csv(R/'dot_actual_size_cohort_divergence_etf_20270102/states.csv',dtype=str).set_index('date');Z=S0.to_dict('index');valid_date={x:True for x in Z};rr=np.array([F[c].reindex(d).adj.pct_change(20).to_numpy() for c in ['510300','510500']]).T;price_rank={day:int(np.argmax(rr[j])) for j,day in enumerate(D)}
"""+s[b:]
a=s.index('def choose(s,policy):');b=s.index('def validbar(',a)
s=s[:a]+"""def choose(s,policy):
 if policy=='passive300':return '510300'
 if s not in Z:return ''
 x=Z[s];a=int(x['raw_divergence']);b=int(x['selected']);p=int(x['price'])
 if policy=='divergence300':v=0 if a>=0 else -1
 elif policy=='repair300':v=0 if b>=0 else -1
 elif policy=='same_active_price':v=price_rank[s] if b>=0 else -1
 elif policy=='divergence':v=a
 elif policy=='repair':v=b
 elif policy=='price':v=p
 else:raise ValueError(policy)
 # Both-cohorts-broad is allocated to liquid main index 300 rather than split 2 positions at small capital.
 return '' if v<0 else '510500' if v==1 else '510300'
"""+s[b:]
s=s.replace("['breadth','repair','relative','price','same300','repair300','relative300','passive300']","['divergence','repair','price','divergence300','repair300','same_active_price','passive300']")
s=s.replace("[('breadth','same300'),('repair','repair300'),('relative','relative300'),('breadth','price'),('repair','price'),('relative','price')]","[('divergence','divergence300'),('repair','repair300'),('repair','same_active_price'),('repair','price'),('divergence','price')]")
s=s.replace("['breadth','repair','relative','price','same300']","['divergence','repair','price','repair300','same_active_price']")
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'size_cohort_true5m','exec'),globals())
(O/'protocol.json').write_text(json.dumps(dict(scope='transparent actual size cohorts, not exact index members; prior close market-state size participation divergence and repair, verified daily source. Same actual 5m ETF execution and 12/20/5 clocks as report260, integer 100-share, actual T+1, conservative fees/volume, fixed exit and cash separation, two capitals and two costs. Both cohorts broad single ETF300 at small capital rather than dual position; alternative predetermined for integer implementation. Compare divergence/repair to ETF300 same active timing and price leader same active. No stale external membership required. No parameter tune, actual late99 and historic cross-clock.',source_sha=hashlib.sha256((R/'dot_actual_constituent_etf_true_5m_20270102/generated.py').read_bytes()).hexdigest()),indent=2))

