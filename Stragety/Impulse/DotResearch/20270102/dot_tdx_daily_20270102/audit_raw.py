from pathlib import Path
import zipfile,sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_tdx_daily_20270102';W=R/'dot_wide_daily_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
dtype=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')])
meta=json.loads((W/'source.json').read_text());sourcefiles=sorted(meta['files'],key=lambda x:x['path']);Q0=pq.read_table(W/Path(sourcefiles[0]['path']).name,columns=['instrument','date']).to_pandas();C=sorted(Q0.instrument.unique());assert len(C)==4422;del Q0
with zipfile.ZipFile(O/'hsjday.zip') as Z:
 names=set(Z.namelist());E=np.frombuffer(Z.read('sh/lday/sh510300.day'),dtype=dtype).view(np.recarray);date_int=E.date[(E.date>=20200101)&(E.date<=20261231)];assert len(date_int)==len(np.unique(date_int))
 d=pd.DatetimeIndex(pd.to_datetime(date_int.astype(str),format='%Y%m%d'));idx={v:i for i,v in enumerate(date_int)};shape=(len(d),len(C))
 X={k:np.full(shape,np.nan,np.float32) for k in ['open','high','low','close','amount']};V=np.zeros(shape,np.uint32);valid=np.zeros(shape,bool);units=np.zeros(shape,np.int8);missing=[];sourcehash=[]
 for i,c in enumerate(C):
  sym=c.replace('.','');p=f'{sym[:2]}/lday/{sym}.day'
  if p not in names:missing.append(c);continue
  raw=Z.read(p);assert len(raw)%32==0;A=np.frombuffer(raw,dtype=dtype).view(np.recarray);A=A[(A.date>=20200101)&(A.date<=20261231)]
  if len(A)==0:missing.append(c);continue
  assert len(A.date)==len(np.unique(A.date));ix=np.array([idx.get(v,-1) for v in A.date]);keep=ix>=0;A=A[keep];ix=ix[keep]
  for k in ['open','high','low','close']:X[k][ix,i]=A[k]/100.
  X['amount'][ix,i]=A.amount;V[ix,i]=A.volume
  o,h,l,c0=[X[k][ix,i] for k in ['open','high','low','close']];g=(l>0)&(h>=np.maximum(o,c0)-.001)&(l<=np.minimum(o,c0)+.001)&(A.amount>=0)
  valid[ix,i]=g&(A.amount>0)&(A.volume>0);avg=A.amount/np.maximum(A.volume,1)
  u1=(avg>=l*.98)&(avg<=h*1.02)&valid[ix,i];u2=(avg/100>=l*.98)&(avg/100<=h*1.02)&valid[ix,i]
  units[ix,i]=np.where(u1,1,np.where(u2,2,0))
  sourcehash.append(dict(instrument=C[i],rows=len(A),first=int(A.date[0]),last=int(A.date[-1]),sha256=hashlib.sha256(raw).hexdigest()))
  if (i+1)%500==0:print('official members',i+1,'/',len(C),flush=True)
 # Also count all candidate A-share-prefix daily files; no claim current listings from prefixes alone.
 pref=[n for n in names if n.startswith('sh/lday/sh6') and n.split('/')[-1][2:5] in ['600','601','603','605','688','689'] or n.startswith('sz/lday/sz') and n.split('/')[-1][2:5] in ['000','001','002','003','300','301']]
 print('A-share-prefix members',len(pref),'matched pool missing',len(missing),flush=True)
np.savez_compressed(O/'official_fixed_2020_2026.npz',date=date_int,codes=np.array(C),vol_raw=V,valid=valid,units=units,**X)
(O/'member_manifest.json').write_text(json.dumps(sourcehash,indent=2))
rows=[]
for file in sourcefiles:
 p=W/Path(file['path']).name;Q=pq.read_table(p,columns=['date','instrument','open','high','low','close','amount','volume','raw_valid','tradestatus']).to_pandas().sort_values(['date','instrument']);Q.date=pd.to_datetime(Q.date);qs=sorted(Q.instrument.unique());assert qs==C;dates=pd.DatetimeIndex(Q.date.unique());ii=d.get_indexer(dates);assert (ii>=0).all();sh=(len(ii),len(C));ok=(Q.raw_valid&(Q.tradestatus=='1')).to_numpy().reshape(sh);g=ok&valid[ii];z=dict(year=int(dates[0].year),formal_valid=int(ok.sum()),official_pair=int(g.sum()))
 for k in ['open','high','low','close']:
  a=Q[k].to_numpy().reshape(sh);u=X[k][ii];delta=np.abs(a-u);z[k+'_equal_tick']=int((g&(delta<.005)).sum());z[k+'_over1pct']=int((g&(delta>np.maximum(.01,abs(a)*.01))).sum())
 a=Q.amount.to_numpy().reshape(sh);u=X['amount'][ii];z['amount_within1pct']=int((g&(abs(a-u)<=np.maximum(1.,abs(a)*.01))).sum())
 rawV=V[ii].astype(float);qv=Q.volume.to_numpy().reshape(sh);u=units[ii];recon=np.where(u==1,rawV,np.where(u==2,rawV*100,np.nan))
 z['volume_shares_unit']=int((g&(u==1)).sum());z['volume_lots_candidate']=int((g&(u==2)).sum());z['volume_unknown']=int((g&(u==0)).sum());z['volume_raw_within1pct']=int((g&(abs(rawV-qv)<=np.maximum(100.,abs(qv)*.01))).sum());z['volume_candidate_within1pct']=int((g&(abs(recon-qv)<=np.maximum(100.,abs(qv)*.01))).sum());rows.append(z);del Q
