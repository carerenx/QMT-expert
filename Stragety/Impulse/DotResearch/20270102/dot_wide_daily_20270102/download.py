from pathlib import Path
import urllib.request,json,hashlib,concurrent.futures,time,datetime,os
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_wide_daily_20270102');O.mkdir(exist_ok=True)
base='https://huggingface.co/datasets/panxy1019/qtrade';api='https://huggingface.co/api/datasets/panxy1019/qtrade'
deadline=datetime.datetime(2027,1,2,4,3,52,tzinfo=datetime.timezone.utc)
def req(url,timeout=60):return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=timeout)
with req(api) as r:meta=json.load(r)
rev=meta['sha']
with req(api+'/tree/'+rev+'/data/historical_daily?recursive=true') as r:tree=json.load(r)
files=[x for x in tree if any(x.get('path','').endswith(f'_{y}.parquet') for y in range(2020,2027))]
assert len(files)==7
(O/'source.json').write_text(json.dumps({'repository':base,'revision':rev,'files':files,'license':meta.get('cardData',{}).get('license'),'use':'Private historical research only; no upstream redistribution rights, historical PIT uncertified'},indent=2),encoding='utf8')
def verify(p,x):
 if not p.exists() or p.stat().st_size!=x['size']:return False
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()==x['lfs']['oid']
def run(x):
 p=O/Path(x['path']).name
 if verify(p,x):return dict(file=p.name,status='verified',size=p.stat().st_size,sha=x['lfs']['oid'])
 for attempt in range(3):
  if datetime.datetime.now(datetime.timezone.utc)>=deadline:return dict(file=p.name,status='cutoff')
  try:
   temp=p.with_suffix('.partial')
   with req(base+'/resolve/'+rev+'/'+x['path']+'?download=true',150) as r,temp.open('wb') as f:
    while True:
     if datetime.datetime.now(datetime.timezone.utc)>=deadline:raise TimeoutError('research cutoff')
     q=r.read(1024*1024)
     if not q:break
     f.write(q)
   assert verify(temp,x),'size/hash mismatch';os.replace(temp,p)
   print('VERIFIED',p.name,p.stat().st_size,flush=True);return dict(file=p.name,status='verified',size=p.stat().st_size,sha=x['lfs']['oid'])
  except Exception as e:
   print('attempt',attempt+1,p.name,str(e),flush=True);time.sleep(3)
 return dict(file=p.name,status='retry_needed')
# newest years first, two threads to minimize load. Every successful file is independently persisted.
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
 jobs={pool.submit(run,x):x for x in sorted(files,key=lambda z:z['path'],reverse=True)}
 out=[]
 for f in concurrent.futures.as_completed(jobs):
  out.append(f.result());(O/'download_status.json').write_text(json.dumps(out,indent=2),encoding='utf8')
print('Done',out,flush=True)
