from pathlib import Path
import urllib.request,json,hashlib
import numpy as np
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_fundamental_20270102');m=json.loads((O/'source.json').read_text());base=m['repo']+'/resolve/'+m['rev']+'/'
for name,path in [('5min_calendar.txt','cn_data_5min/calendars/5min.txt'),('600000_close.bin','cn_data_5min/features/sh600000/close.5min.bin'),('600000_open.bin','cn_data_5min/features/sh600000/open.5min.bin')]:
 try:
  with urllib.request.urlopen(urllib.request.Request(base+path+'?download=true',headers={'User-Agent':'Mozilla/5.0'}),timeout=100) as r:b=r.read()
  (O/name).write_bytes(b);print(name,len(b),hashlib.sha256(b).hexdigest(),flush=True)
 except Exception as e:print(name,repr(e))
try:
 cal=(O/'5min_calendar.txt').read_text().splitlines();print('cal',len(cal),cal[:2],cal[-2:])
 for n in ['600000_close.bin','600000_open.bin']:
  f=np.fromfile(O/n,dtype='<f4');i=int(f[0]);v=f[1:];good=np.flatnonzero(np.isfinite(v)&(v>0));print(n,i,len(v),int(good[0]),int(good[-1]),cal[i+good[0]],cal[i+good[-1]],flush=True)
except Exception as e:print('decode',repr(e))
