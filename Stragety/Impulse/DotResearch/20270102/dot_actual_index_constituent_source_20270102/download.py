from pathlib import Path
import pandas as pd,numpy as np,json,sys,socket,time,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_index_constituent_source_20270102';O.mkdir(exist_ok=True);raw=O/'raw';raw.mkdir(exist_ok=True);sys.path.insert(0,str(R/'dot_baostock_status_20270102/lib'));socket.setdefaulttimeout(55);import baostock as bs
protocol=dict(source='https://baostock.com/mainContent?file=pythonAPI.md, historical date API query_sz50_stocks/query_hs300_stocks/query_zz500_stocks, updateDate retained, weekly snapshots. Query sparse monthly latest completed trading day of previous month; use prior snapshot only, no future membership; explicitly reject updateDate>request, duplicates or implausible counts; 2020 onward. Probe before full requests, 1.5s between successful calls, stop on denial or unexpected error. Distinguish public provider archive from official index provider independent proof.',reason='point-in-time index constituent pools to replace fixed historical survivors; compare large/medium cap state strategy and membership effects.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));D=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');D=D[D.excluded_group==-1].date.tolist();last=pd.DataFrame({'date':D});last['month']=last.date.str[:7];snap=last.groupby('month').date.max().tolist();assert len(snap)==84
funs={'sz50':bs.query_sz50_stocks,'hs300':bs.query_hs300_stocks,'zz500':bs.query_zz500_stocks};expected={'sz50':50,'hs300':300,'zz500':500};manifest=[];records=[];login=bs.login();assert login.error_code=='0'
def get(name,day):
 f=raw/(name+'_'+day+'.csv')
 if f.exists():Q=pd.read_csv(f,dtype=str)
 else:
  rs=funs[name](date=day);a=[]
  while rs.error_code=='0' and rs.next():a.append(rs.get_row_data())
  assert rs.error_code=='0',(name,day,rs.error_code,rs.error_msg);Q=pd.DataFrame(a,columns=rs.fields if len(rs.fields) else ['updateDate','code','code_name']);Q.to_csv(f,index=False,encoding='utf8');time.sleep(1.5)
 q=Q.copy();q['index']=name;q['request']=day
 count=len(Q);valid=count==expected[name] and Q.code.nunique()==count and Q.updateDate.nunique()==1 and Q.updateDate.iloc[0]<=day if count else False
 manifest.append(dict(index=name,request=day,rows=count,valid=bool(valid),update=Q.updateDate.iloc[0] if count else '',sha=hashlib.sha256(f.read_bytes()).hexdigest(),file=f.name));records.append(q);return bool(valid)
try:
 for day in ['2020-01-06','2023-06-05','2026-12-28']:
  for nm in funs:
   valid=get(nm,day);print('probe',nm,day,manifest[-1],flush=True)
 if not all(x['valid'] for x in manifest):raise RuntimeError('Historical snapshot probe failed; no broad requests')
 for day in snap:
  for nm in funs:get(nm,day)
  (O/'manifest_partial.json').write_text(json.dumps(manifest,indent=2));print('month',day,'snapshots',len(manifest),flush=True)
finally:
 bs.logout();pd.concat(records).to_csv(O/'membership.csv',index=False,encoding='utf8');(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2));(O/'result.json').write_text(json.dumps(dict(snapshots=len(manifest),valid=sum(x['valid'] for x in manifest),rows=sum(x['rows'] for x in manifest),source_sha=hashlib.sha256((O/'source_manifest.json').read_bytes()).hexdigest()),indent=2))

