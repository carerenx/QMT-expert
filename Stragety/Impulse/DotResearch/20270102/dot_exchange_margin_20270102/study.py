from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_exchange_margin_20270102';E=R/'dot_etf_new_time_20270102'
source=json.loads((O/'source.json').read_text());raw=(O/'sse_summary_raw.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==source['sha256']
Q=json.loads(raw);q=pd.DataFrame(Q.get('result') or Q['pageHelp']['data']);assert q.opDate.is_unique and q.stockCode.isna().all()
q['date']=pd.to_datetime(q.opDate,format='%Y%m%d');q=q.set_index('date').sort_index();q=q[['rzye','rzmre','rzche','rqylje','rzrqjyzl']].astype(float)
assert (q.rzye>0).all() and (q.rzmre>=0).all() and (q.rzche>=0).all()
balerr=q.rzye+q.rqylje-q.rzrqjyzl;flowerr=q.rzye.diff()-(q.rzmre-q.rzche)
# Reader of verified seven official/Tencent ETF data originally used by report23, unchanged.
exec(compile((E/'study.py').read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf_reader','exec'),globals());O=R/'dot_exchange_margin_20270102'
f=F['510300'].sort_index();d=f.index[(f.index>=pd.Timestamp('2020-01-02'))&(f.index<=pd.Timestamp('2026-12-31'))];f=f.reindex(d);q=q.reindex(d)
audit=dict(dates=len(d),covered=int(q.rzye.notna().sum()),missing=[str(x.date()) for x in q.index[q.rzye.isna()]],balance_identity_nonzero=int((balerr.abs()>1).sum()),netflow_identity_gt_1m=int((flowerr.abs()>1e6).sum()),netflow_median_abs=float(flowerr.abs().median()),source_date_min=str(d[0].date()),source_date_max=str(d[-1].date()))
(O/'audit.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True);assert q.rzye.notna().sum()>=.99*len(d)
P=f.adj;p5=P.pct_change(5);p20=P.pct_change(20);p10=P.pct_change(10)
M=q.rzye.shift(1);g5=M.pct_change(5,fill_method=None);g20=M.pct_change(20,fill_method=None)
l=g20.rolling(120,min_periods=100).quantile(.2).shift(1);u=g20.rolling(120,min_periods=100).quantile(.8).shift(1)
activity=np.where(g20<=l,'low',np.where(g20>=u,'high','mid'));st=np.where(p20>0,'up','down');lev=np.where(g20>0,'increase','decrease');states=pd.DataFrame(dict(state=st,credit=lev,extreme=activity,p5=p5,p10=p10,p20=p20,g5=g5,g20=g20),index=d)
states['known']=g20.notna()&l.notna()&u.notna()&p20.notna()
states['bear_rebound']=(p20<=0)&(p5>0)&(g20<=l)
# Frozen clock observations
out=[]
start=d.searchsorted('2021-01-01')
for h in [3,5,12,20]:
 for clock in [0,h//2]:
  for j in range(start+clock,len(d)-h-1,h+1):
   if not states.known.iloc[j]:continue
   z=states.iloc[j];entry=j+1;exit=j+1+h
   for c,F0 in F.items():
    f0=F0.reindex(d);a=f0.adj_open.iloc[entry];b=f0.adj_open.iloc[exit]
    if not np.isfinite([a,b]).all() or a<=0:continue
    out.append(dict(h=h,clock=clock,date=str(d[j].date()),code=c,state=z.state,credit=z.credit,extreme=z.extreme,bear_rebound=z.bear_rebound,p20=z.p20,g20=z.g20,net=b/a-1-.002))
Y=pd.DataFrame(out);Y.to_csv(O/'paths.csv',index=False)
rows=[]
for per,V in [('early',Y[Y.date<'2024-01-01']),('recent',Y[(Y.date>='2024-01-01')&(Y.date<='2026-08-20')]),('late',Y[Y.date>'2026-08-20']),('all',Y)]:
 for keys,Z in V.groupby(['h','clock','code','state','credit','extreme']):
  retn=Z.net.to_numpy();rows.append(dict(zip(['h','clock','code','state','credit','extreme'],keys),period=per,dates=len(Z),net=retn.mean(),trim3=np.sort(retn)[:-3].mean() if len(retn)>3 else np.nan,win=(retn>0).mean()))
pd.DataFrame(rows).to_csv(O/'state_summary.csv',index=False)
S=Y.groupby(['h','clock','code','state','credit','date']).net.mean().reset_index()
S['period']=np.where(S.date<'2024-01-01','early',np.where(S.date<='2026-08-20','recent','late'))
U=S.groupby(['h','clock','code','state','credit','period']).net.agg(['size','mean']).reset_index();U.to_csv(O/'direction_summary.csv',index=False)
# Continuous actual open-to-open total-return proxy with entry/exit toll, no cash yield.
policies={'hold':pd.Series(True,index=d),'nonbear':p20>0,'nonbear_no_hot':(p20>0)&(g20<u),'nonbear_or_delev_rebound':(p20>0)|states.bear_rebound,'delev_rebound':states.bear_rebound,'price_rebound':(p20<=0)&(p5>0)}
curves=[];sums=[]
for c,F0 in F.items():
 f0=F0.reindex(d);rr=f0.adj_open.shift(-1)/f0.adj_open-1
 for name,sig in policies.items():
  s0=(sig&states.known).shift(1,fill_value=False).astype(float);s0.iloc[:start]=0
  pos=s0.where(rr.notna(),0);chg=pos.diff().abs().fillna(pos.abs());ret=pos*rr.fillna(0)-.001*chg
  for per,mask in [('early',(d>=d[start])&(d<pd.Timestamp('2024-01-01'))),('recent',(d>=pd.Timestamp('2024-01-01'))&(d<=pd.Timestamp('2026-08-20'))),('late',d>pd.Timestamp('2026-08-20')),('new_dec',d>=pd.Timestamp('2026-12-10')),('all',d>=d[start])]:
   risk=ret.loc[mask];eq=np.r_[1,np.cumprod(1+risk)];sums.append(dict(code=c,policy=name,period=per,days=len(risk),total=eq[-1]-1,annual=eq[-1]**(252/len(risk))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),exposure=pos.loc[mask].mean(),changes=chg.loc[mask].sum()))
  curves.append(pd.DataFrame(dict(date=d,code=c,policy=name,position=pos,ret=ret)))
T=pd.DataFrame(sums);T.to_csv(O/'continuous_summary.csv',index=False);pd.concat(curves).to_csv(O/'continuous_paths.csv',index=False)
# Daily analogue acute broad index price events; diagnostic, not native minute confirmation.
A=[]
for j in range(start,len(d)-13):
 if not states.known.iloc[j]:continue
 if p10.iloc[j]<=-.04 and p5.iloc[j]<0:kind='dip'
 elif p10.iloc[j]>=.04 and p5.iloc[j]>0:kind='jump'
 else:continue
 for h in [3,5,12]:A.append(dict(date=str(d[j].date()),kind=kind,extreme=states.extreme.iloc[j],credit=states.credit.iloc[j],h=h,net=f.adj_open.iloc[j+h+1]/f.adj_open.iloc[j+1]-1-.002))
A=pd.DataFrame(A);A.to_csv(O/'pulse_analogue_paths.csv',index=False);A.groupby(['kind','extreme','credit','h']).net.agg(['size','mean']).reset_index().to_csv(O/'pulse_analogue_summary.csv',index=False)
print(T.query("code=='510300'")[['policy','period','total','annual','dd','exposure','changes']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(U.query("code=='510300' and h==12").to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(state_paths=len(Y),continuous_accounts=len(F)*len(policies),analogue_paths=len(A),dates=len(d)),indent=2))
