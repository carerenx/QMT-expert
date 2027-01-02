from pathlib import Path
import urllib.request,json,hashlib,time
import pandas as pd,pyarrow.parquet as pq
R=Path.cwd();O=R/'research/dot_dynamic_constituent_independent_hf_20270102';raw=O/'qtrade';raw.mkdir(exist_ok=True);S=json.loads((R/'repo/Stragety/Impulse/DotResearch/20270102/dot_wide_daily_20270102/source.json').read_text());codes=pd.read_csv(O/'frozen_windows.csv').symbol.unique().tolist();out=[];files=[]
try:
 for m in S['files']:
  name=Path(m['path']).name;p=raw/name;tmp=p.with_suffix('.part');url=S['repository']+'/resolve/'+S['revision']+'/'+m['path']
  if not p.exists():
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=120) as r,tmp.open('wb') as f:
    h=hashlib.sha256()
    while True:
     b=r.read(1024*1024)
     if not b:break
     f.write(b);h.update(b)
   assert tmp.stat().st_size==m['size'] and h.hexdigest()==m['lfs']['oid'];tmp.replace(p);time.sleep(1)
  assert p.stat().st_size==m['size'] and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==m['lfs']['oid'];cols=['instrument','date','open','high','low','close','preclose','amount','volume','tradestatus','is_st','list_state','raw_valid','adjustment_valid','historical_pit_certified']
  q=pq.read_table(p,columns=cols,filters=[('instrument','in',codes)]).to_pandas();q['date']=pd.to_datetime(q.date).dt.strftime('%Y-%m-%d');out.append(q);files.append(dict(name=name,rows=len(q),codes=q.instrument.nunique(),source_bytes=m['size'],sha=m['lfs']['oid'],url=url));(O/'qtrade_status_manifest.json').write_text(json.dumps(files,indent=2));print(name,len(q),q.instrument.nunique(),flush=True)
except Exception as e:(O/'qtrade_failure.json').write_text(json.dumps({'error':repr(e),'note':'stopped first source error'},indent=2));raise
Q=pd.concat(out,ignore_index=True);Q.to_csv(O/'qtrade_status_window.csv',index=False);(O/'qtrade_status_result.json').write_text(json.dumps(dict(files=len(files),rows=len(Q),codes=Q.instrument.nunique(),historical_pit_certified_counts=Q.historical_pit_certified.astype(str).value_counts().to_dict(),source='frozen third-party status advisory, not independently authenticated actual future ST'),indent=2))
