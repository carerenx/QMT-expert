from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_daily_state_strategy_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
protocol=dict(scope='full actual daily public stock universe, 2020-2026, historical listing presence and ST actual, real reference returns, no fixed-current survivorship universe. Five deterministic groups, state from other four.',states='acute if ETF10<-4% and peer 5d breadth<=20%; repair if previous five peer breadth ever<=20%, current >=50% and ETF5>0; narrow bull if ETF20>0 breadth20<=40%; bull if ETF20>0 breadth20>=60%; bear if ETF20<0 breadth20<=40%; otherwise range. All known at close.',candidates='10 historical cap bins, five fixed single factor selectors (20day vol high/low, 5day reversal, 20day momentum, actual low turnover); policy acute/repair highvol, bull momentum, narrow bull ETF, range lowvol, bear cash. Compare same state always lowvol, matched ETF, whole, cash. No parameter tuning.',execution='next real open; conservative within4.7% actual ref trade guard, actual trade status, .6% stock/.2% ETF round cost, sell max five days delayed and last actual mark if unsold (report). 5/12/20 sessions, fixed two conservative clocks h+6 and fresh market-state episodes locked h+6.',statistics='date-level means, early/recent/late OOT periods, remove best3 date, paired date/block and overlapping entry/exit clusters; daily proxy not actual 100-share fills.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (U/'result.json').exists():time.sleep(60)
A=np.load(U/'official_daily_safe.npz');d=pd.DatetimeIndex(pd.to_datetime(A['dates']));C=list(A['codes']);n=len(C);ci={c:k for k,c in enumerate(C)};close=A['close'];op=A['open'];ref=A['preclose'];trade=A['trade'];st=A['st'];amount=A['amount'];turn=A['turn'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<=1e-7);lr=np.where(good,np.log(np.maximum(close,1e-10)/np.maximum(ref,1e-10)),np.where(flat,0.,np.nan)).astype(np.float64);seg=np.cumsum(~np.isfinite(lr),axis=0,dtype=np.int16);adj=np.exp(np.cumsum(np.where(np.isfinite(lr),lr,0.),axis=0));AO=np.where(good,adj*op/close,np.nan);AC=np.where(good|flat,adj,np.nan);L=pd.DataFrame(lr);r5=L.rolling(5,min_periods=5).sum().to_numpy();r20=L.rolling(20,min_periods=20).sum().to_numpy();vol=L.rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(np.where(good,amount,np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy();buy=good&np.isfinite(op)&(op>0)&(abs(op/ref-1)<.047)
# Actual historical public-price adjusted market cap; conservative 120d recognition of historical share capital.
GB=pq.read_table(R/'dot_tdx_gbbq_20270102/gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(ci)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])];GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);TC=np.full((len(d),n),np.nan,np.float32)
for c,V in GB.groupby('instrument'):
 ix=pd.DatetimeIndex(V.date+pd.Timedelta(days=120)).searchsorted(d,side='right')-1;q=ix>=0;TC[q,ci[c]]=V.total.to_numpy()[ix[q]]
cap=close*TC;G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);B=pd.read_csv(U/'daily_breadth_aggregate.csv',parse_dates=['date']);Q=B[B.excluded_group>=0].pivot(index='date',columns='excluded_group',values='b5').reindex(d);Q20=B[B.excluded_group>=0].pivot(index='date',columns='excluded_group',values='b20').reindex(d);prevmin=Q.shift(1).rolling(5,min_periods=5).min()
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf','exec'),ns);E=ns['F']['510300'].reindex(d);e5=E.adj.pct_change(5);e10=E.adj.pct_change(10);e20=E.adj.pct_change(20)
states=[];paths=[];prior={};lock={}
for j,date in enumerate(d):
 if j<65:continue
 ds=str(date.date());possible={}
 for h in [5,12,20]:
  e=j+1;t=e+h
  if t>=len(d):continue
  end=min(t+5,len(d)-1);f=buy[e];sold=np.zeros(n,bool);price=np.full(n,np.nan);sg=seg[e]
  for k in range(t,end+1):
   v=f&~sold&buy[k]&(seg[k]==sg);price[v]=AO[k,v];sold[v]=True
  for k in range(end,e-1,-1):
   v=f&~sold&np.isnan(price)&np.isfinite(AC[k])&(seg[k]==sg);price[v]=AC[k,v]
  r=np.zeros(n);r[f]=price[f]/AO[e,f]-1-.006;assert np.isfinite(r).all();etf=float(E.adj_open.iloc[t]/E.adj_open.iloc[e]-1-.002);possible[h]=(r,f,sold,etf,e,t,end)
 for g in range(5):
  b5=Q.iloc[j,g];b20=Q20.iloc[j,g]
  if not np.isfinite([b5,b20,prevmin.iloc[j,g],e5.iloc[j],e10.iloc[j],e20.iloc[j]]).all():continue
  st0='acute' if e10.iloc[j]<-.04 and b5<=.2 else 'repair' if prevmin.iloc[j,g]<=.2 and b5>=.5 and e5.iloc[j]>0 else 'narrow_bull' if e20.iloc[j]>0 and b20<=.4 else 'bull' if e20.iloc[j]>0 and b20>=.6 else 'bear' if e20.iloc[j]<0 and b20<=.4 else 'range';fresh=prior.get(g)!=st0 and g in prior;prior[g]=st0;states.append(dict(date=ds,group=g,state=st0,fresh=fresh,b5=b5,b20=b20,etf5=e5.iloc[j],etf10=e10.iloc[j],etf20=e20.iloc[j]))
  # Only point-in-time source traded and non-ST, actual amount, and lagged share cap; no hindsight membership.
  good0=good[j]&(st[j]==0)&(G==g)&(close[j]>3)&(close[j]<90)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r5[j])&np.isfinite(r20[j])&(liq[j]>=1e8)&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(turn[j])&(turn[j]>0)
  ix=np.flatnonzero(good0)
  if len(ix)<100:continue
  bins=np.array_split(ix[np.argsort(cap[j,ix],kind='stable')],10)
  def pick(x,sign):return np.array([sorted(a,key=lambda k:(sign*x[k],C[k]))[0] for a in bins])
  arms=dict(highvol=pick(vol[j],-1),lowvol=pick(vol[j],1),reversal5=pick(r5[j],1),momentum20=pick(r20[j],-1),lowturn=pick(turn[j],1),whole=ix)
  for h,(r,f,sold,etf,e,t,end) in possible.items():
   clocks=[]
   for offset in [0,(h+6)//2]:
    if (j-65-offset)%(h+6)==0:clocks.append('fixed_'+str(offset))
   if fresh and j>=lock.get((g,h),-1):clocks.append('fresh');lock[g,h]=j+h+7
   if not clocks:continue
   values={k:float(r[a].mean()) for k,a in arms.items()};values['etf']=etf;values['cash']=0.
   p0='highvol' if st0 in ['acute','repair'] else 'momentum20' if st0=='bull' else 'etf' if st0=='narrow_bull' else 'cash' if st0=='bear' else 'lowvol';b0='cash' if st0=='bear' else 'etf' if st0=='narrow_bull' else 'lowvol'
   values['policy']=values[p0];values['same_state_lowvol']=values[b0];values['same_state_etf']=0. if st0=='bear' else etf
   for clock in clocks:
    paths.append(dict(h=h,clock=clock,date=ds,entry=str(d[e].date()),exit=str(d[end].date()),group=g,state=st0,selected=p0,eligible=len(ix),**values,stock_filled=int(f[arms.get(p0,arms['lowvol'])].sum()) if p0 in arms else 0,stock_settled=int(sold[arms.get(p0,arms['lowvol'])].sum()) if p0 in arms else 0))
 if j%200==0:print('full daily state paths',j,len(d),len(paths),flush=True)
S=pd.DataFrame(states);S.to_csv(O/'states.csv',index=False);P=pd.DataFrame(paths);P.to_csv(O/'paths_aggregate.csv',index=False);out=[];boots=[]
pol=['policy','same_state_lowvol','same_state_etf','highvol','lowvol','reversal5','momentum20','lowturn','whole','etf','cash']
for (h,c),X in P.groupby(['h','clock']):
 for per,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
  for st0,Z in [('all',Y)]+list(Y.groupby('state')):
   if Z.empty:continue
   Q0=Z.groupby('date')[pol].mean();n0=len(Q0)
   for k in pol:
    z=Q0[k];base=Q0.same_state_lowvol if k=='policy' else Q0.etf;delta=z-base;out.append(dict(h=h,clock=c,period=per,state=st0,arm=k,dates=n0,mean=z.mean(),alpha=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n0>3 else np.nan,net_trim3=np.sort(z)[:-3].mean() if n0>3 else np.nan,tail10=np.sort(z)[:max(1,int(np.ceil(n0*.1)))].mean(),positive=(z>0).mean()))
   if per=='all' and st0=='all':
    delta=(Q0.policy-Q0.same_state_lowvol).to_numpy();rng=np.random.default_rng(20270102)
    for b in [5,10]:
     ii=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=delta[ii].mean(1);boots.append(dict(h=h,clock=c,dates=n0,block=b,delta=delta.mean(),lo=float(np.quantile(v,.025)),hi=float(np.quantile(v,.975))))
A0=pd.DataFrame(out);A0.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest(),states=len(S),paths=len(P),dates=P.date.nunique(),state_counts=S.state.value_counts().to_dict()),indent=2));print(A0[(A0.period=='all')&(A0.state=='all')&A0.arm.isin(['policy','same_state_lowvol','same_state_etf'])].round(4).to_string(index=False),flush=True)

