from pathlib import Path
import pandas as pd,numpy as np,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_weekly_state_transition_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';W=R/'dot_weekly_actual_market_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(U/'raw_daily.npz');B=np.load(W/'weekly.npz');Z=np.load(W/'weekly_verified_adjusted.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};assert list(B['codes'])==C and list(Z['codes'])==C;d=pd.DatetimeIndex(pd.to_datetime(A['dates']));wd=pd.DatetimeIndex(pd.to_datetime(B['dates']));mi=d.get_indexer(wd);n=len(C);raw=A['close'];op=A['open'];valid=A['valid'];fixed=A['fixed'];AC=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];buy=valid&np.isfinite(ref)&(ref>0)&(abs(op/ref-1)<.047)&np.isfinite(AO);sell=buy.copy();Q=pd.DataFrame(np.where(valid,AC,np.nan));r5=Q.pct_change(5,fill_method=None).to_numpy(copy=True);r20=Q.pct_change(20,fill_method=None).to_numpy(copy=True);vol=np.log(Q).diff().rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(np.where(valid,A['amount'],np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy()
for h,r0 in [(5,r5),(20,r20)]:r0[h:][seg[h:]!=seg[:-h]]=np.nan
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(cm)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])];GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);TC=np.full((len(wd),n),np.nan)
for c,V in GB.groupby('instrument'):
 ix=pd.DatetimeIndex(V.date+pd.Timedelta(days=120)).searchsorted(wd,side='right')-1;q=ix>=0;TC[q,cm[c]]=V.total.to_numpy()[ix[q]]
cap=raw[mi]*TC;G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);etf=ns['F']['510300'].reindex(d);er5=etf.adj.pct_change(5);er20=etf.adj.pct_change(20);tm=B['turn'];states=[];paths=[];prior={}
for w,j in enumerate(mi):
 if j<61:continue
 e=j+1;date=str(wd[w].date());eligible=B['price_match'][w]&(B['st'][w]==0)&valid[j]&np.isfinite(r5[j])&np.isfinite(r20[j]);liquid=eligible&(raw[j]>=3)&(raw[j]<=90)&np.isfinite(vol[j])&(vol[j]>0)&(liq[j]>=1e8)&np.isfinite(cap[w])&(cap[w]>0)&np.isfinite(tm[w])&(tm[w]>0)
 for g in range(5):
  p=eligible&(G!=g);p0=p&fixed
  if p.sum()<400 or p0.sum()<300:continue
  b5=(r5[j,p]>0).mean();b20=(r20[j,p]>0).mean();ep5=er5.iloc[j];ep20=er20.iloc[j];st='bull' if ep20>0 and b20>=.6 else 'bear' if ep20<0 and b20<=.4 else 'mixed'
  prev=prior.get(g);transition='repair' if prev and prev['state']=='bear' and b5>=.6 and ep5>0 else 'deteriorate' if prev and prev['state']=='bull' and b5<=.4 and ep5<0 else 'narrow_bull' if ep20>0 and b20<=.4 else 'narrow_bear' if ep20<0 and b20>=.6 else 'persistent_bull' if prev and prev['state']=='bull' and st=='bull' else 'persistent_bear' if prev and prev['state']=='bear' and st=='bear' else 'ordinary'
  z=dict(w=w,j=j,date=date,group=g,state=st,transition=transition,b5=b5,b20=b20,fixed_b5=float((r5[j,p0]>0).mean()),fixed_b20=float((r20[j,p0]>0).mean()),peer=int(p.sum()),etf5=ep5,etf20=ep20);states.append(z);prior[g]=z
  ix=np.flatnonzero(liquid&(G==g))
  if len(ix)<100:continue
  oc=np.array(sorted(ix,key=lambda k:(cap[w,k],C[k])));bins=np.array_split(oc,10);pick=lambda v,sg:np.array([sorted(a,key=lambda k:(sg*v[k],C[k]))[0] for a in bins]);arms=dict(highvol=pick(vol[j],-1),lowvol=pick(vol[j],1),reversal5=pick(r5[j],1),momentum20=pick(r20[j],-1),lowturn=pick(tm[w],1),whole=ix)
  for h in [5,10,20]:
   t=e+h
   if t>=len(d):continue
   end=min(len(d)-1,t+5);clock=w%max(1,h//5);fill=buy[e];settle=np.zeros(n,bool);pr=np.full(n,np.nan);seg0=seg[e]
   for k in range(t,end+1):
    q=fill&~settle&sell[k]&(seg[k]==seg0);pr[q]=AO[k,q];settle[q]=True
   for k in range(end,e-1,-1):
    q=fill&~settle&np.isnan(pr)&np.isfinite(AC[k])&(seg[k]==seg0);pr[q]=AC[k,q]
   ret=np.zeros(n);ret[fill]=pr[fill]/AO[e,fill]-1-.006;assert np.isfinite(ret[fill]).all();ef=float(etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002)
   for name,a in arms.items():paths.append(dict(w=w,h=h,clock=clock,date=date,entry=str(d[e].date()),exit=str(d[t].date()),group=g,state=st,transition=transition,policy=name,net=float(ret[a].mean()),etf=ef,filled=int(fill[a].sum()),settled=int(settle[a].sum()),seats=len(a)))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);F=pd.DataFrame(states);F.to_csv(O/'states.csv',index=False);S=[]
