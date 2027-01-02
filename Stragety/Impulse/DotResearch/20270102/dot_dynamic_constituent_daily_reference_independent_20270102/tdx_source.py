from pathlib import Path
import urllib.request,hashlib,zipfile,json
O=Path('research/dot_dynamic_constituent_independent_hf_20270102');p=O/'hsjday.zip';tmp=p.with_suffix('.part')
url='https://data.tdx.com.cn/vipdoc/hsjday.zip';expected=558999915;etag='"6b375cb8-2151a96b"';sha='c1727393596f056acfae1614e4a32a64abf27346373372b78dc321c1f956ad0f'
try:
 if not p.exists():
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','If-Match':etag})
  with urllib.request.urlopen(req,timeout=100) as r,tmp.open('wb') as f:
   assert r.status==200 and r.getheader('ETag')==etag, (r.status,r.getheader('ETag'))
   h=hashlib.sha256();n=0;nextmark=50*1024*1024
   while True:
    b=r.read(1024*1024)
    if not b:break
    h.update(b);f.write(b);n+=len(b)
    if n>=nextmark:print('tdx',n,expected,flush=True);nextmark+=50*1024*1024
   assert n==expected and h.hexdigest()==sha
  tmp.replace(p)
 assert p.stat().st_size==expected and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==sha
 with zipfile.ZipFile(p) as z:
  names=[a for a in z.namelist() if a.lower().endswith('.day')];assert len(names)==12302;bad=z.testzip();assert bad is None
 (O/'tdx_source_result.json').write_text(json.dumps(dict(url=url,bytes=expected,sha256=sha,etag=etag,day_members=len(names),crc_all_pass=True),indent=2));print('TDX exact existing official snapshot verified',flush=True)
except Exception as e:
 (O/'tdx_source_failure.json').write_text(json.dumps({'error':repr(e),'note':'stopped single attempt, no bypass'},indent=2));print('TDX failure',repr(e),flush=True)
