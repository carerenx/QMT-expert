from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_actual_breadth_source_20270102';U=R/'dot_all_monthly_universe_20270102';m=json.loads((O/'source_manifest.json').read_text());A=np.load(U/'raw_daily.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};d=pd.DatetimeIndex(pd.to_datetime(A['dates']));fixed=A['fixed'];raw={k:A[k] for k in ['open','high','low','close','valid','amount']};AC=Z['adj_close'];seg=Z['segment'];liq=pd.DataFrame(np.where(raw['valid'],raw['amount'],np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy();rows=[];features=[]
pat=r'^(sh\.(600|601|603|605|688|689)|sz\.(000|001|002|003|300|301))\d{3}$'
P0=pd.read_csv(R/'v319/paths.csv');ev=pd.DatetimeIndex(sorted(pd.to_datetime(P0.start.astype(str),format='%Y%m%d').unique()));before={str(d[d.get_loc(x)-1].date()):str(x.date()) for x in ev}
for e in m['files']:
 p=O/'raw'/(e['date']+'.csv');assert len(p.read_bytes())==e['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'];q=pd.read_csv(p,dtype={'code':str,'tradestatus':str,'isST':str});q=q[q.code.str.match(pat)];day=pd.Timestamp(e['date']);i=d.get_loc(day);a=q[q.code.isin(cm)].copy();k=np.array([cm[c] for c in a.code]);t=a.tradestatus.eq('1').to_numpy();v=raw['valid'][i,k];x=a[['open','high','low','close']].to_numpy(float);o=np.stack([raw[f][i,k] for f in ['open','high','low','close']],axis=1);match=(abs(x-o).max(axis=1)<.005)&t&v;eligible=match&(a.isST=='0').to_numpy()
 rs={h:np.where((seg[i,k]==seg[i-h,k])&np.isfinite(AC[i-h,k])&(AC[i-h,k]>0),AC[i,k]/AC[i-h,k]-1,np.nan) for h in [5,10,20]}
 z=dict(date=before[e['date']],prior=e['date'],provider=len(q),mapped=len(a),traded=int(t.sum()),match=int(match.sum()),st=int((a.isST=='1').sum()),known=int(a.isST.isin(['0','1']).sum()),outside=len(q)-len(a));rows.append(z)
 for scope,flag in [('full',np.ones(len(k),bool)),('fixed',fixed[k]),('added',~fixed[k])]:
  for kind,cl in [('all',np.ones(len(k),bool)),('liquid',(liq[i,k]>=1e8)&(raw['close'][i,k]>=3)&(raw['close'][i,k]<=90))]:
   v0=eligible&flag&cl;f=dict(date=z['date'],prior=z['prior'],scope=scope,kind=kind,eligible=int(v0.sum()))
   for h,r in rs.items():
    m0=v0&np.isfinite(r);f[f'n{h}']=int(m0.sum());f[f'up{h}']=float((r[m0]>0).mean()) if m0.any() else np.nan;f[f'med{h}']=float(np.median(r[m0])) if m0.any() else np.nan
   features.append(f)
A0=pd.DataFrame(rows);A0.to_csv(O/'source_audit.csv',index=False);F=pd.DataFrame(features);F.to_csv(O/'features.csv',index=False);assert len(A0)==41
P=P0.copy();P['date']=pd.to_datetime(P.start.astype(str),format='%Y%m%d').dt.strftime('%Y-%m-%d');F0=F[(F.scope=='full')&(F.kind=='all')][['date','up5','up10','up20','med5','med10','med20','eligible']];P=P.merge(F0,on='date',validate='many_to_one');P['ret']=P.net/P.cash;P['period']=np.where(P.date<'2024-01-01','early','recent');P['broad']=np.where(P['mode']=='dip',P.up5<=.2,P.up5>=.6);P['strong20']=np.where(P['mode']=='dip',P.up20<=.4,P.up20>=.6)
out=[];state=[]
for keys,W in P.groupby(['cash','scenario','mode']):
 for per,V in [('all',W),('early',W[W.period=='early']),('recent',W[W.period=='recent'])]:
  for pol,a in [('original',np.ones(len(V))),('only_broad5',V.broad.astype(float).to_numpy()),('half_narrow5',np.where(V.broad,1.,.5)),('only_state20',V.strong20.astype(float).to_numpy())]:
   x=V.ret.to_numpy()*a;delta=x-V.ret.to_numpy();out.append(dict(zip(['cash','scenario','mode'],keys),period=per,policy=pol,dates=len(V),exposure=a.mean(),net=x.mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan))
  for st,Z in V.groupby('broad'):state.append(dict(zip(['cash','scenario','mode'],keys),period=per,broad=bool(st),dates=len(Z),net=Z.ret.mean(),median=Z.ret.median()))
S=pd.DataFrame(out);S.to_csv(O/'policy_summary.csv',index=False);pd.DataFrame(state).to_csv(O/'state_summary.csv',index=False)
K=F[F.kind=='all'].pivot(index='date',columns='scope',values=['up5','up10','up20','eligible']);disc=[]
for h in [5,10,20]:
 z=K[('up'+str(h),'full')]-K[('up'+str(h),'fixed')];disc.append(dict(h=h,dates=len(z),mean_abs=float(abs(z).mean()),max_abs=float(abs(z).max()),count_gt5pp=int((abs(z)>.05).sum())))
pd.DataFrame(disc).to_csv(O/'breadth_difference.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_days=len(A0),provider=int(A0.provider.sum()),mapped=int(A0.mapped.sum()),traded=int(A0.traded.sum()),matches=int(A0.match.sum()),outside=int(A0.outside.sum()),native_paths=len(P),features=len(F)),indent=2));print(S.query("cash==50000 and scenario=='base'")[['mode','period','policy','dates','exposure','net','delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True);print(pd.DataFrame(disc).to_string(index=False))

