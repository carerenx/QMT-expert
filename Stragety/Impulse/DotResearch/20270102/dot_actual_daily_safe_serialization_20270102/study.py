from pathlib import Path
import hashlib,json,io,zipfile,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');U=R/'dot_full_daily_actual_market_20270102';O=R/'dot_actual_daily_safe_serialization_20270102';O.mkdir(exist_ok=True)
orig=U/'official_daily.npz';dest=U/'official_daily_safe.npz';dates=np.array([x['date'] for x in json.loads((U/'source_manifest.json').read_text())],dtype='U10');assert len(dates)==1697
buf=io.BytesIO();np.save(buf,dates,allow_pickle=False);rows=[]
# Copy verified data arrays with byte-identical NPY content. Replace only object-typed date vector from canonical manifest; never unpickle.
with zipfile.ZipFile(orig) as src,zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:
 for x in src.infolist():
  b=buf.getvalue() if x.filename=='dates.npy' else src.read(x.filename);out.writestr(x.filename,b);rows.append(dict(member=x.filename,changed=x.filename=='dates.npy',sha=hashlib.sha256(b).hexdigest(),bytes=len(b)))
with zipfile.ZipFile(dest) as out:
 for r in rows:assert hashlib.sha256(out.read(r['member'])).hexdigest()==r['sha']
A=np.load(dest,allow_pickle=False);assert A['dates'].tolist()==dates.tolist();assert len(A['codes'])==5571
for k in A.files:
 x=A[k];assert x.dtype.kind!='O'
result=dict(original_sha=hashlib.sha256(orig.read_bytes()).hexdigest(),safe_sha=hashlib.sha256(dest.read_bytes()).hexdigest(),dates=len(dates),codes=len(A['codes']),members=rows,numeric_arrays_unchanged=True,note='No pickle loading; all numeric array bytes copied unchanged, only deterministic date strings reserialized from hash verified source manifest.')
(O/'result.json').write_text(json.dumps(result,indent=2));print(result['safe_sha'],flush=True)

