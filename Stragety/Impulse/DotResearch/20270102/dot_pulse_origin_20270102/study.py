from pathlib import Path
import sys,json,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_origin_20270102';O.mkdir(exist_ok=True)
s=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf8').split('allrows=[];sentinel={}')[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_pulse_origin_20270102"').replace('start=days.get_loc("2021-01-06"); sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','start=days.get_loc("2020-02-10"); sched=np.arange(start,len(days)-12);end=sched+12;N=len(sched)')
s=s.replace('return dict(r10=r10[sched]', '''ten=scale[sched]*p[sched,30];open0=scale[sched]*p[sched,0];prev=adj[sched-1]
 gap=np.log(open0/prev);am=np.log(ten/open0);prior9=np.log(prev/adj[sched-10]);prior2=np.log(prev/adj[sched-3]);raw10=np.log(ten/adj[sched-10]);raw3=np.log(ten/adj[sched-3])
 assert np.max(abs(prior9+gap+am-raw10))<1e-10 and np.max(abs(prior2+gap+am-raw3))<1e-10
 refill=(scale[end]*p[end,40])/(scale[sched+3]*p[sched+3,41])-1
 r3f=(scale[sched+3]*p[sched+3,40])/(scale[sched]*p[sched,41])-1
 recovery=adj[sched+2]/ten-1
 return dict(gap=gap,am=am,prior9=prior9,prior2=prior2,raw10=raw10,raw3=raw3,refill=refill,r3f=r3f,recovery=recovery,r10=r10[sched]''')
exec(compile(s,'reader','exec'),globals())
D=pd.Index(days[sched].strftime('%Y-%m-%d')); idx={d:i for i,d in enumerate(D)}
S=pd.read_csv(R/'v306'/'rounds.csv',dtype={'start':str});S['date']=pd.to_datetime(S.start).dt.strftime('%Y-%m-%d');S['j']=S.date.map(idx);assert S.j.notna().all()
raw_dip=EF['raw10']<np.log(.96);raw_jump=(EF['raw3']>np.log(1.025))&~raw_dip
def typ(j,mode):
 sg=-1 if mode=='dip' else 1;total=sg*(EF['raw10'][j] if mode=='dip' else EF['raw3'][j]);gap=sg*EF['gap'][j];am=sg*EF['am'][j]
 assert total>0
 return ('overnight' if gap>=am else 'intraday') if gap+am>=.5*total else 'cumulative'
S['origin']=[typ(int(r.j),r.mode) for r in S.itertuples()]
S['today_fraction']=[(EF['gap'][int(r.j)]+EF['am'][int(r.j)])/(EF['raw10'][int(r.j)] if r.mode=='dip' else EF['raw3'][int(r.j)]) for r in S.itertuples()]
S.to_csv(O/'strict_all_dates.csv',index=False)
S=S[S.qualified==1].copy();assert len(S)==41;S.to_csv(O/'strict_original.csv',index=False)
# fixed independent raw schedule per mode, not a shared portfolio; date samples overlap existing.
rawdates={'dip':[],'jump':[]}
for mode,flag,h in [('dip',raw_dip,12),('jump',raw_jump,3)]:
 lock=-1
 for j in range(len(D)):
  if D[j]<'2021-01-06' or not flag[j] or j<lock:continue
  rawdates[mode].append(j);lock=j+h+1
paths=[]
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cs)==n
 ac=actions(f);arr=[read(c,f,ac) for c in cs];M={k:np.stack([z[k] for z in arr],axis=1) for k in arr[0]};del arr
 for mode in ['dip','jump']:
  for scope,js in [('strict_dates',S[S['mode']==mode].j.astype(int).tolist()),('raw_dates',rawdates[mode])]:
   for j in js:
    ix=np.flatnonzero(M['qual'][j]);rank=M['vol'][j] if mode=='dip' else M['old'][j];pick=sorted(ix,key=lambda k:(-rank[k],cs[k]))[:5]
    if mode=='dip':
     c=bool(EF['recovery'][j]>0);base=.5*(M['returns'][j,pick].mean()-.006);inc=.5*(M['refill'][j,pick].mean()-.006)
     val=base+(inc if c else 0);ETF=.5*(EF['returns'][j]-.002)+(.5*(EF['refill'][j]-.002) if c else 0)
     whole=.5*(M['returns'][j,ix].mean()-.006)+(.5*(M['refill'][j,ix].mean()-.006) if c else 0)
    else:c=False;base=M['r3f'][j,pick].mean()-.006;inc=0.;val=base;ETF=EF['r3f'][j]-.002;whole=M['r3f'][j,ix].mean()-.006
    paths.append(dict(group=g,mode=mode,scope=scope,date=D[j],origin=typ(j,mode),gap=EF['gap'][j],am=EF['am'][j],prior=EF['prior9'][j] if mode=='dip' else EF['prior2'][j],confirmed=c,net=val,base=base,increment=inc,etf=ETF,whole=whole,alpha=val-ETF,stockalpha=val-whole,codes=' '.join(cs[k] for k in pick)))
 print(g,len(paths),flush=True)
P=pd.DataFrame(paths);P.to_csv(O/'proxy_paths.csv',index=False);out=[];strict=[]
for (scope,mode),Z in P.groupby(['scope','mode']):
 for period,V in [('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01']),('all',Z)]:
  for origin,X in V.groupby('origin'):
   for g,W in [('ALL',X)]+list(X.groupby('group')):
    Q=W.groupby('date')[['net','etf','whole','alpha','stockalpha']].mean()
    out.append(dict(scope=scope,mode=mode,period=period,origin=origin,group=g,n=len(W),dates=len(Q),net=Q.net.mean(),etf=Q.etf.mean(),whole=Q.whole.mean(),alpha=Q.alpha.mean(),trim3=np.sort(Q.net)[:-3].mean() if len(Q)>3 else np.nan))
for mode,Z in S.groupby('mode'):
 for period,V in [('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01']),('all',Z)]:
  for origin,X in V.groupby('origin'):
   strict.append(dict(mode=mode,period=period,origin=origin,n=len(X),mean=X.pct.mean(),median=X.pct.median(),trim3=np.sort(X.pct)[:-3].mean() if len(X)>3 else np.nan,dd=X.close_dd.mean()))
pd.DataFrame(out).to_csv(O/'proxy_summary.csv',index=False);pd.DataFrame(strict).to_csv(O/'strict_summary.csv',index=False)
print(pd.DataFrame(strict).to_string(index=False));print(pd.DataFrame(out).query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(original_strict=len(S),raw_dip=len(rawdates['dip']),raw_jump=len(rawdates['jump']),proxy_paths=len(P),stocks=972)),encoding='utf8')
