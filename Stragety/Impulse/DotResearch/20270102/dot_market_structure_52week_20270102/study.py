from pathlib import Path
import pandas as pd,numpy as np,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_market_structure_52week_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(U/'raw_daily.npz');B=np.load(U/'monthly.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};fixed=A['fixed'];d=pd.DatetimeIndex(pd.to_datetime(A['dates']));md=pd.DatetimeIndex(pd.to_datetime(B['dates']));mi=d.get_indexer(md);n=len(C);valid=A['valid'];raw=A['close'];op=A['open'];AC=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];Q=pd.DataFrame(np.where(valid,AC,np.nan));r20=Q.pct_change(20,fill_method=None).to_numpy();vol=np.log(Q).diff().rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(np.where(valid,A['amount'],np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy();hi=Q.rolling(252,min_periods=220).max().shift(1).to_numpy();lo=Q.rolling(252,min_periods=220).min().shift(1).to_numpy();near_low=(AC<=lo*1.05)&np.isfinite(lo)&(lo>0);near_high=(AC>=hi*.95)&np.isfinite(hi)&(hi>0)
segstart=np.concatenate([np.full((252,n),-999,dtype=np.int16),seg[:-252]]);elig_range=valid&np.isfinite(hi)&np.isfinite(lo)&(hi>0)&(lo>0)&(seg==segstart)
G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);buy=valid&(ref>0)&np.isfinite(ref)&(abs(op/ref-1)<.047)&np.isfinite(AO);sell=buy.copy()
# Same actual historical monthly source statuses, point-in-time as of decision.
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(cm)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])]
GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);T=np.full((len(md),n),np.nan)
for c,W in GB.groupby('instrument'):
 ix=pd.DatetimeIndex(W.date+pd.Timedelta(days=120)).searchsorted(md,side='right')-1;q=ix>=0;T[q,cm[c]]=W.total.to_numpy()[ix[q]]
cap=raw[mi]*T;ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);etf=ns['F']['510300'].reindex(d);er20=etf.adj.pct_change(20)
states=[];look={}
for k,j in enumerate(mi):
 for g in range(5):
  p=B['price_match'][k]&(B['st'][k]==0)&elig_range[j]&(G!=g);p0=p&fixed
  if p.sum()<300 or p0.sum()<300:continue
  low=float(near_low[j,p].mean());high=float(near_high[j,p].mean());b=(r20[j,p]>0).mean();e=er20.iloc[j];s0='bull' if e>0 and b>=.6 else 'bear' if e<0 and b<=.4 else 'mixed'
  prev=look.get((g,k-1));event='repair' if prev is not None and prev['low']>=.25 and prev['low']-low>=.10 else 'deep_low' if e<0 and low>=.25 else 'broad_high' if e>0 and high>=.25 else 'ordinary'
  z=dict(g=g,k=k,j=j,date=str(md[k].date()),low=low,high=high,fixed_low=float(near_low[j,p0].mean()),fixed_high=float(near_high[j,p0].mean()),state=s0,structure=event,peer=int(p.sum()));look[g,k]=z;states.append(z)
F=pd.DataFrame(states);F.to_csv(O/'states.csv',index=False);out=[]
for h in [20,40]:
 for (g,k),z in look.items():
  j=z['j'];e=j+1;t=e+h;end=min(len(d)-1,t+5)
  if t>=len(d):continue
  clock=k%2 if h==40 else 0;fill=buy[e];settle=np.zeros(n,bool);outp=np.full(n,np.nan);seg0=seg[e]
  for t0 in range(t,end+1):
   q=fill&~settle&sell[t0]&(seg[t0]==seg0);outp[q]=AO[t0,q];settle[q]=True
  for t0 in range(end,e-1,-1):
   q=fill&~settle&np.isnan(outp)&np.isfinite(AC[t0])&(seg[t0]==seg0);outp[q]=AC[t0,q]
  ret=np.zeros(n);ret[fill]=outp[fill]/AO[e,fill]-1-.006
  ix=np.flatnonzero(B['price_match'][k]&(B['st'][k]==0)&elig_range[j]&(G==g)&np.isfinite(r20[j])&np.isfinite(vol[j])&(vol[j]>0)&(liq[j]>=1e8)&(raw[j]>=3)&(raw[j]<=90)&np.isfinite(cap[k])&(cap[k]>0))
  if len(ix)<100:continue
  oc=np.array(sorted(ix,key=lambda k0:(cap[k,k0],C[k0])));bins=np.array_split(oc,10);pick=lambda v,sg:np.array([sorted(a,key=lambda k0:(sg*v[k0],C[k0]))[0] for a in bins])
  arms=dict(highvol=pick(vol[j],-1),lowvol=pick(vol[j],1),near_low=pick(AC[j]/lo[j],1),near_high=pick(AC[j]/hi[j],-1),whole=ix);ef=float(etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002)
  for pol,a in arms.items():out.append(dict(h=h,clock=clock,group=g,date=z['date'],state=z['state'],structure=z['structure'],policy=pol,net=float(ret[a].mean()),etf=ef,filled=int(fill[a].sum()),settled=int(settle[a].sum()),seats=len(a)))
P=pd.DataFrame(out);P.to_csv(O/'paths.csv',index=False);S=[]
for (h,c,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06']),('all',W)]:
  for scope,X in [('all',V)]+list(V.groupby('structure')):
   if X.empty:continue
   q=X.groupby('date')[['net','etf']].mean();a=q.net-q.etf;S.append(dict(h=h,clock=c,policy=policy,period=per,scope=scope,dates=len(q),net=q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(q)>3 else np.nan,net_trim3=np.sort(q.net)[:-3].mean() if len(q)>3 else np.nan))
S=pd.DataFrame(S);S.to_csv(O/'summary.csv',index=False)
M0=P.pivot(index=['h','clock','group','date','state','structure'],columns='policy',values='net').reset_index();L=P.groupby(['h','clock','group','date','state','structure']).etf.first().reset_index();M0=M0.merge(L,validate='one_to_one');pols={'market_etf':M0.etf,'market_lowvol':M0.lowvol,'nonbear_lowvol':M0.lowvol.where(M0.state!='bear',0),'structure_highvol':M0.highvol.where(M0.structure.isin(['deep_low','repair']),0),'structure_etf':M0.etf.where(M0.structure.isin(['deep_low','repair']),0),'mixed_structure':np.where(M0.structure.isin(['deep_low','repair']),M0.highvol,np.where(M0.structure=='broad_high',M0.near_high,0))}
for k,v in pols.items():M0[k]=v
out=[]
for (h,c),W in M0.groupby(['h','clock']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  D=V.groupby('date')[list(pols)].mean()
  for k in pols:
   delta=D[k]-D.market_etf;out.append(dict(h=h,clock=c,period=per,policy=k,dates=len(D),net=D[k].mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,net_trim3=np.sort(D[k])[:-3].mean() if len(delta)>3 else np.nan))
pd.DataFrame(out).to_csv(O/'policy_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(states=len(F),paths=len(P),dates=int(P.date.nunique()),structure_counts=F.structure.value_counts().to_dict()),indent=2));print(pd.DataFrame(out).query("period=='all'").to_string(index=False,float_format=lambda x:f'{x:.4f}'));print(S.query("period=='all' and scope in ['deep_low','repair','broad_high'] and h==40")[['clock','policy','scope','dates','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

