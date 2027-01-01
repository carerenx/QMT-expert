from pathlib import Path
import pandas as pd,json,hashlib,urllib.request,time,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_event_minute_sources_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
revision='ba589a11534825044fe5a6b84838f50ba8d8d188'
source=R/'dot_forecast_event_state_20270102'/'paths.csv';P=pd.read_csv(source);P=P[(P.h==12)&(P.kind=='forecast')&(P.category=='turnaround')&(P.state=='bear')&(P.reaction=='positive')&(P.date<='2026-08-06')].copy();assert len(P)==101
folders=['v64/data','v73/E/data','v73/F/data','v73/C/data','v73/D/data','v84/data','audit72/peer/data'];loc={}
for f in folders:
 q=pd.read_csv(R/f/'audit.csv',dtype={'code':str});loc.update({c:str(R/f/(c+'.pq')) for c in q.loc[q.accepted,'code'] if c!='510300'})
codes=sorted(set(P.stock)|set(P.matched_stock));missing=[c for c in codes if c[3:] not in loc];paths={c:f'data/stock_1m/{c[:2].upper()}/{c[3:]}.parquet' for c in missing}
(O/'frozen_events.json').write_text(json.dumps(dict(source_sha=hashlib.sha256(source.read_bytes()).hexdigest(),events=len(P),stock_codes=codes,local_codes=[c for c in codes if c[3:] in loc],remote_codes=missing,revision=revision),indent=2))
api=f'https://huggingface.co/api/datasets/neigezhu/china-a-share-1min-ohlcv/paths-info/{revision}'
metadata={}
for i in range(0,len(missing),40):
 req=urllib.request.Request(api,data=json.dumps({'paths':[paths[c] for c in missing[i:i+40]],'expand':False}).encode(),headers={'Content-Type':'application/json','User-Agent':'Mozilla/5.0'})
 with urllib.request.urlopen(req,timeout=45) as r:res=json.loads(r.read())
 metadata.update({q['path']:q for q in res});time.sleep(.8)
(O/'file_metadata.json').write_text(json.dumps(metadata,indent=2))
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
out=[];errs=[]
for i,c in enumerate(missing):
 path=paths[c];e=metadata.get(path)
 if not e or not e.get('lfs',{}).get('oid'):
  errs.append(dict(code=c,error='no public LFS metadata'));continue
 url=f'https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv/resolve/{revision}/{path}';p=raw/(c+'.parquet');part=raw/(c+'.part')
 try:
  if not(p.exists() and p.stat().st_size==e['size'] and digest(p)==e['lfs']['oid']):
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=120) as r:
    h=hashlib.sha256()
    with part.open('wb') as f:
     for b in iter(lambda:r.read(1024*1024),b''):f.write(b);h.update(b)
   assert part.stat().st_size==e['size'] and h.hexdigest()==e['lfs']['oid']
   assert part.resolve().is_relative_to(raw.resolve()) and p.resolve().is_relative_to(raw.resolve());part.replace(p);time.sleep(.8)
  Q=pq.ParquetFile(p);md=Q.metadata;first=md.row_group(0).column(2).statistics.min;last=md.row_group(md.num_row_groups-1).column(2).statistics.max
  out.append(dict(code=c,path=path,url=url,bytes=p.stat().st_size,sha256=e['lfs']['oid'],row_groups=md.num_row_groups,rows=md.num_rows,first=str(first),last=str(last)))
 except Exception as e:errs.append(dict(code=c,error=repr(e)));print('error',c,str(e),flush=True);time.sleep(5)
 (O/'source_manifest.json').write_text(json.dumps(dict(revision=revision,files=out,failures=errs),indent=2))
 if (i+1)%10==0:print('fixed source progress',i+1,len(missing),'verified',len(out),'failures',len(errs),flush=True)
 if len(errs)>=10:break
print('source verification finished',len(out),len(missing),len(errs),flush=True)
