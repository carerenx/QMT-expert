from pathlib import Path
import sys,urllib.request,urllib.parse,json,concurrent.futures,re,datetime,hashlib
from html.parser import HTMLParser
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_cross_asset_20270102');O.mkdir(exist_ok=True)
codes=['511010','511260','518880','159934']
class Tables(HTMLParser):
 def __init__(self):super().__init__();self.tables=[];self.rows=None;self.row=None;self.cell=None
 def handle_starttag(self,tag,attrs):
  if tag=='table':self.rows=[]
  elif tag=='tr' and self.rows is not None:self.row=[]
  elif tag in ('td','th') and self.row is not None:self.cell=[]
 def handle_data(self,d):
  if self.cell is not None:self.cell.append(d)
 def handle_endtag(self,tag):
  if tag in ('td','th') and self.cell is not None:self.row.append(''.join(self.cell).strip());self.cell=None
  elif tag=='tr' and self.row is not None:self.rows.append(self.row);self.row=None
  elif tag=='table' and self.rows is not None:self.tables.append(self.rows);self.rows=None
def get(url,referer=None):
 hd={'User-Agent':'Mozilla/5.0'}
 if referer:hd['Referer']=referer
 with urllib.request.urlopen(urllib.request.Request(url,headers=hd),timeout=20) as r:return r.read()
def run(c):
 sym=('sz' if c.startswith('15') else 'sh')+c;end='2026-12-31';rows={};sources=[];act=None
 for n in range(4):
  p={'_var':'kline_day','param':f'{sym},day,,{end},640,','r':'0.751892490072597'}
  url='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?'+urllib.parse.urlencode(p)
  b=get(url,'https://gu.qq.com/');t=b.decode();x=json.loads(t[t.index('{'):].rstrip(';\r\n '));a=x['data'][sym]['day'];assert a
  (O/f'{c}_price{n}.json').write_bytes(b);sources.append(dict(url=url,rows=len(a),first=a[0][0],last=a[-1][0],sha256=hashlib.sha256(b).hexdigest()))
  for row in a:
   if row[0] in rows:assert rows[row[0]][:6]==row[:6]
   rows[row[0]]=row
  if a[0][0]<'2020-01-01':break
  end=str((datetime.date.fromisoformat(a[0][0])-datetime.timedelta(days=1)))
 data=[rows[d] for d in sorted(rows) if '2020-01-01'<=d<='2026-12-31'];assert data[0][0]<='2020-01-10' and data[-1][0]=='2026-12-31'
 (O/f'{c}_daily.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
 url='https://fundf10.eastmoney.com/fhsp_'+c+'.html';b=get(url);(O/f'{c}_actions.html').write_bytes(b);h=Tables();h.feed(b.decode('utf8',errors='replace'))
 t=[a for a in h.tables if any(re.search(r'20[12][0-9]-[01][0-9]-[0-3][0-9]',' '.join(r)) for r in a)]
 return dict(code=c,rows=len(data),first=data[0][0],last=data[-1][0],sources=sources,action_source=url,action_hash=hashlib.sha256(b).hexdigest(),tables=t)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:out=list(ex.map(run,codes))
(O/'sources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
for q in out:print(q['code'],q['rows'],q['first'],q['last'],q['tables'],flush=True)
