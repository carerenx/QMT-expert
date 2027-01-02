from pathlib import Path
import numpy as np,pandas as pd,sys,socket,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_historical_constituent_true_5m_source_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_audit_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='actual old stock 5m coverage established by six successful daily-audited probes from 2020-26. Use all frozen 2020 extension, 41 native qualified old exact1m and 4 new late actual5m event dates; dynamic prior-month historical HS300/ZZ500 members, mainboard only (sh.60,sz.00) to preserve original 100-share minimum/10% guard, no STAR/ChiNext. Prior20 actual reference return volatility for dip and older10 log momentum for jump, previous liquidity>=1e8, prior20 continuity, current known ST and preclose. True 10am five-minute completed bar price 3-90, actual volume, <9.3% ref gap. Rank signal-day quotes sequentially, no future-bar outcomes in selection, only first six records. Later audit entire signal/trade day, no substitution after full-day data quality. Reject event if prior snapshot incomplete; report all exclusions. Freeze all selected targets before fetching any future fixtures. Future 3/12-day hold+5 sessions actual stock 5m. No fabricated 1m.',source='documented public BaoStock 5m raw adjustflag3, public historical monthly membership and full actual daily. 2s minimum delay after successful query; resume only cached verified target freeze after connection EOF, fail closed; no retries on explicit denial, stop on source error or denial. No concurrent BaoStock session.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
A=np.load(U/'official_daily_safe.npz');M=np.load(P/'membership_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();assert M['dates'].tolist()==D and M['codes'].tolist()==C;membership=M['membership'];req=M['request'];ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};close=A['close'];ref=A['preclose'];trade=A['trade'];st=A['st'];amount=A['amount'];validboard=np.array([c.startswith('sh.60') or c.startswith('sz.00') for c in C])
B=pd.read_csv(P/'breadth.csv');Q5=B[B.h==5].pivot(index='date',columns='index',values='breadth');Q20=B[B.h==20].pivot(index='date',columns='index',values='breadth');F=pd.read_csv(U/'daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].set_index('date')
X=pd.read_csv(R/'v306/rounds.csv',dtype={'start':str});X=X[X.qualified==1];events=[dict(date=str(pd.Timestamp(x.start).date()),mode=x.mode,cohort='old_exact') for x in X.itertuples()]
Q=pd.read_csv(R/'dot_actual_breadth_2020_minute_budget_20270102/rounds.csv');Q=Q[(Q.group=='original')&(Q.variant=='base')&(Q.capital==50000)&(Q.pressure=='strict')]
events.extend(dict(date=z.start,mode=z.mode,cohort='2020_extra') for z in Q.itertuples())
Q=pd.read_csv(R/'dot_baostock_5m_native_stock_gap_audit_20270102/rank_summary.csv');events.extend(dict(date=z.date,mode=z.mode,cohort='late_5m') for z in Q.itertuples());events=sorted(events,key=lambda z:z['date']);assert len(set(z['date'] for z in events))==len(events)
rank=[];rankmap={};skip=[];ev0=[]
for z in events:
 date=z['date'];mode=z['mode'];j=di[date];prior=D[j-1];h=12 if mode=='dip' else 3
 if j<20 or prior not in Q5.index or prior not in Q20.index or j+h+5>=len(D) or req[j-1,2]=='2021-09-30':
  skip.append(dict(date=date,mode=mode,reason='prior_or_exit_coverage_or_incomplete_membership'));continue
 b=np.array([Q5.loc[prior,'hs300'],Q5.loc[prior,'zz500']]);b20=np.array([Q20.loc[prior,'hs300'],Q20.loc[prior,'zz500']])
 if not np.isfinite(np.r_[b,b20]).all():skip.append(dict(date=date,mode=mode,reason='breadth_coverage'));continue
 q=close[j-20:j];r=ref[j-20:j];valid=np.isfinite(q)&np.isfinite(r)&(q>0)&(r>0)&((trade[j-20:j]==1)|((trade[j-20:j]==0)&(abs(q/r-1)<1e-7)));ok=valid.all(0)&validboard&np.isfinite(amount[j-20:j]).all(0)&(np.nanmedian(amount[j-20:j],axis=0)>=1e8)&(st[j]==0)&np.isfinite(ref[j])&(ref[j]>0)
 rr=np.log(q.astype(float)/r.astype(float));scores=np.std(rr,axis=0,ddof=1) if mode=='dip' else rr[:10].sum(0)
 sel='hs300' if (b[0]<=b[1] if mode=='dip' else b20[0]>=b20[1]) else 'zz500'
 zz=dict(**z,hold=h,prior=prior,prior_b5=float(F.loc[prior,'b5']),b5_300=b[0],b5_500=b[1],b20_300=b20[0],b20_500=b20[1],state_pool=sel,request_300=req[j-1,1],request_500=req[j-1,2]);ev0.append(zz)
 for g,k0 in [('hs300',1),('zz500',2)]:
  ix=np.flatnonzero(ok&membership[j-1,:,k0]&np.isfinite(scores));ix=sorted(ix,key=lambda k:(-scores[k],C[k]));assert len(ix)>=10,(date,g,len(ix))
  rankmap[date,g]=ix
  for n,k in enumerate(ix):rank.append(dict(date=date,mode=mode,group=g,rank=n+1,code=C[k][3:],symbol=C[k],score=float(scores[k]),prior20_amount=float(np.median(amount[j-20:j,k])),ref=float(ref[j,k])))
pd.DataFrame(rank).to_csv(O/'ranks_before_quote.csv',index=False);pd.DataFrame(ev0).to_csv(O/'events.csv',index=False);pd.DataFrame(skip,columns=['date','mode','reason']).to_csv(O/'skipped.csv',index=False)
sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
# Public library loops forever when peer sends EOF; fail closed on EOF or timeout.
class EOFCheckedSocket(socket.socket):
 def recv(self,*a,**k):
  out=super().recv(*a,**k)
  if not out:raise ConnectionError('public source closed the socket')
  return out
socket.socket=EOFCheckedSocket
oldfreeze=json.loads((O/'freeze.json').read_text()) if (O/'freeze.json').exists() else None
fields='date,time,code,open,high,low,close,volume,amount,adjustflag';g0=np.r_[575:691:5,785:901:5];obs=[];man=[];targets=[];lg=bs.login();assert lg.error_code=='0'
def get(c,a,b):
 f=raw/(c+'_'+a+'_'+b+'.csv')
 if f.exists():Q=pd.read_csv(f,dtype={'code':str,'time':str})
 else:
  q=bs.query_history_k_data_plus(c,fields,start_date=a,end_date=b,frequency='5',adjustflag='3');t=[]
  while q.error_code=='0' and q.next():t.append(q.get_row_data())
  assert q.error_code=='0',(c,a,b,q.error_code,q.error_msg);Q=pd.DataFrame(t,columns=q.fields if len(q.fields) else fields.split(','));Q.to_csv(f,index=False);time.sleep(2.0)
 man.append(dict(symbol=c,start=a,end=b,rows=len(Q),file=f.name,sha=hashlib.sha256(f.read_bytes()).hexdigest()));return Q
try:
 for z in ev0:
  date=z['date'];j=di[date]
  for g in ['hs300','zz500']:
   picks=[]
   for n,k in enumerate(rankmap[date,g]):
    c=C[k];Q=get(c,date,date);valid=False;reason='missing';p=vol=np.nan
    if len(Q)>=6:
     r=Q.iloc[:6];clk=r.time.str[8:10].astype(int)*60+r.time.str[10:12].astype(int)
     if not np.array_equal(clk,g0[:6]):reason='bad_signal_grid'
     else:
      p=float(r.close.iloc[-1]);vol=float(r.volume.iloc[-1])
      if vol<=0:reason='no5mvolume'
      elif not 3<p<90 or abs(p/ref[j,k]-1)>=.093:reason='price_ineligible'
      else:valid=True;reason='eligible'
    obs.append(dict(date=date,mode=z['mode'],group=g,rank=n+1,code=c[3:],actual5m_price=p,volume=vol,valid=valid,reason=reason))
    if valid:picks.append(c[3:])
    if len(picks)==5:break
   if len(picks)!=5:raise RuntimeError(('insufficient real 10am quotes',date,g,len(picks)))
   targets.append(dict(**z,group=g,picks=' '.join(picks),queried=n+1));pd.DataFrame(obs).to_csv(O/'observed_rank.csv',index=False);pd.DataFrame(targets).to_csv(O/'targets_partial.csv',index=False);(O/'manifest_partial.json').write_text(json.dumps(man,indent=2));print('target',date,g,n+1,'groups',len(targets),flush=True)
 pd.DataFrame(targets).to_csv(O/'frozen_targets.csv',index=False);(O/'freeze.json').write_text(json.dumps(dict(target_rows=len(targets),seats=sum(len(z['picks'].split()) for z in targets),sha=hashlib.sha256((O/'frozen_targets.csv').read_bytes()).hexdigest(),rank_sha=hashlib.sha256((O/'ranks_before_quote.csv').read_bytes()).hexdigest(),signal_queries=len(man)),indent=2))
 if oldfreeze is not None:assert oldfreeze==json.loads((O/'freeze.json').read_text()), 'frozen targets changed'
 for t in targets:
  j=di[t['date']];a=D[j+1];b=D[j+t['hold']+5]
  for c0 in t['picks'].split():
   c=('sh.' if c0.startswith('6') else 'sz.')+c0;Q=get(c,a,b);assert not Q.duplicated(['date','time']).any()
  (O/'manifest_partial.json').write_text(json.dumps(man,indent=2));print('fixture',t['date'],t['group'],len(man),flush=True)
finally:bs.logout()
(O/'source_manifest.json').write_text(json.dumps(man,indent=2));(O/'result.json').write_text(json.dumps(dict(target_groups=len(targets),dates=len(ev0),skipped=len(skip),seats=sum(len(z['picks'].split()) for z in targets),files=len(man),rows=sum(z['rows'] for z in man),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2));print('complete',len(man),flush=True)

