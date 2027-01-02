from pathlib import Path
import json,hashlib,lzma
import pandas as pd,numpy as np
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';O=R/'research/dot_defensive_reserve_daily_risk_bounds_20270102';O.mkdir(parents=True,exist_ok=True)
p=D/'dot_native_dividend_tax_audit_20270102/daily_aggregate.csv.manifest.json';m=json.loads(p.read_text());parts=[]
for q in m['parts']:
 b=(p.parent/q['name']).read_bytes();assert len(b)==q['bytes'] and hashlib.sha256(b).hexdigest()==q['sha256'];parts.append(b)
raw=lzma.decompress(b''.join(parts));assert hashlib.sha256(raw).hexdigest()==m['sha256'] and len(raw)==m['bytes']
from io import BytesIO
N=pd.read_csv(BytesIO(raw));N=N.pivot(index='date',columns='capital',values='original_nav').sort_index();assert len(N)==1353 and not N.isna().any().any();cal=N.index.tolist();di={d:i for i,d in enumerate(cal)};p3=N[30000].to_numpy();p5=N[50000].to_numpy();p32=np.r_[30000,p3[:-1]];ep=D/'dot_lot_residual_paired_episode_20270102/episodes.csv';E=pd.read_csv(ep);E=E[(E.capital==30000)&(E.policy=='har_residual')].reset_index(drop=True);M=D/'dot_native_actual_minute_risk_20270102/summary.csv';mr=pd.read_csv(M);mr=mr[(mr.account=='dot_pulse_capital_replay_20270102/30000')&(mr.period=='all')].iloc[0];mr5=pd.read_csv(M).query("account=='dot_pulse_capital_replay_20270102/50000' and period=='all'").iloc[0]
RV=R/'research/dot_segregated_defensive_reserve_20270102/reserve_daily.csv';V=pd.read_csv(RV);CE=pd.read_csv(R/'research/dot_segregated_defensive_reserve_20270102/combined_episode.csv')
protocol=dict(scope='Recover existing archived 188 exact uncorrected original native mark-to-market daily 1353 dates, verify archive SHA and exact boundaries from separate report 197 and 284. Original cash dividend tax already included; later stock bonus/reference corrected account not available, do not claim corrected. Combine literal archived 30k pulse close with each 20k segregated reserve day (real daily OHLC integer fill proxy) and compare original 50k and cash; independently reproduce 60 boundary marks and returns. Report exact daily portfolio risk conditional on original ledger & proxy fills, non-exact intraday bounds. No new strategy selection or actual orders.',bound='For any time in an episode with native maximum minute drawdown d (including opening mark), native minimum at date t >= (1+d)*max(start and previous close marks), native maximum <= min(close on t and future closes through episode end)/(1+d); also robust whole-sample native worst intraday relative prior close and global peak-to-trough maxDD apply. For all s<=t native N_t >= c* N_s (c=1+globalDD, tightened within same episode); R_s<= reserve high_s and R_t>= reserve low_t. Minimize (max(L_t,c*x)+Rlow_t)/(x+Rhigh_s) across x in [L_s,U_s] at either endpoint or kink L_t/c. Include s=t even if temporal order not known; valid conservative min ratio, no exact minute claim. Initial marks included. Gold reserve OHLC envelope from independent 284 conservative hypothetical actual price mark proxy. Compare prior looser episode bound, actual close lower bound, native 50k actual minute 17.009%.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
n=len(N);L=np.full(n,np.nan);U=L.copy();epi=np.full(n,-1);dr=np.zeros(n);mode=np.empty(n,object);checks=[]
for j,e in enumerate(E.itertuples()):
 i,k=di[e.start],di[e.last];c=1+e.base_minute_dd;before=p32[i];co=p3[i:k+1];err=co[-1]/before-1-e.base;assert abs(err)<1e-10 and k-i+1==e.days and c>0
 prior=np.maximum.accumulate(np.r_[before,co[:-1]]);fut=np.minimum.accumulate(co[::-1])[::-1]
 L[i:k+1]=np.maximum(prior*c,p32[i:k+1]*(1+mr.worst_daily_intramin));U[i:k+1]=fut/c;epi[i:k+1]=j;dr[i:k+1]=c;mode[i:k+1]=e.mode;checks.append(dict(start=e.start,last=e.last,days=e.days,base_ret=e.base,reconstructed=co[-1]/before-1,error=err,dd=e.base_minute_dd))
assert (epi>=0).all() and (L<=p3+1e-7).all() and (U>=p3-1e-7).all()
# Closing marks lower/upper bound initial; ensure deterministic robust global pair ratio optimization.
LL=np.r_[30000,L];UU=np.r_[30000,U];ep2=np.r_[-2,epi];C=np.r_[1,dr];cg=1+mr.minute_dd
# Precompute native pair factors and endpoint/kink candidates (triangular arrays 916k).
i,j=np.triu_indices(n+1);c=np.where(ep2[i]==ep2[j],C[i],cg);c=np.maximum(c,cg);xl=LL[i];xu=UU[i];yl=LL[j];xk=np.clip(yl/c,xl,xu);xx=np.stack([xl,xu,xk]);yy=np.maximum(yl,c*xx)
# Actual same-day close risk and pairwise envelopes.
def stats(a,initial):
 v=np.r_[initial,np.array(a)];r=v[1:]/v[:-1]-1;dd=v/np.maximum.accumulate(v)-1
 return ((v[-1]/v[0])**(252/(len(v)-1))-1,float(dd.min()),float(r.min()),float(np.sort(r)[:max(1,int(.05*len(r)))].mean()),float(r.std()*np.sqrt(252)),int(np.argmin(dd)))
base_stat=stats(p5,50000);cash_stat=stats(p3+20000,50000);native_stat=stats(p3,30000)
rows=[];out=[];risk=[];years=[];states=[]
for key,T in V.groupby(['basket','arm','clock','scenario']):
 T=T.set_index('date').reindex(cal);assert not T.nav.isna().any();r=T.nav.to_numpy();rl=np.r_[20000,T.low_envelope.to_numpy()];ru=np.r_[20000,T.high_envelope.to_numpy()]
 assert (rl<=np.r_[20000,r]+1e-7).all() and (ru>=np.r_[20000,r]-1e-7).all()
 Z=CE[(CE.basket==key[0])&(CE.arm==key[1])&(CE.clock==key[2])&(CE.scenario==key[3])]
 z3=np.array([p3[di[d]] for d in Z['last']]);zc=z3+np.array([r[di[d]] for d in Z['last']]);z5=np.array([p5[di[d]] for d in Z['last']]);assert np.max(abs(zc-Z.combined))<1e-7 and np.max(abs(z5-Z.pulse50k))<1e-7
 ratio=(yy+rl[j])/(xx+ru[i]);flat=int(np.argmin(ratio));k=flat%len(i);bound=float(ratio.min()-1);q=stats(p3+r,50000);assert bound<=q[1]+1e-8
 c0=np.r_[50000,p3+r];rp=np.r_[30000,p3];rr=np.r_[20000,r];rcomb=c0[1:]/c0[:-1]-1;rnat=rp[1:]/rp[:-1]-1;rres=rr[1:]/rr[:-1]-1
 for t,d in enumerate(cal):out.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],date=d,mode=mode[t],native3=p3[t],native5=p5[t],reserve=r[t],combined=c0[t+1],native_low=L[t],native_high=U[t],reserve_low=rl[t+1],reserve_high=ru[t+1],combined_daily_dd=c0[t+1]/c0[:t+2].max()-1))
 for per,js in [('all',np.arange(n)),('early',np.where(N.index<'2024-01-01')[0]),('recent',np.where(N.index>='2024-01-01')[0])]+[(str(y),np.where(N.index.str.startswith(str(y)))[0]) for y in range(2021,2027)]:
  if not len(js):continue
  st,en=js[0],js[-1]+1;k0=stats(c0[st+1:en+1],c0[st]);b0=stats(p5[st:en],50000 if st==0 else p5[st-1]);k1=stats(p3[st:en]+20000,50000 if st==0 else p3[st-1]+20000)
  years.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],period=per,days=len(js),annual=k0[0],base_annual=b0[0],cash_annual=k1[0],dd=k0[1],base_dd=b0[1],cash_dd=k1[1],vol=k0[4],base_vol=b0[4],corr_reserve_native=pd.Series(rnat[js]).corr(pd.Series(rres[js])) if np.std(rres[js])>1e-12 else np.nan))
 for lab,js in [('all',np.arange(n)),('dip_episode',np.where(mode=='dip')[0]),('jump_episode',np.where(mode=='jump')[0]),('native_worst5pct',np.argsort(rnat)[:max(1,int(.05*n))])]:
  if len(js):states.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],state=lab,dates=len(js),native_return=rnat[js].mean(),reserve_return=rres[js].mean(),combined_return=rcomb[js].mean(),corr=pd.Series(rnat[js]).corr(pd.Series(rres[js])) if np.std(rres[js])>1e-12 else np.nan,positive_reserve=(rres[js]>0).mean()))
 rows.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],combined_end=c0[-1],annual=q[0],daily_dd=q[1],native5_annual=base_stat[0],native5_daily_dd=base_stat[1],native5_minute_dd=mr5.minute_dd,cash_annual=cash_stat[0],cash_dd=cash_stat[1],annual_vol=q[4],base_vol=base_stat[4],worst_day=q[2],base_worst_day=base_stat[2],tail5_mean=q[3],base_tail5_mean=base_stat[3],minute_dd_lower=q[1],minute_dd_conservative_upper=bound,prior_episode_bound=Z.conditional_dd_bound.min(),bound_from='initial' if i[k]==0 else cal[i[k]-1],bound_to='initial' if j[k]==0 else cal[j[k]-1],peak_trough_pairs=len(i),daily_endpoint_max_error=np.max(abs(zc-Z.combined))))
 # sample assertions for each actual close pair and bounds
 assert (bound>=Z.conditional_dd_bound.min()-1e-8), (key,bound,Z.conditional_dd_bound.min())
pd.DataFrame(out).to_csv(O/'combined_daily.csv',index=False);pd.DataFrame(rows).to_csv(O/'risk_summary.csv',index=False);pd.DataFrame(years).to_csv(O/'period_summary.csv',index=False);pd.DataFrame(states).to_csv(O/'episode_state_correlation.csv',index=False);pd.DataFrame(checks).to_csv(O/'native_episode_reconciliation.csv',index=False)
(O/'source_manifest.json').write_text(json.dumps({str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (p,ep,M,RV)},indent=2));(O/'result.json').write_text(json.dumps(dict(days=n,accounts=len(rows),matched_native_episodes=len(checks),daily_paths=len(out),native_minute_actual=mr.minute_dd,native_daily=mr.daily_dd,max_boundary_error=max(x['daily_endpoint_max_error'] for x in rows),pair_count=len(i)),indent=2))
print(pd.DataFrame(rows).query("scenario=='pressure' and arm in ['gold','cash','bond','naive_equal']")[['basket','arm','annual','daily_dd','minute_dd_conservative_upper','prior_episode_bound','annual_vol','worst_day']].round(5).to_string(index=False),flush=True)

