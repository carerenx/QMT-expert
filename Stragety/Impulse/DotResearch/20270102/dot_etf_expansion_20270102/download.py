from pathlib import Path
import urllib.request, json, hashlib, concurrent.futures, time
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_etf_expansion_20270102');O.mkdir(exist_ok=True)
base='https://huggingface.co/datasets/neigezhu/china-etf-1min-ohlcv'
api='https://huggingface.co/api/datasets/neigezhu/china-etf-1min-ohlcv'
def get(url):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
 with urllib.request.urlopen(req,timeout=150) as r:return r.read()
meta=json.loads(get(api));rev=meta['sha'];tree=json.loads(get(api+'/tree/'+rev+'/data?recursive=true'))
files=[x for x in tree if x.get('path','').endswith('.parquet')]
(O/'source.json').write_text(json.dumps({'repository':base,'revision':rev,'files':files,'license':meta.get('cardData',{}).get('license')},indent=2),encoding='utf8')
def run(x):
 p=O/Path(x['path']).name
 if p.exists() and p.stat().st_size==x['size']:b=p.read_bytes()
 else:
  b=get(base+'/resolve/'+rev+'/'+x['path']);assert len(b)==x['size'],(p,len(b),x['size']);p.write_bytes(b)
 if x.get('lfs',{}).get('oid'):assert hashlib.sha256(b).hexdigest()==x['lfs']['oid']
 return dict(file=p.name,bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
 out=list(ex.map(run,files))
(O/'raw_manifest.json').write_text(json.dumps(out,indent=2),encoding='utf8');print('downloaded',out,flush=True)
