from pathlib import Path
import sys,json,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_etf_new_time_20270102'; SRC=R/'dot_etf_expansion_20270102'; sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
codes=['510050','510210','510300','510500','588000','159845','159915'];AC=pd.read_csv(SRC/'actions_effective.csv',dtype={'code':str});AP=pd.read_csv(SRC/'actions_parsed.csv',dtype={'code':str});states=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day')
F={};audit=[]
for c in codes:
 p=O/f'{c}_tx.json';t=p.read_text(encoding='utf8');sym=('sz' if c.startswith('15') else 'sh')+c;x=json.loads(t[t.index('{'):].rstrip(';\r\n '));z=x['data'][sym]['day'];Q=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in z],columns=['date','open','close','high','low','vol_lot','amount']).set_index('date');Q.index=pd.to_datetime(Q.index);assert len(Q)==640 and Q.index.is_unique
 T=pq.ParquetFile(SRC/f'{c}.parquet').read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();T=T[T.timestamp>='2020-01-01'];T['date']=T.timestamp.dt.normalize();D=T.groupby('date').agg(open=('open','first'),close=('close','last'),high=('high','max'),low=('low','min'),volume=('volume','sum'),amount=('turnover','sum'));A=D.join(Q,lsuffix='_min',rsuffix='_tx',how='inner')
 # Minute OHLC vs daily provider; close tick exact (may reflect daily vendor rounding), report discrepancies; require >=99.5%.
 match=np.isclose(A.close_min,A.close_tx,atol=.0011,rtol=0);ratio=match.mean();assert ratio>=.995,(c,ratio)
 audit.append(dict(code=c,overlap=len(A),close_exact=int(np.isclose(A.close_min,A.close_tx,atol=1e-8,rtol=0).sum()),close_tick=int(match.sum()),open_tick=int(np.isclose(A.open_min,A.open_tx,atol=.0011,rtol=0).sum()),max_close_diff=float(abs(A.close_min-A.close_tx).max()),new_days=int((Q.index>D.index[-1]).sum()),last=str(Q.index[-1].date()),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
 D2=Q[Q.index>D.index[-1]].copy();D2['volume']=D2.vol_lot*100;D2=D2[D.columns];D=pd.concat([D,D2]);assert D.index.is_unique
 ca=np.zeros(len(D));sp=np.ones(len(D))
 for a in AC[AC.code==c].itertuples():
  d=pd.Timestamp(a.effective)
  if d in D.index:i=D.index.get_loc(d);ca[i]=a.cash;sp[i]=a.split
 for a in AP[(AP.code==c)&(AP.date>'2026-08-20')&(AP.date<='2026-12-31')].itertuples():
  assert a.split==1,(c,a.date)
  d=pd.Timestamp(a.date);assert d in D.index;ca[D.index.get_loc(d)]=a.cash
 close=D.close.to_numpy();ref=(np.r_[close[0],close[:-1]]-ca)/sp;adj=np.cumprod(close/ref);scale=np.r_[adj[0],adj[:-1]]/ref
 assert np.isfinite(adj).all() and (adj>0).all()
 D['adj']=adj;D['adj_open']=scale*D.open;D['ret10']=D.adj/D.adj.shift(10)-1;D['ret3']=D.adj/D.adj.shift(3)-1;D['sigma']=np.log(D.adj).diff().rolling(20).std().shift(1);D['liq']=D.amount.rolling(20).median().shift(1);D['usable']=(D.liq>=1e8)&(D.volume>0);F[c]=D
pd.DataFrame(audit).to_csv(O/'audit.csv',index=False)
common=pd.DatetimeIndex(sorted(set.intersection(*(set(x.index) for x in F.values()))));s0=float(json.loads((R/'dot_etf_risk_scale_20270102'/'result.json').read_text())['sigma0'])
b=codes.index('510300');remain=0;cash=[];orig=[]
# Reconstruct analog daily target clock at close, only current/past close data.
for d in common:
 z=F['510300'].loc[d];raw=bool(z.ret10<-.04 or z.ret3>.025)
 if remain>0:active=True;remain-=1
 elif z.ret10<-.04:active=True;remain=11
 elif z.ret3>.025:active=True;remain=2
 else:active=False
 cash.append(not active);orig.append(raw)
D=pd.DataFrame(dict(date=common,cash_proxy=cash,raw_base=orig));D['day']=D.date.dt.strftime('%Y-%m-%d');M=D.set_index('day').join(states,how='inner');print('cash proxy overlap',len(M),float((M.cash_proxy==M.eligible).mean()),flush=True)
D.to_csv(O/'daily_cash_proxy.csv',index=False)
events=[];prev='none';locks={}
for j,d in enumerate(common[:-4]):
 if j<21:continue
 z=[F[c].loc[d] for c in codes];r10=np.array([x.ret10 for x in z]);r3=np.array([x.ret3 for x in z]);sig=np.array([x.sigma for x in z]);good=np.array([x.usable for x in z])
 if not np.isfinite(sig).all():continue
 dip=r10<-.04*sig/s0;jump=(r3>.025*sig/s0)&~dip;n=int(jump.sum());st='none' if n==0 else 'local' if n<=2 and not orig[j] else 'systemic' if n>=5 else 'mixed';fresh=st!=prev;prev=st
 if not fresh or st!='local':continue
 pick=jump&good;other=~jump&good
 if not pick.any() or not other.any():continue
 w=1/sig[pick];w/=w.sum();i=j+1;last=j+4
 # At j+1...j+3 closing signal, exit next open if proxy cash lost.
 priority=next((k+1 for k in range(j+1,j+4) if not cash[k]),last)
 for sc in ['all','cash']:
  if sc=='cash' and not cash[j]:continue
  if j<locks.get(sc,-1):continue
  locks[sc]=j+4
  for policy,end in [('fixed',last),('priority',priority)]:
   rr=np.array([F[c].loc[common[end],'adj_open']/F[c].loc[common[i],'adj_open']-1 for c in codes])
   events.append(dict(date=str(d.date()),entry=str(common[i].date()),exit=str(common[end].date()),scope=sc,policy=policy,codes=' '.join(np.array(codes)[pick]),new=d>pd.Timestamp('2026-08-20'),r=float(w@rr[pick]),other=float(rr[other].mean()),base=float(rr[b]),full_equity=float(rr[good].mean())))
E=pd.DataFrame(events);E.to_csv(O/'events.csv',index=False)
out=[]
for (sc,policy),W in E.groupby(['scope','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('old_recent',W[(W.date>='2024-01-01')&~W.new]),('independent',W[W.new])]:
  if V.empty:continue
  a=V.r-V.other;out.append(dict(scope=sc,policy=policy,period=per,n=len(V),net=(V.r-.002).mean(),pressure=(V.r-.004).mean(),alpha=a.mean(),vs_base=(V.r-V.base).mean(),trim3=np.sort(a)[:-3].mean() if len(V)>3 else np.nan,first=V.date.min(),last=V.date.max()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(pd.DataFrame(audit).to_string(index=False));print(S.to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(E[E.new].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(new_days=min(x['new_days'] for x in audit),cash_overlap=len(M),cash_agreement=float((M.cash_proxy==M.eligible).mean()),new_events=int(E.new.sum()),unique_new_dates=E[E.new].date.nunique(),sigma0=s0)),encoding='utf8')
