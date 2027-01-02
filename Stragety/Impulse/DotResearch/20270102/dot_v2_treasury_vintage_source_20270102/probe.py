"""Audit Treasury H.15 source extension and test ALFRED first-vintage access."""
from pathlib import Path
import urllib.request,hashlib,json
import concurrent.futures
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_v2_treasury_vintage_source_20270102")
O.mkdir(exist_ok=True,parents=True)
U={f"treasury_{y}":f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={y}" for y in (2025,2026)}
U["alfred_page"]="https://alfred.stlouisfed.org/series/downloaddata?seid=DGS2"
U["alfred_graph_probe"]="https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=DGS2&cosd=2020-01-01&coed=2020-02-10&vintage_date=2020-02-01"
def fetch(kv):
 k,u=kv
 try:
  with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=18) as p:b=p.read();url=p.geturl();status=p.status
  path=O/(k+(".xml" if "treasury" in k else ".html" if k=="alfred_page" else ".csv"));path.write_bytes(b)
  print(k,len(b),b[:140],flush=True);return dict(key=k,url=u,final=url,status=status,sha256=hashlib.sha256(b).hexdigest(),bytes=len(b))
 except Exception as e:return dict(key=k,url=u,error=str(e))
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:P=list(ex.map(fetch,U.items()))
(O/"sources.json").write_text(json.dumps(P,indent=2));print(P,flush=True)

