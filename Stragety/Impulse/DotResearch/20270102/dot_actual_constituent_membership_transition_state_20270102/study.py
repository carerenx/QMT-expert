from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_constituent_membership_transition_state_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_source_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='historical monthly observed actual constituent snapshots 2020-26, compare new inclusion/removal and migrations HS300<->ZZ500. First known at snapshot close, trade next real open, 5/12/20 trading sessions, no before-effective front running or current membership. Full stock daily source actual reference/status/nonST and prior liquidity. Exclude both transitions adjacent to incomplete 499-name ZZ500 snapshot 2021-09-30. Month-end snapshot does not establish exact day change first occurred; conservatively trade only after monthly observation.',mechanism='in broad-up market, tested continuation in index upgrades; in recovery after weak prior breadth, tested reversal of index downgrades; range and other states cash. Candidate migration pairs, also entrants/removals across each index; select five largest absolute prior liquidity (not post-event data); matched unchanged index constituent by nearest log20 median amount, prior20 return and prior20 volatility, exact current eligibility, deterministic no replacement; same cost and guards. No tuning. Report all transitions, same market regimes separately, date-level sample (not stocks independent).')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
meta=json.loads((P/'result.json').read_text());assert meta['snapshots']==261 and meta['valid']==260;S=pd.read_csv(P/'membership.csv',dtype=str);A=np.load(U/'official_daily_safe.npz');D=A['dates'].tolist();C=A['codes'].tolist();ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};close=A['close'];op=A['open'];ref=A['preclose'];trade=A['trade'];st=A['st'];amount=A['amount'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0)&(abs(close/ref-1)<1e-7);lr=np.where(good,np.log(close/ref),np.where(flat,0.,np.nan)).astype(float);seg=np.cumsum(~np.isfinite(lr),axis=0,dtype=np.int16);adj=np.exp(np.cumsum(np.where(np.isfinite(lr),lr,0.),axis=0));AO=np.where(good,adj*op/close,np.nan);AC=np.where(good|flat,adj,np.nan);buy=good&np.isfinite(op)&(op>0)&(abs(op/ref-1)<.047)
F=pd.read_csv(U/'daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].set_index('date').reindex(D);B5=F.b5.to_numpy();B20=F.b20.to_numpy();minimum=F.b5.shift(1).rolling(5,min_periods=5).min().to_numpy()
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);E=ns['F']['510300'].reindex(pd.to_datetime(D));er5=E.adj.pct_change(5).to_numpy();er20=E.adj.pct_change(20).to_numpy()
R0={};last=pd.DataFrame({'date':D});last['month']=last.date.str[:7];months=last.groupby('month').date.max().tolist()
for (nm,date),Q in S.groupby(['index','request']):R0[nm,date]=set(Q.code)
paths=[];pairs=[];states=[]
for prev,date in zip(months[:-1],months[1:]):
 if prev=='2021-09-30' or date=='2021-09-30':continue
 j=di[date]
 if j<25 or j+6>=len(D):continue
 b20=B20[j];b5=B5[j];sta='repair' if minimum[j]<=.2 and b5>=.5 and er5[j]>0 else 'bull' if b20>=.6 and er20[j]>0 else 'bear' if b20<=.4 and er20[j]<0 else 'range'
 M0={k:R0[k,prev] for k in ['hs300','zz500','sz50']};M1={k:R0[k,date] for k in M0};V={}
 for k in M0:
  V[k+'_add']=(M1[k]-M0[k],M1[k]&M0[k]);V[k+'_remove']=(M0[k]-M1[k],M0[k]&M1[k])
 V['upgrade']=(M0['zz500']&M1['hs300'],M0['hs300']&M1['hs300']);V['downgrade']=(M0['hs300']&M1['zz500'],M0['zz500']&M1['zz500'])
 liq=np.nanmedian(amount[j-20:j],axis=0);r20=lr[j-19:j+1].sum(0);vol=lr[j-19:j+1].std(0,ddof=1);ok=good[j]&(st[j]==0)&(close[j]>=3)&(close[j]<=90)&np.isfinite(liq)&(liq>=1e8)&np.isfinite(r20)&np.isfinite(vol)&(vol>0)
 def ix(S):return np.array([ci[c] for c in sorted(S) if c in ci and ok[ci[c]]],dtype=int)
 features=np.c_[np.log(np.maximum(liq,1)),r20,vol]
 for label,(a,b) in V.items():
  ca=ix(a);cb=ix(b)
  if len(ca)<3 or len(cb)<10:continue
  A0=np.array(sorted(ca,key=lambda k:(-liq[k],C[k]))[:5]);scale=np.maximum(np.nanstd(features[cb],axis=0),1e-9);remaining=set(cb.tolist());B0=[]
  for k in A0:
   kk=min(remaining,key=lambda m:(np.sum(np.square((features[k]-features[m])/scale)),C[m]));remaining.remove(kk);B0.append(kk)
  B0=np.array(B0);assert len(set(B0))==len(B0) and not set(A0)&set(B0)
  for aa,bb in zip(A0,B0):pairs.append(dict(date=date,state=sta,transition=label,member=C[aa],match=C[bb],amount_ratio=liq[aa]/liq[bb],r20_diff=r20[aa]-r20[bb],vol_diff=vol[aa]-vol[bb]))
  for h in [5,12,20]:
   ent=j+1;end=ent+h
   if end>=len(D):continue
   delay=min(end+5,len(D)-1)
   def leg(a,fee):
    f=buy[ent,a]&(st[ent,a]==0);sold=np.zeros(len(a),bool);px=np.full(len(a),np.nan);sg=seg[ent,a]
    for k in range(end,delay+1):
     v=f&~sold&buy[k,a]&(seg[k,a]==sg);px[v]=AO[k,a[v]];sold[v]=True
    for k in range(delay,ent-1,-1):
     v=f&~sold&np.isnan(px)&np.isfinite(AC[k,a])&(seg[k,a]==sg);px[v]=AC[k,a[v]]
    rr=np.zeros(len(a));rr[f]=px[f]/AO[ent,a[f]]-1-fee;assert np.isfinite(rr).all();return float(rr.mean()),int(f.sum()),int(sold.sum())
   for cost,fee in [('normal',.006),('pressure',.010)]:
    a0,af,ase=leg(A0,fee);b0,bf,bse=leg(B0,fee);etf=E.adj_open.iloc[end]/E.adj_open.iloc[ent]-1-(.002 if cost=='normal' else .004)
    policy=(label=='upgrade' and sta=='bull') or (label=='downgrade' and sta=='repair')
    paths.append(dict(date=date,transition=label,state=sta,h=h,cost=cost,available=len(ca),selected=len(A0),net=a0,matched=b0,delta=a0-b0,etf=etf,policy=policy,filled=af,settled=ase,match_filled=bf,match_settled=bse))
 states.append(dict(date=date,state=sta,b5=b5,b20=b20,hs300_changes=len(M0['hs300']^M1['hs300'])//2,zz500_changes=len(M0['zz500']^M1['zz500'])//2,upgrades=len(V['upgrade'][0]),downgrades=len(V['downgrade'][0])))
T=pd.DataFrame(paths);T.to_csv(O/'paths.csv',index=False);pd.DataFrame(pairs).to_csv(O/'pairs_local.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);out=[]
for (label,h,cost),W in T.groupby(['transition','h','cost']):
 for per,Q in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06'])]:
  for sta,Z in [('all',Q)]+list(Q.groupby('state')):
   if Z.empty:continue
   z=Z.delta.to_numpy();out.append(dict(transition=label,h=h,cost=cost,period=per,state=sta,dates=len(Z),net=Z.net.mean(),matched=Z.matched.mean(),delta=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,alpha_etf=(Z.net-Z.etf).mean(),selected=int(Z.selected.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S0=pd.DataFrame(out);S0.to_csv(O/'summary.csv',index=False);X=T[T.policy].groupby(['h','cost','date'])[['net','matched','delta','etf']].mean().reset_index();X.to_csv(O/'state_policy.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(T),dates=T.date.nunique(),state_policy_dates=X.date.nunique(),matched_pairs=len(pairs),source_sha=meta['source_sha']),indent=2));print(S0.query("h==12 and cost=='pressure' and period=='all' and state=='all'").round(5).to_string(index=False),flush=True);print(X.round(5).to_string(index=False),flush=True)


