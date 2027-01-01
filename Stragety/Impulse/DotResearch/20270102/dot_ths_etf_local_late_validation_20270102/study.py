from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_etf_local_late_validation_20270102';O.mkdir(exist_ok=True);SRC=R/'dot_ths_native_late_minute_20270102';OLD=R/'dot_etf_risk_scale_20270102'
n={};q=R/'dot_etf_new_time_20270102/study.py';exec(compile(q.read_text(encoding='utf8').split('pd.DataFrame(audit).to_csv')[0],'verified_etf_daily','exec'),n);F=n['F'];codes=sorted(F)
s0=float(json.loads((OLD/'result.json').read_text())['sigma0']);assert .005<s0<.03
M=json.loads((SRC/'source_manifest.json').read_text());man={z['code']:z for z in M};raw={};source_dates={}
for c in codes:
 p=SRC/'raw'/(c+'.json');bb=p.read_bytes();assert hashlib.sha256(bb).hexdigest()==man[c]['sha256'];z=json.loads(bb)['data']['quote_data'][0];T=pd.DataFrame(z['value'],columns=['time','open','high','low','close','volume','amount']);T['time']=pd.to_datetime(T.time,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None);T['date']=T.time.dt.normalize();source_dates[c]=set(T.date.unique());raw[c]=T
dates=pd.DatetimeIndex(sorted(set.intersection(*source_dates.values())));assert len(dates)==44 and dates[0]==pd.Timestamp('2026-11-02');idx={d.strftime('%Y-%m-%d'):i for i,d in enumerate(dates)}
A=pd.read_csv(R/'dot_ths_minute_probe_20270102/new_etf_trigger_audit.csv').set_index('date');states=pd.DataFrame({'eligible':A.states_after=='cash:0'},index=A.index);unknown=A.states_after.str.contains(';');assert states.eligible.loc['2026-11-13']
bars={};references={};vol={};acts={};fund={};limit={c:(.20 if c in ['159915','588000'] else .10) for c in codes};invalid={}
AP=pd.read_csv(R/'dot_etf_expansion_20270102/actions_parsed.csv',dtype={'code':str})
for c in codes:
 T=raw[c][raw[c].date.isin(dates)];assert len(T)==len(dates)*241;ts=pd.DatetimeIndex(T.time);assert (dates.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(dates)),unit='m')).equals(ts)
 Z=T[['open','high','low','close','volume','amount']].to_numpy().reshape(len(dates),241,6);z=F[c].reindex(dates);assert np.max(abs(np.stack([Z[:,0,0],Z[:,:,1].max(1),Z[:,:,2].min(1),Z[:,-1,3]],axis=1)-z[['open','high','low','close']].to_numpy()))<.00051
 bars[c]=Z[:,:,:4];vol[c]=Z[:,:,4];references[c]=(F[c].close*F[c].adj.shift(1)/F[c].adj).reindex(dates).to_numpy();acts[c]={}
 for a in AP[(AP.code==c)&AP.date.isin(idx)].itertuples():acts[c][idx[a.date]]=(a.cash,a.split,a.payment)
 # Same prior 20-day sigma and actual 10am normalized pulse, not closing-price approximation.
 G=pd.DataFrame(index=dates);G['sigma']=np.log(F[c].adj).diff().rolling(20,min_periods=20).std().shift(1).reindex(dates);G['r10']=Z[:,30,3]*(z.adj/z.close)/F[c].adj.shift(10).reindex(dates)-1;G['r3']=Z[:,30,3]*(z.adj/z.close)/F[c].adj.shift(3).reindex(dates)-1;G['tradable']=(F[c].amount.rolling(20).median().shift(1).reindex(dates)>=1e8)&(vol[c][:,30]>0);fund[c]=G
 invalid[c]=(Z[:,:,4]>0)&((Z[:,:,5]/np.maximum(Z[:,:,4],1)<Z[:,:,2]-.011)|(Z[:,:,5]/np.maximum(Z[:,:,4],1)>Z[:,:,1]+.011))
