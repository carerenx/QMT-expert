from pathlib import Path
from zipfile import ZipFile
import numpy as np,pandas as pd,json,hashlib,urllib.request
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_cash_overlay_20270102';z=ZipFile(R/'dot_tdx_daily_20270102'/'hsjday.zip');dt=np.dtype([('date','<i4'),('open','<i4'),('high','<i4'),('low','<i4'),('close','<i4'),('amount','<f4'),('volume','<i4'),('reserved','<i4')]);A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));audit=[]
for code,path in [('GC001','sh/lday/sh204001.day'),('R001','sz/lday/sz131810.day'),('GC002','sh/lday/sh204002.day'),('R002','sz/lday/sz131811.day')]:
 b=z.read(path);a=np.frombuffer(b,dt);q=pd.DataFrame(a);q=q[q.date>=20200101].copy();q.date=pd.to_datetime(q.date.astype(str),format='%Y%m%d');assert not q.date.duplicated().any();q=q.set_index('date').reindex(d);v=q[['open','high','low','close']]/10000;v['amount']=q.amount;v['volume']=q.volume;v['valid']=v[['open','high','low','close']].notna().all(axis=1)&(v.volume>0)&(v.low>=0)&(v.high>=v[['open','close']].max(axis=1))&(v.low<=v[['open','close']].min(axis=1));v.to_csv(O/(code+'_daily.csv'));audit.append(dict(code=code,member=path,bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),dates=int(v.valid.sum()),first=str(q.index.min().date()),last=str(q.index.max().date()),median_close=float(v.close.median()),min_close=float(v.close.min()),max_close=float(v.close.max()),latest=v.iloc[-1][['open','high','low','close','amount']].to_dict()))
(O/'source_manifest.json').write_text(json.dumps(dict(source='official TDX hsjday.zip, validated earlier in study54; rate scale 1e4; primary exchange settlement rules linked in report',files=audit),indent=2));print(audit,flush=True)
# Independent public vendor daily current quote, no signed-in access. Preserve raw bytes and fail cleanly if unavailable.
for c in ['sh204001','sz131810']:
 try:
  req=urllib.request.Request('https://hq.sinajs.cn/list='+c,headers={'Referer':'https://finance.sina.com.cn/','User-Agent':'Mozilla/5.0'});b=urllib.request.urlopen(req,timeout=20).read();(O/(c+'_quote_raw.txt')).write_bytes(b);print(c,b.decode('gb18030',errors='replace')[:250],flush=True)
 except Exception as e:print(c,type(e).__name__,str(e),flush=True)
