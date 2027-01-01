from pathlib import Path
import sys,json,math,re,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_cross_asset_20270102';O=R/'dot_cross_asset_risk_20270102';O.mkdir(exist_ok=True)
# Load cross-asset verified inputs and original engine; reset output destination after prefix.
s=(SRC/'study.py').read_text(encoding='utf8').split('# Continuous simulated held lots')[0];exec(compile(s,'cross_asset_verified_inputs','exec'),globals());O=R/'dot_cross_asset_risk_20270102';SRC=R/'dot_cross_asset_20270102'
# Exact positive risk-budget equation by cyclic coordinate descent minimizing 0.5*xCx - sum(log(x_i))/3; normalized.
def erc(C):
 x=1/np.sqrt(np.diag(C));x=x/np.sqrt(x@C@x)
 for _ in range(100):
  old=x.copy()
  for i in range(3):
   a=C[i,i];b=C[i]@x-a*x[i];x[i]=(-b+np.sqrt(b*b+4*a/3))/(2*a)
  if np.max(abs(x-old)/np.maximum(abs(old),1e-10))<1e-9:break
 w=x/x.sum();rc=w*(C@w);assert (w>0).all() and np.max(abs(rc/rc.sum()-1/3))<1e-5
 return w
names=['bond_only','bond90_cash','static_erc_early','erc','inv','static30']
weights={};risks=[]
for basket,cs in [('A',['510300','511010','518880']),('B',['510500','511260','159934'])]:
 Q=pd.DataFrame({c:prices[c].adj for c in cs}).reindex(common);daily=np.log(Q).diff();rr=Q.pct_change(60)
 for j in range(61,len(common)):
  x=daily.iloc[j-60:j].to_numpy();assert np.isfinite(x).all();C=np.cov(x,rowvar=False);C=.90*C+.10*np.diag(np.diag(C));assert np.linalg.eigvalsh(C).min()>0
  inv=1/np.sqrt(np.diag(C));inv/=inv.sum();ew=erc(C);st=np.array([.3,.4,.3])
  def target(w):return w*min(1,.08/np.sqrt(w@C@w*252))
  trend=np.array(rr.iloc[j-1]>0,dtype=float)
  W={'inv':inv,'erc':ew,'inv_target':target(inv),'erc_target':target(ew),'erc_trend':ew*trend,'static30':st,'static30_trend':st*trend,'static30_target':target(st)}
  for k,w in W.items():
   weights[(basket,j,k)]=w
   risks.append(dict(basket=basket,date=str(common[j].date()),policy=k,equity=w[0],bond=w[1],gold=w[2],cash=1-w.sum(),implied_vol=np.sqrt(w@C@w*252)))
Z=pd.DataFrame(risks);Z=Z[(Z.policy=='erc')&(Z.date<'2024-01-01')];bench=[]
for basket,Q in Z.groupby('basket'):
 w=Q[['equity','bond','gold']].mean().to_numpy();w=w/w.sum();bench.append(dict(basket=basket,weights=w.tolist()))
 for j in range(61,len(common)):
  weights[(basket,j,'bond_only')]=np.array([0.,1.,0.]);weights[(basket,j,'bond90_cash')]=np.array([0.,.9,0.]);weights[(basket,j,'static_erc_early')]=w
(O/'benchmark_weights.json').write_text(json.dumps(bench,indent=2),encoding='utf8')

# Reuse exact lot/dividend accounting from previous experiment, only replace policy targets.
tail=(SRC/'study.py').read_text(encoding='utf8').split('# Continuous simulated held lots')[1]
tail=tail[tail.index('rows=[];orders=[];'):]
start=tail.index("names=");stop=tail.index("for basket,",start)
tail=tail[:start]+chr(10)+tail[stop:]
old="""if pol.startswith('dynamic'):w=np.array(maps[st])
       elif pol.startswith('static30'):w=np.array([.3,.4,.3])
       elif pol=='static60':w=np.array([.6,.2,.2])
       elif pol=='static_equal':w=np.ones(3)/3
       else:w=np.array([1.,0.,0.])
       if pol.endswith('trend'):w=w*(RR[j-1]>0)"""
assert old in tail
tail=tail.replace(old,"w=weights[(basket,j,pol)]")
# Keep all metrics; replace output schema annotation only.
tail=tail.replace("['dynamic','dynamic_trend','static30','static30_trend','equity']","['erc','erc_target','static30','static30_trend','erc_trend']")
tail=tail.replace("O/'daily_paths.csv'","O/'bench_daily_paths.csv'").replace("O/'orders.csv'","O/'bench_orders.csv'").replace("O/'summary.csv'","O/'bench_summary.csv'").replace("O/'result.json'","O/'bench_result.json'");exec(compile(tail,'round_lot_account','exec'),globals())
