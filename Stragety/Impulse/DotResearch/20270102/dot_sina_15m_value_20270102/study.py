from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sina_15m_value_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((O/'source_manifest.json').read_text());assert not meta['failures'] and len(meta['files'])==71
sel=json.loads((O/'frozen_selection.json').read_text());prev=R/'dot_quarterly_value_extra_time_20270102'/'paths.csv';assert hashlib.sha256(prev.read_bytes()).hexdigest()==sel['source_sha']
P=pd.read_csv(prev);P=P[(P.scope=='fresh_status')&(P.period=='late_2026')&(P.h==40)&P.complete&((P.policy=='value')|((P.state!='bear')&(P.policy=='nonbear_lowvol')))].copy();assert len(P)==sel['plans']==21
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C={c:i for i,c in enumerate(A['codes'])};raw={k:A[k] for k in ['open','high','low','close','amount','vol_raw','valid','units']}
# Real 2026 as-of listing and ST flags; at post-Nov dates use conservative 4.7% guard and stale-status qualifier.
W=pq.read_table(R/'dot_wide_daily_20270102'/'historical_daily_2026.parquet',columns=['instrument','date','preclose','tradestatus','is_st','list_state']).to_pandas();W.date=pd.to_datetime(W.date);W=W[W.instrument.isin({c[:2]+'.'+c[2:] for c in sel['codes']})].set_index(['date','instrument'])
Z=np.load(R/'dot_tdx_daily_20270102'/'extended_2026.npz');nd=pd.DatetimeIndex(pd.to_datetime(Z['dates']));assert list(Z['codes'])==list(A['codes'])
# ETF original raw daily from independently checked Tencent; no estimated prices.
z=(R/'dot_etf_new_time_20270102'/'510300_tx.json').read_text(encoding='utf8');q=json.loads(z[z.index('{'):].rstrip(';\r\n '))['data']['sh510300']['day'];EF=pd.DataFrame([[x[0],float(x[1]),float(x[3]),float(x[4]),float(x[2]),float(x[5])*100,float(x[8])*1e4] for x in q],columns=['date','open','high','low','close','volume','amount']);EF.date=pd.to_datetime(EF.date);EF=EF.set_index('date')
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[(GB.category==1)&(GB.datetime>=20260701)&(GB.datetime<=20261231)&GB.market.isin([0,1])].copy();GB['instrument']=np.where(GB.market==1,'sh','sz')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d');GB=GB.drop_duplicates(['instrument','date','hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben']);assert not GB[GB.instrument.isin(sel['codes'])].duplicated(['instrument','date']).any()
actions={(x.instrument,x.date):(float(x.hongli_panqianliutong)/10,float(x.songgu_qianzongguben)/10,float(x.peigu_houzongguben)/10) for x in GB.itertuples() if x.instrument in sel['codes']}
etfac=pd.read_csv(R/'dot_etf_expansion_20270102/'/'actions_parsed.csv',dtype={'code':str});assert etfac[(etfac.code=='510300')&(etfac.date>='2026-09-03')].empty
expected=['09:45:00','10:00:00','10:15:00','10:30:00','10:45:00','11:00:00','11:15:00','11:30:00','13:15:00','13:30:00','13:45:00','14:00:00','14:15:00','14:30:00','14:45:00','15:00:00'];B={};quality=[]
for e in meta['files']:
 c=e['code'];z=json.loads((O/'raw'/(c+'.json')).read_text());b=z['body'].encode();assert hashlib.sha256(b).hexdigest()==e['sha256'];Q=pd.DataFrame(json.loads(b));Q['time']=pd.to_datetime(Q.day);Q['date']=Q.time.dt.normalize()
 for k in ['open','high','low','close','volume','amount']:Q[k]=pd.to_numeric(Q[k],errors='coerce')
 assert not Q.time.duplicated().any() and Q.time.is_monotonic_increasing
 for date,g in Q.groupby('date'):
  if len(g)!=16 or list(g.time.dt.strftime('%H:%M:%S'))!=expected or date not in D:continue
  arr=g[['open','high','low','close','volume','amount']].to_numpy();j=D.get_loc(date);tick=.001 if c=='sh510300' else .01
  if c=='sh510300':
   row=EF.loc[date];ref0=EF.loc[D[j-1],'close'];ref=np.array([row.open,row.high,row.low,row.close]);vol0=row.volume;am0=row.amount;status='0'
  else:
   k=C[c[:2]+'.'+c[2:]];ref=np.array([raw[x][j,k] for x in ['open','high','low','close']]);vol0=float(raw['vol_raw'][j,k])*(100 if raw['units'][j,k]==2 else 1);am0=float(raw['amount'][j,k])
   if (date,c[:2]+'.'+c[2:]) in W.index:
    row=W.loc[(date,c[:2]+'.'+c[2:])];ref0=float(row.preclose);status=str(row.is_st) if str(row.list_state)=='LISTED' and str(row.tradestatus)=='1' else 'unknown'
   elif date in nd:ref0=float(Z['ref'][nd.get_loc(date),k]);status=str(Z['status'][nd.get_loc(date),k])
   else:ref0=np.nan;status='unknown'
  ohl=np.array([arr[0,0],np.max(arr[:,1]),np.min(arr[:,2]),arr[-1,3]]);diff=np.max(np.abs(ohl-ref))/tick;vr=abs(arr[:,4].sum()/vol0-1) if vol0>0 else np.inf;ar=abs(arr[:,5].sum()/am0-1) if am0>0 else np.inf
  ok=bool(np.isfinite(arr).all() and (arr[:,:4]>0).all() and (arr[:,4:]>=0).all() and (arr[:,1]>=np.max(arr[:,:4],axis=1)).all() and (arr[:,2]<=np.min(arr[:,:4],axis=1)).all() and diff<=1.05 and vr<=.01 and ar<=.01 and ref0>0)
  quality.append(dict(code=c,date=str(date.date()),ok=ok,max_ticks=diff,volume_error=vr,amount_error=ar,status=status))
  B[c,date]=(arr,ref0,status,ok)