S=pd.DataFrame(rows);S.to_csv(O/'overlap_audit.csv',index=False);print(S.to_string(index=False))
Cmap={c:i for i,c in enumerate(C)};P=R/'dot_late_daily_probe_20270102';B=pq.read_table(P/'shared_close.parquet').to_pandas();B=B[(B['product']=='STOCK')&B.raw_valid];B.date=pd.to_datetime(B.date);B=B[B.instrument.isin(Cmap)].copy();a=d.get_indexer(B.date);k=B.instrument.map(Cmap).to_numpy();g=(a>=0)&valid[a,k];diff=np.abs(X['close'][a,k]-B.raw_close.to_numpy());ss=dict(shared_pairs=int(g.sum()),shared_close_equal=int((g&(diff<.005)).sum()))
T=R/'dot_new_december_20270102'/'raw_tx';tt=[]
for p in sorted(T.glob('*.json')):
 sym=p.stem;c=sym[:2]+'.'+sym[2:];t=p.read_text(encoding='utf8');A=json.loads(t[t.index('{'):].rstrip(';\r\n '))['data'][sym]['day'];Q=pd.DataFrame([[v[0],float(v[1]),float(v[2])] for v in A],columns=['date','open','close']);Q.date=pd.to_datetime(Q.date);ii=d.get_indexer(Q.date);k=Cmap[c];ok=(ii>=0)&valid[ii,k]
 tt.append(dict(pairs=int(ok.sum()),open_equal=int((ok&(abs(Q.open.to_numpy()-X['open'][ii,k])<.005)).sum()),close_equal=int((ok&(abs(Q.close.to_numpy()-X['close'][ii,k])<.005)).sum()),new_pairs=int((ok&(Q.date>pd.Timestamp('2026-11-20'))).sum()),new_open_equal=int((ok&(Q.date>pd.Timestamp('2026-11-20'))&(abs(Q.open.to_numpy()-X['open'][ii,k])<.005)).sum()),new_close_equal=int((ok&(Q.date>pd.Timestamp('2026-11-20'))&(abs(Q.close.to_numpy()-X['close'][ii,k])<.005)).sum())))
ss.update({k:int(v) for k,v in pd.DataFrame(tt).sum().items()})
new=d>pd.Timestamp('2026-11-20');daily=pd.DataFrame(dict(date=d.astype(str),valid=valid.sum(1),unit_shares=(units==1).sum(1),unit_lots_candidate=(units==2).sum(1),unit_unknown=((units==0)&valid).sum(1)));daily.to_csv(O/'daily_coverage.csv',index=False);print(daily[new].to_string(index=False))
# Independent official ETF raw close price scaling and crosscheck versus already verified Tencent source.
with zipfile.ZipFile(O/'hsjday.zip') as Z:
 et=[]
 for c in ['510050','510210','510300','510500','588000','159845','159915']:
  sym=('sz' if c.startswith('15') else 'sh')+c;A=np.frombuffer(Z.read(f'{sym[:2]}/lday/{sym}.day'),dtype=dtype).view(np.recarray);a=pd.DataFrame(dict(date=pd.to_datetime(A.date.astype(str),format='%Y%m%d'),raw_open=A.open/1000.,raw_close=A.close/1000.))
  p=R/'dot_etf_new_time_20270102'/f'{c}_tx.json';t=p.read_text(encoding='utf8');B=json.loads(t[t.index('{'):].rstrip(';\r\n '))['data'][sym]['day'];q=pd.DataFrame([[v[0],float(v[1]),float(v[2])] for v in B],columns=['date','open','close']);q.date=pd.to_datetime(q.date)
  J=a.merge(q,on='date');et.append(dict(code=c,pairs=len(J),close_exact=int(np.isclose(J.close,J.raw_close,atol=1e-8,rtol=0).sum()),open_exact=int(np.isclose(J.open,J.raw_open,atol=1e-8,rtol=0).sum()),last=str(a.date.max().date())))
pd.DataFrame(et).to_csv(O/'etf_crosscheck.csv',index=False)
res=dict(frozen_codes=len(C),matched=len(C)-len(missing),a_share_prefix_files=len(pref),official_days=len(d),new_dates=int(new.sum()),first=str(d[0].date()),last=str(d[-1].date()),new_valid=int(valid[new].sum()),sourcefile_sha256=json.loads((O/'inventory.json').read_text())['zip_sha256'],**ss)
(O/'audit_result.json').write_text(json.dumps(res,indent=2));print(res);print(pd.DataFrame(et).to_string(index=False))