assert (fund['510300'].r10-.0-A.reindex(dates.strftime('%Y-%m-%d')).r10.to_numpy()).abs().max()<1e-9
protocol=dict(source='44 common fully actual 7 ETF days Nov2-Dec31; no filled gap',rule='frozen sigma0 and prior20day volatility, local <=2 triggering ETFs, base raw pulse absent, fresh observed transition, cash scope only when all possible original clock states are cash; wait first 4 complete sessions to avoid unknown prior lock; 3day hold, exact frozen strict.py executor, no tuning',s0=s0,executor_sha=hashlib.sha256((OLD/'strict.py').read_bytes()).hexdigest());(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
rows=[];events=[];prev=None;locks={}
for j,d in enumerate(dates):
 z=[fund[c].loc[d] for c in codes];good=np.array([x.tradable for x in z]);sigma=np.array([x.sigma for x in z]);r10=np.array([x.r10 for x in z]);r3=np.array([x.r3 for x in z]);dip=r10<-.04*sigma/s0;jump=(r3>.025*sigma/s0)&~dip;b=codes.index('510300');basepulse=bool(r10[b]<-.04 or r3[b]>.025);n=int(jump.sum());st='none' if n==0 else 'systemic' if n>=5 else 'local' if n<=2 and not basepulse else 'mixed';fresh=st!=prev and prev is not None;prev=st;pick=jump&good;w=1/sigma[pick];w=w/w.sum() if len(w) else w;ds=d.strftime('%Y-%m-%d');cash=bool(states.loc[ds,'eligible'])
 row=dict(date=ds,state=st,n=n,basepulse=basepulse,cash=cash,clock_uncertain=bool(unknown.loc[ds]),fresh=fresh,codes=' '.join(np.array(codes)[pick]),weights=' '.join(str(x) for x in w),after_warmup=j>=4,complete_exit=j+3<len(dates));rows.append(row)
 if st!='local' or not fresh or j<4 or not pick.any() or j+3>=len(dates):continue
 for scope in ['all','cash']:
  if scope=='cash' and not cash:continue
  if j<locks.get(scope,-1):continue
  locks[scope]=j+4;events.append(dict(**row,scope=scope))
pd.DataFrame(rows).to_csv(O/'signals.csv',index=False);E=pd.DataFrame(events);E.to_csv(O/'events.csv',index=False)
# Extract exact historical execution routine; uses this isolated new verified data and same target weights, receipt and cash checks.
fills=[];paths=[];navrows=[];source=(OLD/'strict.py').read_text(encoding='utf8');fn=source[source.index('def round_sim('):source.index('for pressure in [False,True]:')];exec(compile(fn,'frozen_etf_executor','exec'),globals())
for ev in E.itertuples():
 for pressure in [False,True]:
  for priority in ([False,True] if ev.scope=='cash' else [False]):
   for arm in ['risk','equal','base','other']:
    run=f'{ev.scope}/{arm}/{pressure}/{priority}/{ev.date}';r=round_sim(ev,arm,pressure,priority,run)
    if r is not None:paths.append(dict(**r,scope=ev.scope))
P=pd.DataFrame(paths);P.to_csv(O/'paths_summary.csv',index=False);L=pd.DataFrame(fills);N=pd.DataFrame(navrows);audit=[]
# Verify each transaction independently, only actual quotes, lot size, funds and T+1, and exact close/cash reconstruction.
for r in paths:
 W=L[L.run==r['run']];cash=50000.;holds={};due={};cnt=0;bad=0
 for z in N[N.run==r['run']].itertuples():
  j=idx[z.date];opening=dict(holds)
  for c,qty in list(holds.items()):
   if qty and j in acts[c]:
    ca,sp,pay=acts[c][j];assert sp==1.;due[pay]=due.get(pay,0.)+qty*ca
  for k in list(due):
   if k<=z.date:cash+=due.pop(k)
  for t in W[W.date==z.date].itertuples():
   c=t.code;buy=t.side=='buy';m=t.minute;bb=bars[c][j,m];cap=int(min(vol[c][j,m-1],vol[c][j,m])*.01//100)*100;assert t.qty<=cap and t.qty%100==0 and t.qty>0
   base=bb[1] if r['pressure'] and buy else bb[2] if r['pressure'] else bb[3];slip=.001 if r['pressure'] else .0005;p=math.ceil(base*(1+slip)*1000-1e-9)/1000 if buy else math.floor(base*(1-slip)*1000+1e-9)/1000;assert abs(p-t.price)<1e-10 and abs(max(5,t.qty*p*.0003)-t.fee)<1e-9
   if not buy:assert t.qty<=opening.get(c,0);opening[c]-=t.qty
   holds[c]=holds.get(c,0)+(t.qty if buy else -t.qty);cash+=(-t.qty*p if buy else t.qty*p)-t.fee;assert cash>=-1e-5 and holds[c]>=0 and abs(cash-t.cash)<1e-6 and holds[c]==t.held
   bad+=int(invalid[c][j,m]);cnt+=1
  v=cash+sum(due.values())+sum(q*bars[c][j,-1,3] for c,q in holds.items());assert abs(v-z.nav)<1e-6 and abs(cash-z.cash)<1e-6 and sum(holds.values())==z.qty
 if r['settled']:assert abs(cash/50000-1-r['ret'])<1e-10 and sum(holds.values())==0 and not due
 audit.append(dict(run=r['run'],fills=cnt,invalid_avg_fills=bad,verified=True))
pd.DataFrame(audit).to_csv(O/'independent_audit.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(common_actual_days=len(dates),candidate_events=len(E),distinct_dates=E.date.nunique() if len(E) else 0,paths=len(P),actual_fills=len(L),settled=int(P.settled.sum()) if len(P) else 0,invalid_avg_fills=sum(x['invalid_avg_fills'] for x in audit),clock_certain_cash_dates=int(states.reindex(dates.strftime('%Y-%m-%d')).eligible.sum())),indent=2));print(E.to_string(index=False));print(P[['scope','date','arm','pressure','priority','ret','dd','settled']].to_string(index=False) if len(P) else 'no fully executable frozen events',flush=True)

