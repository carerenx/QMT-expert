from pathlib import Path
import urllib.request,hashlib,zipfile,json,sys,socket
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_status_20270102';O.mkdir(exist_ok=True);p=O/'baostock-0.9.4-py3-none-any.whl';url='https://files.pythonhosted.org/packages/56/df/6984deaa036cc3467f85411d01a48018eb86ed7477e74f33aa5b012ace05/baostock-0.9.4-py3-none-any.whl';sha='0bf71c6069ab5890ff3596632f9c3f8f1fbc6bfcac582c2f9d6a5c11ab2cfaf8'
if not p.exists():
 with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=30) as r:b=r.read()
 assert hashlib.sha256(b).hexdigest()==sha and len(b)==52424;p.write_bytes(b)
assert hashlib.sha256(p.read_bytes()).hexdigest()==sha
# Isolated published wheel, no global package modification.
lib=O/'lib';lib.mkdir(exist_ok=True)
with zipfile.ZipFile(p) as z:
 assert z.testzip() is None
 for f in z.infolist():
  t=(lib/f.filename).resolve();assert t.is_relative_to(lib.resolve())
  if f.is_dir():t.mkdir(parents=True,exist_ok=True)
  else:t.parent.mkdir(parents=True,exist_ok=True);t.write_bytes(z.read(f))
(O/'package.json').write_text(json.dumps(dict(version='0.9.4',url=url,sha256=sha,official_doc='https://baostock.com/mainContent?file=pythonAPI.md'),indent=2))
sys.path.insert(0,str(lib));socket.setdefaulttimeout(15)
import baostock as bs
print('package',bs.__version__ if hasattr(bs,'__version__') else bs.__file__, 'daily API',hasattr(bs,'query_daily_history_k_AStock'),flush=True)
lg=bs.login();print('anonymous login',lg.error_code,lg.error_msg,flush=True)
if lg.error_code!='0':raise SystemExit(2)
try:
 r=bs.query_daily_history_k_AStock(date='2026-12-31');print('daily',r.error_code,r.error_msg,flush=True)
 a=[]
 while r.error_code=='0' and r.next():a.append(r.get_row_data())
 print('daily rows',len(a),'fields',r.fields,'sample',next((x for x in a if 'sh.600519' in x),None),flush=True)
 if a:
  import pandas as pd
  pd.DataFrame(a,columns=r.fields).to_csv(O/'sample_20261231.csv',index=False)
finally:bs.logout()
