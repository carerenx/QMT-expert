from pathlib import Path
import sys,json,hashlib,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_gap_fade_minute_20270102';O.mkdir(exist_ok=True)
# Identify exact minute universe before forming the independent daily state.
folders=[('original','v64/data',105),('E','v73/E/data',134),('F','v73/F/data',123),('C','v73/C/data',127),('D','v73/D/data',123),('V84','v84/data',257),('peer72','audit72/peer/data',103)]
used=set()
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=set(au.loc[au.accepted,'code'])-{'510300'};assert len(cs)==n and not used&cs;used|=cs
assert len(used)==972;sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
W=R/'dot_wide_daily_20270102';src=json.loads((W/'source.json').read_text());blocks=[];seen=set();cols=['instrument','code','date','hfq_open','hfq_close','tradestatus','raw_valid','adjustment_valid','is_st','list_state','amount','close']
for item in sorted(src['files'],key=lambda x:x['path']):
 file=W/Path(item['path']).name;Q=pq.ParquetFile(file).read(columns=cols).to_pandas();Q.date=pd.to_datetime(Q.date);seen|=(set(Q.code)&used);Q=Q[~Q.code.isin(used)];blocks.append(Q)
X=pd.concat(blocks,ignore_index=True);del blocks
X['ok']=X.raw_valid&X.adjustment_valid&(X.tradestatus=='1')&(X.is_st=='0')&(X.list_state=='LISTED')
X=X.sort_values(['instrument','date'])
X['prev']=X.groupby('instrument').hfq_close.shift(1);X['past_ok']=X.groupby('instrument').ok.shift(1,fill_value=False)
# State peer liquidity measured by trailing 20 sessions excluding signal day.
X['liq']=X.groupby('instrument').amount.transform(lambda v:v.rolling(20,min_periods=20).median().shift(1))
X=X[X.ok&X.past_ok&(X.liq>=1e8)&(X.close>=3)&(X.close<=90)&(X.prev>0)&(X.hfq_open>0)]
X['gap']=X.hfq_open/X.prev-1;X['intra']=X.hfq_close/X.hfq_open-1;X['positive']=X.intra>0
ST=X.groupby('date').agg(n=('gap','size'),gap=('gap','median'),intra=('intra','median'),breadth=('positive','mean'));del X
ST['state']=np.select([(ST.gap>=.005)&(ST.intra<=-.003)&(ST.breadth<=.4),(ST.gap<=-.005)&(ST.intra>=.003)&(ST.breadth>=.6)],['fade','repair'],default='none')
ST['fresh']=ST.state!=ST.state.shift(1);ST.to_csv(O/'peer_states.csv');print('minute codes in wide',len(seen),'out of 972; external wide state only',flush=True)
# Use minute exact adjusted reader and current day closes, never next-session information for rank.
s=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf8').split('allrows=[];sentinel={}')[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_gap_fade_minute_20270102"').replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','sched=np.arange(start,len(days)-5);end=sched+3;N=len(sched)')
s=s.replace('["timestamp","close","volume","turnover"]','["timestamp","open","close","volume","turnover"]')
s=s.replace('return dict(r10=r10[sched]', '''op=t['open'].to_numpy().reshape(-1,241)[:,0]
 if c!="510300":op=op.round(2)
 intr=close[sched]/op[sched]-1;known=(liq[sched]>=1e8)&(close[sched]>3)&(close[sched]<90)&(v[sched].sum(1)>0)&np.isfinite(vol[sched])&(vol[sched]>0)
 ex={}
 for clock,m in [(0,1),(1,41)]:
  en=sched+1;exm=1 if clock==0 else 40
  buy=(v[en,m]>0)&(np.abs(p[en,m]/ref[en]-1)<.093)
  for h in [1,3]:
   exi=en+h;rr=(scale[exi]*p[exi,exm])/(scale[en]*p[en,m])-1
   sale=(v[exi,exm]>0)&(np.abs(p[exi,exm]/ref[exi]-1)<.093)
   qty=np.floor(10000/p[en,m]/100)*100
   cp=(qty>=100)&(qty<=.01*np.minimum(v[en,m-1],v[en,m]))&(qty<=.01*np.minimum(v[exi,max(0,exm-1)],v[exi,exm]))&buy&sale
   ex[f'ret{h}_{clock}']=rr;ex[f'buy{h}_{clock}']=buy;ex[f'sale{h}_{clock}']=sale;ex[f'cap{h}_{clock}']=cp
 return dict(**ex,intra=intr,known=known,r10=r10[sched]''')
