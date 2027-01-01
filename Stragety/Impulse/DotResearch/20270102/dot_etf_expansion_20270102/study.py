from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_expansion_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
src=json.loads((O/'source.json').read_text());assert len(src['files'])==7
A0=pd.read_csv(O/'actions_parsed.csv',dtype={'code':str})
# Exchange price discontinuities and manager's announced end-of-day conversion confirm next trading day.
splits={('510210','2021-01-22'):('2021-01-25',5.),('510500','2022-08-26'):('2022-08-29',1.14539),('159845','2022-08-01'):('2022-08-02',.352275906),('159845','2023-02-28'):('2023-03-01',.747644145)}
days=pd.DatetimeIndex(pd.read_csv(R/'v64/data/calendar.csv',parse_dates=['date']).date)
old=pq.ParquetFile(R/'v64/data/510300.pq').read(columns=['timestamp','close','volume','turnover']).to_pandas()
states=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day')
fund={}; audits=[];action_rows=[]
for x in src['files']:
 c=Path(x['path']).stem;p=O/(c+'.parquet');assert p.exists() and p.stat().st_size==x['size'],c
 assert hashlib.sha256(p.read_bytes()).hexdigest()==x['lfs']['oid']
 T=pq.ParquetFile(p).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas()
 T=T[T.timestamp>='2020-01-01'].copy(); t=pd.DatetimeIndex(T.timestamp);ds=t.normalize().unique();assert len(T)==241*len(ds)
 expected=ds.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(ds)),unit='m');assert expected.equals(t),c
 if c=='510300':
  z=T.merge(old,on='timestamp',validate='one_to_one',suffixes=('_new','_old'));assert len(z)==len(old)
  assert np.allclose(z.close_new,z.close_old,atol=1e-8,rtol=0) and np.allclose(z.volume_new,z.volume_old,atol=1e-8,rtol=0) and np.allclose(z.turnover_new,z.turnover_old,atol=.01,rtol=0)
 p0=T.close.to_numpy().reshape(-1,241);v=T.volume.to_numpy().reshape(-1,241);a=T.turnover.to_numpy().reshape(-1,241);ca=np.zeros(len(ds));sp=np.ones(len(ds))
 for y in A0[A0.code==c].itertuples():
  d=pd.Timestamp(y.date)
  if d<ds[0] or d>ds[-1]:continue
  if y.split!=1:
   date,rat=splits[(c,y.date)];i=ds.get_loc(date);sp[i]=rat
   assert abs((p0[i,0]/p0[i-1,-1])*rat-1)<.04
  else:i=ds.get_loc(d);ca[i]=y.cash
  action_rows.append(dict(code=c,reported=y.date,effective=str(ds[i].date()),cash=ca[i],split=sp[i],source=y.source))
 ref=(np.r_[p0[0,-1],p0[:-1,-1]]-ca)/sp;assert (ref>0).all();adj=np.cumprod(p0[:,-1]/ref);scale=np.r_[adj[0],adj[:-1]]/ref
 adjop=p0[:,0]/ref;bad=np.flatnonzero((adjop<.78)|(adjop>1.22));assert not len(bad),(c,ds[bad])
 D=pd.DataFrame(index=ds);D['close']=adj;D['ten']=scale*p0[:,30];D['entry']=scale*p0[:,41];D['exit']=scale*p0[:,40];D['r10']=D.ten/D.close.shift(10)-1;D['r3']=D.ten/D.close.shift(3)-1;D['liq']=pd.Series(a.sum(1),index=ds).rolling(20).median().shift(1)
 D['tradable']=(D.liq>=1e8)&(v[:,30]>0)
 D['cap_entry']=(np.floor(10000/p0[:,41]/100)*100>=100)&(np.floor(10000/p0[:,41]/100)*100<=.01*np.minimum(v[:,40],v[:,41]))
 for h in [3,12]:
  D[f'forward{h}']=D.exit.shift(-h)/D.entry-1
  D[f'cap{h}']=D.cap_entry&(np.floor(10000/p0[:,41]/100)*100<=.01*pd.Series(np.minimum(v[:,39],v[:,40]),index=ds).shift(-h))
 fund[c]=D;audits.append(dict(code=c,days=len(ds),first=str(ds[0].date()),last=str(ds[-1].date()),max_adj_open=float(adjop.max()),min_adj_open=float(adjop.min()),verified_baseline=(c=='510300'),action_count=int(((ca!=0)|(sp!=1)).sum())))
