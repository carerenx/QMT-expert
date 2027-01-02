from pathlib import Path
import json,hashlib,math,lzma
import pandas as pd,numpy as np
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=R/'research/dot_segregated_defensive_reserve_20270102';Q=R/'research/dot_defensive_reserve_daily_risk_bounds_20270102';O=R/'research/dot_native_state_specific_reserve_carry_20270102';O.mkdir(parents=True,exist_ok=True)
protocol=dict(scope='Exact historical native state calendar reconstructed from 60 archived original entry dates, dip12/jump3; final dip truncated at sample end. Count cash971/dip271/jump111 verified against independent full minute 189. State observed after close, reserve only uses yesterday state and rebalances at next session when observed state changes; reserve independent of native money, no anticipated new pulse. Two existing fund baskets and static cash/bond/gold/equal controls, fixed four state maps: gold while cash then bond or cash during both pulse states; gold while cash/jump then bond on dip; reverse gold only during pulse. No threshold search. Real daily raw prices, integer shares, actual disclosed actions, fees and pressure high/low, same data & execution as 284. Exact original daily-native marks not later correction; use conservative 295 native bounds. Static cash, gold and bond results must reproduce. Also additive dollar P&L by actual state, cash-floor proof of idle dates and pure mark differences; decomposition ex-post diagnostic not rule. Annual early/recent, trim annual best periods, 60-trading-day block paired log daily return comparisons; not real investment advice.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
N0=pd.read_csv(Q/'combined_daily.csv').query("basket=='A' and arm=='cash' and scenario=='pressure'").sort_values('date');dates=N0.date.tolist();n=len(dates);j0={d:i for i,d in enumerate(dates)}
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual'")
state=np.repeat('cash',n).astype(object);epi=np.full(n,-1);c=np.zeros(n)
for k,x in enumerate(E.itertuples()):
 i,j=j0[x.start],j0[x.last];h=min(12 if x.mode=='dip' else 3,j-i+1);assert (state[i:i+h]=='cash').all();state[i:i+h]=x.mode;epi[i:j+1]=k;c[i:j+1]=1+x.base_minute_dd
counts=pd.Series(state).value_counts().to_dict();assert counts=={'cash':971,'dip':271,'jump':111}
v3=N0.native3.to_numpy();v5=N0.native5.to_numpy();L=np.r_[30000,N0.native_low];U=np.r_[30000,N0.native_high];sr=pd.read_csv(D/'dot_native_actual_minute_risk_20270102/summary.csv');cg=1+sr[(sr.account=='dot_pulse_capital_replay_20270102/30000')&(sr.period=='all')].minute_dd.iloc[0];ii,jj=np.triu_indices(n+1);e2=np.r_[-2,epi];c2=np.r_[1,c];cc=np.maximum(np.where(e2[ii]==e2[jj],c2[ii],cg),cg);xx=np.stack([L[ii],U[ii],np.clip(L[jj]/cc,L[ii],U[ii])]);yy=np.maximum(L[jj],cc*xx)
# Actual cash-floor proof, no assertion that schedule cash implies no residual receivable.
mp=D/'dot_native_dividend_tax_audit_20270102/daily_aggregate.csv.manifest.json';m=json.loads(mp.read_text());raw=lzma.decompress(b''.join((mp.parent/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(raw).hexdigest()==m['sha256'];from io import BytesIO
A=pd.read_csv(BytesIO(raw));A=A.pivot(index='date',columns='capital',values='model_cash_floor').reindex(dates);prior3=np.r_[30000,v3[:-1]];prior5=np.r_[50000,v5[:-1]];proof3=np.isclose(A[30000],v3,atol=1e-7,rtol=0)&np.isclose(v3,prior3,atol=1e-7,rtol=0);proof5=np.isclose(A[50000],v5,atol=1e-7,rtol=0)&np.isclose(v5,prior5,atol=1e-7,rtol=0);proofboth=proof3&proof5
orig=(P/'study.py').read_text();body=orig[orig.index('Q=pd.read_csv'):orig.index(' p3=EP[30000];p5=EP[50000];before=')];body=body.replace("Q=pd.read_csv(O/'defensive_daily.csv'","Q=pd.read_csv(P/'defensive_daily.csv'");a=body.index('E=pd.read_csv');b=body.index('def fee');body=body[:a]+body[b:]
body=body.replace("if arm=='cash':return np.zeros(2)","if arm in state_maps:\n  state0=state_by_day.get(cal[j-1],'cash');chosen=state_maps[arm][state0]\n  return np.zeros(2) if chosen=='cash' else np.array([1.,0.]) if chosen=='bond' else np.array([0.,1.])\n if arm=='cash':return np.zeros(2)")
body=body.replace("reb=j==start or arm in ['asset_trend','risk_off_gold'] and (j-start-clock)%20==0","reb=j==start or arm in state_maps and state_maps[arm][state_by_day.get(cal[j-1],'cash')]!=state_maps[arm][state_by_day.get(cal[j-2],'cash')]")
state_by_day=dict(zip(dates,state));state_maps={'gold_cash_bond_pulse':{'cash':'gold','dip':'bond','jump':'bond'},'gold_cash_cash_pulse':{'cash':'gold','dip':'cash','jump':'cash'},'gold_cashjump_bond_dip':{'cash':'gold','dip':'bond','jump':'gold'},'gold_pulse_cash_else':{'cash':'cash','dip':'gold','jump':'gold'}};exec(body);P=R/'research/dot_segregated_defensive_reserve_20270102';Q=R/'research/dot_defensive_reserve_daily_risk_bounds_20270102'
arms=['cash','bond','gold','naive_equal']+list(state_maps)
for basket,ix in baskets:
 for arm in arms:
  for sc in ['normal','pressure']:sim(basket,ix,arm,0,sc)
V=pd.concat(daily,ignore_index=True);V.to_csv(O/'reserve_daily.csv',index=False);pd.DataFrame(orders).to_csv(O/'orders.csv',index=False);pd.DataFrame(actlog).to_csv(O/'actions.csv',index=False);pd.DataFrame(checks).to_csv(O/'ledger_checks.csv',index=False)
origV=pd.read_csv(P/'reserve_daily.csv');rows=[];DD=[];attr=[];periods=[];persample=[]
def calc(v,initial):
 z=np.r_[initial,v];r=z[1:]/z[:-1]-1;dd=(z/np.maximum.accumulate(z)-1).min();return (z[-1]/z[0])**(252/len(v))-1,dd,r.std()*np.sqrt(252)
base=calc(v5,50000);pnl3=v3-prior3;pnl5=v5-prior5
for key,T in V.groupby(['basket','arm','scenario']):
 T=T.set_index('date').reindex(dates);assert not T.nav.isna().any();r=T.nav.to_numpy();rl=np.r_[20000,T.low_envelope];ru=np.r_[20000,T.high_envelope];z=v3+r;ret=calc(z,50000);bound=float(((yy+rl[jj])/(xx+ru[ii])).min()-1);assert bound<=ret[1]+1e-6
 if key[1] in ['cash','bond','gold','naive_equal']:
  bench=origV[(origV.basket==key[0])&(origV.arm==key[1])&(origV.scenario==key[2])].set_index('date').reindex(dates);assert np.max(abs(bench.nav-r))<1e-7
 rv=np.r_[20000,r];pnlr=np.diff(rv);delta=pnl3+pnlr-pnl5;assert abs(delta.sum()-(z[-1]-v5[-1]))<1e-7
 comb=np.r_[50000,z];dd=comb/np.maximum.accumulate(comb)-1;lg=np.diff(np.log(comb));b5=np.diff(np.log(np.r_[50000,v5]));rows.append(dict(basket=key[0],arm=key[1],scenario=key[2],annual=ret[0],daily_dd=ret[1],minute_bound=bound,vol=ret[2],end=z[-1],reserve_end=r[-1],base_annual=base[0],base_daily_dd=base[1],orders=sum(1 for q in orders if (q['basket'],q['arm'],q['scenario'])==key)))
 for k,d in enumerate(dates):DD.append(dict(basket=key[0],arm=key[1],scenario=key[2],date=d,state=state[k],state_known=state[k-1] if k else 'cash',proof_idle=bool(proofboth[k]),native3=v3[k],native5=v5[k],reserve=r[k],combined=z[k],delta_log=lg[k]-b5[k]))
 for label,mask in [('all',np.ones(n,bool)),('cash',state=='cash'),('dip',state=='dip'),('jump',state=='jump'),('proof_both_idle',proofboth),('uncertain_cash',(state=='cash')&~proofboth)]:
  if mask.sum():attr.append(dict(basket=key[0],arm=key[1],scenario=key[2],state=label,days=int(mask.sum()),native3_pnl=pnl3[mask].sum(),native5_pnl=pnl5[mask].sum(),reserve_pnl=pnlr[mask].sum(),combined_pnl=(pnl3[mask]+pnlr[mask]).sum(),delta_pnl=delta[mask].sum(),reserve_mean_return=(rv[1:]/rv[:-1]-1)[mask].mean()))
 for label,ix0 in [('early',np.where(np.array(dates)<'2024-01-01')[0]),('recent',np.where(np.array(dates)>='2024-01-01')[0])]+[(str(y),np.where(np.char.startswith(np.array(dates),str(y)))[0]) for y in range(2021,2027)]:
  a,b=ix0[0],ix0[-1]+1;t=calc(comb[a+1:b+1],comb[a]);g=calc(v5[a:b],50000 if a==0 else v5[a-1]);periods.append(dict(basket=key[0],arm=key[1],scenario=key[2],period=label,annual=t[0],daily_dd=t[1],base_annual=g[0],base_dd=g[1]))
X=pd.DataFrame(DD);X.to_csv(O/'paired_daily.csv',index=False);S=pd.DataFrame(rows);S.to_csv(O/'risk_summary.csv',index=False);pd.DataFrame(attr).to_csv(O/'state_pnl_attribution.csv',index=False);pd.DataFrame(periods).to_csv(O/'periods.csv',index=False)
for (basket,sc),T in X.groupby(['basket','scenario']):
 W=T.pivot(index='date',columns='arm',values='combined').reindex(dates);lg=np.diff(np.log(np.vstack([np.ones((1,len(W.columns)))*50000,W.to_numpy()])),axis=0);G=pd.DataFrame(lg,columns=W.columns)
 for arm in state_maps:
  for bench in ['gold','bond','naive_equal']:
   q=G[arm]-G[bench];blocks=pd.DataFrame({'b':np.arange(n)//60,'r':q}).groupby('b').r.agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);z=blocks[rng.integers(0,len(blocks),(10000,len(blocks)))].sum(1);v=z[:,0]/z[:,1]*252;persample.append(dict(basket=basket,scenario=sc,arm=arm,benchmark=bench,annual_log_delta=q.mean()*252,lo=np.quantile(v,.025),hi=np.quantile(v,.975),trim_best3_blocks=(blocks[:,0].sum()-np.sort(blocks[:,0])[-3:].sum())))
pd.DataFrame(persample).to_csv(O/'paired_block_ci.csv',index=False);(O/'result.json').write_text(json.dumps(dict(days=n,state_counts=counts,proof_both_idle=int(proofboth.sum()),proof_idle_in_cash=int((proofboth&(state=='cash')).sum()),accounts=len(S),max_ledger=max(x['error'] for x in checks)),indent=2));print(S.query("scenario=='pressure'")[['basket','arm','annual','daily_dd','minute_bound','orders','reserve_end']].round(5).to_string(index=False));print(pd.DataFrame(attr).query("basket=='A' and arm=='gold' and scenario=='pressure'").round(5).to_string(index=False),flush=True)