Q=pd.DataFrame(quality);Q.to_csv(O/'bar_quality.csv',index=False);Q.groupby('code').agg(days=('ok','size'),verified=('ok','sum'),max_ticks=('max_ticks','max'),max_vol_error=('volume_error','max')).reset_index().to_csv(O/'quality_summary.csv',index=False)
def fee(gross,stock,sell):return max(5.,gross*.0003)+gross*(.001 if stock and sell else 0)
def sim(date,codes,cap,part,slip):
 i=D.get_loc(pd.Timestamp(date));entry=i+1;due=entry+40;last=min(len(D)-1,due+5)
 cash=float(cap);recv=0.;positions={};budget={c:cash/len(codes) for c in codes};cnt=dict(buy=0,sell=0,missing=0,blocked=0,fees=0.,rights=0,spread_not_cost=0);bought=set();nav=[];fills=[]
 for j in range(entry,last+1):
  t=D[j]
  for c,n in list(positions.items()):
   ca,sp,rt=actions.get((c,t),(0.,0.,0.))
   if ca>0:recv+=n*ca*.8;cnt['rights']+=1
   assert sp==0 and rt==0,'unverified split/rights'
  for m in range(2,6):
   if j!=entry and j<due:continue
   for c in (codes if j==entry else list(positions)):
    v=B.get((c,t));stock=c!='sh510300'
    if v is None or not v[3]:cnt['missing']+=1;continue
    arr,ref,st,good=v;prior=arr[m-1];bar=arr[m];lim=.047 if stock else .093
    if min(prior[3],bar[2])/ref-1<=-lim or max(prior[3],bar[1])/ref-1>=lim:cnt['blocked']+=1;continue
    if j==entry and stock and st!='0':cnt['blocked']+=1;continue
    volume=min(prior[4],bar[4])*part
    if j==entry:
     px=bar[1]*(1+slip);maxb=min(cash,budget[c]);n=min(int(volume//100*100),int(max(0,maxb-5)/px//100*100))
     while n>0 and n*px+fee(n*px,stock,False)>maxb:n-=100
     if n<=0:continue
     g=n*px;f=fee(g,stock,False);cash-=g+f;budget[c]-=g+f;positions[c]=positions.get(c,0)+n;bought.add(c);cnt['buy']+=1;cnt['fees']+=f;side=1
    else:
     if c not in positions:continue
     px=bar[2]*(1-slip);n=min(positions[c],int(volume//100*100))
     if n<=0:continue
     g=n*px;f=fee(g,stock,True);cash+=g-f;positions[c]-=n
     if positions[c]==0:del positions[c]
     cnt['sell']+=1;cnt['fees']+=f;side=-1
    assert cash>=-1e-6;fills.append(dict(day=str(t.date()),code=c,bar=expected[m],side=side,qty=n,price=px,prior_volume=prior[4],current_volume=bar[4],cap=volume,fee=f))
  mark=0.
  for c,n in positions.items():
   if c=='sh510300':mark+=n*float(EF.loc[t,'close'])
   else:
    z=float(raw['close'][j,C[c[:2]+'.'+c[2:]]])
    if not np.isfinite(z):raise ValueError('missing mark')
    mark+=n*z
  nav.append(cash+recv+mark)
  if j>=due and not positions:break
 return dict(net_mark=nav[-1]/cap-1,cash_return=cash/cap-1,recv=recv,remaining=len(positions),filled=len(bought),spent=1-sum(budget.values())/cap,dd=(np.array([cap]+nav)/np.maximum.accumulate([cap]+nav)-1).min(),end=str(t.date()),**cnt),fills
rows=[];frows=[]
for row in P.itertuples():
 for part,slip in [(.005,.002),(.001,.003)]:
  names=[x.replace('.','') for x in row.picks.split()];z,ff=sim(row.date,names,50000,part,slip);run=f'{row.date}/{row.group}/{row.policy}/{part}'
  rows.append(dict(run=run,date=row.date,state=row.state,group=row.group,policy=row.policy,participation=part,slip=slip,daily_proxy=row.net,**z))
  frows.extend([dict(run=run,**x) for x in ff])
for date in sorted(P.date.unique()):
 for part,slip in [(.005,.002),(.001,.003)]:
  z,ff=sim(date,['sh510300'],50000,part,slip);run=f'{date}/etf/{part}';rows.append(dict(run=run,date=date,state=P[P.date==date].state.iloc[0],group='ETF',policy='etf',participation=part,slip=slip,daily_proxy=np.nan,**z));frows.extend([dict(run=run,**x) for x in ff])
S=pd.DataFrame(rows);S.to_csv(O/'rounds.csv',index=False);pd.DataFrame(frows).to_csv(O/'hypothetical_orders.csv',index=False)
U=S.groupby(['date','state','policy','participation','slip']).agg(groups=('group','size'),economic=('net_mark','mean'),cash_return=('cash_return','mean'),receive=('recv','sum'),remaining=('remaining','sum'),filled=('filled','sum'),budget=('spent','mean'),data_blocks=('missing','sum'),price_blocks=('blocked','sum'),dd=('dd','mean')).reset_index();U.to_csv(O/'summary.csv',index=False);print(U.to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(sources=len(meta['files']),source_days=len(Q),quality_days=int(Q.ok.sum()),hypothetical_accounts=len(S),hypothetical_orders=len(frows),unresolved=int((S.remaining>0).sum()),source_manifest_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2))
