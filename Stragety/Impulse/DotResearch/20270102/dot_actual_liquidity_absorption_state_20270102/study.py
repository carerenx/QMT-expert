from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_liquidity_absorption_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
s=(R/'dot_actual_daily_state_strategy_20270102/study.py').read_text(encoding='utf8').split('states=[];paths=[];prior={};lock={}')[0].replace("O=R/'dot_actual_daily_state_strategy_20270102'","O=R/'dot_actual_liquidity_absorption_state_20270102'")
exec(compile(s,'verified_full_daily_data','exec'),globals())
protocol=dict(scope='actual market-wide daily prices 2020-26, peer state plus liquidity absorption rather than pure momentum/vol. All features known at decision close; actual historical status and reference return. Daily open proxy not minute execution.',features='CLV=(2C-H-L)/(H-L), zero on zero range; volume-weighted 10d CLV with actual turnover share fraction (not quote flow). Absorption: previous5 sum<0 and most recent two-session positive close location/relative amount; score rank 10d turnover-weighted CLV minus prior5 loss standardized. Expansion: 20d momentum plus 10d CLV rank. Range: low-vol plus 10d CLV rank. Matched controls within cap bins on identical dates and eligibility: raw reversal, momentum, lowvol and same state/number seats. Not genuine buy/sell order flow.',state='same peer breadth six states as study220; acute/bear cash, narrow ETF, repair absorption, bull accumulation momentum, range accumulation lowvol. Independent fixed 5/12/20 clocks two offsets plus fresh lock, .6/1% stock friction, .2/.4% ETF. No sweep; date-level aggregation, early/recent/late, trim best3 and block uncertainty.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
hi=A['high'];lo=A['low'];clv=np.divide(2*close-hi-lo,hi-lo,out=np.zeros_like(close),where=good&np.isfinite(hi)&np.isfinite(lo)&(hi>lo));clv=np.where(good,clv,np.nan);turn_valid=np.where(good&np.isfinite(turn)&(turn>0),turn,np.nan)
T=pd.DataFrame(turn_valid);CL=pd.DataFrame(clv);pressure=(CL*T).rolling(10,min_periods=10).sum().to_numpy(dtype=np.float32)/T.rolling(10,min_periods=10).sum().to_numpy(dtype=np.float32)
prior5=np.vstack([np.full_like(r5[:1],np.nan),r5[:-1]]);rel_amt=amount/np.maximum(liq,1e-9);ratio2=pd.DataFrame(np.where(good,clv*np.log1p(np.maximum(rel_amt,0)),np.nan)).rolling(2,min_periods=2).mean().to_numpy(dtype=np.float32)
path=[];states=[];prior={};lock={}
for j,date in enumerate(d):
 if j<65:continue
 ds=str(date.date());options={}
 for h in [5,12,20]:
  ent=j+1;t=ent+h
  if t>=len(d):continue
  end=min(t+5,len(d)-1);f=buy[ent];sold=np.zeros(n,bool);px=np.full(n,np.nan);sg=seg[ent]
  for k in range(t,end+1):
   vv=f&~sold&buy[k]&(seg[k]==sg);px[vv]=AO[k,vv];sold[vv]=True
  for k in range(end,ent-1,-1):
   vv=f&~sold&np.isnan(px)&np.isfinite(AC[k])&(seg[k]==sg);px[vv]=AC[k,vv]
  rr=np.zeros(n);rr[f]=px[f]/AO[ent,f]-1;assert np.isfinite(rr).all()
  options[h]=(rr,f,sold,float(E.adj_open.iloc[t]/E.adj_open.iloc[ent]-1),ent,end)
 for g in range(5):
  b5=Q.iloc[j,g];b20=Q20.iloc[j,g]
  if not np.isfinite([b5,b20,prevmin.iloc[j,g],e5.iloc[j],e10.iloc[j],e20.iloc[j]]).all():continue
  sta='acute' if e10.iloc[j]<-.04 and b5<=.2 else 'repair' if prevmin.iloc[j,g]<=.2 and b5>=.5 and e5.iloc[j]>0 else 'narrow' if e20.iloc[j]>0 and b20<=.4 else 'bull' if e20.iloc[j]>0 and b20>=.6 else 'bear' if e20.iloc[j]<0 and b20<=.4 else 'range'
  fresh=g in prior and prior[g]!=sta;prior[g]=sta;states.append(dict(date=ds,group=g,state=sta,b5=b5,b20=b20))
  clocks={}
  for h in options:
   cs=[]
   for off in [0,(h+6)//2]:
    if (j-65-off)%(h+6)==0:cs.append('fixed_'+str(off))
   if fresh and j>=lock.get((g,h),-1):cs.append('fresh');lock[g,h]=j+h+7
   if cs:clocks[h]=cs
  if not clocks:continue
  ok=good[j]&(st[j]==0)&(G==g)&(close[j]>3)&(close[j]<90)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r5[j])&np.isfinite(r20[j])&(liq[j]>=1e8)&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(pressure[j])&np.isfinite(prior5[j])&np.isfinite(ratio2[j])
  ix=np.flatnonzero(ok)
  if len(ix)<100:continue
  bins=np.array_split(ix[np.argsort(cap[j,ix],kind='stable')],10)
  arms={k:[] for k in ['absorb','reversal_matched','accum_mom','momentum','accum_low','lowvol','pressure','reversal','highvol']}
  for a in bins:
   M=pd.DataFrame(dict(pr=pressure[j,a],mom=r20[j,a],low=-vol[j,a],rev=-prior5[j,a]/vol[j,a],abs=ratio2[j,a]),index=a).rank(pct=True,method='average')
   Z=dict(accum_mom=(M.pr+M.mom)/2,momentum=M.mom,accum_low=(M.pr+M.low)/2,lowvol=M.low,pressure=M.pr,reversal=M.rev,highvol=-M.low)
   for nm,x in Z.items():arms[nm].append(min(a,key=lambda k:(-x.loc[k],C[k])))
   b=a[(prior5[j,a]<0)&(ratio2[j,a]>0)]
   if len(b):
    a0=(M.pr+M.rev+M['abs'])/3;arms['absorb'].append(min(b,key=lambda k:(-a0.loc[k],C[k])));arms['reversal_matched'].append(min(b,key=lambda k:(-M.rev.loc[k],C[k])))
  arms={k:np.array(v,dtype=int) for k,v in arms.items()}
  for h,cs in clocks.items():
   rr,f,sold,etf,ent,end=options[h]
   for cost,fee in [('normal',.006),('pressure',.010)]:
    val={k:float((rr[a]-fee*f[a]).sum()/10) for k,a in arms.items()};val['etf']=etf-(.002 if cost=='normal' else .004);val['cash']=0.
    pp='cash' if sta in ['bear','acute'] else 'etf' if sta=='narrow' else 'accum_mom' if sta=='bull' else 'absorb' if sta=='repair' else 'accum_low'
    bp='cash' if sta in ['bear','acute'] else 'etf' if sta=='narrow' else 'momentum' if sta=='bull' else 'reversal_matched' if sta=='repair' else 'lowvol'
    val.update(policy=val[pp],same_state_control=val[bp],same_state_etf=0. if sta in ['bear','acute'] else val['etf'])
    for c in cs:path.append(dict(h=h,clock=c,cost=cost,date=ds,entry=str(d[ent].date()),exit=str(d[end].date()),group=g,state=sta,selected=pp,eligible=len(ix),absorb_seats=len(arms['absorb']),**val,filled=int(f[arms[pp]].sum()) if pp in arms else 0,settled=int(sold[arms[pp]].sum()) if pp in arms else 0))
 if j%200==0:print('liquidity absorption',j,len(path),flush=True)
P=pd.DataFrame(path);P.to_csv(O/'paths_aggregate.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);out=[];boots=[]
pol=['policy','same_state_control','same_state_etf','absorb','reversal_matched','accum_mom','momentum','accum_low','lowvol','pressure','reversal','highvol','etf','cash']
for (h,c,cost),X in P.groupby(['h','clock','cost']):
 for pe,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
  for sta,Z in [('all',Y)]+list(Y.groupby('state')):
   if Z.empty:continue
   Q0=Z.groupby('date')[pol].mean();n0=len(Q0)
   for nm in pol:
    x=Q0[nm];base=Q0.same_state_control if nm=='policy' else Q0.etf;delta=x-base;out.append(dict(h=h,clock=c,cost=cost,period=pe,state=sta,arm=nm,dates=n0,mean=x.mean(),alpha=delta.mean(),trim3=np.sort(delta)[:-3].mean() if n0>3 else np.nan,tail10=np.sort(x)[:max(1,int(np.ceil(n0*.1)))].mean(),positive=(x>0).mean()))
   if sta=='all' and n0>=8:
    z=(Q0.policy-Q0.same_state_control).to_numpy();rng=np.random.default_rng(20270102)
    for b in [3,5]:
     ii=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=z[ii].mean(1);boots.append(dict(h=h,clock=c,cost=cost,period=pe,dates=n0,block=b,delta=z.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),dates=P.date.nunique(),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(S[(S.period=='all')&(S.state=='all')&(S.cost=='pressure')&(S.arm.isin(['policy','same_state_control','same_state_etf']))].round(5).to_string(index=False),flush=True)

