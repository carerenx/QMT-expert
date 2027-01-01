from pathlib import Path
import urllib.request,urllib.parse,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_exchange_margin_20270102')
meta=json.loads((R/'source.json').read_text())
with urllib.request.urlopen(urllib.request.Request(meta['url'],headers={'User-Agent':'Mozilla/5.0','Referer':meta['official_page']}),timeout=60) as r:raw=r.read()
# The official endpoint is rolling. Do not overwrite a frozen snapshot if changed.
assert hashlib.sha256(raw).hexdigest()==meta['sha256'], 'current archive differs from frozen research snapshot'
p=R/'sse_summary_raw.json'
if p.exists():assert hashlib.sha256(p.read_bytes()).hexdigest()==meta['sha256']
else:p.write_bytes(raw)
