from pathlib import Path
import json,hashlib,lzma,io
import numpy as np,pandas as pd
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=R/'research/dot_defensive_reserve_daily_risk_bounds_20270102';V=R/'research/dot_segregated_defensive_reserve_20270102';O=R/'research/dot_reserve_tax_adjusted_paired_stability_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Fixed-order conservative tax reserve reconstruction exactly as report190: original 188 daily marks minus 6/12/18 yuan from actual600570 ex-date2022-08-18; all dynamic fills unchanged in190. Compare exact daily annual/end/DD to report190 fixed-order and integrated229 base summaries; 226 actual reference correction aggregate unchanged. Do not claim entire integrated minute path bit-identical from summaries. Transform previous valid original minute drawdown bounds as subtracting constant tax from source opening mark on ex-date: for original N_s=x, N_t>=max(L_t,c*x), corrected combined ratio=(max(L_t,c*x)-tax_t+Rlow_t)/(x-tax_s+Rhigh_s), min at endpoints/kink. Valid for original mark process and explicit tax reserve, not actual corrected minute simulation. Existing 36 separate reserve accounts, no reallocation or new portfolio optimization. Actual rolling252-session return/dailyDD, early and recent, paired stationary contiguous block resample20/60/120 of realized log returns with same date choices, 2000 replications, diagnostic not exact portfolio re-execution or future probabilistic promises. Report remove single best calendar year of paired log delta, no selecting allocation. No actual broker account.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
p=D/'dot_native_dividend_tax_audit_20270102/daily_aggregate.csv.manifest.json';m=json.loads(p.read_text());raw=lzma.decompress(b''.join((p.parent/q['name']).read_bytes() for q in m['parts']));assert hashlib.sha256(raw).hexdigest()==m['sha256'];N=pd.read_csv(io.BytesIO(raw)).pivot(index='date',columns='capital',values='original_nav').sort_index();cal=N.index.tolist();n=len(N);di={d:i for i,d in enumerate(cal)};tax=np.array(N.index>='2022-08-18',float);v3=N[30000].to_numpy();v5=N[50000].to_numpy();u3=v3-12*tax;u5=v5-18*tax
def calc(v,ini):
 z=np.r_[ini,v];return (z[-1]/z[0])**(252/(len(z)-1))-1,(z/np.maximum.accumulate(z)-1).min()
F=pd.read_csv(D/'dot_native_stock_bonus_tax_20270102/fixed_order_tax_summary.csv').set_index('capital');H=pd.read_csv(D/'dot_native_jump_threshold_actual_reference_tax_20270102/summary.csv').query("label=='base' and period=='all'").set_index('capital')
ref=[]
for cap in [20000,30000,50000]:
 v=N[cap].to_numpy()-F.loc[cap,'additional_short_holding_tax']*tax;a,d=calc(v,cap)
 assert abs(a-F.loc[cap,'annual'])<1e-12 and abs(d-F.loc[cap,'dd'])<1e-12 and abs(v[-1]-F.loc[cap,'tax_adjusted_fixed_end'])<1e-7
 assert abs(a-H.loc[cap,'annual'])<1e-12 and abs(d-H.loc[cap,'dd'])<1e-12 and abs(v[-1]-H.loc[cap,'end_nav'])<1e-7
 ref.append(dict(capital=cap,annual=a,dd=d,end=v[-1],exact_190_229_summary_match=True))
pd.DataFrame(ref).to_csv(O/'tax_reconciliation.csv',index=False)
# Conditional bound reuses actual original-mark envelopes.
A=pd.read_csv(P/'combined_daily.csv').query("basket=='A' and arm=='cash' and scenario=='pressure'").sort_values('date');assert list(A.date)==cal
L=np.r_[30000,A.native_low];U=np.r_[30000,A.native_high];E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual'");ep=np.full(n,-1);dc=np.zeros(n)
for k,x in enumerate(E.itertuples()):
 ix=(N.index>=x.start)&(N.index<=x.last);ep[ix]=k;dc[ix]=1+x.base_minute_dd
