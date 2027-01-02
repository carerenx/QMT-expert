from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_size_cohort_pulse_selection_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_size_cohort_breadth_20270102';U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='replace historical fixed native105 stock pool with transparent actual prior-month estimated-cap large300/mid-up-to500 cohorts, NOT official index membership. Same frozen true historical event dates 2020 raw extra, v306 41 qualified old native 2021-26, late 4 true5m proxy (11/19 exact1m exists separate). Prior20 actual daily reference ranks (dip volatility; jump first10 of20 momentum), prior liquidity and non-ST/traded/price eligibility, membership known prior date; no future selection. Selection at known signal, next real daily open only (delayed versus native), 12/3 hold from original signal; 50% initial dip plus remaining 50% only if actual signal day close-to-day2 ETF positive (daily proxy), all jump. Actual status/ref guard and T+1, exit delay <=5, daily adjusted mark if unsold. .6/1% stock cost, .2/.4% ETF; not native execution.',states='dip dislocation: select index with lower prior5 constituent breadth, jump participation: choose higher prior20 cohort breadth. Compare fixed HS300, fixed ZZ500, equal mix, current fixed105 same daily rank, ETF and cash. Same dates/slots. Prior cohort membership monthly known, no external stale constituent archive. No optimization, report 2020/old/late separately and broad/narrow based on full market prior5<=20%.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (P/'result.json').exists():time.sleep(30)
A=np.load(U/'official_daily_safe.npz');M=np.load(P/'cohorts_safe_v2.npz');D=A['dates'].tolist();C=A['codes'].tolist();assert M['dates'].tolist()==D and M['codes'].tolist()==C;ci={c:k for k,c in enumerate(C)};di={d:j for j,d in enumerate(D)};close=A['close'];op=A['open'];ref=A['preclose'];trade=A['trade'];st=A['st'];amount=A['amount'];good=(trade==1)&np.isfinite(close)&(close>0)&np.isfinite(ref)&(ref>0);flat=(trade==0)&np.isfinite(close)&(close>0)&(abs(close/ref-1)<1e-7)&np.isfinite(ref)&(ref>0);lr=np.where(good,np.log(close/ref),np.where(flat,0.,np.nan)).astype(np.float64);seg=np.cumsum(~np.isfinite(lr),axis=0,dtype=np.int16);adj=np.exp(np.cumsum(np.where(np.isfinite(lr),lr,0.),axis=0));AO=np.where(good,adj*op/close,np.nan);AC=np.where(good|flat,adj,np.nan);buy=good&np.isfinite(op)&(op>0)&(abs(op/ref-1)<.047)
B=pd.read_csv(P/'cohort_breadth.csv');Q5=B[B.h==5].pivot(index='date',columns='cohort',values='breadth');Q20=B[B.h==20].pivot(index='date',columns='cohort',values='breadth');F=pd.read_csv(U/'daily_breadth_aggregate.csv');F=F[F.excluded_group==-1].set_index('date')
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns);E=ns['F']['510300'].reindex(pd.to_datetime(D));E50=ns['F']['510050'].reindex(pd.to_datetime(D));E500=ns['F']['510500'].reindex(pd.to_datetime(D))
X=pd.read_csv(R/'v306/rounds.csv',dtype={'start':str});X=X[X.qualified==1];Y=pd.read_csv(R/'v306/stocks.csv',dtype={'start':str,'code':str});Y=Y[Y.qualified==1];events=[]
for z in X.itertuples():events.append(dict(date=str(pd.Timestamp(z.start).date()),mode=z.mode,cohort='old_exact',original_picks=' '.join(Y[(Y.start==z.start)&(Y['mode']==z.mode)].code.tolist())))
Q=pd.read_csv(R/'dot_actual_breadth_2020_minute_budget_20270102/rounds.csv');Q=Q[(Q.group=='original')&(Q.variant=='base')&(Q.capital==50000)&(Q.pressure=='strict')]
for z in Q.itertuples():events.append(dict(date=z.start,mode=z.mode,cohort='2020_extra',original_picks=z.picks))
Q=pd.read_csv(R/'dot_baostock_5m_native_stock_gap_audit_20270102/rank_summary.csv')
for z in Q.itertuples():events.append(dict(date=z.date,mode=z.mode,cohort='late_5m',original_picks=z.picks))
V=pd.DataFrame(events);assert not V.duplicated('date').any();V.to_csv(O/'events.csv',index=False)
audit=pd.read_csv(R/'v64/data/audit.csv',dtype={'code':str});native=set(('sh.' if c.startswith('6') else 'sz.')+c for c in audit.loc[audit.accepted,'code'] if c!='510300');mask_native=np.array([c in native for c in C]);assert mask_native.sum()==105
paths=[];picks=[];skipped=[]
for z in V.itertuples():
 j=di[z.date];prior=D[j-1];h=12 if z.mode=='dip' else 3
 if j<21 or prior not in Q5.index or prior not in Q20.index or j+h>=len(D):skipped.append(dict(date=z.date,reason='prior_or_exit_coverage'));continue
 b=np.array([Q5.loc[prior,'large'],Q5.loc[prior,'mid']]);b20=np.array([Q20.loc[prior,'large'],Q20.loc[prior,'mid']]); 
 if not np.isfinite(np.r_[b,b20]).all():skipped.append(dict(date=z.date,reason='breadth_coverage'));continue
 valid=np.isfinite(lr[j-20:j]).all(0)&good[j-1]&(st[j-1]==0)&(close[j-1]>3)&(close[j-1]<90)&(np.nanmedian(amount[j-20:j],axis=0)>=1e8)
 score=np.std(lr[j-20:j],axis=0,ddof=1) if z.mode=='dip' else lr[j-20:j-10].sum(0)
 arms={}
 for a,mask in [('large',M['membership'][j-1,:,0]),('mid',M['membership'][j-1,:,1]),('native105',mask_native)]:
  ix=np.flatnonzero(valid&mask&np.isfinite(score));assert len(ix)>=5,(z.date,a,len(ix));arms[a]=np.array(sorted(ix,key=lambda k:(-score[k],C[k]))[:5]);picks.append(dict(date=z.date,mode=z.mode,arm=a,eligible=len(ix),picks=' '.join(C[k] for k in arms[a])))
 a=np.array([ci.get(('sh.' if c.startswith('6') else 'sz.')+c,-1) for c in z.original_picks.split()]);assert len(a)==5 and (a>=0).all();arms['historical_targets']=a
 sel='large' if (b[0]<=b[1] if z.mode=='dip' else b20[0]>=b20[1]) else 'mid';end=j+h;wait=min(end+5,len(D)-1);confirm=z.mode=='dip' and E.adj.iloc[j+2]>E.adj.iloc[j];broad=F.loc[prior,'b5']<=.2
 def leg(a,e,fee):
  valid0=buy[e,a]&(st[e,a]==0);sold=np.zeros(len(a),bool);px=np.full(len(a),np.nan);sg=seg[e,a]
  for k in range(end,wait+1):
   v=valid0&~sold&buy[k,a]&(seg[k,a]==sg);px[v]=AO[k,a[v]];sold[v]=True
  for k in range(wait,e-1,-1):
   v=valid0&~sold&np.isnan(px)&np.isfinite(AC[k,a])&(seg[k,a]==sg);px[v]=AC[k,a[v]]
  ret=np.zeros(len(a));ret[valid0]=px[valid0]/AO[e,a[valid0]]-1-fee;assert np.isfinite(ret).all()
  return ret.mean(),int(valid0.sum()),int(sold.sum())
 for lab,fee in [('normal',.006),('pressure',.010)]:
  ret={}
  for a,ix in arms.items():
   r0,n0,s0=leg(ix,j+1,fee);r1,n1,s1=leg(ix,j+3,fee) if confirm else (0.,0,0);net=.5*(r0+r1) if z.mode=='dip' else r0;ret[a]=net;paths.append(dict(date=z.date,mode=z.mode,cohort=z.cohort,cost=lab,arm=a,selected=a,net=net,filled=n0+n1,settled=s0+s1,broad=broad,confirmed=confirm,b5_large=b[0],b5_mid=b[1],b20_large=b20[0],b20_mid=b20[1]))
  etfc=.002 if lab=='normal' else .004
  r0=E.adj_open.iloc[end]/E.adj_open.iloc[j+1]-1-etfc;r1=E.adj_open.iloc[end]/E.adj_open.iloc[j+3]-1-etfc if confirm else 0.;etf=.5*(r0+r1) if z.mode=='dip' else r0
  for a,k,net in [('state_index',sel,ret[sel]),('equal_index','both',(ret['large']+ret['mid'])/2),('etf','510300',etf),('cash','cash',0.)]:
   paths.append(dict(date=z.date,mode=z.mode,cohort=z.cohort,cost=lab,arm=a,selected=k,net=net,filled=np.nan,settled=np.nan,broad=broad,confirmed=confirm,b5_large=b[0],b5_mid=b[1],b20_large=b20[0],b20_mid=b20[1]))