pd.DataFrame(audits).to_csv(O/'adjustment_audit.csv',index=False);pd.DataFrame(action_rows).to_csv(O/'actions_effective.csv',index=False)
# Baseline signal matches for all available common dates.
F=fund['510300'];J=F.copy();J.index=J.index.strftime('%Y-%m-%d');K=J.join(states,how='inner')
assert ((K.r10<-.04)==K.raw_dip).all() and ((K.r3>.025)==K.raw_jump).all()
common=sorted(set.intersection(*(set(z.index) for z in fund.values())));common=pd.DatetimeIndex(common)[20:-12];codes=sorted(fund)
rows=[];events=[];locks={};previous={}
# Same calendar date, separate rules/scope, raw trigger vs fixed active episode.
for j,d in enumerate(common):
 f=[fund[c].loc[d] for c in codes];good=np.array([r.tradable for r in f]);r10=np.array([r.r10 for r in f]);r3=np.array([r.r3 for r in f]);dip=(r10<-.04);jump=(r3>.025)&~dip
 b=codes.index('510300');basepulse=bool(dip[b] or jump[b]);ds=d.strftime('%Y-%m-%d');cash=bool(states.loc[ds,'eligible']) if ds in states.index else False
 for mode,h,trig in [('dip',12,dip),('jump',3,jump)]:
  n=int(trig.sum());nalt=int((good&~trig).sum());pick=trig&good
  state='none' if n==0 else 'systemic' if n>=5 else 'local' if n<=2 and not basepulse else 'mixed'
  fresh=(state!=previous.get(mode,'none'));previous[mode]=state
  if n==0 or not pick.any():continue
  r=np.array([z[f'forward{h}'] for z in f]);capacity=np.array([z[f'cap{h}'] for z in f])
  if not np.isfinite(r[good]).all():continue
  row=dict(date=ds,j=j,mode=mode,state=state,trigger_n=n,tradable_n=int(good.sum()),basepulse=basepulse,cash=cash,fresh=fresh,other_n=nalt,pick_n=int(pick.sum()),codes=' '.join(np.array(codes)[pick]),r_trigger=r[pick].mean(),r_other=r[good&~trig].mean() if nalt else np.nan,r_all=r[good].mean(),r_base=r[b],cap=capacity[pick].mean())
  rows.append(row)
  if not fresh:continue
  for scope in ['all','cash']:
   if scope=='cash' and not cash:continue
   key=(mode,state,scope)
   if j<locks.get(key,-1):continue
   locks[key]=j+h+1;events.append(dict(**row,scope=scope))
Q=pd.DataFrame(rows);E=pd.DataFrame(events);Q.to_csv(O/'etf_raw_signals.csv',index=False);E.to_csv(O/'etf_events.csv',index=False)
out=[]
for (mode,state,scope),X in E.groupby(['mode','state','scope']):
 for period,Y in [('early',X[X.date<'2024-01-01']),('recent',X[X.date>='2024-01-01']),('all',X)]:
  if Y.empty:continue
  for cost in [.002,.004]:
   rr=Y.r_trigger-cost;other=Y.r_other-cost;all_=Y.r_all-cost;base=Y.r_base-cost
   a=rr-other;out.append(dict(mode=mode,state=state,scope=scope,period=period,cost=cost,n=len(Y),net=rr.mean(),other=other.mean(),all_=all_.mean(),base=base.mean(),alpha=a.mean(),vs_base=(rr-base).mean(),other_dates=int(a.notna().sum()),trim3=np.sort(a.dropna())[:-3].mean() if a.notna().sum()>3 else np.nan,cap=Y.cap.mean()))
S=pd.DataFrame(out);S.to_csv(O/'etf_summary.csv',index=False)
print(S.query("cost==.002").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(audits,flush=True)
(O/'strategy_result.json').write_text(json.dumps(dict(funds=codes,common_days=len(common),raw=len(Q),events=len(E),first=str(common[0].date()),last=str(common[-1].date())),indent=2),encoding='utf8')
