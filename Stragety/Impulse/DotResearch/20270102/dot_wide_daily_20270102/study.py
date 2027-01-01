from pathlib import Path
import sys,json,hashlib,math
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse'); O=R/'dot_wide_daily_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
meta=json.loads((O/'source.json').read_text())
cols=['instrument','date','open','close','preclose','hfq_open','hfq_close','amount','tradestatus','is_st','list_state','raw_valid','adjustment_valid','limit_rule']
# Process annual shards independently to limit peak memory on the user's Windows PC.
chunks={k:[] for k in ['open','close','preclose','hfq_open','hfq_close','amount','ok','known','limit']};dates=[];C=None
for entry in sorted(meta['files'],key=lambda x:x['path']):
 p=O/Path(entry['path']).name;assert p.exists() and p.stat().st_size==entry['size'],p
 assert hashlib.sha256(p.read_bytes()).hexdigest()==entry['lfs']['oid']
 Q=pq.ParquetFile(p).read(columns=cols).to_pandas();Q.date=pd.to_datetime(Q.date);assert not Q.duplicated(['date','instrument']).any()
 Q=Q.sort_values(['date','instrument']);ds=pd.DatetimeIndex(Q.date.unique());cs=sorted(Q.instrument.unique());assert len(cs)==4422
 if C is None:C=cs
 else:assert C==cs
 shape=(len(ds),len(C));assert len(Q)==shape[0]*shape[1];assert Q.instrument.to_numpy().reshape(shape)[0].tolist()==C
 dates.extend(ds)
 for k in ['open','close','preclose','hfq_open','hfq_close','amount']:chunks[k].append(Q[k].to_numpy(dtype=np.float32).reshape(shape))
 rule=Q.limit_rule.astype(str);chunks['ok'].append((Q.raw_valid&Q.adjustment_valid&(Q.tradestatus=='1')&(Q.list_state=='LISTED')&(Q.is_st=='0')).to_numpy().reshape(shape))
 chunks['known'].append((rule.str.startswith('ORDINARY_10')|rule.str.startswith('CHINEXT_20')|rule.str.startswith('STAR_20')).to_numpy().reshape(shape))
 chunks['limit'].append(np.where((rule.str.startswith('CHINEXT_20')|rule.str.startswith('STAR_20')).to_numpy().reshape(shape),.20,.10).astype(np.float32))
 print('loaded shard',p.name,len(Q),flush=True);del Q,rule
