from pathlib import Path
import json,urllib.request,hashlib,zipfile,sys,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_tdx_public_minute_probe_20270102';dest=O/'deps';dest.mkdir(exist_ok=True)
if not (dest/'six.py').exists():
 with urllib.request.urlopen('https://pypi.org/pypi/six/1.17.0/json',timeout=20) as f:m=json.load(f)
 a=next(x for x in m['urls'] if x['filename'].endswith('.whl'))
 with urllib.request.urlopen(a['url'],timeout=25) as f:b=f.read()
 assert hashlib.sha256(b).hexdigest()==a['digests']['sha256'];p=O/a['filename'];p.write_bytes(b)
 with zipfile.ZipFile(p) as z:
  (dest/'six.py').write_bytes(z.read('six.py'))
 (O/'six_source.json').write_text(json.dumps(dict(url=a['url'],sha256=a['digests']['sha256'],only='six.py'),indent=2))
sys.path.insert(0,str(dest));sys.path.insert(0,str(O/'package/pytdx-1.72'))
from pytdx.hq import TdxHq_API
api=TdxHq_API(heartbeat=False,auto_retry=False,raise_exception=True);results=[]
try:
 with api.connect('101.227.73.20',7709,time_out=8):
  for name,off,n in [('current',0,10),('sep_range',19200,800),('aug_range',20800,800)]:
   try:
    x=api.get_security_bars(8,1,'510300',off,n);p=O/(name+'.json');p.write_text(json.dumps(x,indent=2));results.append(dict(name=name,rows=len(x or []),first=x[0].get('datetime') if x else None,last=x[-1].get('datetime') if x else None,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
   except Exception as ex:results.append(dict(name=name,error=type(ex).__name__,detail=str(ex)));break
   time.sleep(1.5)
  try:
   x=api.get_history_minute_time_data(1,'510300',20260922);p=O/'history_20260922.json';p.write_text(json.dumps(x,indent=2));results.append(dict(name='history_20260922',rows=len(x or []),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
  except Exception as ex:results.append(dict(name='history_20260922',error=type(ex).__name__,detail=str(ex)))
except Exception as ex:results.append(dict(name='normal_connect',error=type(ex).__name__,detail=str(ex)))
(O/'default_endpoint_result.json').write_text(json.dumps(results,indent=2));print(results,flush=True)

