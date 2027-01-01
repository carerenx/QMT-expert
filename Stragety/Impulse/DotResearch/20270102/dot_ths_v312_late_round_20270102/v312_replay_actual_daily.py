from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,types,zipfile,shutil
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_v312_late_round_20270102';SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));sys.path.insert(0,str(SRC))
try:import numba
except ModuleNotFoundError:
 mod=types.ModuleType('numba')
 def njit(*a,**k):
  if len(a)==1 and callable(a[0]) and not k:return a[0]
  return lambda f:f
 mod.njit=njit;sys.modules['numba']=mod
import pyarrow as pa
unreg=pa.unregister_extension_type
def compat(name):
 try:return unreg(name)
 except pa.ArrowKeyError:
  if name!='arrow.py_extension_type':raise
pa.unregister_extension_type=compat
from check_round312 import Round
from bundle_round312 import filename,tag
from check_bundle311 import command
M0=np.load(O/'material.npz');d=pd.DatetimeIndex(pd.to_datetime(M0['dates']));C=list(map(str,M0['codes']));m=types.SimpleNamespace(codes=C,days=d,close=M0['close'],reference=M0['reference'],amount=pd.DataFrame(M0['amount']),bars=M0['bars'],div=np.zeros(M0['close'].shape),split=np.ones(M0['close'].shape),sell_tax=np.full(len(d),.0005),pool='original')
tape=m.bars[:,:,0,:].copy();start=d.get_loc(pd.Timestamp('2026-11-16'));assert M0['observed'][start:].all() and M0['observed'][start-11:start,0].all()
signal=json.loads((O/'pretrade_signal.json').read_text());assert not signal['potential_actions']
source_sha={'30000':'7a4aa488f721674a0d11f475774094ff24d896a76bc543cd4044c5c80856ca87','50000':'138416dcc26b81396f80cadb8237abcc49a783694274ace124e859cdc7c5220c'}
summary=[];daily=[]
for capital in [30000,50000]:
 cents=capital*100;z=R/'v312'/(filename(cents)+'_PAPER.zip');assert hashlib.sha256(z.read_bytes()).hexdigest()==source_sha[str(capital)]
 root=O/f'bundle_actual_daily_{capital}';root.mkdir(exist_ok=False)
 with zipfile.ZipFile(z) as f:
  names=[filename(cents)+'.py',filename(cents)+'.md','Review312.pyz'];assert f.namelist()==names+['SHA256.txt'] and f.testzip() is None
  assert f.read('SHA256.txt')==''.join(hashlib.sha256(f.read(n)).hexdigest()+'  '+n+'\n' for n in names).encode()
  for n in names:(root/n).write_bytes(f.read(n))
 home=O/f'paper_actual_daily_{capital}';home.mkdir(exist_ok=False);desk=Round((m,tape),home,root,cents);assert desk.q.MODE=='PAPER'
 # Fixture daily high/low must be supplied by genuine daily source, not inferred from missing older minute bars.
 ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'actual_etf_daily','exec'),ns);F=ns['F']['510300'];desk.daily_frames['510300']['high']=F.high.reindex(d).to_numpy();desk.daily_frames['510300']['low']=F.low.reindex(d).to_numpy();assert np.isfinite(desk.daily_frames['510300'][['high','low']]).all().all()

 first=None;settled=False;fees=0.;orders=0;fills=0
 for i in range(start,len(d)):
  s=desk.session(i);assert s['run']=='PAPER' and s['day']==d[i].strftime('%Y%m%d') and s['capital']==capital and not s['halt']
  c=s['clock'];a=list(s['orders'].values());fees+=sum(x['fees'] for x in a);orders+=len(a);fills+=sum(len(x['deals']) for x in a)
  if c['qualified'] and not first:
   first=s['day'];assert first=='20261119' and s['targets']==signal['ranked_targets'] and s['mode']=='dip'
  if s['phase']=='wait':assert not s['positions'] and not a and s['cash']==capital
  nav=s['cash']+sum(s['due'].values())+sum(n*m.close[i,C.index(c0)] for c0,n in s['positions'].items())
  daily.append(dict(capital=capital,day=s['day'],phase=s['phase'],mode=s['mode'],left=s['left'],potential=c['potential'],qualified=c['qualified'],cash=s['cash'],position_count=len(s['positions']),due=sum(s['due'].values()),nav=nav,orders=len(a),fills=sum(len(x['deals']) for x in a),fee=sum(x['fees'] for x in a),refill=s['refill'],settled=s['settled'],restarts=desk.reloads))
  print(capital,s['day'],s['phase'],'cash',s['cash'],'positions',len(s['positions']),'left',s['left'],flush=True)
  if s['settled']:
   settled=True;final=i;break
 assert first=='20261119' and len(desk.lookups)==1
 result=json.loads(command(home,root/'Review312.pyz'));assert result['entered']['day']==first and result['entered']['targets']==signal['ranked_targets'];assert result['orders']==orders and result['fills']==fills and abs(result['fees']-fees)<1e-5 and result['settled']==settled
 inactive=False
 if settled:
  folder=desk.ledger.parent;before={p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()};desk.attach();desk.prepare(final+1)
  for minute in [6,33,41,111]:desk.pulse(minute)
  assert desk.reads==0 and desk.q._RUNTIME.get('done')==desk.dates[final+1] and before=={p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()};inactive=True
 (O/f'review_{capital}_local.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf8')
 navs=np.array([capital]+[x['nav'] for x in daily if x['capital']==capital]);dd=float((navs/np.maximum.accumulate(navs)-1).min())
 summary.append(dict(capital=capital,start=result['start'],first=first,end=result['end'],settled=settled,net=result['net'],cash=result['cash'],fees=fees,orders=orders,fills=fills,restarts=desk.reloads,close_dd=dd,post_settle_inactive=inactive,stock_count=len(signal['ranked_targets'])))
pd.DataFrame(daily).to_csv(O/'daily_aggregate.csv',index=False);pd.DataFrame(summary).to_csv(O/'v312_summary.csv',index=False);print(pd.DataFrame(summary).to_string(index=False),flush=True)

