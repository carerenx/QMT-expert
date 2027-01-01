from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_event_minute_sources_20270102';O=R/'dot_forecast_turnaround_cash_20270102';O.mkdir(exist_ok=True);sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((SRC/'source_manifest.json').read_text());more=json.loads((SRC/'full_candidate_manifest.json').read_text());assert not meta['failures'] and not more['failures'];meta['files']+=more['files']
freeze=json.loads((SRC/'full_candidate_selection.json').read_text());P0=O/'all_candidate_events_local.csv';assert hashlib.sha256(P0.read_bytes()).hexdigest()==freeze['source_sha']
P=pd.read_csv(P0);assert len(P)==149 and P.date.nunique()==44
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C={c:i for i,c in enumerate(A['codes'])};raw={k:A[k] for k in ['open','high','low','close','amount','vol_raw','valid','units']}
codes=set(P.stock)|set(P.matched_stock.dropna());assert set(P.stock)==set(freeze['codes'])
folders=['v64/data','v73/E/data','v73/F/data','v73/C/data','v73/D/data','v84/data','audit72/peer/data'];loc={}
for f in folders:
 a=pd.read_csv(R/f/'audit.csv',dtype={'code':str});loc.update({c:R/f/(c+'.pq') for c in a.loc[a.accepted,'code'] if c!='510300'})
remote={x['code']:x for x in meta['files']}
needed={c:set() for c in codes}
for z in P.itertuples():
 j=D.get_loc(pd.Timestamp(z.date))
 for c in [z.stock,z.matched_stock]:
  if isinstance(c,str):needed[c].update(range(j+1,min(D.searchsorted('2026-08-06')+1,j+1+12+21)))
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

