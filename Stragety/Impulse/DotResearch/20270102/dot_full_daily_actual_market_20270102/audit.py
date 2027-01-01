from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time,re
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_full_daily_actual_market_20270102';U=R/'dot_all_monthly_universe_20270102';W=R/'dot_weekly_actual_market_20270102'
while not (O/'source_manifest.json').exists():time.sleep(60)
M=json.loads((O/'source_manifest.json').read_text());assert len(M)==1697;A=np.load(U/'raw_daily.npz');Z=np.load(W/'weekly_verified_adjusted.npz');d=pd.DatetimeIndex(pd.to_datetime(A['dates']));assert list(d.strftime('%Y-%m-%d'))==[x['date'] for x in M];local=list(A['codes']);li={c:k for k,c in enumerate(local)}
def iseq(c):return bool(re.fullmatch(r'(sh\.(60|68)|sz\.(00|30))\d{4}',str(c)))
basic=pd.read_csv(R/'dot_historical_listing_age_20270102/stock_basic.csv',dtype=str);C=sorted(set(c for c in basic.code if iseq(c))|set(c for c in local if iseq(c)));ci={c:k for k,c in enumerate(C)};n=len(C);shape=(len(d),n)
prices={k:np.full(shape,np.nan,np.float32) for k in ['open','high','low','close','preclose','turn','peTTM','pbMRQ']};amount=np.full(shape,np.nan,np.float64);volume=np.full(shape,np.nan,np.float64);trade=np.full(shape,-1,np.int8);st=np.full(shape,-1,np.int8);out=[];unknown=[];ref0=Z['ref'];valid=A['valid'];local_data={k:A[k] for k in ['open','high','low','close','vol_raw','units','amount']}
for j,z in enumerate(M):
 p=R/z['path'];b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==z['sha256'];Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});assert len(Q)==z['rows'] and Q.date.nunique()==1 and Q.date.iloc[0]==z['date'] and Q.code.is_unique;Q=Q[Q.code.map(iseq)].copy();un=Q[~Q.code.isin(ci)]
 if len(un):unknown.extend(dict(date=z['date'],code=c) for c in un.code)
 Q=Q[Q.code.isin(ci)].copy();idx=np.array([ci[c] for c in Q.code]);assert Q.tradestatus.isin(['0','1']).all();trade[j,idx]=Q.tradestatus.astype(int);st[j,idx]=pd.to_numeric(Q.isST,errors='coerce').fillna(-1).astype(int)
 for k in prices:
  if k in Q:prices[k][j,idx]=pd.to_numeric(Q[k],errors='coerce').to_numpy()
 amount[j,idx]=pd.to_numeric(Q.amount,errors='coerce');volume[j,idx]=pd.to_numeric(Q.volume,errors='coerce')
 L=Q[Q.code.isin(li)].copy();u=np.array([li[c] for c in L.code]);v=np.array([ci[c] for c in L.code]);actual=L.tradestatus=='1';av=actual.to_numpy();lv=valid[j,u];pair=av&lv;ohl=np.ones(len(L),bool)
 for k in ['open','high','low','close']:ohl&=(np.float32(pd.to_numeric(L[k],errors='coerce').to_numpy())==local_data[k][j,u])
 validref=pair&ohl&np.isfinite(prices['preclose'][j,v])&(prices['preclose'][j,v]>0)&np.isfinite(ref0[j,u])&(ref0[j,u]>0);delta=np.full(len(L),np.nan);delta[validref]=prices['preclose'][j,v[validref]]/ref0[j,u[validref]]-1
 tv=local_data['vol_raw'][j,u]*(np.where(local_data['units'][j,u]==2,100,1));sv=volume[j,v];ta=local_data['amount'][j,u];sa=amount[j,v];vq=pair&(tv>0)&(sv>0);aq=pair&(ta>0)&(sa>0)
 # All source-traded rows with positive price+reference usable, not forced into local universe.
 act=trade[j]==1;good=act&np.isfinite(prices['close'][j])&(prices['close'][j]>0)&np.isfinite(prices['preclose'][j])&(prices['preclose'][j]>0);out.append(dict(date=z['date'],source_rows=len(Q),unknown=len(un),actual=int(act.sum()),actual_return_usable=int(good.sum()),actual_st=int((act&(st[j]==1)).sum()),mapped=len(L),mapped_trade=int(pair.sum()),ohlc_exact=int((pair&ohl).sum()),ohlc_conflict=int((pair&~ohl).sum()),source_trade_local_missing=int((av&~lv).sum()),source_no_trade_local_trade=int((~av&lv).sum()),reference_pairs=int(validref.sum()),reference_10bp=int((abs(delta)<=.001).sum()),reference_5pp_conflicts=int((abs(delta)>.05).sum()),reference_different=int((abs(delta)>1e-7).sum()),vol_1pct=int((abs(sv[vq]/tv[vq]-1)<=.01).sum()),amount_1pct=int((abs(sa[aq]/ta[aq]-1)<=.01).sum())))
 if (j+1)%100==0:print('actual daily audit',j+1,len(M),'mapped rows',sum(x['mapped'] for x in out),flush=True)
A0=pd.DataFrame(out);A0.to_csv(O/'audit_by_date.csv',index=False);pd.DataFrame(unknown,columns=['date','code']).to_csv(O/'outside_basic_local.csv',index=False)
np.savez_compressed(O/'official_daily.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d')),trade=trade,st=st,amount=amount,volume=volume,**prices)
# Point-in-time market breadth: actual observed trade, valid reference, no current ST. Known flat official suspensions are 0 return only for continuity, not counted among the day's trade.
close=prices['close'];ref=prices['preclose'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<=1e-7);lr=np.where(good,np.log(np.maximum(close,1e-10)/np.maximum(ref,1e-10)),np.where(flat,0.,np.nan)).astype(np.float64)
X=pd.DataFrame(lr);roll={h:X.rolling(h,min_periods=h).sum().to_numpy() for h in [1,3,5,10,20,60]};G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);bread=[]
for j,date in enumerate(d):
 for g in [-1,0,1,2,3,4]:
  valid0=good[j]&(st[j]==0)&(G!=g if g>=0 else True);q=dict(date=str(date.date()),excluded_group=g,active=int(valid0.sum()),total_amount=float(np.nansum(amount[j,valid0])),extreme_up=float((lr[j,valid0]>np.log(1.09)).mean()) if valid0.any() else None,extreme_down=float((lr[j,valid0]<np.log(.91)).mean()) if valid0.any() else None,median_r1=float(np.median(lr[j,valid0])) if valid0.any() else None,dispersion=float(np.std(lr[j,valid0])) if valid0.any() else None)
  for h,T in roll.items():
   ok=valid0&np.isfinite(T[j]);q['n'+str(h)]=int(ok.sum());q['b'+str(h)]=float((T[j,ok]>0).mean()) if ok.any() else None
  bread.append(q)
B=pd.DataFrame(bread);B.to_csv(O/'daily_breadth_aggregate.csv',index=False)
S=A0.sum(numeric_only=True).to_dict();res=dict(dates=len(M),codes=len(C),unknown=len(unknown),totals={k:int(v) for k,v in S.items()},official_sha=hashlib.sha256((O/'official_daily.npz').read_bytes()).hexdigest(),breadth_rows=len(B),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest());(O/'result.json').write_text(json.dumps(res,indent=2));print(json.dumps(res,indent=2),flush=True)

