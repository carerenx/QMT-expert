from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,zipfile,io
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_all_monthly_universe_20270102';meta=json.loads((O/'result.json').read_text());old=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');d=pd.DatetimeIndex(pd.to_datetime(old['date'].astype(str),format='%Y%m%d'));m=json.loads((R/'dot_baostock_monthly_valuation_20270102'/'source_manifest.json').read_text());md=pd.DatetimeIndex(pd.to_datetime(m['expected_dates']))
for f,dates,key in [('raw_daily.npz',d,'raw_matrix_sha'),('monthly.npz',md,'monthly_matrix_sha')]:
 p=O/f;assert hashlib.sha256(p.read_bytes()).hexdigest()==meta[key];q=O/(f+'.tmp');a=np.array(dates.strftime('%Y-%m-%d'),dtype='U10');buf=io.BytesIO();np.save(buf,a,allow_pickle=False)
 with zipfile.ZipFile(p) as src,zipfile.ZipFile(q,'w',compression=zipfile.ZIP_DEFLATED) as dst:
  for item in src.infolist():dst.writestr(item.filename,buf.getvalue() if item.filename=='dates.npy' else src.read(item.filename))
 p.unlink();q.rename(p);assert list(np.load(p)['dates'])==list(a);meta[key]=hashlib.sha256(p.read_bytes()).hexdigest()
(O/'result.json').write_text(json.dumps(meta,indent=2));print(meta['raw_matrix_sha'],meta['monthly_matrix_sha'])
