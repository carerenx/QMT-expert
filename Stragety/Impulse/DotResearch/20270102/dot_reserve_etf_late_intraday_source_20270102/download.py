from pathlib import Path
import urllib.request,urllib.parse,json,hashlib,time
import pandas as pd
O=Path('research/dot_reserve_etf_late_intraday_source_20270102');raw=O/'raw';raw.mkdir(exist_ok=True);codes=['511010','518880','511260','159934'];man=[]
protocol=dict(codes=codes,scope='Freeze the two bond/gold reserve baskets from284, no candidate selection by outcome. Public Sina completed 5/15-minute endpoint same documented source as98/other old validation, at most1970 rows per symbol and scale. Request each once sequential, 1.5s after success, stop provider at first error. Preserve exact JSON and hashes; do not invent missing opening auction or amount. Validate complete known 48/16 bars and daily OHLC/volume against independent Tencent daily source. 15m is not 5m or 1m. Late coverage only.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
try:
 for c in codes:
  for scale in (5,15):
   u='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol=('sz' if c.startswith('15') else 'sh')+c,scale=scale,ma='no',datalen=1970));p=raw/f'{c}_{scale}.json'
   if not p.exists():
    with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=35) as f:b=f.read()
    p.write_bytes(b);time.sleep(1.5)
   b=p.read_bytes();q=pd.DataFrame(json.loads(b));assert {'day','open','high','low','close','volume'}.issubset(q.columns) and len(q)<=1970 and q.day.is_unique;man.append(dict(code=c,scale=scale,rows=len(q),first=q.day.min(),last=q.day.max(),sha256=hashlib.sha256(b).hexdigest(),url=u));(O/'source_manifest.json').write_text(json.dumps(man,indent=2));print(man[-1],flush=True)
except Exception as e:(O/'source_failure.json').write_text(json.dumps({'error':str(e),'note':'stopped immediately, no retry'},indent=2));raise
(O/'result.json').write_text(json.dumps(dict(codes=len(codes),files=len(man),rows=sum(x['rows'] for x in man)),indent=2))
