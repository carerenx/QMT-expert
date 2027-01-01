from pathlib import Path
import urllib.request,struct,zlib,hashlib,json,binascii,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_tdx_fundamental_20270102');R.mkdir(exist_ok=True)
def folder(name,L):
 u="https://data.tdx.com.cn/vipdoc/"+name;ref="https://www.tdx.com.cn/article/stockfin.html"
 def rng(a,b):
  with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0","Referer":ref,"Range":f"bytes={a}-{b}"}),timeout=90) as r:
   if r.status!=206:raise ValueError(f'range unsupported {r.status}')
   assert r.headers.get('Content-Range')==f'bytes {a}-{b}/{L}';blob=r.read();assert len(blob)==b-a+1
  return blob
 b=rng(L-65557,L-1);i=b.rfind(b"PK\x05\x06");e=struct.unpack_from("<4s4H2LH",b,i);size,off=e[5:7]
 cd=b[off-L+65557:off-L+65557+size] if off>=L-65557 else rng(off,off+size-1)
 pos=0;members={}
 while pos<len(cd):
  assert cd[pos:pos+4]==b"PK\x01\x02";x=struct.unpack_from("<4s6H3L5H2L",cd,pos);f=cd[pos+46:pos+46+x[10]].decode("utf8","replace")
  members[f]=dict(name=f,method=x[4],crc=x[7],compressed=x[8],size=x[9],offset=x[16]);pos+=46+x[10]+x[11]+x[12]
 assert len(members)==e[4];return u,rng,members
def download(u,rng,m):
 p=R/m['name'];assert p.name==m['name'] and p.parent==R
 if p.exists():
  out=p.read_bytes()
 else:
  h=rng(m['offset'],m['offset']+29);v=struct.unpack("<4s5H3L2H",h);assert v[0]==b"PK\x03\x04" and v[3]==m['method']
  a=m['offset']+30+v[-2]+v[-1];b=rng(a,a+m['compressed']-1)
  if m['method']==8:out=zlib.decompress(b,-15)
  elif m['method']==0:out=b
  else:raise ValueError('unexpected method')
  assert len(out)==m['size'] and zlib.crc32(out)&0xffffffff==m['crc'];p.write_bytes(out)
 assert len(out)==m['size'] and zlib.crc32(out)&0xffffffff==m['crc']
 return dict(**m,url=u,sha256=hashlib.sha256(out).hexdigest())
if __name__=='__main__':
 out=[]
 for name,L,names in [('tdxfin.zip',562685713,['gpcw.txt','gpcw20251231.dat','gpcw20260930.dat']),('tdxgp.zip',807418871,['gpsh600519.dat','gpsz000001.dat','gpszsh.txt'])]:
  u,rng,mem=folder(name,L)
  for n in names:
   if n not in mem:print('missing',n);continue
   a=download(u,rng,mem[n]);out.append(a);p=R/n;b=p.read_bytes();print(n,a['size'],a['sha256'],b[:100].hex(),b[:100].decode('gb18030','replace'),flush=True);time.sleep(.8)
 (R/'sample_source.json').write_text(json.dumps(out,indent=2))
