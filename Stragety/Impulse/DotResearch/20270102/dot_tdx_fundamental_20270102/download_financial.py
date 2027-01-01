from pathlib import Path
import json,hashlib,time,importlib.util
R=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_tdx_fundamental_20270102')
spec=importlib.util.spec_from_file_location('zip_reader',R/'remote_zip.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
u,rng,mem=mod.folder('tdxfin.zip',562685713);out=[]
names=['gpcw.txt']+[f'gpcw{y}{q}.dat' for y in range(2019,2027) for q in ('0331','0630','0930','1231') if f'{y}{q}'<='20260930']
assert all(n in mem for n in names)
for i,n in enumerate(names):
 for attempt in range(3):
  try:
   a=mod.download(u,rng,mem[n]);out.append(a);break
  except Exception as e:
   print('retry',n,type(e).__name__,str(e),flush=True)
   if attempt==2:raise
   time.sleep(6)
 (R/'financial_source.json').write_text(json.dumps(dict(official_page='https://www.tdx.com.cn/article/stockfin.html',field_doc='https://help.tdx.com.cn/quant/docs/markdown/TdxQuant.md/mindoc-1h10m001ic888.html',archive_url=u,archive_bytes=562685713,archive_etag='"6b36ec89-2189e711"',files=out),indent=2))
 print(i+1,len(names),n,a['size'],flush=True);time.sleep(.8)
print('official quarterly financial files complete',flush=True)
