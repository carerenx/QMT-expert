from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_baostock_status_20270102';SRC=R/'dot_tdx_daily_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((O/'source_manifest.json').read_text());assert len(meta['files'])==34
A=np.load(SRC/'official_fixed_2020_2026.npz');C=list(A['codes']);D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));J={c:k for k,c in enumerate(C)}
raws={k:A[k] for k in ['open','high','low','close','amount','vol_raw','valid','units']}
new=D[D>pd.Timestamp('2026-11-20')];assert len(new)==29;ni=D.get_indexer(new);shape=(29,len(C))
st=np.full(shape,'unknown',dtype='U12');present=np.zeros(shape,bool);traded=np.zeros(shape,bool);valid=np.zeros(shape,bool);ref=np.full(shape,np.nan);turn=ref.copy();vol=ref.copy();baoclose=ref.copy();aud=[];overlap=[]
q0=pq.read_table(R/'dot_wide_daily_20270102'/'historical_daily_2026.parquet',columns=['instrument','date','close','preclose','hfq_close','raw_valid','adjustment_valid','tradestatus','is_st','list_state','volume','amount']).to_pandas();q0.date=pd.to_datetime(q0.date)
old=q0[q0.date>='2026-11-16'].set_index(['date','instrument'])
for e in meta['files']:
 p=O/'raw'/(e['date']+'.csv');assert p.stat().st_size==e['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256']
 Q=pd.read_csv(p,dtype={'code':str,'isST':str,'tradestatus':str});assert len(Q)==e['rows'] and not Q.code.duplicated().any()
 day=pd.Timestamp(e['date']);i=D.get_loc(day);a=Q[Q.code.isin(C)].copy();k=np.array([J[c] for c in a.code]);t=(a.tradestatus=='1').to_numpy();rvalid=raws['valid'][i,k];x=a[['open','high','low','close']].to_numpy(dtype=float);rv=np.stack([raws[f][i,k] for f in ['open','high','low','close']],axis=1)
 diff=np.max(np.abs(x-rv),axis=1);match=np.isfinite(diff)&(diff<.005)&t&rvalid
 missing_valid=set(np.array(C)[raws['valid'][i]])-set(a.code)
 a['tick_match']=match
 aud.append(dict(date=str(day.date()),provider_rows=len(Q),fixed_present=len(a),official_traded=int(raws['valid'][i].sum()),provider_traded=int(t.sum()),traded_intersection=int((t&rvalid).sum()),matched_ohlc=int(match.sum()),missing_official_valid=len(missing_valid),trade_status_conflicts=int((t!=rvalid).sum()),known_st=int(a.isST.isin(['0','1']).sum()),st=int((a.isST=='1').sum()),max_price_difference=float(np.nanmax(diff[t&rvalid]))))
 if day<=pd.Timestamp('2026-11-20'):
  a['date']=day;z=a.set_index(['date','code']).rename_axis(['date','instrument']).join(old,how='inner',rsuffix='_old');b=(z.tradestatus=='1')&(z.tradestatus_old=='1')
  overlap.append(dict(date=str(day.date()),pairs=len(z),st_match=int((z.isST==z.is_st).sum()),trade_match=int((z.tradestatus==z.tradestatus_old).sum()),raw_price_match=int((abs(z.close-z.close_old)<.005).sum()),preclose_match=int((abs(z.preclose-z.preclose_old)<.005).sum()),trade_common=int(b.sum()),volume_match=int((z.loc[b,'volume']==z.loc[b,'volume_old']).sum()),amount_within1pct=int((abs(z.loc[b,'amount']/z.loc[b,'amount_old']-1)<=.01).sum())))
  continue
 j=new.get_loc(day);present[j,k]=True;traded[j,k]=t;valid[j,k]=match
 status0=a.isST.to_numpy();st[j,k]=np.where(np.isin(status0,['0','1']),status0,'unknown')
 ref[j,k]=a.preclose.to_numpy(dtype=float);turn[j,k]=a.turn.to_numpy(dtype=float)/100.;vol[j,k]=a.volume.to_numpy(dtype=float);baoclose[j,k]=a.close.to_numpy(dtype=float)
 # Status remains source metadata even if prices fail; do not certify a trade if cross-source price mismatch.
