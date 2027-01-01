from pathlib import Path
import pandas as pd,numpy as np,zipfile,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_all_monthly_universe_20270102';O.mkdir(exist_ok=True);B=R/'dot_baostock_monthly_valuation_20270102';m=json.loads((B/'source_manifest.json').read_text());assert len(m['files'])==84
full=[];pattern=r'^(sh\.(600|601|603|605|688|689)|sz\.(000|001|002|003|300|301))\d{3}$'
for e in m['files']:
 p=B/'raw'/(e['date']+'.csv');assert p.stat().st_size==e['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'];q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});q=q[q.code.str.match(pattern)].copy();q.date=pd.to_datetime(q.date);assert not q.code.duplicated().any();full.append(q)
P=pd.concat(full,ignore_index=True);C=sorted(P.code.unique());A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');C0=set(A['codes']);d=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));di=A['date'];idx={v:i for i,v in enumerate(di)};cm={c:k for k,c in enumerate(C)};sh=(len(d),len(C));assert len(C)==5457
fixed=np.array([c in C0 for c in C]);typ=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')]);X={k:np.full(sh,np.nan,np.float32) for k in ['open','high','low','close','amount']};V=np.zeros(sh,np.uint32);valid=np.zeros(sh,bool);units=np.zeros(sh,np.int8);manifest=[]
with zipfile.ZipFile(R/'dot_tdx_daily_20270102'/'hsjday.zip') as z:
 for k,c in enumerate(C):
  sym=c.replace('.','');p=f'{sym[:2]}/lday/{sym}.day';raw=z.read(p);assert len(raw)%32==0;v=np.frombuffer(raw,typ);v=v[(v['date']>=20200101)&(v['date']<=20261231)];assert len(v['date'])==len(np.unique(v['date']));ix=np.array([idx.get(x,-1) for x in v['date']],int);keep=ix>=0;v=v[keep];ix=ix[keep]
  for f in ['open','high','low','close']:X[f][ix,k]=v[f]/100.
  X['amount'][ix,k]=v['amount'];V[ix,k]=v['volume'];o,h,l,cl=[X[f][ix,k] for f in ['open','high','low','close']];g=(l>0)&(h>=np.maximum(o,cl)-.001)&(l<=np.minimum(o,cl)+.001)&(v['amount']>0)&(v['volume']>0);valid[ix,k]=g;avg=v['amount']/np.maximum(v['volume'],1);u1=(avg>=l*.98)&(avg<=h*1.02)&g;u2=(avg/100>=l*.98)&(avg/100<=h*1.02)&g;units[ix,k]=np.where(u1,1,np.where(u2,2,0))
  manifest.append(dict(code=c,member=p,rows=len(v),first=int(v['date'][0]) if len(v) else None,last=int(v['date'][-1]) if len(v) else None,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
  if (k+1)%500==0:print('full source',k+1,len(C),flush=True)
# Actual monthly status/historical denominator, all union codes. No backfill month-to-month.
M=pd.DatetimeIndex(P.date.unique()).sort_values();assert len(M)==84;sm=(len(M),len(C));Y={f:np.full(sm,np.nan,np.float64) for f in ['turn','pe','pb','ps','pcf','volume','reference']};S=np.full(sm,-1,np.int8);present=np.zeros(sm,bool);trade=np.zeros(sm,bool);qmatch=np.zeros(sm,bool);aud=[]
for dd,Q in P.groupby('date'):
 j=M.get_loc(dd);i=d.get_loc(dd);k=np.array([cm[c] for c in Q.code]);present[j,k]=True;t=Q.tradestatus.eq('1').to_numpy();trade[j,k]=t;S[j,k]=np.where(Q.isST=='0',0,np.where(Q.isST=='1',1,-1));ref=Q.preclose.to_numpy(float);rv=valid[i,k];a=Q[['open','high','low','close']].to_numpy(float);o=np.stack([X[f][i,k] for f in ['open','high','low','close']],axis=1);match=(np.max(abs(a-o),axis=1)<.005)&t&rv;qmatch[j,k]=match
 for f,ff in [('turn','turn'),('pe','peTTM'),('pb','pbMRQ'),('ps','psTTM'),('pcf','pcfNcfTTM'),('volume','volume'),('reference','preclose')]:Y[f][j,k]=np.where(match,Q[ff].to_numpy(float)/(100 if f=='turn' else 1),np.nan)
 for scope,z in [('all',np.ones(len(k),bool)),('fixed',fixed[k]),('added',~fixed[k])]:
  aud.append(dict(date=str(dd.date()),scope=scope,present=int(z.sum()),traded=int((z&t).sum()),tdx_traded=int((z&rv).sum()),price_match=int((z&match).sum()),conflict=int((z&(t!=rv)).sum()),known_st=int((z&(S[j,k]>=0)).sum()),st=int((z&(S[j,k]==1)).sum())))
U=pd.DataFrame(aud);U.to_csv(O/'monthly_audit.csv',index=False);pd.DataFrame(manifest).to_csv(O/'member_manifest_local.csv',index=False)
np.savez_compressed(O/'raw_daily.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),fixed=fixed,valid=valid,units=units,vol_raw=V,**X);np.savez_compressed(O/'monthly.npz',codes=np.array(C),dates=np.array(M.strftime('%Y-%m-%d'),dtype='U10'),fixed=fixed,present=present,trade=trade,st=S,price_match=qmatch,**Y)
# Stocks present in historical month lists but absent final month are retained, not erased. Cannot label all as delisted without listing records.
first=present.argmax(axis=0);last=len(M)-1-present[::-1].argmax(axis=0);last_actual=np.where(valid.any(axis=0),len(d)-1-valid[::-1].argmax(axis=0),-1)
COV=pd.DataFrame(dict(code=C,fixed=fixed,first_snapshot=M[first].strftime('%Y-%m-%d'),last_snapshot=M[last].strftime('%Y-%m-%d'),last_traded=[str(d[i].date()) if i>=0 else '' for i in last_actual],monthly_present=present.sum(axis=0),daily_valid=valid.sum(axis=0)));COV.to_csv(O/'coverage_local.csv',index=False)
res=dict(codes=len(C),fixed_intersection=int(fixed.sum()),added=int((~fixed).sum()),snapshots=len(M),days=len(d),provider_pairs=len(P),traded=int(trade.sum()),price_match=int(qmatch.sum()),traded_added=int(trade[:,~fixed].sum()),match_added=int(qmatch[:,~fixed].sum()),absent_latest=int((~present[-1]).sum()),absent_latest_added=int((~present[-1]&~fixed).sum()),daily_valid=int(valid.sum()),daily_valid_added=int(valid[:,~fixed].sum()),fixed_raw_source_sha=hashlib.sha256((R/'dot_tdx_daily_20270102'/'source.json').read_bytes()).hexdigest(),monthly_source_sha=hashlib.sha256((B/'source_manifest.json').read_bytes()).hexdigest(),raw_matrix_sha=hashlib.sha256((O/'raw_daily.npz').read_bytes()).hexdigest(),monthly_matrix_sha=hashlib.sha256((O/'monthly.npz').read_bytes()).hexdigest())
(O/'result.json').write_text(json.dumps(res,indent=2));print(res,flush=True);print(U.groupby('scope')[['present','traded','price_match','conflict','st']].sum().to_string(),flush=True)

