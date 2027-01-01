from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,statistics
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dip_diverse_late_20270102';O.mkdir(exist_ok=True);U=R/'dot_external_late_60day_reference_20270102';RANK=R/'dot_ths_external_late_rank_20270102'
M=json.loads((U/'source_manifest.json').read_text());assert len(M)==61 and M[-1]['date']=='2026-11-19';P=pd.read_csv(RANK/'ranks_local.csv',dtype={'code':str});base=json.loads((RANK/'frozen_ranked_targets_local.json').read_text());assert len(base)==7
codes=P.code.tolist();symbols=[('sh.' if c.startswith('6') else 'sz.')+c for c in codes];d=[];out=[];raw=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');idx={c:k for k,c in enumerate(raw['codes'])};dates=pd.DatetimeIndex(pd.to_datetime(raw['dates']));valid=raw['valid'];rawohl={k:raw[k] for k in ['open','high','low','close']}
for z in M[:-1]:
 p=U/'raw'/(z['date']+'.csv');assert hashlib.sha256(p.read_bytes()).hexdigest()==z['sha256'];Q=pd.read_csv(p,dtype={'code':str,'tradestatus':str}).set_index('code').reindex(symbols);x=Q[['close','preclose']].astype(float).to_numpy();good=np.isfinite(x).all(1)&(x>0).all(1);lr=np.where(good,np.log(x[:,0]/x[:,1]),np.nan);actual=Q.tradestatus=='1';j=dates.get_loc(pd.Timestamp(z['date']));mapped=np.array([idx.get(c,-1) for c in symbols]);k=(mapped>=0)&actual.to_numpy();match=np.ones(len(codes),bool)
 for n in rawohl:match[k]&=(np.float32(Q[n].astype(float).to_numpy()[k])==rawohl[n][j,mapped[k]])
 assert (match[k]&valid[j,mapped[k]]).all(),z['date']
 d.append(lr);out.append(dict(date=z['date'],actual=int(actual.sum()),mapped=int(k.sum()),ohlc_exact=int(match[k].sum()),return_known=int(good.sum())))
D=np.array(d).T;assert D.shape==(972,60);ci={c:k for k,c in enumerate(codes)};stats=[];frozen=[]
for x in base:
 g=x['group'];names=x['ranked_targets'];sub=P[P.group==g];A=sub[sub.rank_status=='eligible'].sort_values(['score','code'],ascending=[False,True]);assert A.head(5).code.tolist()==names
 shortlist=names+[c for c in A.code if c not in names][:10];assert len(shortlist)==15
 uncertain=sub[sub.rank_status=='uncertain_possible'];if_possible=bool((uncertain.score>=float(A.iloc[14].score)).any());known=bool(np.isfinite(D[[ci[c] for c in shortlist]]).all())
 if if_possible or not known:
  stats.append(dict(group=g,stable=False,uncertain_shortlist=if_possible,known60=known,changed=None));continue
 X=D[[ci[c] for c in shortlist]];corr=np.corrcoef(X);assert np.isfinite(corr).all()
 for i,c in enumerate(shortlist):assert abs(statistics.stdev(X[i,-20:])-float(A[A.code==c].score.iloc[0]))<1e-9
 chosen=[0]
 while len(chosen)<5:
  left=[k for k in range(15) if k not in chosen];candidate=[(max(corr[k,x] for x in chosen),k) for k in left];feasible=[k for q,k in candidate if q<=.65];chosen.append(feasible[0] if feasible else min(candidate)[1])
 def score(ix):
  a=corr[np.ix_(ix,ix)][np.triu_indices(5,1)];return a.mean(),a.max()
 bc,bm=score(list(range(5)));nc,nm=score(chosen);target=[shortlist[k] for k in chosen];stats.append(dict(group=g,stable=True,uncertain_shortlist=False,known60=True,changed=5-len(set(target)&set(names)),base_mean_corr=bc,diverse_mean_corr=nc,base_max_corr=bm,diverse_max_corr=nm));frozen.append(dict(group=g,base=names,diverse=target))
pd.DataFrame(out).to_csv(O/'prior_daily_audit.csv',index=False);pd.DataFrame(stats).to_csv(O/'rank_aggregate.csv',index=False);(O/'frozen_targets_local.json').write_text(json.dumps(frozen,indent=2));(O/'rank_result.json').write_text(json.dumps(dict(groups=len(stats),stable=len(frozen),changed_groups=sum(x.get('changed',0)>0 for x in stats if x.get('changed') is not None),new_targets=len(set(c for x in frozen for c in x['diverse'])-set(c for x in frozen for c in x['base'])),frozen_sha=hashlib.sha256((O/'frozen_targets_local.json').read_bytes()).hexdigest(),source_sha=hashlib.sha256((U/'source_manifest.json').read_bytes()).hexdigest(),criterion='same predeclared top15 max pair corr0.65 greedy; if no candidate meets, minimum max correlation; no future outcome used for alternate ranks'),indent=2));print(pd.DataFrame(stats).round(5).to_string(index=False),flush=True)

