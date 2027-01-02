from pathlib import Path
import json,hashlib,lzma,math
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_capital_partition_defense_state_20270102';O.mkdir(parents=True,exist_ok=True);D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=R/'research/dot_segregated_defensive_reserve_20270102';Q=R/'research/dot_defensive_reserve_daily_risk_bounds_20270102'
protocol=dict(scope='Fixed capital partitions 50k total: actual historical native 20k+30k reserve, 30k+20k reserve (existing), 20k+30k separate native pulse accounts and full native 50k. No capital transfer, no rebalancing new strategies after selection, no use of current user assets. Two same predeclared reserve asset baskets static cash/bond/gold/equal/lot-adjusted equal, actual integer lot stress source and action logic taken unchanged from 284 except initial 30k. 188 original native daily not corrected reference/bonus. State-conditioned evaluation of existing entry calendar only: actual day labels unavailable, use 30k episode window explicitly contains cash days, and 5% worst native close days diagnostic. No alpha or causal hedge; same history per partition, not independent OOS. Compare early/recent and years, not tune weights.',bound='For native 20k original actual global minute DD and per-period early/recent DD (same boundary day split as 189), combine prior/future close envelope and worst day relative prior. For any s<=t and native x at s, t>=max(L_t,c*x). Evaluate linear-fractional function endpoints and kink for 20k plus reserve OHLC; for two native accounts evaluate 3x3 kink/end grid for both. Daily close risk exact original and reserve proxy, bound not actual minute. No corrected claim.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
# Reuse immutable source code and exact static execution procedures; only reserve size and output directory change.
orig=(P/'study.py').read_text();body=orig[orig.index('Q=pd.read_csv'):orig.index(' p3=EP[30000];p5=EP[50000];before=')];body=body.replace("Q=pd.read_csv(O/'defensive_daily.csv'","Q=pd.read_csv(P/'defensive_daily.csv'").replace("cap=20000;arms=['cash','bond','gold','naive_equal','lot_mix','asset_trend','risk_off_gold']","cap=30000;arms=['cash','bond','gold','naive_equal','lot_mix']")
# Original body overwrites P with cross-asset archive, fine after source read.
exec(body)
for basket,ix in baskets:
 for arm in arms:
  for sc in ['normal','pressure']:sim(basket,ix,arm,0,sc)
Z=pd.concat(daily,ignore_index=True);Z.to_csv(O/'reserve30_daily.csv',index=False);pd.DataFrame(orders).to_csv(O/'reserve30_orders.csv',index=False);pd.DataFrame(actlog).to_csv(O/'reserve30_actions.csv',index=False);pd.DataFrame(checks).to_csv(O/'reserve30_ledger.csv',index=False)
# Restore file roots overwritten by reused code.
P=R/'research/dot_segregated_defensive_reserve_20270102';Q=R/'research/dot_defensive_reserve_daily_risk_bounds_20270102'
from io import BytesIO
mp=D/'dot_native_dividend_tax_audit_20270102/daily_aggregate.csv.manifest.json';m=json.loads(mp.read_text());raw=lzma.decompress(b''.join((mp.parent/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(raw).hexdigest()==m['sha256'];N=pd.read_csv(BytesIO(raw)).pivot(index='date',columns='capital',values='original_nav').sort_index();cal=N.index.tolist();n=len(N);v2=N[20000].to_numpy();v3=N[30000].to_numpy();v5=N[50000].to_numpy();M=pd.read_csv(D/'dot_native_actual_minute_risk_20270102/summary.csv')
def bnd(v,cap):
 A=M[M.account==f'dot_pulse_capital_replay_20270102/{cap}'].set_index('period');c=1+A.loc['all','minute_dd'];prev=np.r_[cap,v[:-1]]
 L=np.maximum(np.maximum.accumulate(prev)*c,prev*(1+A.loc['all','worst_daily_intramin']));U=np.minimum.accumulate(v[::-1])[::-1]/c
 periods=np.array(['early' if d<'2024-01-01' else 'recent' for d in cal]);cs=np.array([1+A.loc[p,'minute_dd'] for p in periods])
 for p in ['early','recent']:
  ix=np.where(periods==p)[0];c0=1+A.loc[p,'minute_dd'];L[ix]=np.maximum(L[ix],np.maximum.accumulate(prev[ix])*c0);U[ix]=np.minimum(U[ix],np.minimum.accumulate(v[ix][::-1])[::-1]/c0)
 assert (L<=v+1e-6).all() and (U>=v-1e-6).all()
 return np.r_[cap,L],np.r_[cap,U],np.concatenate([['initial'],periods]),np.r_[1,cs],c
L2,U2,p2,c2,cg2=bnd(v2,20000);L3,U3,p3,c3,cg3=bnd(v3,30000)
C=pd.read_csv(Q/'combined_daily.csv');C=C.query("basket=='A' and arm=='cash' and scenario=='pressure'").sort_values('date');assert list(C.date)==cal and np.max(abs(C.native3-v3))<1e-6
L3[1:]=np.maximum(L3[1:],C.native_low);U3[1:]=np.minimum(U3[1:],C.native_high);assert (L3[1:]<=v3+1e-6).all() and (U3[1:]>=v3-1e-6).all()
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual'");ep=np.full(n,-1);dc=np.zeros(n);mode=np.empty(n,object)
for k,x in enumerate(E.itertuples()):
 mask=(N.index>=x.start)&(N.index<=x.last);ep[mask]=k;dc[mask]=1+x.base_minute_dd;mode[mask]=x.mode
assert (ep>=0).all();ep=np.r_[-2,ep];dc=np.r_[1,dc]
i,j=np.triu_indices(n+1)
def cand(L,U,p,c,cg,extra=False):
 cs=np.where(p[i]==p[j],c[i],cg);cs=np.maximum(cs,cg)
 if extra:cs=np.maximum(cs,np.where(ep[i]==ep[j],dc[i],cg))
 xl=L[i];xu=U[i];yl=L[j];xk=np.clip(yl/cs,xl,xu);xs=np.stack([xl,xu,xk]);ys=np.maximum(yl,cs*xs)
 return xs,ys
x2,y2=cand(L2,U2,p2,c2,cg2);x3,y3=cand(L3,U3,p3,c3,cg3,True)
def risk(v,initial=50000):
 z=np.r_[initial,v];r=z[1:]/z[:-1]-1;return (z[-1]/z[0])**(252/len(v))-1,(z/np.maximum.accumulate(z)-1).min(),r.std()*np.sqrt(252),r.min()
r0=risk(v5);rows=[];out=[];per=[];st=[]
def output(partition,basket,arm,scenario,primary,reserve,bound):
 z=primary+reserve;rm=risk(z);assert bound<=rm[1]+1e-6;rows.append(dict(partition=partition,basket=basket,arm=arm,scenario=scenario,annual=rm[0],daily_dd=rm[1],minute_bound=bound,vol=rm[2],worst_day=rm[3],end=z[-1],base_annual=r0[0],base_daily_dd=r0[1]))
 for k,d in enumerate(cal):out.append(dict(partition=partition,basket=basket,arm=arm,scenario=scenario,date=d,primary=primary[k],reserve=reserve[k],nav=z[k]))
 zz=np.r_[50000,z];a=np.r_[20000 if partition.startswith('20') else 30000,primary];b=np.r_[30000 if partition.startswith('20') else 20000,reserve];ar=a[1:]/a[:-1]-1;br=b[1:]/b[:-1]-1;rr=zz[1:]/zz[:-1]-1
 for label,ix in [('early',np.where(N.index<'2024-01-01')[0]),('recent',np.where(N.index>='2024-01-01')[0])]+[(str(y),np.where(N.index.str.startswith(str(y)))[0]) for y in range(2021,2027)]:
  k,l=ix[0],ix[-1]+1;k0=risk(zz[k+1:l+1],zz[k]);b0=risk(v5[k:l],50000 if k==0 else v5[k-1]);per.append(dict(partition=partition,basket=basket,arm=arm,scenario=scenario,period=label,annual=k0[0],dd=k0[1],base_annual=b0[0],base_dd=b0[1]))
 for label,ix in [('all',np.arange(n)),('dip_episode',np.where(mode=='dip')[0]),('jump_episode',np.where(mode=='jump')[0]),('native_worst5pct',np.argsort(ar)[:int(.05*n)])]:
  st.append(dict(partition=partition,basket=basket,arm=arm,scenario=scenario,state=label,days=len(ix),primary=ar[ix].mean(),reserve=br[ix].mean(),combined=rr[ix].mean(),corr=pd.Series(ar[ix]).corr(pd.Series(br[ix])) if np.std(br[ix])>1e-12 else np.nan))
for key,T in Z.groupby(['basket','arm','scenario']):
 T=T.set_index('date').reindex(cal);assert not T.nav.isna().any();rl=np.r_[30000,T.low_envelope.to_numpy()];ru=np.r_[30000,T.high_envelope.to_numpy()];bound=float(np.min((y2+rl[j])/(x2+ru[i]))-1);output('20pulse_30reserve',*key,v2,T.nav.to_numpy(),bound)
V=pd.read_csv(P/'reserve_daily.csv');V=V[V.arm.isin(arms)]
for key,T in V.groupby(['basket','arm','scenario']):
 T=T.set_index('date').reindex(cal);rl=np.r_[20000,T.low_envelope.to_numpy()];ru=np.r_[20000,T.high_envelope.to_numpy()];bound=float(np.min((y3+rl[j])/(x3+ru[i]))-1);output('30pulse_20reserve',*key,v3,T.nav.to_numpy(),bound)
bound=min(float(np.min((y2[a]+y3[b])/(x2[a]+x3[b]))-1) for a in range(3) for b in range(3));output('20pulse_30pulse','native','two_native','original',v2,v3,bound)
pd.DataFrame(out).to_csv(O/'combined_daily.csv',index=False);U=pd.DataFrame(rows);U.to_csv(O/'risk_summary.csv',index=False);pd.DataFrame(per).to_csv(O/'period_summary.csv',index=False);pd.DataFrame(st).to_csv(O/'state_overlap.csv',index=False);(O/'result.json').write_text(json.dumps(dict(partition_accounts=len(U),dates=n,source_code_sha=hashlib.sha256(orig.encode()).hexdigest(),peak_trough_pairs=len(i),base_annual=r0[0],base_daily_dd=r0[1]),indent=2));print(U.query("scenario!='normal'")[['partition','basket','arm','annual','daily_dd','minute_bound','vol','worst_day']].round(5).to_string(index=False),flush=True)

