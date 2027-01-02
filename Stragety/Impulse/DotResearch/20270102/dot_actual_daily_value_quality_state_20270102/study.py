from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_daily_value_quality_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='full actual point-in-time 2020–26 daily source, five disjoint stock groups, historical non-ST/liquidity/size, daily PE/PB fields. Lower-turnover 40/60 day stock factor research; lag valuation fields 5 or20 days, no current-restated guarantee; exclude stocks with recent share/cash action reference gap from lagged valuation ranks. 10 size bins, fixed one seat per bin. Value rank (positive earnings yield and book yield); valuation quality proxy PB/PE (not actual reported ROE), value+60day momentum, value+low prior20 volatility. Market expansion value momentum; repair value quality; range value low-vol; narrow up ETF; acute and bear cash. Compare same-state value, lowvol, momentum, unconditional value quality, ETF and cash. Predefined not tune.',execution='prior/current close known, next actual open guard 4.7% actual reference, true status, hold40/60, exit retry5, .6/1% round trip modeled friction; no 1m fills. Fixed independent clocks and fresh regime events with horizon lock. Report all clocks/lag/cost and early/recent/late, avoid best-only.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
s=(R/'dot_actual_daily_state_strategy_20270102/study.py').read_text(encoding='utf8').split('states=[];paths=[];prior={};lock={}')[0].replace("O=R/'dot_actual_daily_state_strategy_20270102'","O=R/'dot_actual_daily_value_quality_state_20270102'")
pr0=protocol.copy();exec(compile(s,'verified_full_daily_data','exec'),globals());protocol=pr0;(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
pe=A['peTTM'];pb=A['pbMRQ'];r60=pd.DataFrame(lr).rolling(60,min_periods=60).sum().to_numpy(dtype=np.float32)
# Avoid mixing lagged ratios across any ex-reference discontinuity in valuation lag interval.
previous=np.vstack([close[0:1],close[:-1]]);adjust_event=np.isfinite(previous)&np.isfinite(ref)&(abs(ref-previous)>.0051)&good;bad_lag=pd.DataFrame(adjust_event.astype(np.int8)).rolling(20,min_periods=20).sum().to_numpy()>0
paths=[];statelist=[];prior={};lock={}
for j,date in enumerate(d):
 if j<90:continue
 ds=str(date.date());poss={}
 for h in [40,60]:
  ent=j+1;t=ent+h
  if t>=len(d):continue
  end=min(t+5,len(d)-1);f=buy[ent];sold=np.zeros(n,bool);px=np.full(n,np.nan);sg=seg[ent]
  for k in range(t,end+1):
   vv=f&~sold&buy[k]&(seg[k]==sg);px[vv]=AO[k,vv];sold[vv]=True
  for k in range(end,ent-1,-1):
   vv=f&~sold&np.isnan(px)&np.isfinite(AC[k])&(seg[k]==sg);px[vv]=AC[k,vv]
  rr=np.zeros(n);rr[f]=px[f]/AO[ent,f]-1;assert np.isfinite(rr).all()
  etf=float(E.adj_open.iloc[t]/E.adj_open.iloc[ent]-1);poss[h]=(rr,f,sold,etf,ent,end)
 for g in range(5):
  b5=Q.iloc[j,g];b20=Q20.iloc[j,g]
  if not np.isfinite([b5,b20,prevmin.iloc[j,g],e5.iloc[j],e10.iloc[j],e20.iloc[j]]).all():continue
  sta='acute' if e10.iloc[j]<-.04 and b5<=.2 else 'repair' if prevmin.iloc[j,g]<=.2 and b5>=.5 and e5.iloc[j]>0 else 'narrow' if e20.iloc[j]>0 and b20<=.4 else 'bull' if e20.iloc[j]>0 and b20>=.6 else 'bear' if e20.iloc[j]<0 and b20<=.4 else 'range'
  fresh=g in prior and prior[g]!=sta;prior[g]=sta;statelist.append(dict(date=ds,group=g,state=sta))
  clocks={}
  for h in poss:
   cs=[]
   for off in [0,(h+6)//2]:
    if (j-90-off)%(h+6)==0:cs.append('fixed_'+str(off))
   if fresh and j>=lock.get((g,h),-1):cs.append('fresh');lock[g,h]=j+h+7
   if cs:clocks[h]=cs
  if not clocks:continue
  for lag in [5,20]:
   # Same eligible set across lags, both ratios positive and finite; no corporate action over prior20.
   good0=good[j]&(st[j]==0)&(G==g)&(close[j]>3)&(close[j]<90)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r60[j])&(liq[j]>=1e8)&np.isfinite(cap[j])&(cap[j]>0)&~bad_lag[j]&(pe[j-5]>0)&(pb[j-5]>0)&(pe[j-20]>0)&(pb[j-20]>0)&np.isfinite(pe[j-5])&np.isfinite(pb[j-5])&np.isfinite(pe[j-20])&np.isfinite(pb[j-20])
   ix=np.flatnonzero(good0)
   if len(ix)<100:continue
   bins=np.array_split(ix[np.argsort(cap[j,ix],kind='stable')],10);arms={k:[] for k in ['value','quality','qvalue','vmom','vlow','lowvol','momentum']}
   for a in bins:
    M=pd.DataFrame(dict(ey=1/pe[j-lag,a],by=1/pb[j-lag,a],quality=pb[j-lag,a]/pe[j-lag,a],mom=r60[j,a],low=-vol[j,a]),index=a).rank(pct=True,method='average')
    score=dict(value=(M.ey+M.by)/2,quality=M.quality,qvalue=(M.ey+M.by+2*M.quality)/4,vmom=(M.ey+M.by+2*M.mom)/4,vlow=(M.ey+M.by+2*M.low)/4,lowvol=M.low,momentum=M.mom)
    for nm,x in score.items():arms[nm].append(min(a,key=lambda k:(-x.loc[k],C[k])))
   arms={k:np.array(v,dtype=int) for k,v in arms.items()}
   for h,cs in clocks.items():
    rr,f,sold,etf,ent,end=poss[h]
    for cost,fee in [('normal',.006),('pressure',.010)]:
     val={k:float((rr[a]-fee*f[a]).mean()) for k,a in arms.items()};val['etf']=etf-(.002 if cost=='normal' else .004);val['cash']=0.
     pp='cash' if sta in ['bear','acute'] else 'etf' if sta=='narrow' else 'vmom' if sta=='bull' else 'qvalue' if sta=='repair' else 'vlow'
     bp='cash' if sta in ['bear','acute'] else 'etf' if sta=='narrow' else 'value'
     cp='cash' if sta in ['bear','acute'] else 'etf' if sta=='narrow' else 'lowvol'
     val.update(policy=val[pp],same_state_value=val[bp],same_state_lowvol=val[cp],same_state_etf=0. if sta in ['bear','acute'] else val['etf'])
     for c in cs:paths.append(dict(h=h,clock=c,lag=lag,cost=cost,date=ds,entry=str(d[ent].date()),exit=str(d[end].date()),group=g,state=sta,selected=pp,eligible=len(ix),**val,filled=int(f[arms[pp]].sum()) if pp in arms else 0,settled=int(sold[arms[pp]].sum()) if pp in arms else 0))
 if j%200==0:print('actual value-state',j,len(paths),flush=True)
P=pd.DataFrame(paths);P.to_csv(O/'paths_aggregate.csv',index=False);pd.DataFrame(statelist).to_csv(O/'states.csv',index=False);out=[];boots=[]
pol=['policy','same_state_value','same_state_lowvol','same_state_etf','value','quality','qvalue','vmom','vlow','lowvol','momentum','etf','cash']
for (h,c,lag,cost),X in P.groupby(['h','clock','lag','cost']):
 for pe,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
  for sta,Z in [('all',Y)]+list(Y.groupby('state')):
   if Z.empty:continue
   Q0=Z.groupby('date')[pol].mean();n0=len(Q0)
   for nm in pol:
    x=Q0[nm];base=Q0.same_state_value if nm=='policy' else Q0.etf;delta=x-base;out.append(dict(h=h,clock=c,lag=lag,cost=cost,period=pe,state=sta,arm=nm,dates=n0,mean=x.mean(),alpha=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n0>3 else np.nan,tail10=np.sort(x)[:max(1,int(np.ceil(n0*.1)))].mean(),positive=(x>0).mean()))
   if sta=='all' and n0>=8:
    z=(Q0.policy-Q0.same_state_value).to_numpy();rng=np.random.default_rng(20270102)
    for b in [3,5]:
     ii=((rng.integers(0,n0,size=(10000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(10000,-1)[:,:n0];v=z[ii].mean(1);boots.append(dict(h=h,clock=c,lag=lag,cost=cost,period=pe,dates=n0,block=b,delta=z.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(paths=len(P),dates=P.date.nunique(),states=len(statelist),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(S[(S.period=='all')&(S.state=='all')&(S.lag==20)&(S.cost=='pressure')&(S.arm.isin(['policy','same_state_value','same_state_etf']))].round(4).to_string(index=False),flush=True)

