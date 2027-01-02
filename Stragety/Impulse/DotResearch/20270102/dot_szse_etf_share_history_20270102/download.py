from pathlib import Path
import pandas as pd,numpy as np,urllib.request,urllib.parse,json,time,hashlib
R=Path.cwd();O=R/'research/dot_szse_etf_share_history_20270102';raw=O/'raw';raw.mkdir(exist_ok=True)
protocol=dict(scope='Official SZSE ETF historical total shares public report scsj_fund_jjgm (unit 10000 shares). Page metadata explicitly allows code and one-month date range; obey calendar month range and page size20 server result, every page checked exact reported recordcount, date, code. Predeclared 159915 growth, 159919 large HS300 and 159922 mid CSI500, 2020-01-01 to 2026-12-31. Latest post-clearing data date, do not assume intraday or exact release time; use one/two day lags; two day primary. Share split/merge must align trading versus accounting date before using changes. No external paid resource, no live orders. 2.5 seconds minimum per response after one 7-minute network timeout cooldown; stop on any subsequent server/network error, preserve cached pages.',official='https://www.szse.cn/market/fund/volume/etf/index.html',api='https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=scsj_fund_jjgm&jjlb=ETF',limit='metadata clientvalidate dateRange(all,txtEnd,1m); server pagesize20')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));D=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());months=pd.period_range('2020-01','2026-12',freq='M');codes=['159915','159919','159922'];rows=[];man=[];missing=[]
def save():
 pd.DataFrame(rows).to_csv(O/'partial.csv',index=False);(O/'manifest_partial.json').write_text(json.dumps(man,indent=2));pd.DataFrame(missing,columns=['code','date','reason']).to_csv(O/'missing.csv',index=False)
for c in codes:
 for m in months:
  a=m.start_time.strftime('%Y-%m-%d');b=m.end_time.strftime('%Y-%m-%d');all0=[];page=1;total=None;npage=None
  while True:
   f=raw/f'{c}_{a}_{page}.json';probe=O/f'probe_{a}.json'
   if not f.exists() and c=='159915' and page==1 and probe.exists():f.write_bytes(probe.read_bytes())
   if not f.exists():
    params={'SHOWTYPE':'JSON','CATALOGID':'scsj_fund_jjgm','jjlb':'ETF','TABKEY':'tab1','txtDm':c,'txtStart':a,'txtEnd':b,'PAGENO':str(page)}
    u='https://www.szse.cn/api/report/ShowReport/data?'+urllib.parse.urlencode(params);req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.szse.cn/market/fund/volume/etf/index.html','Accept':'application/json, text/javascript, */*; q=0.01'})
    try:
     with urllib.request.urlopen(req,timeout=30) as z:v=z.read()
     f.write_bytes(v);time.sleep(2.5)
    except Exception as e:missing.append(dict(code=c,date=a,reason=str(e)));save();raise
   v=f.read_bytes();z=json.loads(v)[0];md=z['metadata'];assert md['catalogid']=='scsj_fund_jjgm' and md['pageno']==page and not z.get('error');q=z['data']
   if total is None:total=int(md['recordcount']);npage=int(md['pagecount'])
   else:assert total==int(md['recordcount']) and npage==int(md['pagecount'])
   assert all(x['fund_code'].strip()==c and a<=x['size_date']<=b for x in q);man.append(dict(code=c,month=str(m),page=page,reported_total=total,rows=len(q),sha=hashlib.sha256(v).hexdigest(),bytes=len(v)));all0.extend(q)
   if page>=npage:break
   page+=1
  assert len(all0)==total and len({x['size_date'] for x in all0})==total
  for x in all0:
   size=float(x['current_size'].replace(',',''))*10000;assert size>0 and np.isfinite(size);rows.append(dict(code=c,date=x['size_date'],shares=size,raw_wan=x['current_size']))
  if m.month in [3,6,9,12]:save();print('SZSE source',c,str(m),len(rows),len(man),flush=True)
 W=pd.DataFrame(rows);got=set(W.loc[W.code==c,'date']);forbid=got-set(D);assert not forbid,(c,forbid)
 for d in set(D)-got:missing.append(dict(code=c,date=d,reason='official_month_records_missing'))
 W[W.code==c].to_csv(O/f'{c}_daily.csv',index=False);save()
save();Q=pd.DataFrame(rows);assert not Q.duplicated(['code','date']).any();Q.to_csv(O/'shares.csv',index=False);(O/'source_manifest.json').write_text(json.dumps(man,indent=2));(O/'result.json').write_text(json.dumps(dict(codes=len(codes),rows=len(Q),coverage=Q.groupby('code').date.nunique().to_dict(),expected_days=len(D),missing=len(missing),pages=len(man),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2));print('SZSE complete',len(Q),len(missing),flush=True)

