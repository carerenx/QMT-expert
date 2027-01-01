from pathlib import Path
import pandas as pd,json,importlib.util,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sina_15m_value_20270102';O.mkdir(exist_ok=True);rawdir=O/'raw';rawdir.mkdir(exist_ok=True)
prev=R/'dot_quarterly_value_extra_time_20270102'/'paths.csv';P=pd.read_csv(prev);Q=P[(P.scope=='fresh_status')&(P.period=='late_2026')&(P.h==40)&P.complete&((P.policy=='value')|((P.state!='bear')&(P.policy=='nonbear_lowvol')))].copy()
assert Q.date.nunique()==2 and Q.group.nunique()==7
codes={'sh510300'};codes.update(c.replace('.','') for row in Q.picks for c in row.split())
(O/'frozen_selection.json').write_text(json.dumps(dict(source_sha=hashlib.sha256(prev.read_bytes()).hexdigest(),plans=len(Q),codes=sorted(codes),dates=sorted(Q.date.unique())),indent=2))
spec=importlib.util.spec_from_file_location('sample',R/'dot_sina_15m_source_20270102'/'download_sample.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
mod.RAW=rawdir
out=[];err=[]
for i,c in enumerate(sorted(codes)):
 # Reuse exact already captured sample rows if code present, no refetch.
 p=R/'dot_sina_15m_source_20270102'/'raw'/(c+'.json')
 if p.exists() and not (rawdir/(c+'.json')).exists():(rawdir/(c+'.json')).write_bytes(p.read_bytes())
 try:
  q,z=mod.fetch(c);out.append(dict(code=c,rows=len(q),first=q.day.min(),last=q.day.max(),sha256=z['sha256'],url=z['url']))
 except Exception as e:err.append(dict(code=c,error=str(e)));time.sleep(5)
 if (i+1)%10==0:print('15m preselected',i+1,len(codes),'failures',len(err),flush=True)
 (O/'source_manifest.json').write_text(json.dumps(dict(files=out,failures=err),indent=2))
 if len(err)>5:break
print('complete',len(out),len(codes),len(err),flush=True)
