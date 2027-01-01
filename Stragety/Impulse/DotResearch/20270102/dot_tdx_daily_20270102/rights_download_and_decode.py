from pathlib import Path
import urllib.request,json,zipfile,io,ast,struct,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_tdx_gbbq_20270102';O.mkdir(exist_ok=True)
def fetch(u,timeout=60):
 with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=timeout) as r:return r.read(),dict(r.headers)
# Download only public data; no use of vendor accounts or protocol authentication.
url='https://www.tdx.com.cn/products/data/data/dbf/gbbq.zip';p0=O/'gbbq.zip';headers={}
if not p0.exists():b,headers=fetch(url,100);assert hashlib.sha256(b).hexdigest()=='be6f3892d59470ca7abc21d7687e9644dc3fdd3bc9d92ffa27b437abe6a96736', 'official archive changed; supply original local snapshot';p0.write_bytes(b)
b=p0.read_bytes();assert hashlib.sha256(b).hexdigest()=='be6f3892d59470ca7abc21d7687e9644dc3fdd3bc9d92ffa27b437abe6a96736'
with zipfile.ZipFile(io.BytesIO(b)) as z:
 assert 'gbbq' in z.namelist();raw=z.read('gbbq');assert len(raw)>4
# Obtain version-pinned open-source parser TEXT; do not execute module imports or install dependency.
commit='d032195da4e0fe53f446152ef73d779c39e45088'
base='https://raw.githubusercontent.com/ShanNing-YU/a-share-tdxdata/'+commit+'/src/tdxdata/'
sources={}
for name in ['gbbq.py','gbbq_keys.py']:
 expected={'gbbq.py':'e75a71dd70c855afca03da6456984c2defef6d381d99c713d6072f4a634241af','gbbq_keys.py':'001d7d41ad3896055c2c7ff9947cc20ecd5c173fc121e78c2a727e67c3d47f93'}[name]
 p1=O/name;code=p1.read_bytes() if p1.exists() else fetch(base+name)[0];assert hashlib.sha256(code).hexdigest()==expected;sources[name]=expected
 if not p1.exists():p1.write_bytes(code)
K=ast.parse((O/'gbbq_keys.py').read_text(encoding='utf8'));nodes=[n for n in K.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='KEYS_HEX' for t in n.targets)];assert len(nodes)==1
kh=ast.literal_eval(nodes[0].value);KEYS=bytes.fromhex(kh);assert len(KEYS)>=4168
T=ast.parse((O/'gbbq.py').read_text(encoding='utf8'));node=next(n for n in T.body if isinstance(n,ast.FunctionDef) and n.name=='decrypt_record')
# Explicit allowlist: parser is a pure byte transformation, only the reviewed struct/builtins allowed.
allowed={'struct','KEYS','bytes','bytearray','range'};assert not any(isinstance(x,(ast.Import,ast.ImportFrom,ast.Global,ast.Nonlocal,ast.With,ast.Try,ast.Lambda)) for x in ast.walk(node))
names={x.id for x in ast.walk(node) if isinstance(x,ast.Name)};locals_={x.id for x in ast.walk(node) if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store)}|{'rec'}
assert names-(allowed|locals_)==set(),names-(allowed|locals_)
ns={'struct':struct,'KEYS':KEYS,'__builtins__':{'bytes':bytes,'bytearray':bytearray,'range':range}}
exec(compile(ast.Module(body=[node],type_ignores=[]),'pinned_pure_public_format_decoder','exec'),ns)
count=struct.unpack_from('<I',raw,0)[0];assert len(raw)==4+29*count,(count,len(raw));records=[]
for i in range(count):
 c=ns['decrypt_record'](raw[4+29*i:4+29*(i+1)]);m,s,dt,k,f1,f2,f3,f4=struct.unpack('<B7sIBffff',c);code=s.rstrip(b'\x00').decode('ascii',errors='strict');records.append((m,code,dt,k,f1,f2,f3,f4))
 if (i+1)%50000==0:print('decoded',i+1,count,flush=True)
sys.path.insert(0,str(R/'lib'));import pandas as pd,numpy as np,pyarrow as pa,pyarrow.parquet as pq
Q=pd.DataFrame(records,columns=['market','code','datetime','category','hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben']);assert Q.datetime.between(19900101,20281231).mean()>.99
pq.write_table(pa.Table.from_pandas(Q,preserve_index=False),O/'gbbq_latest.parquet',compression='zstd')
source=dict(url=url,bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),headers={k:v for k,v in headers.items() if k.lower() in ['last-modified','etag','content-length']},parser_repo='https://github.com/ShanNing-YU/a-share-tdxdata',parser_commit=commit,source_sha256=sources,raw_sha256=hashlib.sha256(raw).hexdigest(),rows=len(Q),fields=list(Q.columns),min_date=int(Q.datetime.min()),max_date=int(Q.datetime.max()),codes=int(Q.code.nunique()),parquet_sha256=hashlib.sha256((O/'gbbq_latest.parquet').read_bytes()).hexdigest())
(O/'source.json').write_text(json.dumps(source,indent=2));print(source,flush=True)
# Compare public independent older source; use exact raw float values only for distinct matching keys.
A=pq.read_table(R/'dot_event_sources_20270102'/'gbbq.parquet').to_pandas();k=['market','code','datetime','category'];A=A[~A.duplicated(k,keep=False)];B=Q[~Q.duplicated(k,keep=False)];J=A.merge(B,on=k);cols=list(Q.columns)[4:];exact=np.ones(len(J),bool)
for f in cols:exact&=np.isclose(J[f+'_x'],J[f+'_y'],rtol=0,atol=1e-5)
audit=dict(old_unique=len(A),latest_unique=len(B),common_unique=len(J),exact_fields=int(exact.sum()),all_four_exact_fraction=float(exact.mean()),last_old=int(A.datetime.max()),last_new=int(B.datetime.max()))
(O/'crosscheck.json').write_text(json.dumps(audit,indent=2));print(audit)
