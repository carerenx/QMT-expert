from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,urllib.request,urllib.parse,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_monthly_late_exit_minute_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True)
P=pd.read_csv(R/'dot_monthly_value_extra_time_20270102'/'paths_local.csv');Q=P[(P.date=='2026-11-30')&(P.h==20)&P.policy.isin(['actual_value','implied_low_turn','lowvol'])];assert len(Q)==15 and Q.invested.all() and set(Q.due)=={'2026-12-29'};Q[['group','policy','date','due','picks']].to_csv(O/'frozen_plans_local.csv',index=False);codes=sorted(set(c for z in Q.picks for c in z.split()));print('frozen unique codes',len(codes),flush=True);out=[];errors=[]
for i,c0 in enumerate(codes):
 c=c0.replace('.','');p=raw/(c+'.json');url='https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData?'+urllib.parse.urlencode(dict(symbol=c,scale=1,ma='no',datalen=1970))
 if p.exists():b=p.read_bytes();v=json.loads(b)
 else:
  good=False
  for try0 in range(2):
   try:
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'}),timeout=25) as r:b=r.read()
    v=json.loads(b);assert isinstance(v,list) and len(v)>0 and 'day' in v[0];p.write_bytes(b);good=True;break
   except Exception as e:errors.append(dict(code=c0,attempt=try0+1,error=str(e)));print('failed',c0,str(e),flush=True);time.sleep(10)
  if not good:continue
  time.sleep(1.4)
 out.append(dict(code=c0,rows=len(v),first=v[0]['day'],last=v[-1]['day'],bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),url=url))
 (O/'source_manifest.json').write_text(json.dumps(dict(frozen_count=len(codes),files=out,errors=errors),indent=2))
 if (i+1)%15==0:print('true minute exit sources',i+1,len(codes),flush=True)
 if len(errors)>=8:break
print('complete',len(out),'of',len(codes),'errors',len(errors),flush=True)