d=pd.DatetimeIndex(dates);assert d.is_unique and d.is_monotonic_increasing
rawopen,rawclose,pre,ho,hc,amt,ok,known,limit=[np.concatenate(chunks[k],axis=0) for k in chunks];del chunks
shape=rawopen.shape
# Only when real trades + adjustment labels available. Decision stock eligibility uses known past and current close.
hc=np.where(ok,hc,np.nan);ho=np.where(ok,ho,np.nan);D=pd.DataFrame(hc)
r5=(D/D.shift(5)-1).to_numpy();logret=np.log(D).diff()
vol=logret.rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(np.where(ok,amt,np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy()
eligible=ok&(liq>=1e8)&(rawclose>=3)&(rawclose<=90)&np.isfinite(vol)&(vol>0)&np.isfinite(r5)
# Limit reference uncertified: conservative require known rule and open clearly inside rounded limit.
buy=ok&known&np.isfinite(pre)&(pre>0)&(rawopen<np.round(pre*(1+limit),2)-.005)&np.isfinite(ho)
sell=ok&known&np.isfinite(pre)&(pre>0)&(rawopen>np.round(pre*(1-limit),2)+.005)&np.isfinite(ho)
# Construct exact daily ETF comparison from previously validated raw minute+independent day data.
E0=R/'dot_etf_new_time_20270102'
source=(E0/'study.py').read_text(encoding='utf8').split("common=pd.DatetimeIndex")[0]
# execute in separate environment to avoid overwriting wide input arrays
ns={};exec(compile(source,'verified_etf_day','exec'),ns);etf=ns['F']['510300'].reindex(d);assert etf.adj.notna().all()
er10=etf.adj/etf.adj.shift(10)-1;G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);assert set(G)==set(range(5))
# Precompute prospective exit labels, only used after admission. Not-filled entries earn zero;
# an unexited position is marked on last available adjusted close and explicitly unsettled.
labels={}
for h in [3,12]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(21,len(d)-h-6):
  entry=j+1;v=buy[entry];filled[j]=v;price=ho[entry]
  out=np.full(len(C),np.nan)
  for k in range(entry+h,entry+h+6):
   take=v&np.isnan(out)&sell[k];out[take]=ho[k,take];settled[j,take]=True
  miss=v&~settled[j]
  if miss.any():
   marks=np.full(len(C),np.nan)
   for k in range(entry+h+5,entry-1,-1):
    z=miss&np.isnan(marks)&np.isfinite(hc[k]);marks[z]=hc[k,z]
   out[miss]=marks[miss]
  r=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1
  ret[j,v]=r[v]-.006
 labels[h]=(ret,filled,settled)
raw=[];events=[];states=[]
for g in range(5):
 peer=G!=g;target=~peer;previous=False;locks={('shock',12):-1,('control',12):-1,('shock',3):-1,('control',3):-1}
 for j in range(21,len(d)-18):
  if d[j]<pd.Timestamp('2021-01-01'):continue
  q=eligible[j];p=q&peer;t=q&target;ix=np.flatnonzero(t)
  if p.sum()<300 or len(ix)<20 or not np.isfinite(er10.iloc[j]):continue
  median=float(np.median(r5[j,p]));breadth=float((r5[j,p]<0).mean());et=float(er10.iloc[j]);shock=(breadth>.8 and median<=-.03 and et>=-.04);fresh=shock and not previous;previous=shock
  states.append(dict(group=g,date=str(d[j].date()),j=j,peer=int(p.sum()),target=len(ix),median=median,breadth=breadth,etf10=et,shock=shock,fresh=fresh))
  # control is non-shock among ordinary broad index no acute drop; entry only on fixed calendar clocks.
  control=(not shock and et>=-.04 and j%13==0)
  if not fresh and not control:continue
  st='shock' if fresh else 'control'
  order=sorted(ix,key=lambda k:(-vol[j,k],C[k]));top=np.array(order[:5])
  for h in [12,3]:
   if j<locks[(st,h)]:continue
   locks[(st,h)]=j+h+2
   rt,f,s=labels[h];ee=(etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1)-.002
   for arm,ind in [('high_vol5',top),('equal_proxy',ix)]:
    events.append(dict(group=g,date=str(d[j].date()),j=j,state=st,h=h,arm=arm,n_names=len(ind),filled=int(f[j,ind].sum()),settled=int(s[j,ind].sum()),net=float(rt[j,ind].mean()),etf=ee,alpha=float(rt[j,ind].mean()-ee),codes=' '.join(np.array(C)[ind if arm=='high_vol5' else []])))
A=pd.DataFrame(events);A.to_csv(O/'derived_events.csv',index=False);pd.DataFrame(states).to_csv(O/'derived_states.csv',index=False)
out=[]
for (st,h,arm),W in A.groupby(['state','h','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','alpha']].mean()
   out.append(dict(state=st,h=h,arm=arm,period=per,group=g,n=len(Z),dates=len(Q),net=Q.net.mean(),etf=Q.etf.mean(),alpha=Q.alpha.mean(),trim3=np.sort(Q.alpha)[:-3].mean() if len(Q)>3 else np.nan,filled=int(Z.filled.sum()),settled=int(Z.settled.sum()),seats=int(Z.n_names.sum())))
S=pd.DataFrame(out);S.to_csv(O/'derived_summary.csv',index=False)
print(S.query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print('events',len(A),'states',len(states),'dates',len(d),'stocks',len(C))
(O/'study_result.json').write_text(json.dumps(dict(stocks=len(C),dates=len(d),events=len(A),states=len(states))),encoding='utf8')
