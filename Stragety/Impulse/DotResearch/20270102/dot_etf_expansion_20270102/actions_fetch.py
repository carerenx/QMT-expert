from pathlib import Path
import urllib.request,concurrent.futures,re,json
from html.parser import HTMLParser
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_etf_expansion_20270102')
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
def fetch(code):
 url='https://fundf10.eastmoney.com/fhsp_'+code+'.html'
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
  with urllib.request.urlopen(req,timeout=25) as r:b=r.read()
  (O/(code+'_actions.html')).write_bytes(b)
  h=Tables();h.feed(b.decode('utf-8',errors='replace'));t=[x for x in h.tables if any(re.search(r'20[12][0-9]-[01][0-9]-[0-3][0-9]',' '.join(z)) for z in x)]
  return {'code':code,'url':url,'tables':t,'count':len(t),'bytes':len(b)}
 except Exception as e:return {'code':code,'url':url,'error':str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 out=list(ex.map(fetch,['510050','510210','510300','510500','588000','159845','159915']))
(O/'actions_source.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
for x in out:print(x['code'],x.get('count'),x.get('error'),str(x.get('tables'))[:500],flush=True)