start=D.searchsorted('2021-01-01');end=D.get_loc(pd.Timestamp('2026-08-06'))
def simulate(cap,part,slip,policy):
 cash=float(cap);pos={};recv=0.;lastmark={};navs=[];orders=[];counts=dict(signals=0,planned=0,filled=0,full_slots=0,data_guard=0,blocked=0,corp_issue=0,fees=0.,dividend=0.,expiry_delays=0,slot_value=0.,used_budget=0.)
 plan={}
 for z in P.itertuples():
  if policy!='full' and not isinstance(z.matched_stock,str):continue
  c=z.matched_stock if policy=='matched_control' else z.stock
  j=D.get_loc(pd.Timestamp(z.date))+1
  if j<=end:plan.setdefault(j,[]).append((float(z.impact),c,z.stock))
 for j in range(start,end+1):
  date=D[j]
  for c,w in list(pos.items()):
   ac=action.get((c,date),(0.,0.,0.))
   if ac is None:w['issue']=True;counts['corp_issue']+=1
   else:
    ca,sp,ri=ac
    if ca>0:dv=w['qty']*ca*.8;recv+=dv;counts['dividend']+=dv
    if sp or ri:
     # No independently verified share-sale date, mark economic split if integral but lock the unsupported new share sale.
     new=w['qty']*(1+sp)
     if ri or abs(new-round(new))>1e-6:w['issue']=True;counts['corp_issue']+=1
     else:w['qty']=int(round(new));w['issue']=True;counts['corp_issue']+=1
  wanted=[];budget={};initial_cash=cash
  if j in plan:
   allp=sorted(plan[j],key=lambda a:(-a[0],a[1],a[2]));counts['signals']+=len(allp)
   for _,c,_ in allp:
    if c in pos or c in wanted:continue
    if len(pos)+len(wanted)>=5:counts['full_slots']+=1;continue
    wanted.append(c)
   prevnav=navs[-1]['nav'] if navs else cap;seat=min(prevnav/5,initial_cash/max(len(wanted),1))
   budget={c:seat for c in wanted};counts['slot_value']+=seat*len(wanted);counts['planned']+=len(wanted)
  bought=set()
  if wanted or any(j>=w['due'] for w in pos.values()):
   for m in range(1,61):
    for c in list(pos):
     w=pos[c]
     if j<w['due'] or w['issue']:continue
     k=C[c];v=B.get((c,j))
     if not raw['valid'][j,k]:continue
     if v is None or not v[2] or v[0] is None:counts['data_guard']+=1;continue
     ar,ref,_,old=v
     if old is None or not np.isfinite(ref) or ref<=0:counts['data_guard']+=1;continue
     prev=ar[m-1];bar=ar[m]
     if min(prev[3],bar[2])/ref-1<=-.047 or max(prev[3],bar[1])/ref-1>=.047 or bar[2]<prev[3]*.99:continue
     px=bar[2]*(1-slip);capacity=min(prev[4],bar[4])*part;q=min(w['qty'],int(capacity//100*100))
     if q<=0:continue
     gross=q*px;f=fee(gross,True,date);cash+=gross-f;w['qty']-=q;counts['fees']+=f;orders.append(dict(date=str(date.date()),code=c,side=-1,minute=int(window[m]),qty=q,price=px,fee=f))
     if w['qty']==0:del pos[c]
    for c in wanted:
     if budget[c]<=5 or c in pos and pos[c]['born']!=j or len(pos)>=5 and c not in pos:continue
     k=C[c];v=B.get((c,j))
     if not raw['valid'][j,k]:continue
     if v is None or not v[2] or v[0] is None:counts['data_guard']+=1;continue
     ar,ref,_,old=v
     if old is None or not np.isfinite(ref) or ref<=0:counts['data_guard']+=1;continue
     if str(old.is_st)!='0' or str(old.tradestatus)!='1' or str(old.list_state)!='LISTED':counts['blocked']+=1;continue
     prev=ar[m-1];bar=ar[m]
     if min(prev[3],bar[2])/ref-1<=-.047 or max(prev[3],bar[1])/ref-1>=.047 or bar[1]>prev[3]*1.01:continue
     px=bar[1]*(1+slip);capacity=min(prev[4],bar[4])*part;maxb=min(cash,budget[c]);q=min(int(capacity//100*100),int(max(0,maxb-5)/px//100*100))
     while q>0 and q*px+fee(q*px,False,date)>maxb:q-=100
     if q<=0:continue
     gross=q*px;f=fee(gross,False,date);cash-=gross+f;budget[c]-=gross+f;counts['fees']+=f;bought.add(c)
     if c in pos:pos[c]['qty']+=q
     else:pos[c]=dict(qty=q,born=j,due=j+12,issue=False)
     assert cash>=-1e-6 and len(pos)<=5
     orders.append(dict(date=str(date.date()),code=c,side=1,minute=int(window[m]),qty=q,price=px,fee=f))
  if wanted:counts['used_budget']+=seat*len(wanted)-sum(budget.values());counts['filled']+=len(bought)
  counts['expiry_delays']+=sum(j>=w['due'] for w in pos.values())
  mark=0.
  for c,w in pos.items():
   k=C[c];q=raw['close'][j,k]
   if raw['valid'][j,k] and np.isfinite(q) and q>0:lastmark[c]=float(q)
   if c not in lastmark:w['issue']=True;counts['corp_issue']+=1;continue
   mark+=w['qty']*lastmark[c]
  navs.append(dict(date=str(date.date()),nav=cash+recv+mark,cash=cash,receivable=recv,held=len(pos),due=sum(j>=w['due'] for w in pos.values())))
 counts['end_held']=len(pos);counts['end_due']=sum(end>=w['due'] for w in pos.values());counts['end_receivable']=recv
 return pd.DataFrame(navs),counts,pd.DataFrame(orders)
rows=[];curves=[];trades=[];fills=[]
for capital in [30000,50000]:
 for part,slip in [(.01,.002),(.005,.003)]:
  for pol in ['full','matched_event','matched_control']:
   Q,C0,F0=simulate(capital,part,slip,pol);ret=Q.nav.pct_change();ret.iloc[0]=Q.nav.iloc[0]/capital-1
   for per,m in [('early',Q.date<'2024-01-01'),('recent',Q.date>='2024-01-01'),('all',np.ones(len(Q),bool))]:
    v=ret[m];eq=np.r_[1,np.cumprod(1+v)];rows.append(dict(capital=capital,participation=part,slip=slip,policy=pol,period=per,days=len(v),total=eq[-1]-1,annual=eq[-1]**(252/len(v))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),cash_mean=(Q.cash[m]/Q.nav[m]).mean(),active_days=int((Q.held[m]>0).sum())))
   k=dict(capital=capital,participation=part,slip=slip,policy=pol);curves.append(Q.assign(**k));trades.append(dict(**k,**C0));fills.append(F0.assign(**k));print(k,Q.nav.iloc[-1],flush=True)
S=pd.DataFrame(rows);S.to_csv(O/'summary.csv',index=False);pd.concat(curves).to_csv(O/'curves.csv',index=False);pd.DataFrame(trades).to_csv(O/'trades_summary.csv',index=False);pd.concat(fills).to_csv(O/'orders_local.csv',index=False);print(S.to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(full_events=len(P),matched_events=int(P.matched_stock.notna().sum()),source_codes=len(sources),accounts=len(trades),source_sha=freeze['source_sha'],added_files=len(more['files']),price_coverage_days=int(pd.DataFrame(qa).ok.sum()),price_total_days=len(qa)),indent=2))
