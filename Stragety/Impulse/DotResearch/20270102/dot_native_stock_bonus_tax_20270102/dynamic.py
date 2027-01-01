from pathlib import Path
import sys,json,hashlib,tempfile,types,inspect,textwrap
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_stock_bonus_tax_20270102';SRC=R.parent.parent/'Stragety'/'Impulse';BASE=R/'dot_pulse_capital_replay_20270102';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
try:import numba
except ModuleNotFoundError:
 mod=types.ModuleType('numba')
 def njit(*a,**k):
  if len(a)==1 and callable(a[0]):return a[0]
  return lambda f:f
 mod.njit=njit;sys.modules['numba']=mod
import pyarrow as pa
u=pa.unregister_extension_type
def compat(name):
 try:return u(name)
 except pa.ArrowKeyError:
  if name!='arrow.py_extension_type':raise
pa.unregister_extension_type=compat
from omission_core import load
import paired_replay_core as pr
proof=pd.read_csv(O/'issuer_evidence.csv',dtype={'code':str,'date':str,'payment':str}).set_index(['code','date']);assert len(proof)==7
M=load('original',O).market;ix=M.codes.index('600570');i=M.days.get_loc('2022-08-18');assert abs(M.div[i,ix]-.08)<1e-10 and M.split[i,ix]==1.3
M.div=M.div.copy();M.div[i,ix]-=.06;assert abs(M.div[i,ix]-.02)<1e-10
policy='bonus_tax_original_delay';paylog=[]
def pay_date(c,day,m,i):
 if policy=='bonus_tax_original_delay':return str(m.days[i+5].date())
 assert (c,day) in proof.index,('unexpected_unverified_cash_dividend',c,day)
 a=proof.loc[(c,day)];date=pd.Timestamp(a.payment);j=m.days.get_loc(date)+1;assert j<len(m.days);pay=str(m.days[j].date());assert pay>=day;paylog.append(dict(capital=capital,policy=policy,code=c,ex_date=day,issuer_payment=a.payment,conservative_available=pay));return pay
source=SRC/'paired_replay_core.py';sha=hashlib.sha256(source.read_bytes()).hexdigest();f=textwrap.dedent(inspect.getsource(pr.simulate));old='pay = str(m.days[i+5].date()) if net else day';assert f.count(old)==1;f=f.replace(old,'pay = pay_date(c,day,m,i) if net else day');ns=pr.__dict__.copy();ns['pay_date']=pay_date;exec(compile(f,'isolated_issuer_net_payment','exec'),ns);simulate=ns['simulate'];rows=[];issues=[]
for capital in [20000,30000,50000]:
 for policy in ['bonus_tax_original_delay','issuer_next_session']:
  out=O/f'{capital}_{policy}';out.mkdir(exist_ok=True)
  try:
   with tempfile.TemporaryDirectory(dir=out) as tmp:
    p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());F=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
  except (ValueError,AssertionError,KeyError) as ex:
   issues.append(dict(capital=capital,policy=policy,error=str(ex)));print('blocked',issues[-1],flush=True);continue
  for k,v in F.items():v.to_csv(out/(k+'.csv'),index=False)
  Q=F['daily'];N=F['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
  v=np.r_[capital,Q.nav];b=np.r_[capital,old.nav];a0=pd.read_csv(BASE/str(capital)/'fills.csv',dtype={'code':str});a1=F['fills'].copy();a1['date']=a1.date.astype(str);k=['date','code','start','minute','qty','price','fee'];s0=a0[k].round(8);s1=a1[k].round(8);different=0 if s0.equals(s1) else len(set(map(tuple,s0.to_numpy()))^set(map(tuple,s1.to_numpy())))
  rows.append(dict(capital=capital,policy=policy,days=len(Q),annual=v[-1]**(252/len(Q)) / capital**(252/len(Q))-1,base_annual=(b[-1]/capital)**(252/len(Q))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),end_nav=v[-1],base_end=b[-1],delta=v[-1]-b[-1],changed_fill_records=different,min_cash=Q.cash.min(),missing=int(Q.missing.sum())))
  pd.DataFrame(rows).to_csv(O/'dynamic_summary.csv',index=False);pd.DataFrame(paylog).to_csv(O/'payment_audit.csv',index=False);print(capital,policy,'final',v[-1],'diff',v[-1]-b[-1],'changed',different,flush=True)
assert hashlib.sha256(source.read_bytes()).hexdigest()==sha;(O/'dynamic_issues.json').write_text(json.dumps(issues,indent=2));(O/'result.json').write_text(json.dumps(dict(planned=6,complete=len(rows),source_sha=sha,method='one 600570 nominal bonus share tax deduction, actual issuer net payment+1 trading day alternative, same original order/target engine, no production edits'),indent=2));print(pd.DataFrame(rows).round(6).to_string(index=False),flush=True)

