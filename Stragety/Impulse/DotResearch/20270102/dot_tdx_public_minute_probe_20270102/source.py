from pathlib import Path
import json,urllib.request,hashlib,tarfile,zipfile
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_tdx_public_minute_probe_20270102';O.mkdir(exist_ok=True)
url='https://pypi.org/pypi/pytdx/json'
with urllib.request.urlopen(url,timeout=25) as f:info=json.load(f)
v=info['info']['version'];files=info['urls'];pick=next((x for x in files if x['packagetype']=='sdist'),None) or next(x for x in files if x['filename'].endswith('.whl'))
with urllib.request.urlopen(pick['url'],timeout=35) as f:b=f.read()
assert hashlib.sha256(b).hexdigest()==pick['digests']['sha256'];p=O/pick['filename'];p.write_bytes(b);dest=O/'package';dest.mkdir(exist_ok=True)
if p.name.endswith('.tar.gz'):
 with tarfile.open(p) as z:
  for x in z.getmembers():assert (dest/x.name).resolve().is_relative_to(dest.resolve()) and not x.issym() and not x.islnk(),x.name
  z.extractall(dest,filter='data')
else:
 with zipfile.ZipFile(p) as z:
  for x in z.namelist():assert (dest/x).resolve().is_relative_to(dest.resolve()),x
  z.extractall(dest)
(O/'package_source.json').write_text(json.dumps(dict(version=v,file=p.name,url=pick['url'],sha256=pick['digests']['sha256'],pypi=url,method='source package inspection only, no installation/execution of setup scripts'),indent=2));print(v,p.name,len(b),info['info'].get('requires_dist'),flush=True)

