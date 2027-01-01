from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
from dataclasses import dataclass
import pandas as pd,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_cash_reconciliation_20270102';O.mkdir(exist_ok=True);SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(SRC))
from order_guard import start
from session_guard import open_next,schedule
from observation_core import VERSION
D=lambda v:Decimal(str(v))
def cent(v):return D(v).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
@dataclass(frozen=True)
class Loan:
 id:str
 day:str
 due:str
 principal:Decimal
 fee:Decimal
 interest:Decimal
class Ledger:
 # Research-only shadow ledger. Never accepts an unverified cash difference.
 def __init__(self):self.pending={};self.completed={};self.extra=D(0);self.booked={}
 def book(self,loan,actual_after,equity_cash):
  if loan.id in self.booked:
   if self.booked[loan.id]!=loan:raise ValueError('duplicate booking conflict')
   return False
  if self.pending or loan.principal<=0 or loan.principal%1000!=0 or loan.fee<0 or loan.interest<=loan.fee or loan.due<=loan.day:raise ValueError('invalid or already pending')
  if abs(D(actual_after)-(D(equity_cash)+self.extra-loan.fee-loan.principal))>D('.00001'):raise ValueError('booking cash mismatch')
  self.extra-=loan.fee;self.pending[loan.id]=loan;self.booked[loan.id]=loan;return True
 def mature(self,id,day,received,actual_after,equity_cash):
  if id in self.completed:
   if self.completed[id]!=(day,D(received)):raise ValueError('duplicate settlement conflict')
   return False
  if id not in self.pending:raise ValueError('unknown receipt')
  q=self.pending[id]
  if day<q.due or D(received)!=q.principal+q.interest:raise ValueError('maturity/amount mismatch')
  if abs(D(actual_after)-(D(equity_cash)+self.extra+q.interest))>D('.00001'):raise ValueError('settlement cash mismatch')
  self.extra+=q.interest;del self.pending[id];self.completed[id]=(day,D(received));return True
 def equity_view(self,actual,equity_expected):
  expected=D(equity_expected)+self.extra-sum((q.principal for q in self.pending.values()),D(0))
  if abs(D(actual)-expected)>D('.00001'):raise ValueError('unexpected broker cash')
  if self.pending:raise ValueError('repo principal unavailable; no virtual equity cash')
  if D(actual)<D(equity_expected):raise ValueError('insufficient verified actual funds')
  return float(D(equity_expected))
# Native unchanged verifier responds to unknown cash changes. Synthetic known positions empty (no broker connection).
uni=['510300','600000','600001','600002','600003','600004'];cal=['2026-12-29','2026-12-30','2026-12-31'];cfg=schedule(cal,uni)
def native(cash):
 prior=start(cal[0],50000,{},[]);prior.update(sealed=True,claims={});sig=dict(version=VERSION,codes=uni,date=cal[1],targets=[],mode='cash',remaining=0)
 return open_next(prior,cfg,sig,dict(day=cal[1],cash=cash,positions={},sellable={},open_keys=[]),{})
tests=[]
def check(name,fn,ok=True):
 try:fn();actual=True;error=''
 except Exception as e:actual=False;error=str(e)
 assert actual==ok,(name,error);tests.append(dict(test=name,passed=True,accepted=actual,error=error))
