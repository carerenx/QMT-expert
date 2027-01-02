from pathlib import Path
import urllib.request,json,hashlib
P=Path('repo/Stragety/Impulse/DotResearch/20270102/dot_exchange_margin_20270102');O=Path('research/dot_credit_creation_consensus_20270102')
m=json.loads((P/'source.json').read_text())
try:
 with urllib.request.urlopen(urllib.request.Request(m['url'],headers={'User-Agent':'Mozilla/5.0','Referer':m['official_page']}),timeout=35) as r:b=r.read()
 q=json.loads(b);a=q.get('result') or q['pageHelp']['data'];assert len(a)>=1697
 (O/'sse_summary_raw.json').write_bytes(b)
 print('success',len(b),len(a),hashlib.sha256(b).hexdigest(),m['sha256'],flush=True)
except Exception as e:
 (O/'source_failure.json').write_text(json.dumps({'error':str(e),'url':m['url'],'note':'Stopped after single attempt, no bypass or substitute'},indent=2));print('source failed',str(e),flush=True)
