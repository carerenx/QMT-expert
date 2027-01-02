from pathlib import Path
import json,hashlib
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_premium_market_state_20270102';O.mkdir(exist_ok=True);P=R/'dot_etf_nav_share_source_20270102'
protocol=dict(scope='Official NAV three ETFs and independently observed market close/open, actual 2020-26. Correct Aug26 510500 split unit before calculating. Lag1 plausible publication, lag2 conservative; no same-day closing NAV at morning. Individual premium/discount bins +/-25bp (economic cost-sized, not optimized) and severe 100bp; cross-section ranks absolute and relative to each ETF own prior60 median, compare equal three, same active price momentum, opposite rank. Daily diagnostic and non-overlap h=5/12/20 with 3-day gaps, clocks 0 and midpoint. ETF net open-to-open cost20bp approximated (not integer execution). Market crowding at least2 of three premiums>25bp or any>100bp; discount stress at least2 <-25bp. Public disclosure extreme 2024-10-08 kept as case study, not selected for strategy threshold. Frozen native pulse dates, paired 61 original actual5m event results and original continuous exact 1m episode P&L, no future market state, compare guard/half only as exposure diagnostic, no production changes.',risk='Single ETF excess vs same-day equal-three is style-sensitive, not pure alpha; NAV convergence measured after entry close separately from full market return. Annual and 60-session block means, drop top3 by event, 2020 before 2022, old recent, late dates, no hypothesis promotion from same-period selection.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
Q=pd.read_csv(P/'nav_daily.csv',dtype={'code':str});D=sorted(Q.date.unique());C=['510300','510500','159915'];di={d:j for j,d in enumerate(D)}
def mat(k):return Q.pivot(index='date',columns='code',values=k).reindex(index=D,columns=C).to_numpy()
prem=mat('premium');open0=mat('market_adj_open');market=mat('market_adj');nav=mat('nav_adj');assert np.isfinite(np.c_[prem,open0,market,nav]).all();nf=len(D)
B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].set_index('date').reindex(D);b5=B.b5.to_numpy()
states=[];rows=[];cross=[];diag=[]
for lag in [1,2]:
 for j in range(65,nf-20):
  s=j-lag;z=prem[s];rel=z-np.median(prem[s-60:s],axis=0);m=market[s]/market[s-20]-1;crowd=(z>.0025).sum()>=2 or z.max()>.01;discount=(z<-.0025).sum()>=2;state='crowd' if crowd else 'discount' if discount else 'neutral';broad='wide_down' if b5[s]<=.2 else 'wide_up' if b5[s]>=.8 else 'mixed';choice={'lowest':int(np.argmin(z)),'relative_low':int(np.argmin(rel)),'highest':int(np.argmax(z)),'momentum':int(np.argmax(m)),'lowest_if_discount':int(np.argmin(z)) if discount else -1,'high_if_crowd':int(np.argmax(z)) if crowd else -1,'300_if_not_crowd':0 if not crowd else -1};states.append(dict(date=D[j],lag=lag,signal_date=D[s],market_state=state,breadth_state=broad,prior_b5=b5[s],max_premium=z.max(),min_premium=z.min(),premium_mean=z.mean(),low_code=C[choice['lowest']],relative_low_code=C[choice['relative_low']],momentum_code=C[choice['momentum']]))
  for h in [1,3,5,12,20]:
   ret=open0[j+h]/open0[j]-1-.002;eq=ret.mean()
   for k,c in enumerate(C):
    lab='discount' if z[k]<-.0025 else 'premium' if z[k]>.0025 else 'neutral';severe=abs(z[k])>.01;post=prem[j+h,k]-prem[j,k];gross_nav=nav[j+h,k]/nav[j,k]-1;gross_price=market[j+h,k]/market[j,k]-1
    rows.append(dict(date=D[j],lag=lag,signal_date=D[s],code=c,h=h,state=lab,severe=severe,signal_premium=z[k],entry_close_premium=prem[j,k],exit_close_premium=prem[j+h,k],post_entry_premium_change=post,net=ret[k],delta_equal=ret[k]-eq,close_market_minus_nav=gross_price-gross_nav,market_state=state,breadth_state=broad))
   for a,k in choice.items():
    value=ret[k] if k>=0 else 0.;same=eq if k>=0 else 0.;cross.append(dict(date=D[j],lag=lag,signal_date=D[s],h=h,arm=a,code=C[k] if k>=0 else 'cash',active=k>=0,state=state,breadth_state=broad,net=value,same_equal=same,delta=value-same,momentum_same=ret[choice['momentum']] if k>=0 else 0.))
   cross.append(dict(date=D[j],lag=lag,signal_date=D[s],h=h,arm='equal',code='equal',active=True,state=state,breadth_state=broad,net=eq,same_equal=eq,delta=0.,momentum_same=ret[choice['momentum']]))
