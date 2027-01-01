from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pulse_capital_robustness_20270102';O.mkdir(exist_ok=True);U=R/'dot_pulse_capital_replay_20270102'
ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns)
F=ns['F']['510300'];S={k:pd.read_csv(U/str(k)/'daily.csv',parse_dates=['day']).set_index('day') for k in [20000,30000,50000]};d=S[50000].index;assert all(v.index.equals(d) for v in S.values());assert len(d)==1353
X=pd.DataFrame({str(k):v.nav.div(v.nav.shift(fill_value=k))-1 for k,v in S.items()},index=d);X['ETF']=F.adj.reindex(d).pct_change(fill_method=None);first=F.index.get_loc(d[0]);X.loc[d[0],'ETF']=F.adj.iloc[first]/F.adj.iloc[first-1]-1;assert X.notna().all().all();logs=np.log1p(X);rows=[];roll=[];year=[];trim=[];bootstrap=[];pair=[]
for c in X:
 r=X[c].to_numpy();lr=logs[c].to_numpy();nav=np.r_[1,np.cumprod(1+r)];rows.append(dict(policy=c,days=len(d),annual=nav[-1]**(252/len(d))-1,dd=(nav/np.maximum.accumulate(nav)-1).min(),vol=np.std(r)*np.sqrt(252),positive_days=int((r>0).sum()),worst_day=r.min()))
 for yy,W in X.groupby(d.year):
  z=W[c].to_numpy();v=np.r_[1,np.cumprod(1+z)];year.append(dict(policy=c,year=int(yy),days=len(z),net=v[-1]-1,dd=(v/np.maximum.accumulate(v)-1).min()))
 for h in [126,252,504]:
  z=logs[c].rolling(h).sum().dropna();v=np.exp(z)-1;roll.append(dict(policy=c,h=h,windows=len(v),mean=v.mean(),median=v.median(),minimum=v.min(),q05=v.quantile(.05),q25=v.quantile(.25),negative=int((v<0).sum()),worst_end=str(v.idxmin().date())))
 # Replace best months (not delete time) with cash returns, same horizon. Separate original event-cluster concentration.
 mo=pd.Series(lr,index=d).groupby(d.to_period('M')).sum();episode=np.repeat(-1,len(d))
 if c!='ETF':
  z=S[int(c)].targets.to_numpy()>0;eid=0;on=False
  for i,a in enumerate(z):
   if a and not on:eid+=1;on=True
   elif not a and on:on=False
   if a or i>0 and z[i-1]:episode[i]=eid # include first exit session
  for k in [1,3,5]:
   ids=pd.Series(lr[episode>=0]).groupby(episode[episode>=0]).sum().nlargest(k).index.to_numpy();m=np.isin(episode,ids);z0=np.where(m,0,lr);trim.append(dict(policy=c,scope='event',k=k,excluded_days=int(m.sum()),removed_log=lr[m].sum(),annual=np.exp(z0.sum()*252/len(d))-1,dd=(np.exp(np.r_[0,np.cumsum(z0)])/np.maximum.accumulate(np.exp(np.r_[0,np.cumsum(z0)]))-1).min()))
 for k in [1,3,5]:
  m=d.to_period('M').isin(mo.nlargest(k).index);z0=np.where(m,0,lr);v=np.exp(np.r_[0,np.cumsum(z0)]);trim.append(dict(policy=c,scope='month',k=k,excluded_days=int(m.sum()),removed_log=lr[m].sum(),annual=v[-1]**(252/len(d))-1,dd=(v/np.maximum.accumulate(v)-1).min()))
# Same bootstrap block index for all capital accounts and ETF; paired distribution, not independent sample.
rng=np.random.default_rng(20270102)
for h in [252,1353]:
 for block in [20,60]:
  n=5000;starts=rng.integers(0,len(d),size=(n,int(np.ceil(h/block))));indices=(starts[:,:,None]+np.arange(block)[None,None,:])%len(d);indices=indices.reshape(n,-1)[:,:h];ann={}
  for c in X:
   paths=np.exp(np.cumsum(logs[c].to_numpy()[indices],axis=1));paths=np.column_stack([np.ones(n),paths]);re=paths[:,-1]**(252/h)-1;dd=(paths/np.maximum.accumulate(paths,axis=1)-1).min(axis=1);ann[c]=re
   bootstrap.append(dict(policy=c,h=h,block=block,n=n,annual_p025=np.quantile(re,.025),annual_median=np.median(re),annual_p975=np.quantile(re,.975),negative=(re<0).mean(),dd_p05=np.quantile(dd,.05),dd_median=np.median(dd)))
  for c in ['20000','30000','50000']:
   for ref in ['50000','ETF']:
    if c==ref:continue
    x=ann[c]-ann[ref];pair.append(dict(policy=c,ref=ref,h=h,block=block,mean=x.mean(),p025=np.quantile(x,.025),median=np.median(x),p975=np.quantile(x,.975),positive=(x>0).mean()))
for name,x in [('summary',rows),('rolling',roll),('yearly',year),('trim',trim),('bootstrap',bootstrap),('paired_bootstrap',pair)]:pd.DataFrame(x).to_csv(O/(name+'.csv'),index=False)
(O/'result.json').write_text(json.dumps(dict(days=len(d),seed=20270102,simulations=5000,blocks=[20,60],horizons=[252,1353],source_hashes={str(k):hashlib.sha256((U/str(k)/'daily.csv').read_bytes()).hexdigest() for k in S},caveat='observed historical path re-sampling; not risk guarantee and not a forward simulation'),indent=2))
print(pd.DataFrame(rows).to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(pd.DataFrame(roll).query("h==252").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(pd.DataFrame(trim).query("policy=='50000'").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(pd.DataFrame(bootstrap).query("h==252 and block==60").to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

