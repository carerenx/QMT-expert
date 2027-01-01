from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time,statistics
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_external_late_rank_20270102';U=R/'dot_ths_late_daily_reference_20270102'
while not (O/'source_result.json').exists():time.sleep(20)
P=pd.read_csv(O/'rank_source_local.csv',dtype={'code':str});assert len(P)==972 and P.code.is_unique
D=json.loads((U/'source_manifest.json').read_text());ds=pd.DatetimeIndex(pd.to_datetime([x['date'] for x in D]));i=ds.get_loc(pd.Timestamp('2026-11-19'));cc=list(P.code);symbols=[('sh.' if c.startswith('6') else 'sz.')+c for c in cc];X=[]
for z in D[i-20:i+1]:
 p=U/'raw'/(z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];a=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str}).set_index('code').reindex(symbols)
 X.append(a)
for k,c in enumerate(cc):
 p=P.iloc[k];h=pd.DataFrame([x.iloc[k] for x in X]);prior=h.iloc[:-1];today=h.iloc[-1]
 close=pd.to_numeric(prior.close,errors='coerce').to_numpy();ref=pd.to_numeric(prior.preclose,errors='coerce').to_numpy();amt0=pd.to_numeric(prior.amount,errors='coerce').to_numpy(); prior_status=prior.tradestatus.to_numpy(); amt=np.where(np.isfinite(amt0),amt0,0.)
 known=np.isfinite(close).all() and np.isfinite(ref).all() and (close>0).all() and (ref>0).all() and (np.isfinite(amt0)|(prior_status=='0')).all()
 score=float(statistics.stdev(np.log(close/ref))) if known else np.nan;liq=float(np.median(amt)) if known else np.nan
 tr=today.tradestatus=='1';r=float(today.preclose);low=float(today.low);high=float(today.high);possible=bool(tr and known and liq>=1e8 and high>max(3,.907*r) and low<min(90,1.093*r))
 if p.reason=='ok':
  actual=bool(known and liq>=1e8 and 3<p.ten<90 and p.volume>0 and abs(p.ten/r-1)<.093)
  assert not actual or possible
  status='eligible' if actual else 'ineligible'
 elif not tr:status='not_traded' if today.tradestatus=='0' else 'unknown_status'
 elif not known:status='unknown_prior'
 elif not possible:status='ineligible_bounds'
 else:status='uncertain_possible'
 P.loc[P.index[k],['score','liquidity','reference','daily_low','daily_high','rank_status']]=[score,liq,r,low,high,status]
basic=pd.read_csv(R/'dot_historical_listing_age_20270102/stock_basic.csv',dtype=str).set_index('code')
assert basic.loc['sh.601198','outDate']=='2026-10-19'
assert len(P[(P.code=='601198')&(P.rank_status=='unknown_status')])==1
P.loc[P.code=='601198','rank_status']='delisted_verified'
(O/'delisting_proof.json').write_text(json.dumps(dict(code='601198',date='2026-10-19',source='https://www.sse.com.cn/disclosure/announcement/listing/stock/c/c_20261012_10834560.shtml',notice='2026-10-12 exchange final listing termination, confirmed BaoStock historical outDate'),indent=2))
P.to_csv(O/'ranks_local.csv',index=False);summary=[];selected=[]
for g,z in P.groupby('group',sort=False):
 A=z[z.rank_status=='eligible'].sort_values(['score','code'],ascending=[False,True]);B=z[z.rank_status=='uncertain_possible'].sort_values(['score','code'],ascending=[False,True]);unknown=z[z.rank_status.isin(['unknown_status','unknown_prior'])];top=A.head(5);assert len(top)==5
 combined=pd.concat([A,B]).sort_values(['score','code'],ascending=[False,True]);bound=combined.head(5).code.tolist();names=top.code.tolist()
 stable=bound==names and unknown.empty
 summary.append(dict(group=g,size=len(z),known_eligible=len(A),known_ineligible=int(z.rank_status.isin(['ineligible','ineligible_bounds','not_traded','delisted_verified']).sum()),uncertain_possible=len(B),unknown=len(unknown),stable=stable,rank5_score=float(top.score.iloc[-1]),max_uncertain_score=float(B.score.max()) if len(B) else None))
 if stable:selected.append(dict(group=g,ranked_targets=names))
 if g=='original':
  sig=json.loads((R/'dot_ths_v312_late_round_20270102/pretrade_signal.json').read_text());assert stable and names==sig['ranked_targets'] and len(A)==sig['eligible']
pd.DataFrame(summary).to_csv(O/'rank_aggregate.csv',index=False);(O/'frozen_ranked_targets_local.json').write_text(json.dumps(selected,indent=2));(O/'rank_result.json').write_text(json.dumps(dict(groups=len(summary),stable_groups=len(selected),frozen_sha=hashlib.sha256((O/'frozen_ranked_targets_local.json').read_bytes()).hexdigest(),source_sha=hashlib.sha256((O/'rank_source_local.csv').read_bytes()).hexdigest(),method='exact known 20 actual daily reference returns, past median amount, source minute eligibility; missing candidates bounded by observed actual daily high/low and score; no rank if any missing possible outranks fifth'),indent=2));print(pd.DataFrame(summary).to_string(index=False),flush=True)