check('native exact unchanged cash',lambda:native(50000));check('native unregistered interest rejects',lambda:native(50001),False);check('native locked principal rejects',lambda:native(1000),False)
L=Ledger();q=Loan('L1',cal[0],cal[1],D(49000),D('.49'),D('6.04'));check('verified book',lambda:L.book(q,D('999.51'),50000));check('idempotent duplicate book',lambda:L.book(q,D('999.51'),50000));check('changed duplicate book',lambda:L.book(Loan('L1',cal[0],cal[1],D(48000),D('.49'),D('6.04')),D('1999.51'),50000),False)
check('unknown receipt',lambda:L.mature('X',cal[1],D('49006.04'),D('50005.55'),50000),False);check('early receipt',lambda:L.mature('L1',cal[0],D('49006.04'),D('50005.55'),50000),False);check('partial receipt',lambda:L.mature('L1',cal[1],D('49006'),D('50005.51'),50000),False)
check('unavailable repo not passed as cash',lambda:L.equity_view(D('999.51'),50000),False);check('unexpected cash even on pending',lambda:L.equity_view(D('999.52'),50000),False)
check('verified exact maturity receipt',lambda:L.mature('L1',cal[1],D('49006.04'),D('50005.55'),50000));check('idempotent maturity',lambda:L.mature('L1',cal[1],D('49006.04'),D('50005.55'),50000));check('changed maturity duplicate',lambda:L.mature('L1',cal[1],D('49006.05'),D('50005.56'),50000),False)
check('isolated authorized interest normalized',lambda:native(L.equity_view(D('50005.55'),50000)));check('unknown one cent never ignored',lambda:L.equity_view(D('50005.56'),50000),False)
pd.DataFrame(tests).to_csv(O/'fixture_results.csv',index=False)
# Actual historical schedule from fee guard. Replay accounting while keeping original equity positions/orders exactly unchanged.
A=pd.read_csv(R/'dot_repo_cash_fee_guard_20270102'/'selected_curves.csv',parse_dates=['date']);A=A[(A.gate=='safe2_multi_day')&(A.fee==1e-5)&(A.minfee==0)];Q=pd.read_csv(R/'dot_pulse_capital_replay_20270102'/'50000'/'daily.csv',parse_dates=['day']).set_index('day')
summary=[];rows=[]
for delay,W in A.groupby('delay'):
 W=W.sort_values('date').set_index('date');assert W.index.equals(Q.index);L=Ledger();planned={};approved=blocked=booked=0
 for i,(day,z) in enumerate(W.iterrows()):
  ds=str(day.date());E=D(Q.cash.iloc[i-1] if i>0 else 50000)
  # Use original previous closing cash as fixture for pre-equity cash, independently of corporate payments.
  if i in planned:
   t,q=planned[i];L.mature(q.id,ds,q.principal+q.interest,E+L.extra+q.interest,E)
  actual=E+L.extra-sum((r.principal for r in L.pending.values()),D(0))
  try:virtual=L.equity_view(actual,E);assert abs(virtual-float(E))<=1e-5;approved+=1;status='approved'
  except ValueError as e:blocked+=1;status=str(e)
  # Do not claim original orders feasible on blocked dates; use historical close as diagnostic only.
  E2=D(Q.cash.iloc[i]);a=D(z.principal)
  if a>0:
   fee=cent(a*D('0.00001'));interest=cent(D(z.net)+a*D('0.00001'));due=str(W.index[i+int(delay)].date());contract=str(W.index[i+1].date());q=Loan(f'{ds}-{delay}',ds,contract,a,fee,interest)
   if L.pending:raise AssertionError('overlap not allowed by this isolated fixture')
   L.book(q,E2+L.extra-fee-a,E2);planned[i+int(delay)]=(i,q);booked+=1
  rows.append(dict(delay=int(delay),date=ds,status=status,principal=float(a),extra=float(L.extra),pending=len(L.pending),actual_pre_equity=float(actual),virtual_expected=float(E)))
 assert not L.pending
 summary.append(dict(delay=int(delay),days=len(W),approved=approved,reconciliation_blocked=blocked,booked=booked,verified_net=float(L.extra)))
pd.DataFrame(rows).to_csv(O/'historical_reconciliation.csv',index=False);pd.DataFrame(summary).to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(fixtures=len(tests),native_sources={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in ['session_guard.py','order_guard.py','order_journal.py']},research_only=True),indent=2));print(pd.DataFrame(summary).to_string(index=False),flush=True)