M=pd.read_csv(D/'dot_native_actual_minute_risk_20270102/summary.csv');cg=1+M.query("account=='dot_pulse_capital_replay_20270102/30000' and period=='all'").minute_dd.iloc[0];i,j=np.triu_indices(n+1);ep=np.r_[-2,ep];dc=np.r_[1,dc];c=np.maximum(np.where(ep[i]==ep[j],dc[i],cg),cg);xx=np.stack([L[i],U[i],np.clip(L[j]/c,L[i],U[i])]);yy=np.maximum(L[j],c*xx);tx=np.r_[0.,12*tax]
base_ret=np.diff(np.log(np.r_[50000,u5]));B0=calc(u5,50000);W=pd.read_csv(V/'reserve_daily.csv');out=[];roll=[];boot=[];leave=[];daily=[]
# Reserve results use realized daily portfolio weights/path; resampling not executable capital paths.
rng=np.random.default_rng(20270102)
for key,T in W.groupby(['basket','arm','clock','scenario']):
 T=T.set_index('date').reindex(cal);r=T.nav.to_numpy();comb=u3+r;v=np.r_[50000,comb];z=np.diff(np.log(v));a,d=calc(comb,50000);rl=np.r_[20000,T.low_envelope];ru=np.r_[20000,T.high_envelope];bound=float(((yy-tx[j]+rl[j])/(xx-tx[i]+ru[i])).min()-1);assert bound<=d+1e-8
 out.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],annual=a,daily_dd=d,conditional_minute_bound=bound,base_annual=B0[0],base_daily_dd=B0[1],end=comb[-1]))
 for k,d0 in enumerate(cal):daily.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],date=d0,native3_tax=u3[k],native5_tax=u5[k],reserve=r[k],combined=comb[k]))
 for k in range(252,n+1):
  a0,d0=calc(v[k-251:k+1],v[k-252]);bb=np.r_[50000,u5];b0,dd0=calc(bb[k-251:k+1],bb[k-252]);roll.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],last=cal[k-1],annual=a0,base_annual=b0,dd=d0,base_dd=dd0,delta=a0-b0,risk_improvement=d0-dd0))
 for h in [20,60,120]:
  idx=((rng.integers(0,n,(2000,int(np.ceil(n/h))))[:,:,None]+np.arange(h))%n).reshape(2000,-1)[:,:n]
  x=z[idx];y=base_ret[idx];xv=np.exp(np.c_[np.zeros(len(x)),np.cumsum(x,axis=1)]);yv=np.exp(np.c_[np.zeros(len(y)),np.cumsum(y,axis=1)]);ann=np.exp(x.mean(1)*252)-np.exp(y.mean(1)*252);dx=(xv/np.maximum.accumulate(xv,axis=1)-1).min(1);dy=(yv/np.maximum.accumulate(yv,axis=1)-1).min(1);ri=dx-dy
  boot.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],block=h,annual_diff=a-B0[0],ann_lo=np.quantile(ann,.025),ann_hi=np.quantile(ann,.975),risk_lo=np.quantile(ri,.025),risk_hi=np.quantile(ri,.975),prob_lower_dd=np.mean(ri>0),prob_return_within2pp=np.mean(ann>=-.02)))
 for y in range(2021,2027):
  ix0=np.array([d.startswith(str(y)) for d in cal]);j0=~ix0;leave.append(dict(basket=key[0],arm=key[1],clock=key[2],scenario=key[3],excluded_year=y,year_log_delta=(z-base_ret)[ix0].sum(),remaining_annual_delta=np.exp(z[j0].mean()*252)-np.exp(base_ret[j0].mean()*252)))
pd.DataFrame(daily).to_csv(O/'corrected_daily.csv',index=False);pd.DataFrame(out).to_csv(O/'risk_summary.csv',index=False);R0=pd.DataFrame(roll);R0.to_csv(O/'rolling252.csv',index=False);pd.DataFrame(boot).to_csv(O/'bootstrap_diagnostic.csv',index=False);pd.DataFrame(leave).to_csv(O/'leave_year_out.csv',index=False)
S=R0.groupby(['basket','arm','clock','scenario']).agg(windows=('last','size'),annual_delta_median=('delta','median'),risk_improvement_median=('risk_improvement','median'),fraction_return_near=('delta',lambda x:(x>=-.02).mean()),fraction_lower_dd=('risk_improvement',lambda x:(x>0).mean()),fraction_return_positive=('annual',lambda x:(x>0).mean())).reset_index();S.to_csv(O/'rolling_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(accounts=len(out),days=n,rolling_windows=len(R0),bootstrap_rows=len(boot),tax_summary_match=3,peak_trough_pairs=len(i)),indent=2));print(pd.DataFrame(out).query("scenario=='pressure' and arm in ['gold','cash','naive_equal']")[['basket','arm','annual','daily_dd','conditional_minute_bound']].round(5).to_string(index=False));print(S.query("scenario=='pressure' and arm in ['gold','cash','naive_equal']").round(5).to_string(index=False),flush=True)

