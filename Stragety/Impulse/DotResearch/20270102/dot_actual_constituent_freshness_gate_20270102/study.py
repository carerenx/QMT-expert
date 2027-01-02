from pathlib import Path
import numpy as np,pandas as pd,json,hashlib,calendar
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_constituent_freshness_gate_20270102';O.mkdir(exist_ok=True);P=R/'dot_actual_index_constituent_audit_20270102';S0=R/'dot_actual_index_constituent_source_20270102'
protocol=dict(scope='historical provider snapshot archive audit discovered 211 calendar-day old updateDate and missing official 2021/2022 year-end rebalance. Previously observed lagged lists are valid observations but not necessarily actual current constituents. Strict pre-outcome gate: each of 3 indexes snapshot source updateDate at/before prior request, complete count, <=45 calendar days age at decision (one monthly interval + week buffer), and updateDate at or after most recent scheduled semiannual rebalance effective date (second Friday Jun/Dec next actual trading day), no fill through gap. Dynamic stock ranks use previous day snapshot; apply decision-date freshness and both pools. Freeze event gate before future raw stock5m fixtures. Re-evaluate already computed daily proxy cohorts separately; do not alter old files or replace missing names. Official sources cited.',sources=['https://www.sse.com.cn/market/sseindex/diclosure/c/c_20221125_5712726.shtml','https://big5.sse.com.cn/site/cht/www.sse.com.cn/market/sseindex/diclosure/c/c_20211126_5644497.shtml','https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/000300_Index_Methodology_cn.pdf','https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/000906_Index_Methodology_cn.pdf'])
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
M=np.load(P/'membership_safe.npz');D=M['dates'].tolist();req=M['request'];indexes=M['indexes'].tolist();assert indexes==['sz50','hs300','zz500'];A=pd.read_csv(P/'snapshot_audit.csv',dtype={'request':str,'update':str});A=A.set_index(['index','request']);di={d:j for j,d in enumerate(D)};effective=['2019-12-16']
for y in range(2020,2027):
 for m in [6,12]:
  wk=[j for j in calendar.Calendar().itermonthdates(y,m) if j.month==m and j.weekday()==4];second=wk[1].isoformat();e=next(x for x in D if x>second);effective.append(e)
rows=[]
for j,date in enumerate(D):
 eff=max(x for x in effective if x<=date)
 for lag in [0,1]:
  if j-lag<0:continue
  vals=[];rec=dict(date=date,lag=lag,effective=eff)
  for k,nm in enumerate(indexes):
   q=req[j-lag,k]
   if not q:rec[nm+'_request']='';rec[nm+'_update']='';rec[nm+'_age']=np.nan;rec[nm+'_valid']=False;vals.append(False);continue
   z=A.loc[nm,q];age=(pd.Timestamp(date)-pd.Timestamp(z['update'])).days;complete=int(z['count'])=={'sz50':50,'hs300':300,'zz500':500}[nm];fresh=complete and 0<=age<=45 and z['update']>=eff
   rec[nm+'_request']=q;rec[nm+'_update']=z['update'];rec[nm+'_age']=age;rec[nm+'_valid']=fresh;vals.append(fresh)
  rec['fresh_all']=all(vals);rec['fresh_stock_pools']=all(vals[1:]);rows.append(rec)
T=pd.DataFrame(rows);T.to_csv(O/'freshness_daily.csv',index=False);F=T[T.lag==0].set_index('date');F1=T[T.lag==1].set_index('date')
proof=[dict(effective='2021-12-13',before='2021-11-30',after='2021-12-31',removed=['600009','600016','600703','600918','601818'],added=['600436','600900','601633','601728','601919'],source=protocol['sources'][1]),dict(effective='2022-12-12',before='2022-11-30',after='2022-12-30',removed=['600570','600588','600837','601211','601728'],added=['600406','601225','601669','603260','688599'],source=protocol['sources'][0])]
B=pd.read_csv(S0/'membership.csv',dtype=str);audit=[]
for x in proof:
 a=set(B[(B['index']=='sz50')&(B.request==x['before'])].code.str[3:]);b=set(B[(B['index']=='sz50')&(B.request==x['after'])].code.str[3:]);assert len(a)==len(b)==50
 for typ in ['added','removed']:
  for c in x[typ]:audit.append(dict(effective=x['effective'],code=c,expected=typ,before=c in a,after=c in b,match=(c not in a and c in b) if typ=='added' else(c in a and c not in b),source=x['source']))
A0=pd.DataFrame(audit);A0.to_csv(O/'official_stale_conflict.csv',index=False)
# Predetermine strict dynamic minute event gate now, before future fixtures retrieved.
EV=pd.read_csv(R/'dot_historical_constituent_true_5m_source_20270102/events.csv');EV=EV.merge(F1[['fresh_stock_pools','hs300_update','zz500_update','hs300_age','zz500_age','effective']],left_on='date',right_index=True,validate='one_to_one');EV.to_csv(O/'frozen_event_freshness_gate.csv',index=False)
out=[]
for name,file,keys,gate in [('etf','dot_actual_constituent_breadth_etf_state_20270102/paths.csv',['h','clock','cost'],'fresh_all'),('pulse','dot_actual_constituent_pulse_stock_selection_20270102/paths.csv',['mode','cost'],'fresh_stock_pools')]:
 Q=pd.read_csv(R/file);G=F if name=='etf' else F1;Q=Q.merge(G[[gate]],left_on='date',right_index=True,validate='many_to_one')
 for (k),W in Q.groupby(keys):
  if not isinstance(k,tuple):k=(k,)
  for scope,Z in [('observed_all',W),('strict_fresh',W[W[gate]]),('stale',W[~W[gate]])]:
   if Z.empty:continue
   nm='policy' if name=='etf' else 'arm';V=Z.pivot(index='date',columns=nm,values='net');base=V.price if name=='etf' else V.native105
   for a in V:
    z=V[a]-base;n=len(z);out.append(dict(study=name,**dict(zip(keys,k)),scope=scope,arm=a,dates=n,net=V[a].mean(),delta=z.mean(),trim3=np.sort(z)[:-3].mean() if n>3 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'freshness_strategy_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(day_rows=len(T),fresh_same_day=int(F.fresh_all.sum()),fresh_prior_day=int(F1.fresh_stock_pools.sum()),official_changes=len(A0),official_matches=int(A0.match.sum()),dynamic_events=len(EV),fresh_dynamic_events=int(EV.fresh_stock_pools.sum()),gate_sha=hashlib.sha256((O/'frozen_event_freshness_gate.csv').read_bytes()).hexdigest()),indent=2));print(A0.groupby('effective').match.agg(['count','sum']).to_string(),flush=True);print(EV.groupby(['cohort','mode']).fresh_stock_pools.agg(['count','sum']).to_string(),flush=True);print(S[(S.scope=='strict_fresh')&(S.cost=='pressure')&S.arm.isin(['state_index','equal_index','native105','breadth','repair','relative','price'])].round(5).to_string(index=False),flush=True)

