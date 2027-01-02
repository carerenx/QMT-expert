from pathlib import Path
import json,hashlib,urllib.request,time,datetime
import pandas as pd,numpy as np,pyarrow.parquet as pq
R=Path.cwd();O=R/'research/dot_dynamic_constituent_independent_hf_20270102';raw=O/'raw';raw.mkdir(exist_ok=True);data=O/'windows';data.mkdir(exist_ok=True)
rev='ba589a11534825044fe5a6b84838f50ba8d8d188';base='https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv';api='https://huggingface.co/api/datasets/neigezhu/china-a-share-1min-ohlcv/paths-info/'+rev
target=R/'data/frozen_targets.csv';expected=json.loads((R/'data/dynamic_freeze.json').read_text())['sha'];assert hashlib.sha256(target.read_bytes()).hexdigest()==expected
T=pd.read_csv(target);F=pd.read_csv(R/'data/freshness_gate.csv')[['date','fresh_stock_pools']];T=T.merge(F,on='date');T=T[(T.fresh_stock_pools)&(T.date<='2026-08-06')].copy()
cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
rows=[]
for a in T.itertuples():
 for c in a.picks.split():
  e=min(di[a.date]+a.hold+5,di['2026-08-06'])
  rows.append(dict(date=a.date,group=a.group,code=c,symbol=('sz.' if c.startswith('00') else 'sh.')+c,mode=a.mode,last=cal[e],hold=a.hold))
W=pd.DataFrame(rows);assert len(T)==88 and T.date.nunique()==44 and len(W)==440 and W.symbol.nunique()==281
W.to_csv(O/'frozen_windows.csv',index=False)
# Predeclared priority latest dates first, then ticker; no future return based order.
codes=W.groupby('symbol').date.max().sort_values(ascending=False,kind='stable').index.tolist();paths={c:f'data/stock_1m/{c[:2].upper()}/{c[3:]}.parquet' for c in codes}
protocol=dict(scope='Recover independent public raw historical actual minute source in Dot cloud while user Windows offline. Same exact target hash271, 44 strict freshness 2020–Aug2026 event dates/88 groups/440 seats/281 unique stock codes, old archive ends Aug7 so late dates not requested. Public HF pinned revision already used previously (82), not native Codex, no new selection. Metadata 40 public file paths per query, full file exact size+official LFS SHA, one normal request per file, sequential 1s spacing; stop on denial/auth/service failure, never bypass. Deterministic latest required event date first then ticker, report incomplete groups separately. Preserve only actual downloaded rows; check full daily against independently previously verified TDX official exact snapshot if available, signal-day completed 10am 5m compare to frozen BaoStock quote. No fabricated minute, no changing frozen targets.',revision=rev,source=base,target_sha=expected,requested_codes=len(codes))
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
meta={}
try:
 for i in range(0,len(codes),40):
  query={'paths':[paths[c] for c in codes[i:i+40]],'expand':False};req=urllib.request.Request(api,data=json.dumps(query).encode(),headers={'Content-Type':'application/json','User-Agent':'Mozilla/5.0'})
  with urllib.request.urlopen(req,timeout=45) as r:res=json.loads(r.read())
  assert isinstance(res,list);meta.update({q['path']:q for q in res});time.sleep(.8);print('metadata',len(meta),'/',len(codes),flush=True)
except Exception as e:(O/'metadata_failure.json').write_text(json.dumps({'error':repr(e),'note':'stop, no bypass'},indent=2));raise
(O/'file_metadata.json').write_text(json.dumps(meta,indent=2));present=[c for c in codes if paths[c] in meta and meta[paths[c]].get('lfs',{}).get('oid')];print('metadata complete',len(present),sum(meta[paths[c]]['size'] for c in present),flush=True)
out=[];failures=[dict(code=c,error='no public LFS metadata') for c in codes if c not in present]
def save():
 (O/'source_manifest.json').write_text(json.dumps(dict(revision=rev,files=out,failures=failures,total_requested=len(codes)),indent=2))
save()
for i,c in enumerate(present):
 path=paths[c];m=meta[path];url=base+'/resolve/'+rev+'/'+path;p=raw/(c+'.parquet');tmp=raw/(c+'.part');part=data/(c+'.parquet')
 try:
  if not (p.exists() and p.stat().st_size==m['size'] and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==m['lfs']['oid']):
   req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
   with urllib.request.urlopen(req,timeout=120) as r,tmp.open('wb') as f:
    h=hashlib.sha256()
    while True:
     b=r.read(1024*1024)
     if not b:break
     f.write(b);h.update(b)
   assert tmp.stat().st_size==m['size'] and h.hexdigest()==m['lfs']['oid'];tmp.replace(p);time.sleep(1)
  pf=pq.ParquetFile(p);cols=pf.schema_arrow.names;ts='timestamp' if 'timestamp' in cols else 'datetime' if 'datetime' in cols else None;assert ts and all(x in cols for x in ['open','high','low','close','volume'])
  T0=pf.read(columns=[ts,'open','high','low','close','volume']+[x for x in ['turnover','amount'] if x in cols]).to_pandas();T0=T0.rename(columns={ts:'timestamp'});T0['timestamp']=pd.to_datetime(T0.timestamp);assert T0.timestamp.is_unique
  T0['date']=T0.timestamp.dt.strftime('%Y-%m-%d');wanted=set()
  for q in W[W.symbol==c].itertuples():wanted.update(cal[di[q.date]:di[q.last]+1])
  Z=T0[T0.date.isin(wanted)].sort_values('timestamp');Z.to_parquet(part,index=False)
  out.append(dict(code=c,path=path,bytes=p.stat().st_size,sha256=m['lfs']['oid'],rows=pf.metadata.num_rows,first=str(T0.timestamp.min()),last=str(T0.timestamp.max()),extracted_rows=len(Z),extracted_days=int(Z.date.nunique()),window_sha=hashlib.file_digest(part.open('rb'),'sha256').hexdigest(),wanted_days=len(wanted)))
  save()
  if (i+1)%5==0 or i==0:print('verified',i+1,'/',len(present),'files',len(out),'window bars',sum(x['extracted_rows'] for x in out),flush=True)
 except Exception as e:
  failures.append(dict(code=c,error=repr(e)));save();print('STOP first source error',c,repr(e),flush=True);break
save();(O/'result.json').write_text(json.dumps(dict(requested=len(codes),metadata_present=len(present),verified=len(out),failures=failures,window_bars=sum(x['extracted_rows'] for x in out)),indent=2));print('finished',len(out),len(codes),flush=True)
