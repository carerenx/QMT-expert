from pathlib import Path
from decimal import Decimal as DD,getcontext
import json,hashlib
import pandas as pd,numpy as np
getcontext().prec=45
R=Path.cwd();O=R/'research/dot_pulse_clock_tick_robustness_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'research/dot_dynamic_constituent_independent_hf_20270102';L=R/'research/dot_sector_etf_late_intraday_source_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102'
protocol=dict(scope='Original exact 10:00 ETF trigger threshold strict 10d<-4% or 3d>2.5%, actual ETF quote 0.001 tick. Source public pinned 1608 actual raw 1m days + late independently daily-audited Sina true5/15m 10am endpoints; 15m label preserved, use finest available 1m/5m then15m, not interpolation. Compute Decimal exact price-reference cumulative using actual raw close and verified split/dividend; compare original float ratio, one/two tick perturbations and high/low of actual bar containing10am diagnostically, no shift, no new counterfactual strategy. Raw trigger days overlap; distinct original actual 60 clock and 61 reset event dates matched separately, no iid count. Candidate source verification only; do not remove events from actual strategy just because one tick could differ, report consequential ambiguity and evidence.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
N=pd.read_csv(R/'data/nav_daily.csv',dtype={'code':str});N=N[N.code=='510300'].set_index('date').sort_index();cal=N.index.tolist();di={d:i for i,d in enumerate(cal)};n=len(N)
Q=pd.read_parquet(P/'510300_hf.parquet');Q.timestamp=pd.to_datetime(Q.timestamp);Q['date']=Q.timestamp.dt.strftime('%Y-%m-%d');Q['time']=Q.timestamp.dt.strftime('%H:%M:%S')
S=pd.read_csv(L/'intraday.csv',dtype={'code':str});S=S[(S.code=='510300')&S.quality&(S.time=='10:00:00')];quotes=[]
for d,V in Q.groupby('date'):
 if len(V)!=241 or d not in N.index or abs(V.close.iloc[-1]-N.loc[d].raw_close)>.00051:continue
 z=V[V.time=='10:00:00'];assert len(z)==1;z=z.iloc[0];quotes.append(dict(date=d,scale=1,close=round(float(z.close),3),high=round(float(z.high),3),low=round(float(z.low),3)))
for z in S.itertuples():quotes.append(dict(date=z.date,scale=z.scale,close=round(z.close,3),high=round(z.high,3),low=round(z.low,3)))
Q0=pd.DataFrame(quotes);Q0.to_csv(O/'all_source_quotes.csv',index=False);co=[]
for d,W in Q0.groupby('date'):
 if len(W)>1:
  a=W.sort_values('scale').iloc[0]
  for z in W.sort_values('scale').iloc[1:].itertuples():co.append(dict(date=d,first_scale=a.scale,other_scale=z.scale,first=a.close,other=z.close,diff=z.close-a.close,exact=abs(z.close-a.close)<.0005))
pd.DataFrame(co).to_csv(O/'cross_source_clock.csv',index=False);A=Q0.sort_values(['date','scale']).drop_duplicates('date').set_index('date')
f=[DD(1)]
def dec(x):return DD(str(round(float(x),9)))
for j in range(1,n):
 prev=dec(N.raw_close.iloc[j-1]);cash=dec(N.cash.iloc[j]);sp=dec(N.market_split.iloc[j]);f.append(f[-1]*prev/( (prev-cash)/sp))
rows=[]
def label(x,y):return 'dip' if x<DD('-.04') else 'jump' if y>DD('.025') else 'cash'
for j in range(10,n):
 d=cal[j]
 if d not in A.index:continue
 q=A.loc[d];ref10=dec(N.raw_close.iloc[j-10])*f[j-10];ref3=dec(N.raw_close.iloc[j-3])*f[j-3];p=dec(q.close)
 def moves(px):return px*f[j]/ref10-1,px*f[j]/ref3-1
 dip,jump=moves(p);mode=label(dip,jump);labels1={label(*moves(p+DD(k)*DD('.001'))) for k in [-1,0,1]};labels2={label(*moves(p+DD(k)*DD('.001'))) for k in [-2,-1,0,1,2]};lo=label(*moves(dec(q.low)));hi=label(*moves(dec(q.high)));flo= float(N.market_adj.iloc[j]*q.close/N.raw_close.iloc[j]/N.market_adj.iloc[j-10]-1);fsh=float(N.market_adj.iloc[j]*q.close/N.raw_close.iloc[j]/N.market_adj.iloc[j-3]-1);floatmode='dip' if flo<-.04 else 'jump' if fsh>.025 else 'cash'
 lowline=ref10*DD('.96')/f[j];highline=ref3*DD('1.025')/f[j];rows.append(dict(date=d,scale=int(q.scale),price=float(p),dip=float(dip),jump=float(jump),mode=mode,float_mode=floatmode,one_tick_ambiguous=len(labels1)>1,two_tick_ambiguous=len(labels2)>1,range_ambiguous=len({lo,hi,mode})>1,dip_margin_ticks=float((p-lowline)/DD('.001')),jump_margin_ticks=float((p-highline)/DD('.001')),dip_equal=dip==DD('-.04'),jump_equal=jump==DD('.025')) )
V=pd.DataFrame(rows);V.to_csv(O/'actual_clock_tick_daily.csv',index=False)
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("policy=='har_residual'");E=E.rename(columns={'start':'date','base':'ret'});E['source']='continuous_original';E=E[['source','date','capital','mode','ret']]
Z=[]
for cohort,fn in [('2020','dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv'),('old','dot_native_old_true_5m_calibration_20270102/paired_rounds.csv'),('late','dot_native_late_true_5m_rounds_20270102/summary.csv')]:
 T=pd.read_csv(D/fn);T=T[T.scenario=='joint'][['date','capital','mode','ret']];T['source']='reset_'+cohort;Z.append(T)
W=pd.concat([E]+Z,ignore_index=True).merge(V,on=['date','mode'],how='left');W.to_csv(O/'event_tick_sensitivity.csv',index=False)
res=dict(source_days=A.shape[0],decision_days=len(V),raw_dip=int((V['mode']=='dip').sum()),raw_jump=int((V['mode']=='jump').sum()),float_decimal_diff=int((V['mode']!=V.float_mode).sum()),one_tick_ambiguous=int(V.one_tick_ambiguous.sum()),two_tick_ambiguous=int(V.two_tick_ambiguous.sum()),bar_range_ambiguous=int(V.range_ambiguous.sum()),exact_cross_endpoints=sum(x['exact'] for x in co),cross_pairs=len(co),actual_event_dates=W.date.nunique(),actual_one_tick_dates=W[W.one_tick_ambiguous==True].date.nunique(),actual_bar_range_dates=W[W.range_ambiguous==True].date.nunique(),missing_event_rows=int(W.scale.isna().sum()))
(O/'result.json').write_text(json.dumps(res,indent=2,default=int));print(res);print(W.query("capital==50000 and one_tick_ambiguous==True")[['source','date','mode','ret','scale','dip_margin_ticks','jump_margin_ticks']].round(5).to_string(index=False));print(V[V['mode']!=V.float_mode].to_string(index=False),flush=True)

