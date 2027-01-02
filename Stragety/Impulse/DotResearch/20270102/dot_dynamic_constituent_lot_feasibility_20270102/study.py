from pathlib import Path
import json,hashlib,lzma,math
import pandas as pd,numpy as np
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=D/'dot_historical_constituent_target_freeze_20270102';N=D/'dot_pulse_capital_minimum_viability_20270102';O=R/'research/dot_dynamic_constituent_lot_feasibility_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Pre-outcome diagnostic only. Frozen 61 actual pulse dates, 122 historical HS300/ZZ500 target groups, 610 actual selected seats as report271, strict historical membership freshness48 dates. Source real completed signal-day 5m quote and actual previous reference before future source. Reconstruct report270 exact same one-lot pressure cap arithmetic floor(min(price*1.01,ref*1.095)*100)/100, 100 shares, max5 or .03% commission plus .252% friction; base dip initial factor .5, jump1, narrow prior b5>20% dip half .25. 20/30/40/50/60/80/100k same thresholds. Compare same-date native fixed105 exact observed target quotes from270, group-specific not new affordable selection. Report state_pool frozen selector as is, no use future price/return. Rank rejection and set overlap, coverage source audit pending; 48 freshness dates not proof execution. No recommendation to increase capital.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
fr=json.loads((P/'freeze.json').read_text());t=P/'frozen_targets.csv';assert hashlib.sha256(t.read_bytes()).hexdigest()==fr['sha'];F=pd.read_csv(t,dtype={'picks':str});A=pd.read_csv(P/'observed_rank.csv',dtype={'code':str})
p=P/'ranks_before_quote.csv.manifest.json';m=json.loads(p.read_text());raw=lzma.decompress(b''.join((p.parent/q['name']).read_bytes() for q in m['parts']));assert hashlib.sha256(raw).hexdigest()==m['sha256'];from io import BytesIO
B=pd.read_csv(BytesIO(raw),dtype={'code':str});A=A.merge(B[['date','group','rank','code','score','ref','prior20_amount']],on=['date','group','rank','code'],how='left',validate='one_to_one');assert len(A)==765 and A.ref.notna().all()
G=pd.read_csv(R/'data/freshness_gate.csv').set_index('date');orig=pd.read_csv(N/'event_thresholds.csv');orig=orig[orig.date.isin(F.date)].copy();cost0=pd.read_csv(N/'lot_cost_local.csv',dtype={'code':str});cost0=cost0[cost0.date.isin(F.date)]
rows=[];seats=[];rejects=[]
for x in F.itertuples():
 W=A[(A.date==x.date)&(A.group==x.group)].sort_values('rank');S=W[W.valid].copy();target=x.picks.split();assert len(target)==5 and S.code.tolist()==target
 old=cost0[cost0.date==x.date];assert len(old)==5
 C=[]
 for y in S.itertuples():
  lim=math.floor(min(y.actual5m_price*1.01,y.ref*1.095)*100+1e-8)/100;g=lim*100;c=g+max(5.,g*.0003)+g*.00252;C.append(c)
  seats.append(dict(date=x.date,mode=x.mode,group=x.group,code=y.code,rank=y.rank,price=y.actual5m_price,ref=y.ref,limit=lim,one_lot_cost=c,score=y.score,amount20=y.prior20_amount,in_native=y.code in old.code.tolist()))
 broad=x.prior_b5<=.2;fresh=bool(G.loc[x.date,'fresh_stock_pools']);overlap=len(set(target)&set(old.code))
 for policy,factor in [('base',.5 if x.mode=='dip' else 1.),('half_narrow',(.5 if broad else .25) if x.mode=='dip' else 1.)]:
  v=np.sort(C)*5/factor;n=orig[(orig.date==x.date)&(orig.policy==policy)];assert len(n)==1;n=n.iloc[0];assert abs(factor-n.total_budget_factor)<1e-10
  r=dict(date=x.date,mode=x.mode,cohort=x.cohort,group=x.group,state_pool=x.state_pool,selected_pool=x.group==x.state_pool,strict_fresh=fresh,prior_b5=x.prior_b5,broad=broad,policy=policy,qualifying_queries=len(W),rejected=len(W)-5,overlap_native=overlap,min_1=v[0],min_3=v[2],min_5=v[4],native_min_1=n.min_1,native_min_3=n.min_3,native_min_5=n.min_5,mean_price=S.actual5m_price.mean())
  for cap in (20000,30000,40000,50000,60000,80000,100000):r[f'seats_{cap}']=int((v<=cap).sum());r[f'native_seats_{cap}']=int(n[f'seats_{cap}'])
  rows.append(r)
T=pd.DataFrame(rows);T.to_csv(O/'event_thresholds.csv',index=False);pd.DataFrame(seats).to_csv(O/'seat_costs.csv',index=False)
out=[]
for scope,V in [('all',T),('strict_fresh',T[T.strict_fresh]),('stale',T[~T.strict_fresh])]:
 for grp,W in [('hs300',V[V.group=='hs300']),('zz500',V[V.group=='zz500']),('state_pool',V[V.selected_pool])]:
  for key,Y in W.groupby(['mode','policy']):
   if Y.empty:continue
   r=dict(scope=scope,group=grp,mode=key[0],policy=key[1],dates=len(Y),median3=Y.min_3.median(),native_median3=Y.native_min_3.median(),median5=Y.min_5.median(),native_median5=Y.native_min_5.median(),median_delta3=(Y.min_3-Y.native_min_3).median(),median_price=Y.mean_price.median(),median_overlap=Y.overlap_native.median(),mean_rejected=Y.rejected.mean())
   for cap in (20000,30000,40000,50000,60000,80000,100000):
    a=Y[f'seats_{cap}'];b=Y[f'native_seats_{cap}'];r[f'zero_{cap}']=(a==0).sum();r[f'native_zero_{cap}']=(b==0).sum();r[f'ge3_{cap}']=(a>=3).sum();r[f'native_ge3_{cap}']=(b>=3).sum();r[f'improved_{cap}']=(a>b).sum();r[f'worse_{cap}']=(a<b).sum()
   out.append(r)
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False)
Q=A.copy();Q['price_band']=pd.cut(Q.actual5m_price,[-np.inf,3,10,20,40,60,90,np.inf],right=False).astype(str);Q.groupby(['mode','group','valid','reason','price_band'],observed=True).size().rename('rows').reset_index().to_csv(O/'candidate_rejection.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(targets=len(F),seats=len(seats),frozen_dates=F.date.nunique(),strict_dates=T[T.strict_fresh].date.nunique(),native_dates=orig.date.nunique(),rank_rows=len(A),freeze_sha=fr['sha']),indent=2))
print(U.query("scope=='strict_fresh' and policy=='base'")[['group','mode','dates','median3','native_median3','ge3_30000','native_ge3_30000','ge3_50000','native_ge3_50000','median_overlap']].round(2).to_string(index=False));print(T.query("date=='2026-11-19' and policy=='base'")[['group','min_1','min_3','min_5','native_min_1','native_min_3','seats_30000','seats_50000','overlap_native']].round(2).to_string(index=False),flush=True)

