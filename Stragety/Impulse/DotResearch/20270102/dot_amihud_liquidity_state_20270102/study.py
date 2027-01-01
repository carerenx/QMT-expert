from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_amihud_liquidity_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';W=R/'dot_weekly_actual_market_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
protocol=dict(definition='daily abs adjusted log return / actual amount in 100m yuan. Current20day mean compared with prior120day median of rolling20 measure, lagged20 to avoid overlap. Peer groups (excluded target group) breadth of ratio>=1.5, stress>=40%, calm<=15%; ETF20 down and ETF5 up are repair proxy.',match='5 cap bins × 2 volatility bins, high/low shock quartile pairs matched amount within factor2, vol within factor1.5, 20day return within5pp, nearest normalized distance; independently fixed 5 groups',trade='real weekly status and corrected reference; next open, .6% total cost, delayed sell 5 days, nonfills cash, report group date clusters and 5/10/20 day clocks',hypotheses='liquidity resilience low shock during stress; illiquid high shock rebound after price repair, no short sales; compare same-date equal matched and ETF')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=np.load(U/'raw_daily.npz');B=np.load(W/'weekly.npz');Z=np.load(W/'weekly_verified_adjusted.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};assert list(B['codes'])==C and list(Z['codes'])==C;d=pd.DatetimeIndex(pd.to_datetime(A['dates']));wd=pd.DatetimeIndex(pd.to_datetime(B['dates']));mi=d.get_indexer(wd);n=len(C);raw=A['close'];op=A['open'];valid=A['valid'];AC=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];amount=A['amount'];buy=valid&np.isfinite(ref)&(ref>0)&(abs(op/ref-1)<.047)&np.isfinite(AO)
q=pd.DataFrame(np.where(valid,AC,np.nan));rr=np.log(q).diff().to_numpy(copy=True);rr[1:][seg[1:]!=seg[:-1]]=np.nan;vol=pd.DataFrame(rr).rolling(20,min_periods=20).std().shift(1).to_numpy();r20=q.pct_change(20,fill_method=None).to_numpy(copy=True);r20[20:][seg[20:]!=seg[:-20]]=np.nan;liq=pd.DataFrame(np.where(valid,amount,np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy()
ill=pd.DataFrame(np.where(valid&(amount>0),abs(rr)/np.maximum(amount/1e8,1e-12),np.nan));ill20=ill.rolling(20,min_periods=20).mean();den=ill20.rolling(120,min_periods=100).median().shift(20);ratio=(ill20/den.where(den>0)).to_numpy();del ill,ill20,den,rr
# Historical shares with conservative 120-calendar-day recognition, same verified source as weekly states.
GB=pq.read_table(R/'dot_tdx_gbbq_20270102/gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(cm)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])];GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);TC=np.full((len(wd),n),np.nan)
for c,V in GB.groupby('instrument'):
 ix=pd.DatetimeIndex(V.date+pd.Timedelta(days=120)).searchsorted(wd,side='right')-1;q0=ix>=0;TC[q0,cm[c]]=V.total.to_numpy()[ix[q0]]
cap=raw[mi]*TC;G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf','exec'),ns);etf=ns['F']['510300'].reindex(d);e20=etf.adj.pct_change(20);e5=etf.adj.pct_change(5)
rows=[];states=[];matches=[]
for w,j in enumerate(mi):
 if j<150:continue
 date=str(wd[w].date());elig=B['price_match'][w]&(B['st'][w]==0)&valid[j]&np.isfinite(ratio[j])&(ratio[j]>0)&np.isfinite(r20[j]);good=elig&(raw[j]>=3)&(raw[j]<=90)&np.isfinite(vol[j])&(vol[j]>0)&(liq[j]>=1e8)&np.isfinite(cap[w])&(cap[w]>0)
 for g in range(5):
  p=elig&(G!=g)
  if p.sum()<400:continue
  breadth=float((ratio[j,p]>=1.5).mean());st='stress' if breadth>=.4 else 'calm' if breadth<=.15 else 'mixed';market='bear' if e20.iloc[j]<0 else 'bull';repair=bool(market=='bear' and e5.iloc[j]>0)
  z=dict(w=w,j=j,date=date,group=g,state=st,market=market,repair=repair,breadth=breadth,peer=int(p.sum()));states.append(z)
  ix=np.flatnonzero(good&(G==g))
  if len(ix)<80:continue
  high=[];low=[];dist=[];cs=[];vs=[];ls=[];rs=[]
  for cb in np.array_split(ix[np.argsort(cap[w,ix],kind='stable')],5):
   for vb in np.array_split(cb[np.argsort(vol[j,cb],kind='stable')],2):
    if len(vb)<8:continue
    v=vb[np.argsort(ratio[j,vb],kind='stable')];k=max(2,len(v)//4);L=v[:k];H=v[-k:]
    pairs=[]
    for a in L:
     for b in H:
      dl=abs(math.log(liq[j,a]/liq[j,b]));dv=abs(math.log(vol[j,a]/vol[j,b]));dc=abs(math.log(cap[w,a]/cap[w,b]));dr=abs(r20[j,a]-r20[j,b])
      if dl>math.log(2) or dv>math.log(1.5) or dc>math.log(2) or dr>.05:continue
      score=dl/math.log(2)+dv/math.log(1.5)+dc/math.log(2)+dr/.05
      pairs.append((score,C[a],C[b],a,b,dc,dv,dl,dr))
    if not pairs:continue
    sc,_,__,a,b,dc,dv,dl,dr=min(pairs);low.append(a);high.append(b);dist.append(sc);cs.append(dc);vs.append(dv);ls.append(dl);rs.append(dr)
  if len(low)<5:continue
  low=np.array(low);high=np.array(high);matches.append(dict(**z,pairs=len(low),score_gap=float(np.mean(np.log(ratio[j,high]/ratio[j,low]))),cap_diff=float(np.mean(cs)),vol_diff=float(np.mean(vs)),liq_diff=float(np.mean(ls)),r20_diff=float(np.mean(rs))))
  for h in [5,10,20]:
   e=j+1;t=e+h
   if t>=len(d):continue
   end=min(len(d)-1,t+5);ix=np.r_[low,high];fill=buy[e,ix];settle=np.zeros(len(ix),bool);pr=np.full(len(ix),np.nan);seg0=seg[e,ix]
   for k in range(t,end+1):
    q0=fill&~settle&buy[k,ix]&(seg[k,ix]==seg0);pr[q0]=AO[k,ix[q0]];settle[q0]=True
   for k in range(end,e-1,-1):
    q0=fill&~settle&np.isnan(pr)&np.isfinite(AC[k,ix])&(seg[k,ix]==seg0);pr[q0]=AC[k,ix[q0]]
   ret=np.zeros(len(ix));ret[fill]=pr[fill]/AO[e,ix[fill]]-1-.006;assert np.isfinite(ret).all();ef=etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002;n0=len(low)
   rows.append(dict(**z,h=h,clock=w%max(1,h//5),entry=str(d[e].date()),exit=str(d[t].date()),pairs=n0,low=float(ret[:n0].mean()),high=float(ret[n0:].mean()),etf=float(ef),filled=int(fill.sum()),settled=int(settle.sum())))
 if w%50==0:print('week',w,'rows',len(rows),flush=True)
M=pd.DataFrame(rows);M.to_csv(O/'paths_group_aggregate.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);pd.DataFrame(matches).to_csv(O/'matching_quality.csv',index=False);out=[]
for (h,c),X in M.groupby(['h','clock']):
 for per,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
  cond=[('all',Y),('stress',Y[Y.state=='stress']),('calm',Y[Y.state=='calm']),('stress_bear',Y[(Y.state=='stress')&(Y.market=='bear')]),('stress_repair',Y[(Y.state=='stress')&Y.repair]),('calm_bull',Y[(Y.state=='calm')&(Y.market=='bull')])]
  for state,Z0 in cond:
   if Z0.empty:continue
   V=Z0.groupby('date')[['low','high','etf']].mean();delta=V.low-V.high
   out.append(dict(h=h,clock=c,period=per,state=state,dates=len(V),low=V.low.mean(),high=V.high.mean(),etf=V.etf.mean(),low_high=delta.mean(),low_high_trim3=np.sort(delta)[:-3].mean() if len(V)>3 else np.nan,high_low_trim3=np.sort(-delta)[:-3].mean() if len(V)>3 else np.nan,low_net_trim3=np.sort(V.low)[:-3].mean() if len(V)>3 else np.nan,high_net_trim3=np.sort(V.high)[:-3].mean() if len(V)>3 else np.nan,positive=(delta>0).mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(weekly_states=len(states),paths=len(M),dates=M.date.nunique(),matched_pairs=int(pd.DataFrame(matches).pairs.sum()),state_counts=pd.DataFrame(states).state.value_counts().to_dict(),source_sha=hashlib.sha256((W/'weekly_verified_adjusted.npz').read_bytes()).hexdigest()),indent=2));print(S[(S.period=='all')&S.state.isin(['stress','stress_bear','stress_repair','calm_bull'])].round(4).to_string(index=False),flush=True)