for keys,X in P.groupby(['h','clock','policy']):
 for per,V in [('2020',X[X.date<'2021-01-01']),('early',X[(X.date>='2021-01-01')&(X.date<'2024-01-01')]),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06']),('all',X)]:
  for state,A0 in [('all',V)]+list(V.groupby('transition')):
   if A0.empty:continue
   Q0=A0.groupby('date')[['net','etf']].mean();delta=Q0.net-Q0.etf;S.append(dict(zip(['h','clock','policy'],keys),period=per,state=state,dates=len(Q0),net=Q0.net.mean(),alpha=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,net_trim3=np.sort(Q0.net)[:-3].mean() if len(Q0)>3 else np.nan,seats=A0.seats.sum(),filled=A0.filled.sum(),settled=A0.settled.sum()))
S=pd.DataFrame(S);S.to_csv(O/'summary.csv',index=False)
M=P.pivot(index=['h','clock','w','date','entry','exit','group','state','transition'],columns='policy',values='net').reset_index();M=M.merge(P.groupby(['h','clock','w','date','entry','exit','group','state','transition']).etf.first().reset_index(),validate='one_to_one')
POLS={'market_etf':M.etf,'nonbear_lowvol':M.lowvol.where(M.state!='bear',0),'repair_highvol':M.highvol.where(M.transition=='repair',0),'repair_reversal':M.reversal5.where(M.transition=='repair',0),'persistent_momentum':M.momentum20.where(M.transition=='persistent_bull',0),'state_mix':np.select([M.transition=='repair',M.transition=='persistent_bull',M.state=='mixed'],[M.highvol,M.momentum20,M.lowvol],0)}
for k,v in POLS.items():M[k]=v
O0=[];cluster=[]
for (h,c),X in M.groupby(['h','clock']):
 for per,V in [('early',X[(X.date>='2021-01-01')&(X.date<'2024-01-01')]),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('all',X)]:
  D=V.groupby('date')[list(POLS)].mean()
  for k in POLS:
   delta=D[k]-D.nonbear_lowvol;O0.append(dict(h=h,clock=c,period=per,policy=k,dates=len(D),net=D[k].mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,net_trim3=np.sort(D[k])[:-3].mean() if len(delta)>3 else np.nan))
 # Cluster original repair dates across overlapping decision/holding intervals, not independent groups.
 for name,policy in [('repair','highvol'),('repair','reversal5'),('persistent_bull','momentum20')]:
  W0=X[X.transition==name].copy();q=W0.groupby(['date','entry','exit'])[[policy,'lowvol','etf']].mean().reset_index();end=None;k=0
  for z in q.itertuples():
   if end is None or z.entry>end:k+=1;end=z.exit
   else:end=max(end,z.exit)
   cluster.append(dict(h=h,clock=c,state=name,policy=policy,cluster=k,date=z.date,net=getattr(z,policy),lowvol=z.lowvol,etf=z.etf))
pd.DataFrame(O0).to_csv(O/'policy_summary.csv',index=False);pd.DataFrame(cluster).to_csv(O/'cluster_dates.csv',index=False);(O/'result.json').write_text(json.dumps(dict(states=len(F),paths=len(P),dates=int(P.date.nunique()),transition_counts=F.transition.value_counts().to_dict(),source_sha=hashlib.sha256((W/'weekly_verified_adjusted.npz').read_bytes()).hexdigest(),method='actual week-end status and reference, cross-group state, date clusters. h-clock diagnostic may overlap holidays; not continuous accounts'),indent=2))
print(pd.DataFrame(O0).query("period=='all'").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(S.query("period=='all' and state=='repair' and policy in ['highvol','reversal5','lowvol']")[['h','clock','policy','dates','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)


