from pathlib import Path
import sys,json,hashlib,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_old_true_5m_calibration_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';SRC=R.parent.parent/'Stragety'/'Impulse';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
protocol=dict(scope='calibrate independently defined late true 5m original105 alternative executor on all 41 prior qualified original native V314 round dates (19 dip/22 jump), same five original targets and hold, actual historical 241 1m aggregate to real 5m; normal/joint both 3w/5w, compare V314 true1m path only on same date/capital/scenario. Not original execution equivalence. No synthetic bars or actual orders.',actions='actual gross cash and split from old frozen archived actions, verified listing dates from original listing_core; ordinary conservative .8 dividend, confirmed 600570 nominal bonus tax; actual archived payout date+1 conservative. Holdings with issuer listing not verified exclude whole path. Actual official raw reference and history ST, no trade status conflicts used.' )
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
X=pd.read_csv(R/'v306/rounds.csv',dtype={'start':str,'expected':str});X=X[X.qualified==1].copy();Y=pd.read_csv(R/'v306/stocks.csv',dtype={'start':str,'code':str});Y=Y[Y.qualified==1];assert len(X)==41
plans=[]
for x in X.itertuples():
 c=Y[(Y.start==x.start)&(Y['mode']==x.mode)].code.tolist();assert len(c)==5 and len(set(c))==5;plans.append(dict(date=str(pd.Timestamp(x.start).date()),mode=x.mode,picks=' '.join(c)))
