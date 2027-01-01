from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_etf_expansion_20270102';OUT=R/'dot_etf_rotation_state_20270102'
s=(SRC/'study.py').read_text(encoding='utf8').split("rows=[];events=[];locks={}")[0];exec(compile(s,'verified_multi_etf','exec'),globals());O=OUT
# Real minutes up to overlap with original cash state; independently validated daily extension as separate clock.
minute=fund;md=pd.DatetimeIndex(sorted(set.intersection(*(set(x.index) for x in minute.values()))));base_states=states.copy()
D0=R/'dot_etf_new_time_20270102';Q={};exec(compile((D0/'study.py').read_text(encoding='utf8').split("common=pd.DatetimeIndex")[0],'verified_daily_extension','exec'),Q);daily=Q['F'];dd=pd.DatetimeIndex(sorted(set.intersection(*(set(x.index) for x in daily.values()))));b=codes.index('510300')
paths=[];statesrows=[]
for source,F,ds in [('minute',minute,md),('daily',daily,dd)]:
 D=pd.DataFrame({c:(F[c].close if source=='minute' else F[c].adj) for c in codes}).reindex(ds);log=np.log(D).diff();sig=log.rolling(20,min_periods=20).std().shift(1);r5=pd.DataFrame({c:F[c].ten/F[c].close.shift(5)-1 if source=='minute' else F[c].adj.pct_change(5) for c in codes}).reindex(ds)
 rawcash=np.zeros(len(ds),bool);remain=0
 if source=='minute':
  rawcash=np.array([bool(base_states.loc[str(d.date()),'eligible']) if str(d.date()) in base_states.index else False for d in ds])
 else:
  rr=D['510300'];r10=rr.pct_change(10);r3=rr.pct_change(3)
  for j in range(len(ds)):
   if remain>0:remain-=1
   elif r10.iloc[j]<-.04:remain=11
   elif r3.iloc[j]>.025:remain=2
   else:rawcash[j]=True
 states_=[];allz=[];goods=[]
 for j,d in enumerate(ds):
  z=r5.iloc[j].to_numpy()/np.maximum(sig.iloc[j].to_numpy()*np.sqrt(5),1e-9);good=np.array([bool(F[c].loc[d,'tradable' if source=='minute' else 'usable']) for c in codes]);pos=int((z>0).sum());disp=float(np.std(z)) if np.isfinite(z).all() else np.nan
  st='invalid' if not np.isfinite(z).all() or good.sum()<5 else 'rotation' if 2<=pos<=5 and disp>=.75 else 'mixed_low' if 2<=pos<=5 else 'aligned_up' if pos>=6 else 'aligned_down'
  states_.append(st);allz.append(z);goods.append(good);statesrows.append(dict(source=source,date=str(d.date()),state=st,dispersion=disp,positive=pos,cash=rawcash[j],eligible=int(good.sum())))
 anchor=next(i for i,d in enumerate(ds) if d>=pd.Timestamp('2021-02-01'));start=max(anchor,25);L=len(ds);h=5
 for clock in [0,2,'fresh']:
  prev='invalid';lock=-1
  for j in range(start,L-h-2):
   st=states_[j];fresh=st!=prev;prev=st
   if st=='invalid' or not rawcash[j]:continue
   if clock=='fresh':
    if not fresh or j<lock:continue
    lock=j+h+1
   elif (j-start-clock)%(h+1)!=0:continue
   z=allz[j];good=goods[j];ix=np.flatnonzero(good);order=np.array(sorted(ix,key=lambda k:(z[k],codes[k])));lo=order[:2];hi=order[-2:];w=1/sig.iloc[j].to_numpy()
   if source=='minute':entry=j;fixed=j+h;priority=next((k for k in range(j+1,fixed) if not rawcash[k]),fixed)
   else:entry=j+1;fixed=entry+h;priority=next((k+1 for k in range(j+1,fixed-1) if not rawcash[k]),fixed)
   for policy,end in [('fixed',fixed),('priority',priority)]:
    r=np.array([F[c].loc[ds[end],'exit']/F[c].loc[ds[entry],'entry']-1 if source=='minute' else F[c].loc[ds[end],'adj_open']/F[c].loc[ds[entry],'adj_open']-1 for c in codes])
    if not np.isfinite(r[ix]).all():continue
    for arm,a in [('lag2',lo),('lead2',hi),('all',ix),('base',np.array([b]))]:
     for weighting in ['equal','risk']:
      ww=np.ones(len(a))/len(a) if weighting=='equal' else w[a]/w[a].sum()
      gross=float(ww@r[a]);paths.append(dict(source=source,clock=str(clock),date=str(ds[j].date()),state=st,policy=policy,arm=arm,weighting=weighting,days=end-entry,advance=priority<fixed,gross=gross,all=float(r[ix].mean()),base=float(r[b]),codes=' '.join(np.array(codes)[a])))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(statesrows).to_csv(O/'states.csv',index=False)
out=[]
for (src,clock,st,pol,arm,wt),W in P.groupby(['source','clock','state','policy','arm','weighting']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-20')]),('new',W[W.date>'2026-08-20']),('all',W)]:
  if V.empty:continue
  a=V.gross-V['all'];b=V.gross-V.base;r=V.gross-.004
  out.append(dict(source=src,clock=clock,state=st,policy=pol,arm=arm,weighting=wt,period=per,dates=len(V),net=r.mean(),alpha=a.mean(),base_alpha=b.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,trim3_abs=np.sort(r)[:-3].mean() if len(r)>3 else np.nan,advance=V.advance.mean(),days=V.days.mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("state=='rotation' and weighting=='risk' and arm in ['lag2','lead2','all'] and policy=='priority'")[['source','clock','arm','period','dates','net','alpha','base_alpha','trim3','advance']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(statesrows),minute_last=str(md[-1].date()),daily_last=str(dd[-1].date()),funds=codes),indent=2))