exec(compile(s,'minute_reader','exec'),globals());O=R/'dot_gap_fade_minute_20270102'
dates=pd.DatetimeIndex(days[sched]);SP=ST.reindex(dates);assert SP.state.notna().all()
rows=[]
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');ac=actions(f)
 arr=[read(c,f,ac) for c in cs];M={k:np.stack([z[k] for z in arr],axis=1) for k in arr[0]};del arr
 locks={}
 for j,d in enumerate(dates):
  q=SP.iloc[j]
  if q.state not in ['fade','repair'] or not q.fresh:continue
  ix=np.flatnonzero(M['known'][j]);assert len(ix)>=10
  val=M['intra'][j]/np.maximum(M['vol'][j],1e-10);order=sorted(ix,key=lambda k:(-val[k],cs[k]));hi=np.array(order[:5]);lo=np.array(order[-5:])
  for h in [1,3]:
   for clock in [0,1]:
    key=(q.state,h,clock)
    if j<locks.get(key,-1):continue
    locks[key]=j+h+2
    for arm,inds in [('high',hi),('low',lo),('whole',ix)]:
     buy=M[f'buy{h}_{clock}'][j,inds];sold=M[f'sale{h}_{clock}'][j,inds]&buy
     rr=np.where(buy,M[f'ret{h}_{clock}'][j,inds]-.006,0);etf=EF[f'ret{h}_{clock}'][j]-.002
     rows.append(dict(group=g,date=str(d.date()),j=j,state=q.state,h=h,clock=clock,arm=arm,net=float(rr.mean()),etf=float(etf),alpha=float(rr.mean()-etf),n=len(inds),filled=int(buy.sum()),settled=int(sold.sum()),capacity=int(M[f'cap{h}_{clock}'][j,inds].sum())))
 print(g,len(rows),flush=True)
A=pd.DataFrame(rows);A.to_csv(O/'paths.csv',index=False);out=[];contr=[]
for (st,h,clock,arm),W in A.groupby(['state','h','clock','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','alpha','etf']].mean()
   out.append(dict(state=st,h=h,clock=clock,arm=arm,period=per,group=g,n=len(Z),dates=len(Q),net=Q.net.mean(),alpha=Q.alpha.mean(),etf=Q.etf.mean(),trim3=np.sort(Q.alpha)[:-3].mean() if len(Q)>3 else np.nan,seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum()),cap=int(Z.capacity.sum())))
for (st,h,clock),W in A.groupby(['state','h','clock']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
  Q=V.pivot(index=['group','date','j'],columns='arm',values='net').dropna();Q['delta']=Q.low-Q.high;Q=Q.reset_index().groupby(['j','date']).delta.mean().reset_index();blk=Q.groupby(Q.j//20).delta.agg(['sum','count']).values
  if len(blk):
   rng=np.random.default_rng(483);ix=rng.integers(0,len(blk),(5000,len(blk)));v=blk[ix].sum(1);boot=v[:,0]/v[:,1];lo,hi=np.quantile(boot,[.025,.975])
  else:lo=hi=np.nan
  contr.append(dict(state=st,h=h,clock=clock,period=per,dates=len(Q),diff=Q.delta.mean(),lo=lo,hi=hi,trim3=np.sort(Q.delta)[:-3].mean() if len(Q)>3 else np.nan))
S1=pd.DataFrame(out);S1.to_csv(O/'summary.csv',index=False);pd.DataFrame(contr).to_csv(O/'contrast.csv',index=False);print(S1.query("group=='ALL' and h==3").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(pd.DataFrame(contr).query("h==3").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(minute_stocks=len(used),overlap_wide=len(seen),events=len(A),external_source='dot_wide_daily_20270102')),encoding='utf8')
