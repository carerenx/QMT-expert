from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_dynamic_industry_breadth_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102';P=R/'dot_dynamic_industry_index_20270102'
s=(R/'dot_actual_daily_state_strategy_20270102/study.py').read_text(encoding='utf8').split('states=[];paths=[];prior={};lock={}')[0].replace("O=R/'dot_actual_daily_state_strategy_20270102'","O=R/'dot_actual_dynamic_industry_breadth_state_20270102'")
exec(compile(s,'verified_full_daily_data','exec'),globals())
protocol=dict(scope='full real point-in-time 2020-26 daily universe 5571 stocks, quarterly historical observed CSRC industry snapshots from prior research ext source 87 files. Map all actual codes, only use after request date; not exact daily industry change, no current-industry backfill. Source update drift recorded. Leave target stock group out of all industry market signals; actual current trade/nonST, prior liquidity/cap. Market state same six peer-breadth as earlier.',strategy='broad/narrow up: five strongest peer industries b20>=60%, one momentum stock per sector. Repair: peer sector prior5 breadth<=20%, current>=50%, pick biggest breadth improvement, one highvol stock/sector. Range only if top-bottom peer sector breadth spread>=40pp: sectors closest to balanced b20=50%, one lowvol stock per sector. Acute/bear cash. Compare same sectors lowvol, peer industry median price momentum/r5 recovery rather than breadth with same number of seats, unconditional same-state lowvol with same seat count and ETF. Missing seats remain cash. Fixed 10/20/40-day two clocks, fresh lock, next actual open, .6/1% costs. No sweep; date-level means & trim best3, cluster uncertainty.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2));meta=json.loads((P/'source_manifest.json').read_text(encoding='utf8'));dates0=meta['dates'];ind=np.zeros((len(d),n),np.int16);aud=[]
for m,dt in enumerate(dates0):
 p=P/'raw'/f'industry_{dt}.csv';e=next(e for e in meta['files'] if e['kind']=='industry' and e['date']==dt);assert hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'];Q0=pd.read_csv(p,dtype=str).fillna('');assert Q0.code.is_unique and (Q0.updateDate<=dt).all();f=Q0.industry.str.extract(r'^([A-Z][0-9]{2})',expand=False);labels={z:(ord(z[0])-64)*100+int(z[1:]) for z in f.dropna().unique()};a0=d.searchsorted(pd.Timestamp(dt),side='right');a1=d.searchsorted(pd.Timestamp(dates0[m+1]),side='right') if m+1<len(dates0) else len(d);mapped=0
 for c,z in zip(Q0.code,f):
  if c in ci and pd.notna(z):ind[a0:a1,ci[c]]=labels[z];mapped+=1
 aud.append(dict(request=dt,rows=len(Q0),mapped=mapped,labels=len(labels),update_min=Q0.updateDate.min(),update_max=Q0.updateDate.max(),start=str(d[a0].date()) if a0<len(d) else '',end=str(d[a1-1].date()) if a1>a0 else ''))
pd.DataFrame(aud).to_csv(O/'industry_source_audit.csv',index=False);cov=pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'),actual_active=good.sum(1),active_classified=(good&(ind>0)).sum(1)));cov['coverage']=cov.active_classified/cov.actual_active;cov.to_csv(O/'industry_coverage.csv',index=False)
paths=[];states=[];prior={};lock={};sector_rows=[]
for j,date in enumerate(d):
 if j<65:continue
 ds=str(date.date());options={}
 for h in [10,20,40]:
  ent=j+1;t=ent+h
  if t>=len(d):continue
  end=min(t+5,len(d)-1);f=buy[ent];sold=np.zeros(n,bool);px=np.full(n,np.nan);sg=seg[ent]
  for k in range(t,end+1):
   vv=f&~sold&buy[k]&(seg[k]==sg);px[vv]=AO[k,vv];sold[vv]=True
  for k in range(end,ent-1,-1):
   vv=f&~sold&np.isnan(px)&np.isfinite(AC[k])&(seg[k]==sg);px[vv]=AC[k,vv]
  rr=np.zeros(n);rr[f]=px[f]/AO[ent,f]-1;assert np.isfinite(rr).all();options[h]=(rr,f,sold,float(E.adj_open.iloc[t]/E.adj_open.iloc[ent]-1),ent,end)
 for g in range(5):
  b5=Q.iloc[j,g];b20=Q20.iloc[j,g]
  if not np.isfinite([b5,b20,prevmin.iloc[j,g],e5.iloc[j],e10.iloc[j],e20.iloc[j]]).all():continue
  sta='acute' if e10.iloc[j]<-.04 and b5<=.2 else 'repair' if prevmin.iloc[j,g]<=.2 and b5>=.5 and e5.iloc[j]>0 else 'narrow' if e20.iloc[j]>0 and b20<=.4 else 'bull' if e20.iloc[j]>0 and b20>=.6 else 'bear' if e20.iloc[j]<0 and b20<=.4 else 'range'
  fresh=g in prior and prior[g]!=sta;prior[g]=sta;states.append(dict(date=ds,group=g,state=sta,b5=b5,b20=b20))
  clocks={}
  for h in options:
   cs=[]
   for off in [0,(h+6)//2]:
    if (j-65-off)%(h+6)==0:cs.append('fixed_'+str(off))
   if fresh and j>=lock.get((g,h),-1):cs.append('fresh');lock[g,h]=j+h+7
   if cs:clocks[h]=cs
  if not clocks:continue
  peer=good[j]&(st[j]==0)&(G!=g)&(ind[j]>0)&np.isfinite(r20[j])&np.isfinite(r5[j])&np.isfinite(r5[j-5])
  target=good[j]&(st[j]==0)&(G==g)&(ind[j]>0)&(close[j]>3)&(close[j]<90)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r5[j])&np.isfinite(r20[j])&(liq[j]>=1e8)&np.isfinite(cap[j])&(cap[j]>0)
  ix=np.flatnonzero(target)
  if len(ix)<100:continue
  metrics=[];target_by={}
  for k in np.unique(ind[j,peer]):
   a=peer&(ind[j]==k);b=np.flatnonzero(target&(ind[j]==k))
   if a.sum()<20 or len(b)<3:continue
   b5s=(r5[j,a]>0).mean();old=(r5[j-5,a]>0).mean();b20s=(r20[j,a]>0).mean();med20=np.median(r20[j,a]);med5=np.median(r5[j,a]);oldmed=np.median(r5[j-5,a]);metrics.append(dict(k=int(k),b5=b5s,b20=b20s,old=old,change=b5s-old,med20=med20,med5=med5,medchange=med5-oldmed,peer=int(a.sum()),target=len(b)));target_by[int(k)]=b
  M=pd.DataFrame(metrics)
  if len(M)<5:continue
  if sta in ['bull','narrow']:
   AA=M[M.b20>=.6].sort_values(['b20','k'],ascending=[False,True]);BB=M[M.med20>0].sort_values(['med20','k'],ascending=[False,True]);score=r20[j]
  elif sta=='repair':
   AA=M[(M.old<=.2)&(M.b5>=.5)].sort_values(['change','k'],ascending=[False,True]);BB=M[(M.med5>0)&(M.medchange>0)].sort_values(['medchange','k'],ascending=[False,True]);score=vol[j]
  elif sta=='range' and M.b20.max()-M.b20.min()>=.4:
   AA=M.assign(dist=abs(M.b20-.5)).sort_values(['dist','k']);BB=M.assign(dist=abs(M.med20)).sort_values(['dist','k']);score=-vol[j]
  else:AA=M.iloc[:0];BB=M.iloc[:0];score=-vol[j]
  ka=AA.k.tolist()[:5];kb=BB.k.tolist()[:len(ka)];seats=min(len(ka),len(kb));ka=ka[:seats];kb=kb[:seats]
  def select(ks,sc):return np.array([min(target_by[k],key=lambda x:(-sc[x],C[x])) for k in ks],dtype=int)
  arms={'industry_breadth':select(ka,score),'industry_price':select(kb,score),'same_sector_lowvol':select(ka,-vol[j])}
  low=[]
  if seats:
   bins=np.array_split(ix[np.argsort(cap[j,ix],kind='stable')],seats)
   low=[min(a,key=lambda k:(vol[j,k],C[k])) for a in bins]
  arms['matched_lowvol']=np.array(low,dtype=int)
  sector_rows.append(dict(date=ds,group=g,state=sta,industry_count=len(M),breadth_sectors=' '.join(str(x) for x in ka),price_sectors=' '.join(str(x) for x in kb),seats=seats,spread=float(M.b20.max()-M.b20.min())))
  for h,cs in clocks.items():
   rr,f,sold,etf,ent,end=options[h]
   for cost,fee in [('normal',.006),('pressure',.010)]:
    values={k:float((rr[a]-fee*f[a]).sum()/5) for k,a in arms.items()};values['same_etf']=(etf-(.002 if cost=='normal' else .004))*seats/5;values['cash']=0.
    for c in cs:paths.append(dict(h=h,clock=c,cost=cost,date=ds,group=g,state=sta,eligible=len(ix),seats=seats,**values,filled=int(f[arms['industry_breadth']].sum()),settled=int(sold[arms['industry_breadth']].sum())))
 if j%200==0:print('dynamic actual industries',j,len(paths),flush=True)
P0=pd.DataFrame(paths);P0.to_csv(O/'paths_aggregate.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);pd.DataFrame(sector_rows).to_csv(O/'sector_selection.csv',index=False);out=[];boots=[];pol=['industry_breadth','industry_price','same_sector_lowvol','matched_lowvol','same_etf','cash']
for (h,c,cost),X in P0.groupby(['h','clock','cost']):
 for pe,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
  for sta,Z in [('all',Y)]+list(Y.groupby('state')):
   if Z.empty:continue
   Q0=Z.groupby('date')[pol+['seats']].mean();n0=len(Q0)
   for nm in pol:
    x=Q0[nm];a=x-Q0.industry_price;b=x-Q0.same_etf;out.append(dict(h=h,clock=c,cost=cost,period=pe,state=sta,arm=nm,dates=n0,mean=x.mean(),alpha_price=a.mean(),alpha_etf=b.mean(),trim3=np.sort(a)[:-3].mean() if n0>3 else np.nan,mean_seats=Q0.seats.mean()))
   if sta=='all' and n0>=8:
    z=(Q0.industry_breadth-Q0.industry_price).to_numpy();rng=np.random.default_rng(20270102)
    for b in [3,5]:
     ii=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=z[ii].mean(1);boots.append(dict(h=h,clock=c,cost=cost,period=pe,dates=n0,block=b,delta=z.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P0),states=len(states),dates=P0.date.nunique(),mean_classified_coverage=float(cov.coverage.mean()),source_sha=hashlib.sha256((P/'source_manifest.json').read_bytes()).hexdigest()),indent=2));print(S[(S.period=='all')&(S.state=='all')&(S.cost=='pressure')&S.arm.isin(['industry_breadth','industry_price','same_sector_lowvol','same_etf'])].round(5).to_string(index=False),flush=True)

