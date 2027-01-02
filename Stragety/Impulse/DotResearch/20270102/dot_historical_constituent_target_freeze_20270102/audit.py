from pathlib import Path
import pandas as pd,numpy as np,hashlib,json,shutil
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');P=R/'dot_historical_constituent_true_5m_source_20270102';O=R/'dot_historical_constituent_target_freeze_20270102';O.mkdir(exist_ok=True)
f=json.loads((P/'freeze.json').read_text());T=pd.read_csv(P/'frozen_targets.csv',dtype={'picks':str});Q=pd.read_csv(P/'observed_rank.csv',dtype={'code':str});M=json.loads((P/'manifest_partial.json').read_text())[:f['signal_queries']];assert len(T)==f['target_rows']==122 and len(Q)==len(M)==f['signal_queries'];assert hashlib.sha256((P/'frozen_targets.csv').read_bytes()).hexdigest()==f['sha'] and hashlib.sha256((P/'ranks_before_quote.csv').read_bytes()).hexdigest()==f['rank_sha'];assert all(x['start']==x['end'] for x in M)
for x in M:
 p=P/'raw'/x['file'];assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha']
for z in T.itertuples():
 W=Q[(Q.date==z.date)&(Q.group==z.group)].sort_values('rank');p=W[W.valid].code.tolist();assert len(p)==5 and ' '.join(p)==z.picks and len(W)==z.queried and W.iloc[-1].valid;assert len(set(p))==5
G=pd.read_csv(R/'dot_actual_constituent_freshness_gate_20270102/frozen_event_freshness_gate.csv').set_index('date');assert T.date.nunique()==len(G)==61;T['fresh']=T.date.map(G.fresh_stock_pools);assert T.fresh.sum()==96
for x in ['freeze.json','frozen_targets.csv','ranks_before_quote.csv','observed_rank.csv','protocol.json','skipped.csv','events.csv']:shutil.copyfile(P/x,O/x)
(O/'signal_only_manifest.json').write_text(json.dumps(M,indent=2));V=Q.groupby(['reason','mode']).size().rename('queries').reset_index();V.to_csv(O/'rank_rejections.csv',index=False);T.groupby(['cohort','mode','fresh']).size().rename('groups').reset_index().to_csv(O/'cohort_coverage.csv',index=False);(O/'result.json').write_text(json.dumps(dict(events=T.date.nunique(),groups=len(T),seats=f['seats'],signal_queries=len(Q),rejected=int((~Q.valid).sum()),fresh_events=int(G.fresh_stock_pools.sum()),fresh_groups=int(T.fresh.sum()),frozen_target_sha=f['sha'],rank_sha=f['rank_sha'],gate_sha=hashlib.sha256((R/'dot_actual_constituent_freshness_gate_20270102/frozen_event_freshness_gate.csv').read_bytes()).hexdigest()),indent=2));print(V.to_string(index=False),flush=True)

