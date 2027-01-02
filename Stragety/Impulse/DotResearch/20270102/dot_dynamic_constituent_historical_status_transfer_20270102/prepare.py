from pathlib import Path
import pandas as pd,io,json,lzma,hashlib
R=Path.cwd();P=R/'research/dot_dynamic_constituent_independent_hf_20270102';O=R/'research/dot_dynamic_constituent_historical_status_transfer_20270102';W=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_historical_constituent_true_5m_audit_20270102'
n='daily_audit.csv';m=json.loads((W/(n+'.manifest.json')).read_text());z=lzma.decompress(b''.join((W/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(z).hexdigest()==m['sha256']
w=pd.read_csv(io.BytesIO(z),dtype={'code':str});w['symbol']=w.code.map(lambda c:('sz.' if c.startswith('00') else 'sh.')+c);assert w.groupby(['symbol','date'])[['active','st']].nunique().max().max()==1
b=w[['symbol','date','active','st']].drop_duplicates().rename(columns={'active':'bs_active','st':'bs_st'})
v=pd.read_csv(P/'status_crosscheck.csv',dtype={'code':str,'is_st':str});u=v.merge(b,on=['symbol','date'],how='left',validate='one_to_one');assert len(u)==5703 and u.bs_st.notna().all() and u.bs_active.notna().all() and (u.active==u.bs_active).all()
u['vendor_advisory_before']=u.advisory_nonst_trade;u['advisory_nonst_trade']=u.bs_active&~u.bs_st
u.to_csv(O/'status_crosscheck.csv',index=False)
protocol=dict(scope='Windows reconnected. Recover actual as-recorded historical BaoStock daily trade/ST flags from report327 verified archived daily audit, full 5703 exact stock-date match, duplicate consistency, activity vs TDX cross-validation. Use solely replacement of advisory qtrade non-ST coverage with actual historical flag, no alteration of quotes/executor/targets/tick tolerance/costs. Native BaoStock historical status record is distinct from verified real-time availability; no claim independently audited publication timestamps. Re-run all frozen eligible, compare existing before-status paths for exact invariant. New source coverage chosen without returns.')
s=(R/'research/dot_dynamic_constituent_independent_execution_20270102/study.py').read_text()
orig=s
s=s.replace("O=R/'research/dot_dynamic_constituent_independent_execution_20270102'","O=R/'research/dot_dynamic_constituent_historical_status_transfer_20270102'")
s=s.replace("Q=pd.read_csv(P/'status_crosscheck.csv'","Q=pd.read_csv(O/'status_crosscheck.csv'")
s=s.replace('Stock true ST future from Windows actual BaoStock not available; historical qtrade status source exact file hash, raw price/refs crossmatch, but historical_pit_certified False. Require known vendor non-ST active through scheduled exit, label advisory not independent confirmed, no promotion or exact original policy reproduction claim.','Windows restored; require historical actual daily BaoStock trade/ST from report327, verified archive and exact keys plus TDX activity match; qtrade advisory retained for coverage comparison only. Historical as-recorded source, not proof of realtime publication timestamps.')
assert s!=orig
(O/'study.py').write_text(s)
ev=(R/'research/dot_dynamic_constituent_independent_execution_20270102/evaluate.py').read_text().replace("O=R/'research/dot_dynamic_constituent_independent_execution_20270102'","O=R/'research/dot_dynamic_constituent_historical_status_transfer_20270102'").replace('Vendor future ST advisory only, full native acceptance still awaits actual BaoStock ST/complete source.','Historical BaoStock daily ST flags restored; actual full daily/5m source completeness still limits eligibility.')
(O/'evaluate.py').write_text(ev)
r=dict(stock_days=len(u),daily_activity_agrees=int((u.active==u.bs_active).sum()),actual_nonst_active=int(u.advisory_nonst_trade.sum()),vendor_nonst_active=int(u.vendor_advisory_before.sum()),vendor_missing_recovered=int((u.advisory_nonst_trade&~u.vendor_advisory_before).sum()),source_sha=m['sha256'],original_engine_sha=hashlib.sha256(orig.encode()).hexdigest(),new_engine_sha=hashlib.sha256(s.encode()).hexdigest())
(O/'status_result.json').write_text(json.dumps(r,indent=2));(O/'preregister.json').write_text(json.dumps(protocol,indent=2));print(r)