T=pd.DataFrame(paths);T.to_csv(O/'paths.csv',index=False);pd.DataFrame(picks).to_csv(O/'picks_local.csv',index=False);pd.DataFrame(skipped).to_csv(O/'skipped.csv',index=False);out=[];boots=[]
for (mode,cost),W in T.groupby(['mode','cost']):
 for per,Q in [('all',W)]+list(W.groupby('cohort')):
  for scope,Z in [('all',Q),('broad',Q[Q.broad]),('narrow',Q[~Q.broad])]:
   if Z.empty:continue
   V=Z.pivot(index='date',columns='arm',values='net')
   for arm in V:
    v=V[arm];a=v-V.native105;b0=v-V.equal_index;n=len(v);out.append(dict(mode=mode,cost=cost,period=per,scope=scope,arm=arm,dates=n,net=v.mean(),alpha_native=a.mean(),alpha_equal_index=b0.mean(),trim3=np.sort(a)[:-3].mean() if n>3 else np.nan,alpha_equal_trim3=np.sort(b0)[:-3].mean() if n>3 else np.nan))
   if len(V)>=4:
    z=V.state_index-V.equal_index;j=np.array([di[d] for d in z.index]);b0=z.groupby(j//60).agg(['sum','count']).to_numpy();rng=np.random.default_rng(20270102);ix=rng.integers(0,len(b0),(5000,len(b0)));v=b0[ix].sum(1);a=v[:,0]/v[:,1];boots.append(dict(mode=mode,cost=cost,period=per,scope=scope,dates=len(z),delta=z.mean(),lo=np.quantile(a,.025),hi=np.quantile(a,.975)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(planned_events=len(events),tested_events=T.date.nunique(),paths=len(T),skipped=len(skipped),source_sha=hashlib.sha256((P/'cohorts_safe_v2.npz').read_bytes()).hexdigest()),indent=2));print(S.query("cost=='pressure' and period in ['all','2020_extra','late_5m'] and scope=='all' and arm in ['state_index','equal_index','native105','historical_targets','large','mid']").round(5).to_string(index=False),flush=True)

