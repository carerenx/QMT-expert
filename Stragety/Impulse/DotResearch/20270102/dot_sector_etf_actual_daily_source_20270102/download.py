from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,urllib.request,urllib.parse,time
R=Path.cwd();O=R/'research/dot_sector_etf_actual_daily_source_20270102';raw=O/'raw';raw.mkdir(exist_ok=True)
# Fixed representative sectors before any performance outcomes: finance brokers, chip, healthcare, defense, consumer liquor, bank.
codes=['512000','512480','512170','512660','512690','512800']
protocol=dict(codes=codes,definition='Six overlapping 2020-era sector ETFs: brokers, semiconductors, healthcare, defense, liquor, banks; no outcome-driven substitutions. Use the same publicly accessible Tencent raw daily quote endpoint and 640 rows per page as prior research 284. Raw day only, not adjusted or guessed. 3 pages per code, exact date and OHLC/volume validation. Vendor corporate action summary from fundf10 publicly accessible, quarantine until verified. No direct broker or native Codex use. Stop provider on source error or denial, no retry or workarounds.',source='https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get',action_source='https://fundf10.eastmoney.com/fhsp_CODE.html')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());rows=[];man=[];actions=[]
def save():
 pd.DataFrame(rows).to_csv(O/'partial_daily.csv',index=False);(O/'source_manifest_partial.json').write_text(json.dumps(man,indent=2))
try:
 for c in codes:
  sym='sh'+c;end='2026-12-31';all0={}
  for i in range(3):
   params={'_var':'kline_day','param':f'{sym},day,,{end},640,','r':'0.751892490072597'}
   url=protocol['source']+'?'+urllib.parse.urlencode(params);p=raw/f'{c}_{i}.json'
   if not p.exists():
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://gu.qq.com/'}),timeout=25) as f:b=f.read()
    p.write_bytes(b);time.sleep(1.5)
   b=p.read_bytes();s=b.decode();val=json.loads(s[s.index('{'):].rstrip(';\r\n '));a=val['data'][sym]['day'];assert 0<len(a)<=640 and a[-1][0]<=end and sorted(x[0] for x in a)==[x[0] for x in a]
   for x in a:
    if x[0] in all0:assert all0[x[0]][:6]==x[:6]
    all0[x[0]]=x
   man.append(dict(code=c,page=i,url=url,rows=len(a),first=a[0][0],last=a[-1][0],sha=hashlib.sha256(b).hexdigest(),bytes=len(b)))
   end=(pd.Timestamp(a[0][0])-pd.Timedelta(days=1)).strftime('%Y-%m-%d')
   if a[0][0]<='2020-01-02':break
  for d in cal:
   if d not in all0:continue
   x=all0[d];o,cl,h,l,v=map(float,x[1:6]);assert 0<l<=min(o,cl)<=max(o,cl)<=h and v>=0;am=float(x[8])*1e4 if len(x)>8 else np.nan;rows.append(dict(code=c,date=d,open=o,close=cl,high=h,low=l,volume_lot=v,amount=am))
  save();print(c,len([x for x in rows if x['code']==c]),flush=True)
except Exception as e:
 save();(O/'source_failure.json').write_text(json.dumps({'error':str(e),'provider':'Tencent','note':'stopped on first error'},indent=2));raise
Q=pd.DataFrame(rows);Q.to_csv(O/'daily_raw.csv',index=False);(O/'source_manifest.json').write_text(json.dumps(man,indent=2));print('prices',Q.groupby('code').date.nunique().to_dict(),flush=True)
# Corporate action source is separate and must not turn unverified adjustment into valid total return.
try:
 for c in codes:
  url='https://fundf10.eastmoney.com/fhsp_'+c+'.html';p=raw/f'{c}_actions.html'
  if not p.exists():
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=25) as f:b=f.read()
   p.write_bytes(b);time.sleep(1.5)
  b=p.read_bytes();actions.append(dict(code=c,url=url,bytes=len(b),sha=hashlib.sha256(b).hexdigest()))
  (O/'action_manifest.json').write_text(json.dumps(actions,indent=2));print(c,'action html',len(b),flush=True)
except Exception as e:(O/'action_failure.json').write_text(json.dumps({'error':str(e),'provider':'Eastmoney','note':'stopped on first error, raw prices remain valid; do not infer missing corporate action'},indent=2))
(O/'result.json').write_text(json.dumps(dict(codes=len(codes),rows=len(Q),coverage=Q.groupby('code').date.nunique().to_dict(),pages=len(man),action_pages=len(actions)),indent=2))
