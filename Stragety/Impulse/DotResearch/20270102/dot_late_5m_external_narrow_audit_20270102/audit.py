from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_late_5m_external_narrow_audit_20270102';O.mkdir(exist_ok=True);S=R/'dot_late_5m_external_narrow_source_20270102';U=R/'dot_full_daily_actual_market_20270102';P=R/'dot_baostock_5m_etf_full_20270102'
A=np.load(U/'official_daily_safe.npz',allow_pickle=False);ci={c:k for k,c in enumerate(A['codes'])};di={c:j for j,c in enumerate(A['dates'])};days=[str(d) for d in A['dates'] if d>='2026-08-07'];dpi={d:j for j,d in enumerate(days)};ix=np.array([di[d] for d in days]);a0={k:A[k][ix,:] for k in ['open','high','low','close','preclose','trade','st','volume','amount']}
F=pd.read_csv(S/'frozen_targets.csv');assert len(F)==18;C=['510300']+sorted(set(' '.join(F.picks).split()));cc={c:k for k,c in enumerate(C)};n=len(C);grid=np.r_[575:691:5,785:901:5]
bars=np.full((99,48,n,6),np.nan);obs=np.zeros((99,n),bool);qual=np.zeros((99,n),bool);strict=np.zeros((99,n),bool);price=np.full((99,n),np.nan);ref=price.copy();active=qual.copy();st=qual.copy();out=[]
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);E=ns['F']['510300'].reindex(pd.to_datetime(days));price[:,0]=E.close;ref[:,0]=E.close/(E.adj/ns['F']['510300'].adj.shift(1).reindex(E.index));active[:,0]=True
Q=pd.read_csv(P/'sh.510300_local.csv',dtype={'time':str});Q=Q[Q.date.isin(days)];assert len(Q)==99*48
for d,V in Q.groupby('date'):
 j=dpi[d];x=V[['open','high','low','close','volume','amount']].to_numpy(float);bars[j,:,0]=x;obs[j,0]=True;qual[j,0]=abs(x[-1,3]-price[j,0])<=.0011 and abs(x[:,4].sum()/E.volume.iloc[j]-1)<=.01 and abs(x[:,5].sum()/E.amount.iloc[j]-1)<=.01;strict[j,0]=qual[j,0]
def sym(c):return ('sh.' if c.startswith('6') else 'sz.')+c
for c in C[1:]:
 k=cc[c];j=ci[sym(c)];price[:,k]=a0['close'][:,j];ref[:,k]=a0['preclose'][:,j];active[:,k]=a0['trade'][:,j]==1;st[:,k]=a0['st'][:,j]==1
manifest=json.loads((S/'source_manifest.json').read_text());forfiles={}
for a in manifest:
 p=S/'raw'/a['file'];assert hashlib.sha256(p.read_bytes()).hexdigest()==a['sha'];c=a['symbol'].split('.')[-1]
 if c not in cc:continue
 T=pd.read_csv(p,dtype={'time':str,'code':str});assert len(T)==a['rows']
 for d,V in T.groupby('date'):
  if d not in dpi:continue
  ii=dpi[d];k=cc[c];j=ci[a['symbol']];z=V[['open','high','low','close','volume','amount']].to_numpy(float)
  if obs[ii,k]:assert np.array_equal(bars[ii,:,k],z),('source_overlap_disagreement',c,d);continue
  clk=V.time.str[8:10].astype(int)*60+V.time.str[10:12].astype(int);assert len(V)==48 and np.array_equal(clk.to_numpy(),grid)
  bars[ii,:,k]=z;obs[ii,k]=True;w=z[:,4]>0;avg=z[w,5]/z[w,4];bad=int(((avg<z[w,2]-.011)|(avg>z[w,1]+.011)).sum())
  ce=abs(z[-1,3]-price[ii,k]);he=max(abs(z[:,1].max()-a0['high'][ii,j]),abs(z[:,2].min()-a0['low'][ii,j]));v=a0['volume'][ii,j];aamt=a0['amount'][ii,j];ve=abs(z[:,4].sum()/v-1) if v>0 else np.nan;ae=abs(z[:,5].sum()/aamt-1) if aamt>0 else np.nan
  qual[ii,k]=active[ii,k] and ce<.0051 and ve<=.01 and ae<=.01;strict[ii,k]=qual[ii,k] and he<.011
  out.append(dict(code=c,date=d,actual_trade=bool(active[ii,k]),regular=bool(qual[ii,k]),strict=bool(strict[ii,k]),close_err=ce,hl_err=he,volume_rel=ve,amount_rel=ae,invalid_avg=bad))
