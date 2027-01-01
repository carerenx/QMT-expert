from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_event_minute_sources_20270102';O=R/'dot_forecast_turnaround_minute_20270102';O.mkdir(exist_ok=True);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((SRC/'source_manifest.json').read_text());freeze=json.loads((SRC/'frozen_events.json').read_text());P0=R/'dot_forecast_event_state_20270102'/'paths.csv';assert hashlib.sha256(P0.read_bytes()).hexdigest()==freeze['source_sha']
P=pd.read_csv(P0);P=P[(P.h==12)&(P.kind=='forecast')&(P.category=='turnaround')&(P.state=='bear')&(P.reaction=='positive')&(P.date<='2026-08-06')].copy();assert len(P)==101
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C={c:i for i,c in enumerate(A['codes'])};raw={k:A[k] for k in ['open','high','low','close','amount','vol_raw','valid','units']}
codes=set(P.stock)|set(P.matched_stock);assert codes==set(freeze['stock_codes'])
folders=['v64/data','v73/E/data','v73/F/data','v73/C/data','v73/D/data','v84/data','audit72/peer/data'];loc={}
for f in folders:
 a=pd.read_csv(R/f/'audit.csv',dtype={'code':str});loc.update({c:R/f/(c+'.pq') for c in a.loc[a.accepted,'code'] if c!='510300'})
remote={x['code']:x for x in meta['files']}
needed={c:set() for c in codes}
for z in P.itertuples():
 j=D.get_loc(pd.Timestamp(z.date))
 for c in [z.stock,z.matched_stock]:needed[c].update(range(j+1,j+1+12+6))
# Retrieve supplied date-specific state/reference fields only for candidates, no data outside requested range.
W=[];v=R/'dot_wide_daily_20270102'
for p in sorted(v.glob('historical_daily_*.parquet')):
 q=pq.read_table(p,columns=['instrument','date','preclose','tradestatus','is_st','list_state'],filters=[('instrument','in',sorted(codes))]).to_pandas();q.date=pd.to_datetime(q.date);W.append(q)
