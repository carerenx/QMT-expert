from pathlib import Path
import urllib.request,json,datetime,time
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_ths_minute_probe_20270102')
zone=datetime.timezone(datetime.timedelta(hours=8));u='https://quota-h.10jqka.com.cn/fuyao/common_hq_aggr/quote/v1/single_kline'
for code,market,day in [('510300','20','2026-12-31'),('510300','20','2026-11-05'),('510300','20','2026-09-22'),('510300','20','2026-08-20'),('600519','17','2026-11-05')]:
 a=datetime.datetime.fromisoformat(day).replace(tzinfo=zone);b=a+datetime.timedelta(days=1)
 body={'code_list':[{'codes':[code],'market':market}],'data_fields':['1','7','8','9','11','13','19'],'trade_class':'intraday','time_period':'min_1','trade_date':-1,'begin_time':int(a.timestamp()*1000),'end_time':int(b.timestamp()*1000)-1,'adjust_type':'actual'}
 r=urllib.request.Request(u,data=json.dumps(body).encode(),method='POST',headers={'User-Agent':'Mozilla/5.0','Content-Type':'application/json','Referer':'https://stock.10jqka.com.cn/'})
 try:
  with urllib.request.urlopen(r,timeout=25) as f:raw=f.read()
  p=O/(code+'_'+day+'.json');p.write_bytes(raw);z=json.loads(raw);q=z.get('data',{});L=q.get('quote_data',[]) if isinstance(q,dict) else [];v=L[0].get('value',[]) if L else []
  print(code,day,'status',z.get('status_code'),'bars',len(v),'first',v[0] if v else None,'last',v[-1] if v else None,'fields',L[0].get('data_fields') if L else None,flush=True)
 except Exception as e:print(code,day,type(e).__name__,str(e)[:150],flush=True)
 time.sleep(1.2)

