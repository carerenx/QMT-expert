from pathlib import Path
import json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_constituent_etf_true_5m_20270102';O.mkdir(exist_ok=True);P=R/'dot_etf_size_rotation_true_5m_execution_20270102/study.py'
s=P.read_text(encoding='utf8').replace("O=R/'dot_etf_size_rotation_true_5m_execution_20270102'","O=R/'dot_actual_constituent_etf_true_5m_20270102'")
old="states=pd.read_csv(B/'states.csv');d=pd.DatetimeIndex(pd.to_datetime(states.date));D=states.date.tolist();state=states.state.tolist();assert len(D)==1697;start=next(i for i,z in enumerate(state) if z!='warmup' and i>=65)"
new="""bs=pd.read_csv(B/'states.csv');d=pd.DatetimeIndex(pd.to_datetime(bs.date));D=bs.date.tolist();state=D;assert len(D)==1697;start=65
S0=pd.read_csv(R/'dot_actual_constituent_breadth_etf_state_20270102/state_daily.csv',dtype=str).set_index('date');G=pd.read_csv(R/'dot_actual_constituent_freshness_gate_20270102/freshness_daily.csv');G=G[G.lag==0].set_index('date');Z=S0.to_dict('index');valid_date=G.fresh_all.to_dict()
"""
assert s.count(old)==1;s=s.replace(old,new)
a=s.index('def choose(s,policy):');b=s.index('def validbar(',a)
s=s[:a]+"""def choose(s,policy):
 if policy=='passive300':return '510300'
 if s not in Z or not valid_date.get(s,False):return ''
 x=Z[s]
 if policy=='same300':return '510300' if x['breadth']!='cash' else ''
 k={'breadth':'breadth','repair':'repair','relative':'relative','price':'momentum','repair300':'repair','relative300':'relative'}[policy];val=x[k]
 if val=='cash':return ''
 return '510300' if policy in ['repair300','relative300'] else val
"""+s[b:]
s=s.replace("[(5,0),(5,2),(10,0),(10,5)]","[(5,0),(5,5),(5,-1),(12,0),(12,9),(12,-1),(20,0),(20,13),(20,-1)]").replace("['regular','strict']","['regular']").replace("['rotation','same300','reverse','passive300','passive500']","['breadth','repair','relative','price','same300','repair300','relative300','passive300']")
s=s.replace('begin=len(orders)','begin=len(orders);planned_exit=-1;next_entry=-1;previous_state=None')
old="if j>=start+1+offset and (j-start-1-offset)%h==0:target=choose(s0,pol)"
new="""if pol=='passive300':target='510300'
      elif offset==-1:
       nowstate=Z[s0]['state'] if s0 in Z and valid_date.get(s0,False) else 'unknown'
       fresh=previous_state is not None and nowstate!=previous_state;previous_state=nowstate
       if j==planned_exit:target=''
       if fresh and nowstate!='unknown' and j>=next_entry:
        target=choose(s0,pol);planned_exit=j+h;next_entry=j+h+6
      elif j>=start+1+offset:
       cycle=(j-start-1-offset)%(h+6)
       if cycle==0:target=choose(s0,pol)
       elif cycle==h:target=''
"""
assert s.count(old)==1;s=s.replace(old,new.rstrip())
a=s.index('out=[]\nfor key,Z in D0.groupby');s=s[:a]+"""out=[]
for key,V0 in D0.groupby(['capital','h','offset','pressure','quality']):
 Q=V0.pivot(index='date',columns='policy',values='ret');assert Q.notna().all().all()
 for pe,V in [('all',Q),('early',Q[Q.index<'2024-01-01']),('recent',Q[(Q.index>='2024-01-01')&(Q.index<='2026-08-06')]),('late',Q[Q.index>'2026-08-06'])]:
  monthly=np.log1p(V).groupby(V.index.str[:7]).sum()
  for arm,base in [('breadth','same300'),('repair','repair300'),('relative','relative300'),('breadth','price'),('repair','price'),('relative','price')]:
   z=(monthly[arm]-monthly[base]).to_numpy();n0=len(z)
   if n0<4:continue
   b=3;rng=np.random.default_rng(20270102);ix=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=z[ix].sum(1);out.append(dict(capital=key[0],h=key[1],offset=key[2],pressure=key[3],quality=key[4],policy=arm,base=base,period=pe,months=n0,total=z.sum(),trim3=np.sort(z)[:-3].sum(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
pd.DataFrame(out).to_csv(O/'paired_month.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=len(rows),daily_rows=len(D0),orders=len(orders),actions=len(actions_audit),quality=pd.DataFrame(qa).groupby('source')[['regular','strict']].sum().to_dict('index')),indent=2));print(S[(S.period=='all')&(S.capital==50000)&(S.pressure=='pressure')&(S.policy.isin(['breadth','repair','relative','price','same300']))][['h','offset','policy','annual','dd','mean_cash','orders']].round(5).to_string(index=False),flush=True)
"""
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'constituent_true_5m','exec'),globals())
(O/'protocol.json').write_text(json.dumps(dict(scope='actual3 ETF 2020-26 true aggregated old1m and new actual5m bars, actual independent daily marks, real ETF corporate actions, integer 100-share orders, T+1, 1% volume stress, commissions and pessimistic fill. Strict historical constituent freshness report259, prior close state; fixed 5/12/20 hold with six-session cash separation and two offsets, plus fresh transition lock; compare breadth-confirmed, repair, relative and price all strict gate, ETF300 exactly same exposure, passive benchmark. No new target when membership stale; sell at fixed exit. All clocks, capital 3/5w and costs normal/pressure. No parameter optimization. Not live execution.',source_sha=hashlib.sha256((R/'dot_etf_size_rotation_true_5m_execution_20270102/study.py').read_bytes()).hexdigest()),indent=2))


