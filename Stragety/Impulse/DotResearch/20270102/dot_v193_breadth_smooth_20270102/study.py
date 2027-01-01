from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,tempfile
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_v193_breadth_smooth_20270102';O.mkdir(exist_ok=True)
base=R/'dot_v193_breadth_continuous_20270102'
s=(base/'study.py').read_text(encoding='utf-8-sig').split("M=load('original',O).market;")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_v193_breadth_smooth_20270102'")
exec(compile(s,'isolated_base_setup','exec'),globals())
UP=dict(zip(B.day,B.up5));profile='unit_linear'
# No optimization or learned thresholds. First ties the risk factor to fraction rising,
# second uses fixed broad-to-neutral ramp with a half-risk floor.
def factor(day):
 u=UP[day]
 return 1-.5*u if profile=='unit_linear' else .5+.5*np.clip((.5-u)/.3,0,1)
M=load('original',O).market;records=[]
for capital,profile in [(50000,'unit_linear'),(30000,'unit_linear'),(20000,'unit_linear'),(50000,'ramp'),(30000,'ramp'),(20000,'ramp')]:
 name=f'{capital}_{profile}';out=O/name;out.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory(dir=out) as tmp:
  p=Path(tmp).resolve();assert p.is_relative_to(out.resolve());frames=simulate(p/'account.db',M,'strict','2021-01-06',capital=capital)
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];oldm=pd.read_csv(base/'50000_base'/'minutes.csv');assert Q.day.tolist()==oldm.day.tolist() and len(Q)==1353
 assert N.day.tolist()==oldm.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
 r=Q.nav.pct_change();r.iloc[0]=Q.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
  v=np.r_[1,np.cumprod(1+r[mask])];z=Q.loc[mask];records.append(dict(capital=capital,policy=profile,mean_factor=np.mean([factor(dd) for dd in UP]),period=per,days=len(z),net=v[-1]-1,annual=v[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),cash=(z.cash/z.nav).mean(),stranded=int(z.stranded.sum()),missing=int(z.missing.sum()),blocked=int(z.blocked.sum()),end_nav=float(z.nav.iloc[-1]),order_count=int(N.loc[mask,'orders'].sum())))
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False);print(name,'final',Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names}
(O/'result.json').write_text(json.dumps(dict(accounts=6,days_per_account=1353,breadth_hash=hashlib.sha256(mapfile.read_bytes()).hexdigest(),sources=hashes,method='fixed continuous slope and ramp, no parameter sweep, native order/selection clocks unchanged'),indent=2));print(pd.DataFrame(records).query("period=='all'").to_string(index=False),flush=True)

