from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_constituent_official_crosscheck_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_source_20270102'
proof=[dict(effective='2026-06-15',before='2026-05-29',after='2026-06-30',index='sz50',removed=['600104','600690','601225','601816','601985'],added=['600089','600183','601600','601688','603986'],source='https://big5.sse.com.cn/site/cht/www.sse.com.cn/market/sseindex/diclosure/c/10820183/files/eaebcb5e5ad343ce87ce9a55f8ba3cce.pdf'),dict(effective='2026-12-14',before='2026-11-30',after='2026-12-31',index='sz50',removed=['600050','600760','600809','600930','601658'],added=['600176','600989','601869','688072','688498'],source='https://big5.sse.com.cn/site/cht/www.sse.com.cn/market/sseindex/diclosure/c/10839235/files/46c24318d4344227ac30f09058e60992.pdf')]
(O/'official_proof.json').write_text(json.dumps(proof,indent=2))
while not (P/'result.json').exists():time.sleep(30)
S=pd.read_csv(P/'membership.csv',dtype=str);rows=[];summary=[]
for x in proof:
 nm=x['index'];a=S[(S['index']==nm)&(S.request==x['before'])];b=S[(S['index']==nm)&(S.request==x['after'])];assert len(a)==len(b)==50
 aa=set(a.code.str[3:]);bb=set(b.code.str[3:]);added=bb-aa;removed=aa-bb
 for typ,codes in [('removed',x['removed']),('added',x['added'])]:
  for c in codes:rows.append(dict(index=nm,effective=x['effective'],before=x['before'],after=x['after'],code=c,expected=typ,observed_before=c in aa,observed_after=c in bb,matches=(c in aa and c not in bb) if typ=='removed' else (c not in aa and c in bb),source=x['source']))
 summary.append(dict(effective=x['effective'],provider_added=len(added),provider_removed=len(removed),official_added=len(x['added']),official_removed=len(x['removed']),unmatched_additions=' '.join(sorted(added-set(x['added']))),unmatched_removals=' '.join(sorted(removed-set(x['removed'])))))
T=pd.DataFrame(rows);T.to_csv(O/'official_matches.csv',index=False);pd.DataFrame(summary).to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(official_changes=len(T),matches=int(T.matches.sum()),provider_sha=hashlib.sha256((P/'membership.csv').read_bytes()).hexdigest()),indent=2));print(T.to_string(index=False),flush=True);print(pd.DataFrame(summary).to_string(index=False),flush=True)

