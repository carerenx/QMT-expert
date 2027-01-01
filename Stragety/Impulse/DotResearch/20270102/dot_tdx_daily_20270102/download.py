from pathlib import Path
import urllib.request,json,hashlib,time,zipfile,os
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_tdx_daily_20270102');O.mkdir(exist_ok=True)
url='https://data.tdx.com.cn/vipdoc/hsjday.zip';expected=558999915;etag='"6b375cb8-2151a96b"';last='Fri, 01 Jan 2027 07:58:48 GMT'
(O/'source.json').write_text(json.dumps(dict(url=url,official_description='https://www.tdx.com.cn/article/vipdata.html.',bytes=expected,etag=etag,last_modified=last,research_only=True),indent=2))
p=O/'hsjday.zip';part=O/'hsjday.partial'
for att in range(3):
 if p.exists():break
 try:
  start=part.stat().st_size if part.exists() else 0
  assert start<=expected
  if start<expected:
   h={'User-Agent':'Mozilla/5.0','If-Match':etag}
   if start:h['Range']=f'bytes={start}-'
   with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=100) as q,part.open('ab' if start else 'wb') as f:
    assert q.getheader('ETag')==etag,(q.getheader('ETag'),etag)
    assert q.status==(206 if start else 200),q.status
    if start:assert q.getheader('Content-Range').startswith(f'bytes {start}-')
    total=start;nextmark=((total//(50*1024*1024))+1)*50*1024*1024
    while True:
     z=q.read(1024*1024)
     if not z:break
     f.write(z);total+=len(z);assert total<=expected
     if total>=nextmark:print('download',total,'/',expected,flush=True);nextmark+=50*1024*1024
  assert part.stat().st_size==expected;os.replace(part,p);break
 except Exception as e:
  print('attempt',att+1,repr(e),flush=True);time.sleep(3)
assert p.exists() and p.stat().st_size==expected
h=hashlib.sha256()
with p.open('rb') as f:
 for x in iter(lambda:f.read(1024*1024),b''):h.update(x)
with zipfile.ZipFile(p) as z:
 names=z.namelist();day=[n for n in names if n.lower().endswith('.day')]
 # Check all archive member CRCs, never extract executable or paths.
 bad=z.testzip();assert bad is None,bad
 (O/'inventory.json').write_text(json.dumps(dict(zip_sha256=h.hexdigest(),size=p.stat().st_size,members=len(names),day_members=len(day),examples=day[:12],verified_crc=True),indent=2))
 print('complete archive',len(names),len(day),h.hexdigest(),flush=True)
