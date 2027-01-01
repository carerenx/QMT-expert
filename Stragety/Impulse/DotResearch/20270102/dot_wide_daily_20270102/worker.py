from pathlib import Path
import sys,subprocess,json,time,datetime,os
O=Path(r'C:\01MyProject\QMT-expert\output\impulse\dot_wide_daily_20270102')
end=datetime.datetime(2027,1,2,4,3,52,tzinfo=datetime.timezone.utc)
env=os.environ.copy();env.update({'OMP_NUM_THREADS':'2','MKL_NUM_THREADS':'2','OPENBLAS_NUM_THREADS':'2'})
while datetime.datetime.now(datetime.timezone.utc)<end:
 if len(list(O.glob('historical_daily_*.parquet')))==7:break
 time.sleep(15)
else:raise SystemExit('deadline reached before complete')
for name in ['audit.py','study.py']:
 remaining=max(1,int((end-datetime.datetime.now(datetime.timezone.utc)).total_seconds()))
 if name=='study.py':
  x=json.loads((O/'crosscheck_result.json').read_text());assert x['overlap']>5000 and x['raw_exact']/x['overlap']>=.99 and x['ret_10bp']/x['overlap']>=.99
 print('START',name,datetime.datetime.now().isoformat(),flush=True)
 subprocess.run([sys.executable,'-B','-I','-X','utf8',str(O/name)],env=env,timeout=remaining,check=True)
 print('DONE',name,flush=True)
(O/'worker_completed.json').write_text(json.dumps({'done':True,'note':'Data verified and study completed; report and Git archive pending root validation.'},indent=2),encoding='utf8')
