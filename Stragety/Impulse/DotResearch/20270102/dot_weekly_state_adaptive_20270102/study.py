from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_weekly_state_adaptive_20270102';O.mkdir(exist_ok=True)
src=R/'dot_weekly_state_transition_20270102';P=pd.read_csv(src/'paths.csv');A=np.load(R/'dot_all_monthly_universe_20270102/raw_daily.npz');cal=pd.DatetimeIndex(pd.to_datetime(A['dates']))
keys=['h','clock','w','date','entry','exit','group','state','transition'];M=P.pivot(index=keys,columns='policy',values='net').reset_index();M=M.merge(P.groupby(keys).etf.first().reset_index(),validate='one_to_one');M['cash']=0.;M['available']=pd.to_datetime(M['exit']).map(lambda v:cal[min(cal.get_loc(v)+5,len(cal)-1)]);M['signal']=pd.to_datetime(M.date)
arms=['highvol','lowvol','reversal5','momentum20','lowturn','etf','cash'];strategies=['cash','etf','nonbear_lowvol','state_learn','transition_learn','state_excess','transition_excess']
protocol=dict(trials='fixed prequential rule, no parameter grid',train='past signals only, all potentially delayed exits known before decision; date-level averages; use last 156 weeks',min_dates=20,min_subsample=8,shrink_equivalent_dates=20,rule='lower of both chronological half means >0 and full mean minus 1.28 block-SE >0, shrink mean by n/(n+20), compare absolute or excess vs ETF; use cash fallback absolute, ETF fallback excess. No same-day information.',test='2022+ annual year holdings proxies, report full and conservative nonoverlap sequence; equal groups',arms=arms,source_sha=hashlib.sha256((src/'paths.csv').read_bytes()).hexdigest())
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
def se(z,h):
 z=np.asarray(z);n=len(z);u=z-z.mean();L=max(1,h//5);v=np.dot(u,u)/n
 for l in range(1,min(L,n-1)+1):v+=2*(1-l/(L+1))*np.dot(u[l:],u[:-l])/n
 return np.sqrt(max(v,0)/n)
def pick(H,label,value,relative,h):
 T=H[H[label]==value].groupby('date')[arms].mean().sort_index()
 n=len(T)
 if n<20:return ('etf' if relative else 'cash',n,0.)
 base=T.etf if relative else 0.
 V=T.sub(base,axis=0) if relative else T
 out=[]
 for a in arms:
  z=V[a].to_numpy();half=n//2
  m=z.mean();s=se(z,h);rob=min(z[:half].mean(),z[half:].mean(),m-1.28*s)
  if rob>0:out.append((m*n/(n+20),a))
 if not out:return ('etf' if relative else 'cash',n,0.)
 score,arm=max(out);return arm,n,score
out=[]
for (h,clock),D in M.groupby(['h','clock']):
 D=D.sort_values(['date','group']);nextdate=None
 for date,Q in D.groupby('date',sort=True):
  now=pd.Timestamp(date)
  if now.year<2022:continue
  H=D[(D.available<now)&(D.signal>=now-pd.Timedelta(weeks=156))]
  # Same actual clock history for this portfolio; group returns pooled by date/state, never group treated as new sample.
  for z in Q.to_dict('records'):
   choices={'cash':('cash',0,0.),'etf':('etf',0,0.),'nonbear_lowvol':('cash' if z['state']=='bear' else 'lowvol',0,0.)}
   for k,label,relative in [('state_learn','state',False),('transition_learn','transition',False),('state_excess','state',True),('transition_excess','transition',True)]:
    choices[k]=pick(H,label,z[label],relative,h)
   for k,(a,n,score) in choices.items():out.append(dict(h=h,clock=clock,date=date,entry=z['entry'],available=str(z['available'].date()),group=z['group'],state=z['state'],transition=z['transition'],strategy=k,arm=a,n=n,score=score,net=z[a],etf=z['etf']))
F=pd.DataFrame(out);F.to_csv(O/'choices_aggregate.csv',index=False);Q=F.groupby(['h','clock','date','entry','available','strategy']).agg(net=('net','mean'),active=('arm',lambda x:(x!='cash').mean())).reset_index();rows=[]
for (h,c),D in Q.groupby(['h','clock']):
 dates=D[['date','entry','available']].drop_duplicates().sort_values('date');selected=[];last=''
 for z in dates.itertuples():
  if z.entry>last:selected.append(z.date);last=z.available
 for mode,Y in [('all_proxy',D),('strict_nonoverlap',D[D.date.isin(selected)])]:
  V=Y.pivot(index='date',columns='strategy',values='net');act=Y.pivot(index='date',columns='strategy',values='active')
  for per,Z in [('all',V),('2022-23',V[V.index<'2024-01-01']),('2024-26',V[V.index>='2024-01-01'])]+[(str(y),V[V.index.str.startswith(str(y))]) for y in range(2022,2027)]:
   if Z.empty:continue
   for k in strategies:
    z=Z[k].to_numpy();delta=(Z[k]-Z.etf).to_numpy();curve=np.r_[1.,np.cumprod(1+z)];rows.append(dict(h=h,clock=c,mode=mode,period=per,strategy=k,dates=len(z),active=act.loc[Z.index,k].mean(),net=z.mean(),net_compound=curve[-1]-1,dd=(curve/np.maximum.accumulate(curve)-1).min(),delta_etf=delta.mean(),delta_trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,net_trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan))
S=pd.DataFrame(rows);S.to_csv(O/'summary.csv',index=False);F.groupby(['h','clock','strategy','arm']).size().rename('choices').reset_index().to_csv(O/'arm_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(rows=len(F),dates=F.date.nunique(),strategy_count=len(strategies),method=protocol['test']),indent=2))
print(S[(S.period=='all')&(S.mode=='strict_nonoverlap')][['h','clock','strategy','dates','active','net','net_compound','delta_etf','delta_trim3']].round(4).to_string(index=False),flush=True)