pd.DataFrame(aud).to_csv(O/'daily_audit.csv',index=False);pd.DataFrame(overlap).to_csv(O/'overlap_audit.csv',index=False)
# Anchor adjusted price on latest verified qtrade traded close, then chain actual daily reference returns.
q0=q0.sort_values(['date','instrument']);od=pd.DatetimeIndex(q0.date.unique());assert q0.instrument.to_numpy().reshape(-1,len(C))[0].tolist()==C
qshape=(len(od),len(C));qc=q0.hfq_close.to_numpy(dtype=float).reshape(qshape);good=(q0.raw_valid&q0.adjustment_valid&(q0.tradestatus=='1')).to_numpy().reshape(qshape)&np.isfinite(qc)
op=np.full(shape,np.nan);cl=op.copy();anchors=0
for k in range(len(C)):
 ix=np.flatnonzero(good[:,k])
 if not len(ix):continue
 ac=qc[ix[-1],k];anchors+=1;broken=False
 for j in range(len(new)):
  if raws['valid'][ni[j],k] and not valid[j,k]:broken=True
  if not valid[j,k] or broken:continue
  rr=ref[j,k]
  if not np.isfinite(rr) or rr<=0:broken=True;continue
  scale=ac/rr;op[j,k]=raws['open'][ni[j],k]*scale;cl[j,k]=raws['close'][ni[j],k]*scale;ac=cl[j,k]
Z=np.load(SRC/'extended_2026.npz');assert list(Z['codes'])==C
g0=valid&np.isfinite(Z['ref'])&(Z['ref']>0)&(ref>0)
rdiff=np.abs(ref[g0]-Z['ref'][g0]);g1=np.isfinite(cl)&np.isfinite(Z['adj_close'])&(Z['adj_close']>0)
old_status=(Z['status']=='0')|(Z['status']=='1');same=old_status&(st!='unknown');status_changes=int((same&(Z['status']!=st)).sum())
# Shared source actual adjusted crosscheck (through Dec9) based on consecutive observations.
S=pq.read_table(R/'dot_late_daily_probe_20270102'/'shared_close.parquet').to_pandas();S=S[(S['product']=='STOCK')&S.instrument.isin(J)&S.adjusted_valid];S.date=pd.to_datetime(S.date);pairs=within1=within10=0;bad=set()
for c,Q in S[S.date>pd.Timestamp('2026-11-20')].groupby('instrument'):
 Q=Q.sort_values('date');ix=new.get_indexer(Q.date);a=cl[ix,J[c]];b=Q.hfq_close.to_numpy();m=np.isfinite(a)&np.isfinite(b)&(b>0)
 for k in range(1,len(a)):
  if m[k-1] and m[k]:
   err=abs(a[k]/a[k-1]-b[k]/b[k-1]);pairs+=1;within1+=err<=.0001;within10+=err<=.001
   if err>.001:bad.add(c)
(O/'adjustment_disagreement_local.json').write_text(json.dumps(sorted(bad)))
np.savez_compressed(O/'verified_extended_2026.npz',dates=np.array(new.strftime('%Y-%m-%d'),dtype='U10'),codes=np.array(C),raw_open=raws['open'][ni],raw_close=raws['close'][ni],amount=raws['amount'][ni],volume_raw=raws['vol_raw'][ni],volume_units=raws['units'][ni],raw_valid=valid,adj_open=op,adj_close=cl,ref=ref,status=st,listed=present,status_age=np.where(st=='unknown',999,0),trading=traded,actual_turn=turn,actual_volume=vol)
res=dict(days=len(meta['files']),new_days=29,provided_rows=sum(x['provider_rows'] for x in aud),new_valid=int(valid.sum()),new_adjusted=int(np.isfinite(cl).sum()),new_status_known=int((st!='unknown').sum()),new_st=int((st=='1').sum()),new_zero_status_traded=int(((st=='0')&traded).sum()),old_snapshot_changes=status_changes,reference_pairs=int(g0.sum()),ref_within_half_tick=int((rdiff<.005).sum()),ref_max=float(rdiff.max()),adjusted_abs_pairs=int(g1.sum()),adj_within10bp=int((np.abs(cl[g1]/Z['adj_close'][g1]-1)<=.001).sum()),anchors=anchors,shared_pairs=pairs,within1bp=int(within1),within10bp=int(within10),disagreement_codes=len(bad),verified_sha=hashlib.sha256((O/'verified_extended_2026.npz').read_bytes()).hexdigest())
(O/'result.json').write_text(json.dumps(res,indent=2));print(res);print(pd.DataFrame(overlap).to_string(index=False));print(pd.DataFrame(aud).tail(5).to_string(index=False))
