from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse')
O=R/'dot_v193_breadth_continuous_20270102';B=pd.read_csv(R/'dot_v193_breadth_extra_20270102'/'v193_breadth_map.csv');broad=dict(zip(B.day,B.broad))
P=[];A=[];E=[]
for capital,pol in [(50000,'base'),(50000,'broad_only'),(50000,'half_narrow'),(50000,'uniform_75'),(30000,'base'),(30000,'broad_only'),(30000,'half_narrow')]:
 a=O/f'{capital}_{pol}' if pol!='base' or capital==50000 else R/'dot_pulse_capital_replay_20270102'/str(capital)
 if not (a/'daily.csv').exists():continue
 D=pd.read_csv(a/'daily.csv');M=pd.read_csv(a/'minutes.csv');assert D.day.tolist()==M.day.tolist();D['r']=D.nav.pct_change();D.loc[0,'r']=D.nav.iloc[0]/capital-1
 mode=M['mode'].to_numpy();fresh=np.r_[True, (mode[1:]!=mode[:-1])]|(M.left==11)|(M.left==2)&(M['mode']=='jump')
 episode=np.cumsum(fresh);D['mode']=mode;D['episode']=episode;D['policy']=pol;D['capital']=capital;D['year']=D.day.str[:4]
 for y,W in D.groupby('year'):
  v=np.r_[1,np.cumprod(1+W.r)];A.append(dict(capital=capital,policy=pol,year=y,days=len(W),net=v[-1]-1,dd=(v/np.maximum.accumulate(v)-1).min(),fees=M.loc[W.index,'fees'].sum(),actual_invested=(1-W.cash/W.nav-W.due/W.nav).mean(),missing=W.missing.sum(),blocked=W.blocked.sum()))
 for k,W in D.groupby('episode'):
  m=W['mode'].iloc[0];dt=W.day.iloc[0];v=np.r_[1,np.cumprod(1+W.r)];E.append(dict(capital=capital,policy=pol,day=dt,mode=m,broad=broad.get(dt,None),days=len(W),net=v[-1]-1,dd=(v/np.maximum.accumulate(v)-1).min(),invested=(1-W.cash/W.nav-W.due/W.nav).mean(),missing=W.missing.sum(),blocked=W.blocked.sum()))
 P.append(D[['capital','policy','day','r','mode','episode']])
pd.DataFrame(A).to_csv(O/'yearly.csv',index=False);p=pd.concat(P);e=pd.DataFrame(E);e.to_csv(O/'episode_aggregate.csv',index=False)
L=[]
for cap,W in p.groupby('capital'):
 d=W.pivot(index='day',columns='policy',values='r');rng=np.random.default_rng(20270102)
 for pol in d.columns:
  if pol=='base':continue
  delta=np.log1p(d[pol].to_numpy())-np.log1p(d.base.to_numpy()); n=len(delta)
  for block in [20,60]:
   starts=rng.integers(0,n,size=(5000,int(np.ceil(n/block))));ix=(starts[:,:,None]+np.arange(block))%n;ix=ix.reshape(5000,-1)[:,:n];x=delta[ix].mean(axis=1)*252
   L.append(dict(capital=cap,policy=pol,block=block,p2_5=np.expm1(np.quantile(x,.025)),median=np.expm1(np.quantile(x,.5)),p97_5=np.expm1(np.quantile(x,.975)),positive=(x>0).mean()))
pd.DataFrame(L).to_csv(O/'paired_bootstrap.csv',index=False)
print(pd.DataFrame(A).to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(pd.DataFrame(L).to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(e.groupby(['capital','policy','mode','broad'],dropna=False).agg(episodes=('net','size'),mean_net=('net','mean'),invested=('invested','mean'),blocked=('blocked','sum')).to_string(float_format=lambda x:f'{x:.4f}'))

