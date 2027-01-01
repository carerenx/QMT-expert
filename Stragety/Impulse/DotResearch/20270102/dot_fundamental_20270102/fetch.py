from pathlib import Path
import urllib.request,json,hashlib,concurrent.futures,os
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_fundamental_20270102');O.mkdir(exist_ok=True)
base='https://huggingface.co/datasets/yifishbossman/financial-analyst-data-full';api='https://huggingface.co/api/datasets/yifishbossman/financial-analyst-data-full'
def req(u,t=60):return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=t)
with req(api) as r:meta=json.load(r)
rev=meta['sha']
with req(api+'/tree/'+rev+'/parquet/financial?recursive=true') as r:tree=json.load(r)
files=[x for x in tree if Path(x['path']).name in ['profit_sheet.parquet','balance_sheet.parquet','cash_flow.parquet']];assert len(files)==3
(O/'source.json').write_text(json.dumps(dict(repo=base,rev=rev,files=files,license=meta.get('cardData',{}).get('license')),indent=2),encoding='utf8')
def dl(x):
 p=O/Path(x['path']).name;temp=p.with_suffix('.partial')
 try:
  with req(base+'/resolve/'+rev+'/'+x['path']+'?download=true',120) as r,temp.open('wb') as f:
   while True:
    a=r.read(1024*1024)
    if not a:break
    f.write(a)
  assert temp.stat().st_size==x['size']
  sha=hashlib.sha256(temp.read_bytes()).hexdigest();assert sha==x['lfs']['oid']
  os.replace(temp,p);return dict(file=p.name,size=p.stat().st_size,sha=sha)
 except Exception as e:return dict(file=p.name,error=str(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:res=list(pool.map(dl,files))
(O/'download_status.json').write_text(json.dumps(res,indent=2),encoding='utf8');print(res,flush=True)