U=pd.DataFrame(rows);X=pd.DataFrame(cross);pd.DataFrame(states).to_csv(O/'states.csv',index=False);U.to_csv(O/'single_local.csv',index=False);X.to_csv(O/'cross_local.csv',index=False)
out=[]
for key,W in U.groupby(['lag','code','h','state']):
 for per,V in [('all',W),('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<'2026-08-07')]),('late',W[W.date>='2026-08-07'])]:
  if V.empty:continue
  z=V.delta_equal.to_numpy();out.append(dict(lag=key[0],code=key[1],h=key[2],state=key[3],period=per,dates=len(V),severe=int(V.severe.sum()),net=V.net.mean(),delta_equal=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,signal_premium=V.signal_premium.mean(),entry_close_premium=V.entry_close_premium.mean(),exit_close_premium=V.exit_close_premium.mean(),post_entry_premium_change=V.post_entry_premium_change.mean(),close_market_minus_nav=V.close_market_minus_nav.mean()))
pd.DataFrame(out).to_csv(O/'individual_summary.csv',index=False)
out=[];boot=[]
for (lag,h,arm),W in X[X.h.isin([5,12,20])].groupby(['lag','h','arm']):
 for clock in [0,(h+3)//2,-1]:
  # Fixed non-overlap hold and 3 calendar trading sessions out, plus fresh-state-only using same cooldown.
  if clock>=0:V=W[(W.date.map(di)-65-clock)%(h+3)==0]
  else:
   vv=[];ready=-1;prev=None
   for a in W.sort_values('date').itertuples():
    j=di[a.date];fresh=prev is not None and a.state!=prev;prev=a.state
    if fresh and a.state!='neutral' and j>=ready:vv.append(a.date);ready=j+h+3
   V=W[W.date.isin(vv)]
  for per,Y in [('all',V),('early',V[V.date<'2024-01-01']),('recent',V[(V.date>='2024-01-01')&(V.date<'2026-08-07')]),('late',V[V.date>='2026-08-07'])]:
   for st,Z in [('all',Y),('crowd',Y[Y.state=='crowd']),('discount',Y[Y.state=='discount']),('neutral',Y[Y.state=='neutral'])]:
    if Z.empty:continue
    q=Z.delta.to_numpy();p=(Z.net-Z.momentum_same).to_numpy();out.append(dict(lag=lag,h=h,arm=arm,clock=clock,period=per,state=st,dates=len(Z),active=int(Z.active.sum()),net=Z.net.mean(),same_equal=Z.same_equal.mean(),delta=q.mean(),trim3=np.sort(q)[:-3].mean() if len(q)>3 else np.nan,delta_momentum=p.mean(),positive=int((q>0).sum())))
    if len(Z)>=8 and st=='all':
     G=pd.DataFrame(dict(block=Z.date.map(di)//60,delta=q)).groupby('block').delta.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);idx=rng.integers(0,len(G),(5000,len(G)));v=G[idx].sum(1);z=v[:,0]/v[:,1];boot.append(dict(lag=lag,h=h,arm=arm,clock=clock,period=per,n=len(Z),lo=np.quantile(z,.025),hi=np.quantile(z,.975)))
pd.DataFrame(out).to_csv(O/'cross_summary.csv',index=False);pd.DataFrame(boot).to_csv(O/'cross_block.csv',index=False)
# Frozen same-date native actual 5m episode controls; no stock replacement, gate half/cash only diagnostic proportional return not exact lot.
orig=[]
for co,src in [('2020_extra','dot_2020_original_true_5m_pulse_calibration_20270102'),('old_exact','dot_native_old_true_5m_calibration_20270102'),('late_5m','dot_native_late_true_5m_rounds_20270102')]:
 Y=pd.read_csv(R/src/'summary.csv');Y['cohort']=co;orig.append(Y[['date','mode','capital','scenario','cohort','ret','marked_dd','settled']])
J=pd.concat(orig);assert J.settled.all();events=[]
for x in J.itertuples():
 j=di[x.date]
 for lag in [1,2]:
  s=j-lag;z=prem[s];crowd=bool((z>.0025).sum()>=2 or z.max()>.01);disc=bool((z<-.0025).sum()>=2);events.append(dict(date=x.date,cohort=x.cohort,mode=x.mode,capital=x.capital,scenario=x.scenario,lag=lag,signal_date=D[s],crowd=crowd,discount=disc,premium300=z[0],premium500=z[1],premiumgrowth=z[2],ret=x.ret,dd=x.marked_dd,guard_jump=0. if x.mode=='jump' and crowd else x.ret,half_jump=.5*x.ret if x.mode=='jump' and crowd else x.ret,half_dip_nocrowd=.5*x.ret if x.mode=='dip' and not disc else x.ret))
E=pd.DataFrame(events);E.to_csv(O/'pulse_paired.csv',index=False);out=[]
for key,W in E.groupby(['mode','capital','scenario','lag']):
 for per,Y in [('all',W)]+[(p,W[W.cohort==p]) for p in W.cohort.unique()]:
  for label,V in [('all',Y),('crowd',Y[Y.crowd]),('discount',Y[Y.discount]),('neutral',Y[~Y.crowd&~Y.discount])]:
   if V.empty:continue
   out.append(dict(mode=key[0],capital=key[1],scenario=key[2],lag=key[3],period=per,state=label,dates=len(V),net=V.ret.mean(),dd=V.dd.mean(),guard_delta=(V.guard_jump-V.ret).mean(),half_jump_delta=(V.half_jump-V.ret).mean(),positive=(V.ret>0).sum()))
pd.DataFrame(out).to_csv(O/'pulse_summary.csv',index=False)
# Explicit days in official premium-risk notice window; no intraday NAV claim.
Q[(Q.date>='2024-09-24')&(Q.date<='2024-10-14')][['date','code','official_nav','raw_close','premium','market_adj','market_adj_open']].to_csv(O/'notice_window.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(individual_paths=len(U),cross_paths=len(X),dates=X.date.nunique(),pulse_paths=len(E),pulse_dates=E.date.nunique(),source_sha=hashlib.sha256((P/'nav_daily.csv').read_bytes()).hexdigest()),indent=2))
print(pd.read_csv(O/'cross_summary.csv').query("period=='all' and state=='all' and lag==2 and h==12 and clock>=0")[['arm','clock','dates','active','net','delta','trim3','delta_momentum']].round(5).to_string(index=False),flush=True)
print(pd.read_csv(O/'pulse_summary.csv').query("capital==50000 and scenario=='joint' and period=='all'").round(5).to_string(index=False),flush=True)