coverage=[];events=[]
for z in F.itertuples():
 i=dpi[z.date];end=i+z.hold+5
 for c in z.picks.split():
  k=cc[c];a=active[i:end+1,k];o=obs[i:end+1,k];q=qual[i:end+1,k];missing=int((a&~o).sum());bad=int((a&~q).sum())
  assert qual[i,k] and not st[i,k] and bars[i,5,k,4]>0
  coverage.append(dict(date=z.date,group=z.group,code=c,days=end-i+1,actual=int(a.sum()),observed=int((a&o).sum()),valid=int((a&q).sum()),missing=missing,invalid=bad))
  for j in range(i+1,end+1):
   if active[j,k] and np.isfinite(ref[j,k]) and np.isfinite(price[j-1,k]) and abs(ref[j,k]-price[j-1,k])>.0051:events.append(dict(signal_date=z.date,group=z.group,code=c,ex=days[j],prior_close=price[j-1,k],actual_reference=ref[j,k],gap=ref[j,k]-price[j-1,k]))
# Check independent CSD-like action source, including events so small they round to same price.
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
H=pq.read_table(R/'dot_tdx_gbbq_20270102/gbbq_latest.parquet').to_pandas();H=H[H.category==1];evt=[]
for z in F.itertuples():
 i=dpi[z.date];end=i+z.hold+5;a=int(z.date.replace('-',''));b=int(days[end].replace('-',''))
 for c in z.picks.split():
  for h in H[(H.code==c)&(H.datetime>a)&(H.datetime<=b)].itertuples():
   evt.append(dict(signal_date=z.date,group=z.group,code=c,ex=str(pd.Timestamp(str(h.datetime)).date()),gross_cash_per10=h.hongli_panqianliutong,stock_dividend_per10=h.songgu_qianzongguben,rights_price=h.peigujia_qianzongguben,rights_qty=h.peigu_houzongguben))
T=pd.DataFrame(out);T.to_csv(O/'daily_audit.csv',index=False);V=pd.DataFrame(coverage);V.to_csv(O/'coverage.csv',index=False);pd.DataFrame(events,columns=['signal_date','group','code','ex','prior_close','actual_reference','gap']).to_csv(O/'reference_events.csv',index=False);pd.DataFrame(evt,columns=['signal_date','group','code','ex','gross_cash_per10','stock_dividend_per10','rights_price','rights_qty']).to_csv(O/'gbbq_events.csv',index=False)
np.savez_compressed(O/'external_5m_local.npz',dates=np.array(days,dtype='U10'),codes=np.array(C),bars=bars,observed=obs,quality=qual,strict=strict,price=price,reference=ref,active=active,st=st)
(O/'result.json').write_text(json.dumps(dict(target_groups=len(F),target_seats=len(V),unique_stock_codes=n-1,source_sha=hashlib.sha256((S/'source_manifest.json').read_bytes()).hexdigest(),stock_days=len(T),actual_traded=int(T.actual_trade.sum()),regular=int(T.regular.sum()),strict=int(T.strict.sum()),missing=sum(V.missing),invalid=sum(V.invalid),reference_events=len(events),gbbq_events=len(evt),matrix_sha=hashlib.sha256((O/'external_5m_local.npz').read_bytes()).hexdigest()),indent=2))
print((O/'result.json').read_text(),flush=True);print(pd.DataFrame(events).to_string(index=False),flush=True);print(pd.DataFrame(evt).to_string(index=False),flush=True)


