from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_etf_true_5m_20270102'
D=pd.read_csv(O/'daily_local.csv',dtype={'pos':str,'target':str}).fillna({'pos':'','target':''});B=pd.read_csv(O/'orders_local.csv',dtype={'code':str});A=pd.read_csv(O/'actions_audit.csv',dtype={'code':str,'pay':str});K=['capital','h','offset','pressure','quality','policy'];ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf_marks','exec'),ns);prices={c:{str(d.date()):float(v) for d,v in ns['F'][c].close.items()} for c in ['510050','510300','510500']}
og={k:{d:list(q.itertuples()) for d,q in W.groupby('date',sort=False)} for k,W in B.groupby(K,sort=False)};ag={k:{d:list(q.itertuples()) for d,q in W.groupby('date',sort=False)} for k,W in A.groupby(K,sort=False)};rows=[];fills=0
for k,W in D.groupby(K,sort=False):
 cash=float(k[0]);qty=0;pos='';due={};maxerr=0.;n=0;last=float(k[0]);acts=0
 for z in W.itertuples():
  for a in ag.get(k,{}).get(z.date,[]):
   assert a.code==pos and a.old_qty==qty;qty=int(a.new_qty);acts+=1
   if a.dividend:due[a.pay]=due.get(a.pay,0.)+a.dividend
  for x in list(due):
   if x<=z.date:cash+=due.pop(x)
  opening=qty;oldpos=pos;lastsell=-1
  for a in og.get(k,{}).get(z.date,[]):
   n+=1;assert a.qty>0 and a.qty<=a.capacity
   if a.side<0:
    assert a.code==oldpos==pos and a.qty<=opening;opening-=a.qty;lastsell=a.minute;qty-=a.qty;cash+=a.qty*a.price-a.fee
    if qty==0:pos=''
   else:
    assert a.minute>lastsell and (not pos or a.code==pos) and a.qty%100==0;qty+=a.qty;pos=a.code;cash-=a.qty*a.price+a.fee
   assert cash>=-1e-6 and qty>=0;maxerr=max(maxerr,abs(cash-a.cash_after))
  nav=cash+sum(due.values())+(qty*prices[pos][z.date] if pos else 0);err=max(abs(cash-z.cash),abs(qty-z.qty),abs(sum(due.values())-z.due),abs(nav-z.nav),abs(nav/last-1-z.ret)*1e4);maxerr=max(maxerr,err);assert pos==z.pos and err<1e-5,(k,z.date,err,pos,z.pos);last=nav
 fills+=n;rows.append(dict(zip(K,k),days=len(W),orders=n,actions=acts,max_error=maxerr,final_nav=last))
assert fills==len(B);Q=pd.DataFrame(rows);Q.to_csv(O/'independent_ledger_audit.csv',index=False);(O/'ledger_audit_result.json').write_text(json.dumps(dict(accounts=len(Q),daily_rows=len(D),fills=fills,actions=len(A),max_error=float(Q.max_error.max()),orders_sha=hashlib.sha256((O/'orders_local.csv').read_bytes()).hexdigest()),indent=2));print(Q[['days','orders','actions','max_error']].agg(['sum','max']).to_string(),flush=True)