W=pd.concat(W).set_index(['date','instrument']);assert not W.index.duplicated().any()
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[(GB.category==1)&GB.market.isin([0,1])&(GB.datetime>=20210101)&(GB.datetime<=20260806)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB=GB[GB.instrument.isin(codes)];GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d');GB=GB.drop_duplicates(['instrument','date','hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben'])
action={}
for (c,t),q in GB.groupby(['instrument','date']):
 if len(q)!=1:action[c,t]=None
 else:
  a=q.iloc[0];action[c,t]=(float(a.hongli_panqianliutong)/10,float(a.songgu_qianzongguben)/10,float(a.peigu_houzongguben)/10)
minutes=np.r_[570:691,781:901];window=np.arange(600,661);B={};qa=[];sources=[]
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
for n,c in enumerate(sorted(codes)):
 pp=loc.get(c[3:]);typ='local'
 if pp is None:
  typ='remote';e=remote.get(c);pp=SRC/'raw'/(c+'.parquet')
  if e is None or not pp.exists():sources.append(dict(code=c,source='missing',events_days=len(needed[c])));continue
  assert pp.stat().st_size==e['bytes'] and digest(pp)==e['sha256']
 f=pq.ParquetFile(pp);lo=D[min(needed[c])];hi=D[max(needed[c])]+pd.Timedelta(days=1)
 # Only read row groups whose actual timestamp range intersects requested data.
 i0=f.schema_arrow.names.index('timestamp');rgs=[]
 for i in range(f.metadata.num_row_groups):
  a=f.metadata.row_group(i).column(i0).statistics
  if a is None or a.max>=lo and a.min<hi:rgs.append(i)
 if not rgs:continue
 q=f.read_row_groups(rgs,columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();q=q[(q.timestamp>=lo)&(q.timestamp<hi)].copy();q['date']=q.timestamp.dt.normalize()
 k=C[c];sources.append(dict(code=c,source=typ,sha256=digest(pp),bytes=pp.stat().st_size,events_days=len(needed[c])))
 for date,g in q.groupby('date'):
  if date not in D:continue
  j=D.get_loc(date)
  if j not in needed[c]:continue
  g=g.sort_values('timestamp');times=(g.timestamp.dt.hour*60+g.timestamp.dt.minute).to_numpy();arr=g[['open','high','low','close','volume','turnover']].to_numpy(dtype=float)
  # Require actual recorded execution window, no interpolation of missing quotes.
  wi=np.flatnonzero(np.isin(times,window));full=len(wi)==61 and np.array_equal(times[wi],window)
  if not len(arr):continue
  official=np.array([raw[x][j,k] for x in ['open','high','low','close']]);ohl=np.array([arr[0,0],np.max(arr[:,1]),np.min(arr[:,2]),arr[-1,3]])
  ticks=np.max(abs(ohl-official))/.01;vol0=float(raw['vol_raw'][j,k])*(100 if raw['units'][j,k]==2 else 1);am0=float(raw['amount'][j,k])
  vr=abs(arr[:,4].sum()/vol0-1) if vol0>0 else np.inf;ar=abs(arr[:,5].sum()/am0-1) if am0>0 else np.inf
  ok=bool(raw['valid'][j,k] and full and not g.timestamp.duplicated().any() and np.isfinite(arr).all() and (arr[:,:4]>0).all() and (arr[:,4:]>=0).all() and ticks<=1.05 and vr<=.01 and ar<=.01)
  status=W.loc[(date,c)] if (date,c) in W.index else None;ref=float(status.preclose) if status is not None else np.nan
  B[c,j]=(arr[wi] if full else None,ref,ok,status)
  qa.append(dict(code=c,date=str(date.date()),source=typ,bars=len(arr),window=len(wi),max_ticks=ticks,volume_rel=vr,amount_rel=ar,ok=ok))
 if (n+1)%25==0:print('audited minute event codes',n+1,len(codes),flush=True)
pd.DataFrame(sources).to_csv(O/'source_audit_local.csv',index=False);pd.DataFrame(qa).to_csv(O/'day_audit_local.csv',index=False)
def fee(gross,sell,day):return max(5.,gross*.0003)+(gross*(.001 if day<pd.Timestamp('2023-08-28') else .0005) if sell else 0.)
def sim(c,j,part,slip):
 entry=j+1;due=entry+12;last=due+5;cash=10000.;pos=0;recv=0.;miss=0;blocked=0;guard=False;issue=False;fees=0.;buyqty=0;nav=[];fills=[];lastmark=0.
 for i in range(entry,last+1):
  date=D[i];k=C[c]
  if pos:
   ac=action.get((c,date),(0.,0.,0.))
   if ac is None:issue=True
   else:
    ca,sp,ri=ac
    if sp or ri:issue=True
    if ca>0:recv+=pos*ca*.8
  if i==entry or i>=due and pos:
   v=B.get((c,i))
   if not raw['valid'][i,k]:
    old=W.loc[(date,c)] if (date,c) in W.index else None
    if old is not None and (str(old.tradestatus)=='0' or str(old.list_state)!='LISTED'):blocked+=1
    else:guard=True;miss+=1
   elif v is None or not v[2] or v[0] is None:
    guard=True;miss+=1
   elif issue:guard=True
   else:
    ar,ref,_,status=v
    if status is None or not np.isfinite(ref) or ref<=0:guard=True;miss+=1
    elif i==entry and (str(status.is_st)!='0' or str(status.tradestatus)!='1' or str(status.list_state)!='LISTED'):blocked+=1
    else:
     for m in range(1,61):
      prev=ar[m-1];bar=ar[m];sell=(i>=due)
      if min(prev[3],bar[2])/ref-1<=-.047 or max(prev[3],bar[1])/ref-1>=.047:continue
      if not sell and bar[1]>prev[3]*1.01 or sell and bar[2]<prev[3]*.99:continue
      vcap=min(prev[4],bar[4])*part;px=(bar[2]*(1-slip) if sell else bar[1]*(1+slip))
      if sell:n=min(pos,int(vcap//100*100))
      else:
       n=min(int(vcap//100*100),int(max(0,cash-5)/px//100*100))
       while n>0 and n*px+fee(n*px,False,date)>cash:n-=100
      if n<=0:continue
      gross=n*px;f=fee(gross,sell,date);cash+=gross-f if sell else -gross-f;pos+=-n if sell else n;fees+=f
      if not sell:buyqty+=n
      assert cash>=-1e-6 and pos>=0
      fills.append(dict(day=str(date.date()),minute=int(window[m]),side=-1 if sell else 1,qty=n,price=px,fee=f,cap=vcap))
      if sell and pos==0:break
  q=raw['close'][i,k]
  if np.isfinite(q) and q>0 and raw['valid'][i,k]:lastmark=float(q)
  if pos and lastmark<=0:guard=True
  nav.append(cash+recv+pos*lastmark)
  if i>=due and not pos:break
 return dict(ret_mark=nav[-1]/10000-1,cash_return=cash/10000-1,receivable=recv,remaining=pos,settled=pos==0 and not issue,buyqty=buyqty,guard=guard,missing=miss,blocked=blocked,corp_issue=issue,fees=fees,dd=float((np.array([10000]+nav)/np.maximum.accumulate([10000]+nav)-1).min())),fills
rows=[];fr=[]
for z in P.itertuples():
 j=D.get_loc(pd.Timestamp(z.date))
 for part,slip in [(.01,.002),(.005,.003)]:
  for arm,c in [('event',z.stock),('control',z.matched_stock)]:
   a,f=sim(c,j,part,slip);run=f'{z.date}/{z.stock}/{arm}/{part}';rows.append(dict(run=run,stock=z.stock,code=c,date=z.date,announcement=z.announcement,arm=arm,participation=part,slip=slip,daily_proxy=z.net if arm=='event' else z.control,**a));fr.extend([dict(run=run,**x) for x in f])
S=pd.DataFrame(rows);S.to_csv(O/'rounds.csv',index=False);pd.DataFrame(fr).to_csv(O/'fills_local.csv',index=False)
X=S[S.arm=='event'].merge(S[S.arm=='control'],on=['stock','date','participation','slip'],suffixes=('_event','_control'),validate='one_to_one');X['delta']=X.ret_mark_event-X.ret_mark_control;X['daily_delta']=X.daily_proxy_event-X.daily_proxy_control;X['clean']=X.settled_event&X.settled_control&~X.guard_event&~X.guard_control
out=[]
for sc,Z in [('all_mark',X),('clean',X[X.clean])]:
 for per,W0 in [('all',Z),('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01'])]:
  for part,Q0 in W0.groupby('participation'):
   Q=Q0.groupby('date')[['ret_mark_event','ret_mark_control','delta','daily_delta','daily_proxy_event']].mean();a=Q.delta.to_numpy()
   out.append(dict(scope=sc,period=per,participation=part,pairs=len(Q0),dates=len(Q),net=Q.ret_mark_event.mean(),control=Q.ret_mark_control.mean(),delta=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,daily_delta=Q.daily_delta.mean(),daily_net=Q.daily_proxy_event.mean(),filled=int((Q0.buyqty_event>0).sum()),unsettled=int((~Q0.settled_event).sum()),guard=int(Q0.guard_event.sum())))
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False);print(U.to_string(index=False,float_format=lambda x:f'{x:.4f}'))
qa=pd.DataFrame(qa);z=dict(events=len(P),sources=len(sources),verified_source_days=int(qa.ok.sum()),all_source_days=len(qa),paths=len(S),actual_model_fills=len(fr),clean_pairs=int(X.clean.sum()),unsettled=int((~S.settled).sum()),guard=int(S.guard.sum()),source_sha=hashlib.sha256((SRC/'source_manifest.json').read_bytes()).hexdigest())
(O/'result.json').write_text(json.dumps(z,indent=2));print(z)