P0=pd.DataFrame(plans);P0.to_csv(O/'plans.csv',index=False);C=['510300']+sorted(set(' '.join(P0.picks).split()));ci={c:k for k,c in enumerate(C)}
days=pd.read_csv(R/'v64/data/calendar.csv').date.tolist();di={c:j for j,c in enumerate(days)};n=len(days);grid=np.r_[575:691:5,785:901:5];bars=np.full((n,48,len(C),6),np.nan,np.float32);price=np.full((n,len(C)),np.nan);ref=price.copy();qual=np.zeros((n,len(C)),bool);obs=qual.copy();active=qual.copy();st=qual.copy()
A=np.load(U/'official_daily_safe.npz',allow_pickle=False);ai={c:k for k,c in enumerate(A['codes'])};ad={d:j for j,d in enumerate(A['dates'])};ix=np.array([ad[d] for d in days]);V0={x:A[x][ix,:] for x in ['close','preclose','trade','st','volume','amount']}
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);F=ns['F']['510300'].reindex(pd.to_datetime(days));E=F.adj.to_numpy();price[:,0]=F.close;ref[:,0]=F.close/(F.adj/F.adj.shift(1));ref[0,0]=price[0,0];active[:,0]=True
qa=[]
for k,c in enumerate(C):
 file=R/'dot_etf_expansion_20270102/510300.parquet' if c=='510300' else R/'v64/data'/(c+'.pq')
 T=pq.ParquetFile(file).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();T=T[(T.timestamp>=pd.Timestamp(days[0]))&(T.timestamp<pd.Timestamp(days[-1])+pd.Timedelta(days=1))].copy();T['date']=T.timestamp.dt.strftime('%Y-%m-%d');m=T.timestamp.dt.hour*60+T.timestamp.dt.minute;T['tick']=np.where(m<=690,np.maximum(575,570+((m-570+4)//5)*5),780+((m-780+4)//5)*5);Q=T.groupby(['date','tick'],sort=True).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),amount=('turnover','sum')).reset_index();assert Q.date.drop_duplicates().tolist()==days and Q.groupby('date').size().eq(48).all()
 z=Q[['open','high','low','close','volume','amount']].to_numpy();z=z.reshape(n,48,6);z[:,:,:4]=z[:,:,:4].round(3 if c=='510300' else 2);bars[:,:,k,:]=z;obs[:,k]=True
 if c!='510300':
  j=ai[('sh.' if c.startswith('6') else 'sz.')+c];price[:,k]=V0['close'][:,j];ref[:,k]=V0['preclose'][:,j];active[:,k]=V0['trade'][:,j]==1;st[:,k]=V0['st'][:,j]==1;vol=V0['volume'][:,j];amt=V0['amount'][:,j]
 else:vol=F.volume.to_numpy();amt=F.amount.to_numpy()
 ce=abs(z[:,-1,3]-price[:,k]);ve=abs(z[:,:,4].sum(1)/np.maximum(vol,1)-1);ae=abs(z[:,:,5].sum(1)/np.maximum(amt,1)-1);qual[:,k]=active[:,k]&(ce<(.0011 if c=='510300' else .0051))&(ve<=.01)&(ae<=.01)
 qa.append(dict(code=c,days=n,active=int(active[:,k].sum()),quality=int(qual[:,k].sum()),status_conflict=int(((z[:,:,4].sum(1)>0)!=active[:,k]).sum()),close_conflict=int((active[:,k]&(ce>.0051)).sum())))
 if (k+1)%20==0:print('calibration bars',k+1,len(C),flush=True)
pd.DataFrame(qa).to_csv(O/'source_quality.csv',index=False)
# Old actual cash/split and listing evidence; no hidden fabricated entitlements.
H=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str,'date':str,'payment':str});actions={(z.code,z.date):z for z in H.itertuples()}
listing={('600570','2022-08-18'):(3,'2022-08-19'),('002881','2022-06-10'):(3,'2022-06-10'),('002030','2021-05-19'):(6,'2021-05-19'),('000625','2021-07-01'):(4,'2021-07-01')}
orders=[];daily=[];results=[];issues=[];checks=[]
p=R/'dot_native_late_true_5m_rounds_20270102/study.py';s=p.read_text(encoding='utf-8-sig');s=s[s.index('def fee('):s.index('for e in plans.itertuples():')]
s=s.replace('corp=0;blocked=False','corp=0;locked={};blocked=False')
a=s.index('  for q,k in enumerate(idx):');b=s.index('  if blocked:break',a)
new="""  locked={q:x for q,x in locked.items() if day<x[0]}
  for q,k in enumerate(idx):
   if qty[q]<=0 or j==start:continue
   c=C[k];z=actions.get((c,day));gross=float(z.cash) if z is not None else 0.;sp=float(z.split) if z is not None else 1.
   if (c,day)==('601601','2021-06-30'):gross=1.3
   if gross or sp!=1:
    corp+=1;before=int(qty[q]);amount=before*gross*.8
    if (c,day)==('600570','2022-08-18'):amount-=before*.06
    if amount:
     if z is None or not isinstance(z.payment,str) or z.payment not in di:blocked=True;issues.append(dict(date=ev.date,day=day,code=c,capital=capital,scenario=label,reason='unknown_payment'));continue
     pay=days[min(di[z.payment]+1,len(days)-1)];due[pay]=due.get(pay,0.)+amount
    if sp!=1:
     v=listing.get((c,day))
     if v is None or abs(sp-(1+v[0]/10))>1e-8 or before*v[0]%10:blocked=True;issues.append(dict(date=ev.date,day=day,code=c,capital=capital,scenario=label,reason='unknown_listing'));continue
     extra=before*v[0]//10;qty[q]+=extra
     if v[1]>day:locked[q]=(v[1],extra)
   elif np.isfinite(ref[j,k]) and np.isfinite(price[j-1,k]) and abs(ref[j,k]-price[j-1,k])>.011:
    blocked=True;issues.append(dict(date=ev.date,day=day,code=c,capital=capital,scenario=label,reason='unverified_reference_event'))
  opening_available=qty.copy()
  for q,x in locked.items():opening_available[q]-=x[1]
"""
s=s[:a]+new+s[b:]
s=s.replace("if side<0 and qty[q]<=0:continue","if side<0 and opening_available[q]<=0:continue")
s=s.replace("n=int(qty[q]) if qty[q]<=maxq else min(int(qty[q]),maxq//100*100)","n=int(qty[q]) if qty[q]<=maxq and qty[q]==opening_available[q] else min(int(opening_available[q])//100*100,maxq//100*100)")
# Sell guard ST applies only to buys (all original historical eligible/held ST audited zero).
s=s.replace('or st[j,k] or not np.isfinite','or (side>0 and st[j,k]) or not np.isfinite')
exec(compile(s,'same_conservative_5m_executor','exec'),globals())
for e in P0.itertuples():
 for cap in [30000,50000]:
  for lab in ['normal','joint']:results.append(run(e,cap,lab))
for nm,ll in [('summary',results),('orders_local',orders),('daily_local',daily),('issues',issues),('ledger_checks',checks)]:pd.DataFrame(ll).to_csv(O/(nm+'.csv'),index=False)
old=pd.read_csv(R/'v314/paths.csv',dtype={'start':str});old=old[old.scenario.isin(['base','joint'])].copy();old['date']=pd.to_datetime(old.start).dt.strftime('%Y-%m-%d');old['scenario']=old.scenario.replace({'base':'normal'});old=old.rename(columns={'cash':'capital','pct':'native_1m_pct','dd':'native_1m_dd'})
Q=pd.DataFrame(results).merge(old[['date','mode','capital','scenario','native_1m_pct','native_1m_dd']],on=['date','mode','capital','scenario'],how='left');assert Q.native_1m_pct.notna().all() and len(Q)==164;Q['delta']=Q.ret-Q.native_1m_pct/100;Q.to_csv(O/'paired_rounds.csv',index=False)
out=[]
for (c,mode,sc),V in Q[Q.settled].groupby(['capital','mode','scenario']):
 out.append(dict(capital=c,mode=mode,scenario=sc,dates=len(V),actual5m_mean=V.ret.mean(),native1m_mean=(V.native_1m_pct/100).mean(),delta=V.delta.mean(),mae=V.delta.abs().mean(),sign_agreement=float((np.sign(V.ret)==np.sign(V.native_1m_pct)).mean()),corr=V.ret.corr(V.native_1m_pct),worst5m=V.ret.min(),worst1m=V.native_1m_pct.min()/100))
S=pd.DataFrame(out);S.to_csv(O/'calibration_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(Q),settled=int(Q.settled.sum()),fills=len(orders),issues=len(issues),actual_stock_codes=len(C),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(S.round(4).to_string(index=False),flush=True)

