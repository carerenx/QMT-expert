from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_etf_risk_scale_20270102';SOURCE=R/'dot_etf_expansion_20270102';O.mkdir(exist_ok=True)
# reuse frozen seven-fund adjustment audit; paths for source data remain in expansion directory
s=(SOURCE/'study.py').read_text(encoding='utf8').split("rows=[];events=[];locks={}")[0]
exec(compile(s,'verified_multi_etf','exec'),globals())
O=R/'dot_etf_risk_scale_20270102'
for c,F in fund.items():F['sigma']=np.log(F.close).diff().rolling(20,min_periods=20).std().shift(1)
s0=float(fund['510300'].loc[:'2020-12-31','sigma'].median());assert .005<s0<.03
print('sigma0',s0,flush=True)
rows=[];ev=[];locks={};prev={}
for j,d in enumerate(common):
 z=[fund[c].loc[d] for c in codes];good=np.array([x.tradable for x in z]);sigma=np.array([x.sigma for x in z]);r10=np.array([x.r10 for x in z]);r3=np.array([x.r3 for x in z]);
 if not (np.isfinite(sigma).all() and (sigma>0).all()):continue # warmup only; no realized labels used
 dip=r10<-.04*sigma/s0;jump=(r3>.025*sigma/s0)&~dip
 b=codes.index('510300');basepulse=bool(r10[b]<-.04 or r3[b]>.025);ds=d.strftime('%Y-%m-%d');cash=bool(states.loc[ds,'eligible']) if ds in states.index else False
 for mode,h,trig in [('dip',12,dip),('jump',3,jump)]:
  n=int(trig.sum());pick=trig&good;alt=good&~trig;st='none' if n==0 else 'systemic' if n>=5 else 'local' if n<=2 and not basepulse else 'mixed'
  fresh=st!=prev.get(mode,'none');prev[mode]=st
  if n==0 or not pick.any():continue
  r=np.array([x[f'forward{h}'] for x in z]);cap=np.array([x[f'cap{h}'] for x in z]);w=1/sigma[pick];w/=w.sum()
  row=dict(date=ds,j=j,mode=mode,state=st,n=n,pick_n=int(pick.sum()),alt_n=int(alt.sum()),cash=cash,fresh=fresh,codes=' '.join(np.array(codes)[pick]),weights=' '.join(str(x) for x in w),equal=float(r[pick].mean()),risk=float(w@r[pick]),other=float(r[alt].mean()) if alt.any() else np.nan,all=float(r[good].mean()),base=float(r[b]),cap=float(cap[pick].mean()))
  rows.append(row)
  if not fresh:continue
  for scope in ['cash','all']:
   if scope=='cash' and not cash:continue
   key=(mode,st,scope)
   if j<locks.get(key,-1):continue
   locks[key]=j+h+1;ev.append(dict(**row,scope=scope))
E=pd.DataFrame(ev);pd.DataFrame(rows).to_csv(O/'signals.csv',index=False);E.to_csv(O/'events.csv',index=False)
out=[]
for (mode,state,scope),Q in E.groupby(['mode','state','scope']):
 for per,V in [('early',Q[Q.date<'2024-01-01']),('recent',Q[Q.date>='2024-01-01']),('all',Q)]:
  if V.empty:continue
  for arm in ['equal','risk']:
   a=V[arm]-V.other;net=V[arm]-.002;T=V.assign(alpha=a).dropna(subset=['alpha']);block=T.groupby(T.j//20).alpha.agg(['sum','count']).values
   if len(block):
    rng=np.random.default_rng(8102);ix=rng.integers(0,len(block),(10000,len(block)));v=block[ix].sum(1);boot=v[:,0]/v[:,1];lo,hi=np.quantile(boot,[.025,.975])
   else:lo=hi=np.nan
   out.append(dict(mode=mode,state=state,scope=scope,period=per,arm=arm,n=len(V),net=net.mean(),pressure=(V[arm]-.004).mean(),alpha=a.mean(),vs_base=(V[arm]-V.base).mean(),lo=lo,hi=hi,trim3=np.sort(a.dropna())[:-3].mean() if a.notna().sum()>3 else np.nan,cap=V.cap.mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("scope=='cash'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
# constituent diagnostics and leave-one asset for each local mode cash; same date recomposed when remaining eligible.
a=[]
for row in E[(E.scope=='cash')&(E.state=='local')].itertuples():
 d=pd.Timestamp(row.date);h=12 if row.mode=='dip' else 3
 for c,w in zip(row.codes.split(),map(float,row.weights.split())):
  f=fund[c].loc[d];a.append(dict(mode=row.mode,date=row.date,j=row.j,code=c,w=w,r=f[f'forward{h}'],other=row.other))
P=pd.DataFrame(a);P.to_csv(O/'constituents.csv',index=False);o=[]
for mode,V in P.groupby('mode'):
 for per,Q in [('early',V[V.date<'2024-01-01']),('recent',V[V.date>='2024-01-01']),('all',V)]:
  for ex in ['none']+sorted(V.code.unique()):
   Y=Q[Q.code!=ex].copy()
   if Y.empty:continue
   Y['wr']=Y.w*Y.r;Z=Y.groupby(['j','date']).agg(eq=('r','mean'),wr=('wr','sum'),w=('w','sum'),other=('other','first'));Z['risk']=Z.wr/Z.w
   for arm in ['eq','risk']:
    t=Z[arm]-Z.other;o.append(dict(mode=mode,period=per,exclude=ex,arm=arm,n=len(Z),net=(Z[arm]-.002).mean(),pressure=(Z[arm]-.004).mean(),alpha=t.mean(),trim3=np.sort(t.dropna())[:-3].mean() if t.notna().sum()>3 else np.nan))
pd.DataFrame(o).to_csv(O/'leave_one.csv',index=False);print(pd.DataFrame(o).query("exclude in ['none','588000'] and arm=='risk'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(sigma0=s0,raw=len(rows),events=len(E),funds=codes,baseline_source='dot_etf_expansion_20270102')),encoding='utf8')
