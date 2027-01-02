from pathlib import Path
import numpy as np,pandas as pd,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_late_5m_external_narrow_source_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='three new historical 5m events 2026-09-22 jump, 10-09 dip, 10-27 dip; six disjoint previously fixed groups E,F,C,D,V84,peer72 (867 historical coverage-selected stocks). Compute frozen older10 of20 momentum for jump, prior20 vol for dip, using actual raw close/preclose, true prior turnover, current non-ST; no future price/return selection. Query actual 5m signal day in deterministic rank sequence until five actual 10am eligible per group. Freeze all 90 target assignments and record rejected higher ranks, then fetch future actual 5m bars only for targets within 3/12 day plus five-session exit buffer, 1.5s minimum pause; stop if source denial or unexpected error. No claim of true 1m.',source='full actual BaoStock daily + documented public 5m endpoint, existing fixed historical universe not actual forward sample membership; actual signal dates not used in older research before 5m source discovery')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));A=np.load(U/'official_daily_safe.npz',allow_pickle=False);C=A['codes'].tolist();D=A['dates'].tolist();ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};close=A['close'];ref=A['preclose'];trade=A['trade'];st=A['st'];amount=A['amount']
gr=[('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)];groups={};allcodes=set()
for g,path,n in gr:
 q=pd.read_csv(R/path/'audit.csv',dtype={'code':str});names=sorted(c for c in q.loc[q.accepted,'code'] if c!='510300');assert len(names)==n and not set(names)&allcodes;allcodes.update(names);groups[g]=names
assert len(allcodes)==867
events=[('2026-09-22','jump',3),('2026-10-09','dip',12),('2026-10-27','dip',12)]
def sym(c):return ('sh.' if c.startswith('6') else 'sz.')+c
rank=[];orders={}
for date,mode,h in events:
 j=di[date]
 for g,names in groups.items():
  rows=[]
  for c in names:
   k=ci.get(sym(c))
   if k is None:continue
   z=close[j-20:j,k];r=ref[j-20:j,k];tt=trade[j-20:j,k];valid=np.isfinite(z)&np.isfinite(r)&(z>0)&(r>0)&((tt==1)|((tt==0)&(abs(z/r-1)<1e-7)))
   if not valid.all() or not np.isfinite(amount[j-20:j,k]).all() or np.median(amount[j-20:j,k])<1e8 or st[j,k]!=0 or not np.isfinite(ref[j,k]) or ref[j,k]<=0:continue
   rr=np.log(z.astype(np.float64)/r.astype(np.float64));score=float(np.std(rr,ddof=1) if mode=='dip' else rr[:10].sum());rows.append(dict(code=c,symbol=sym(c),score=score,prior20_amount=float(np.median(amount[j-20:j,k])),ref=float(ref[j,k]),actual_st=int(st[j,k])))
  rows=sorted(rows,key=lambda x:(-x['score'],x['code']));assert len(rows)>=10
  orders[(date,g)]=rows
  for k,z in enumerate(rows):rank.append(dict(date=date,group=g,mode=mode,rank=k+1,**z))
pd.DataFrame(rank).to_csv(O/'ranked_before_quote_local.csv',index=False)
sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
fields='date,time,code,open,high,low,close,volume,amount,adjustflag';g0=np.r_[575:691:5,785:901:5];obs=[];man=[];targets=[];lg=bs.login();assert lg.error_code=='0'
def get(c,a,b):
 f=raw/(c+'_'+a+'_'+b+'.csv')
 if f.exists():Q=pd.read_csv(f,dtype={'code':str,'time':str})
 else:
  q=bs.query_history_k_data_plus(c,fields,start_date=a,end_date=b,frequency='5',adjustflag='3');t=[]
  while q.error_code=='0' and q.next():t.append(q.get_row_data())
  assert q.error_code=='0',(c,a,b,q.error_code,q.error_msg);Q=pd.DataFrame(t,columns=q.fields if len(q.fields) else fields.split(','));Q.to_csv(f,index=False);time.sleep(1.5)
 man.append(dict(symbol=c,start=a,end=b,rows=len(Q),file=f.name,sha=hashlib.sha256(f.read_bytes()).hexdigest()))
 return Q
try:
 for date,mode,h in events:
  j=di[date]
  for g,names in groups.items():
   picks=[]
   for i,z in enumerate(orders[(date,g)]):
    c=z['symbol'];Q=get(c,date,date)
    valid=False;reason='missing';p=vol=np.nan
    if len(Q)==48:
     clk=Q.time.str[8:10].astype(int)*60+Q.time.str[10:12].astype(int);assert np.array_equal(clk,g0) and Q.date.nunique()==1
     if trade[j,ci[c]]!=1:reason='source_no_trade'
     else:
      r=Q.iloc[5];p=float(r.close);vol=float(r.volume);dc=float(Q.close.iloc[-1]);dy=float(close[j,ci[c]])
      if abs(dc-dy)>.0051:reason='daily_close_conflict'
      elif vol<=0:reason='no5mvolume'
      elif not 3<p<90 or abs(p/z['ref']-1)>=.093:reason='price_ineligible'
      else:valid=True;reason='eligible'
    elif len(Q):reason='bad_grid'
    obs.append(dict(date=date,mode=mode,group=g,rank=i+1,code=z['code'],actual5m_price=p,volume=vol,valid=valid,reason=reason))
    if valid:picks.append(z['code'])
    if len(picks)==5:break
   assert len(picks)==5,(date,g,len(picks))
   targets.append(dict(date=date,group=g,mode=mode,hold=h,picks=' '.join(picks),queried=i+1))
   pd.DataFrame(obs).to_csv(O/'observed_rank_local.csv',index=False);pd.DataFrame(targets).to_csv(O/'targets_partial.csv',index=False);(O/'manifest_partial.json').write_text(json.dumps(man,indent=2));print('frozen group',date,g,len(picks),'queried',i+1,flush=True)
 # As of this point no future bars requested. Commit frozen ranks and source hash first.
 pd.DataFrame(targets).to_csv(O/'frozen_targets.csv',index=False);(O/'freeze.json').write_text(json.dumps(dict(target_rows=len(targets),seats=sum(len(z['picks'].split()) for z in targets),sha=hashlib.sha256((O/'frozen_targets.csv').read_bytes()).hexdigest(),rank_source_sha=hashlib.sha256((O/'ranked_before_quote_local.csv').read_bytes()).hexdigest(),signal_queries=len(man)),indent=2))
 for t in targets:
  j=di[t['date']];a=D[j+1];b=D[j+t['hold']+5]
  for c0 in t['picks'].split():
   c=sym(c0);Q=get(c,a,b);assert not Q.duplicated(['date','time']).any()
  (O/'manifest_partial.json').write_text(json.dumps(man,indent=2));print('fixtures',t['date'],t['group'],flush=True)
finally:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(man,indent=2));(O/'result.json').write_text(json.dumps(dict(target_groups=len(targets),seats=90,files=len(man),rows=sum(z['rows'] for z in man),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2));print('complete',len(man),flush=True)

