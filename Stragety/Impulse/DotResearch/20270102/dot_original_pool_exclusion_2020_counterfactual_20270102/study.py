from pathlib import Path
import pandas as pd,numpy as np,json,re,hashlib,sys,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_original_pool_exclusion_2020_counterfactual_20270102';O.mkdir(exist_ok=True)
P=R/'dot_original_pool_historical_provenance_20270102';W=pd.read_csv(P/'excluded_rank_screen.csv',dtype={'excluded_code':str});U=pd.read_csv(R/'dot_original_pool_exclusion_2020_source_20270102/summary.csv',dtype={'code':str});U=U[U.signal_eligible&U.strict_scheduled];Q=W.merge(U[['date','mode','code']].rename(columns={'code':'excluded_code'}),on=['date','mode','excluded_code'],validate='one_to_one')
B=pd.read_csv(R/'dot_2020_original_true_5m_pulse_calibration_20270102/summary.csv');target=B.query("capital==50000 and scenario=='joint'")[['date','mode','picks']]
Q=Q.merge(target,on=['date','mode'],validate='many_to_one');assert Q.date.nunique()==2
pr=dict(scope='Read-only sensitivity of original 108 hard-coded list reduced retrospectively to 105. Use all 11 old true5m reset dates where an excluded stock passes independently audited signal/prior ranking proxy above original fifth (study348), original frozen target and ranking monotone. Add validated excluded names only, rank same prior20 actual reference scores and preserve five. Use actual historical native minute aggregation for accepted stocks and independent BaoStock true5m for excluded 2020 stocks; Feb7 original prior rank proxy nonmonotone, label explicitly; no fabrication. Baseline same original 3/5w normal/joint executor with same dates and actual corporate proofs; preserve original outcomes exactly to verify. Excluded corporate event missing proof blocks. This is sensitivity to possible hindsight selection, not a forward strategy or proof of selection bias direction. No optimization, no live.')
(O/'preregister.json').write_text(json.dumps(pr,indent=2))
sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
cal=pd.read_csv(R/'v64/data/calendar.csv').date.tolist();globaldi={d:j for j,d in enumerate(cal)};A=np.load(R/'dot_full_daily_actual_market_20270102/official_daily_safe.npz');ad={d:j for j,d in enumerate(A['dates'])};ai={c:k for k,c in enumerate(A['codes'])}
fields={n:A[n] for n in ['open','high','low','close','preclose','volume','amount','trade','st']}
def sym(c):return ('sh.' if c.startswith('6') else 'sz.')+c
plans=[]
for (d,m),G in Q.groupby(['date','mode']):
 old=G.picks.iloc[0].split();others=G.excluded_code.tolist();J=ad[d];cs=old+others
 idx=[ai[sym(c)] for c in cs];q=fields['close'][J-20:J,idx];ref0=fields['preclose'][J-20:J,idx];rr=np.log(q.astype(float)/ref0.astype(float));score=np.std(rr,axis=0,ddof=1) if m=='dip' else rr[:10].sum(0);orig_monotone=bool(np.all(np.diff(score[:5])<=1e-8));assert orig_monotone or d=='2020-02-07'
 order=sorted(range(len(cs)),key=lambda k:(-score[k],cs[k]));new=[cs[k] for k in order[:5]];assert set(new)!=set(old)
 plans.append(dict(date=d,mode=m,base=' '.join(old),restored=' '.join(new),excluded_added=' '.join(c for c in new if c in others),original_order_proxy_monotone=orig_monotone))
P0=pd.DataFrame(plans);P0.to_csv(O/'plans.csv',index=False)
ns={};src=R/'dot_etf_new_time_20270102/study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'verified_etf','exec'),ns)
F0=ns['F']['510300'];grid=np.r_[575:691:5,785:901:5];wanted=set()
for z in P0.itertuples():
 j=globaldi[z.date];hold=12 if z.mode=='dip' else 3;wanted.update(cal[j:j+hold+6])
codes=sorted(set(' '.join(P0.base.tolist()+P0.restored.tolist()).split()));raw={};manifest=[]
for c in ['510300']+codes:
 p=R/'dot_etf_expansion_20270102/510300.parquet' if c=='510300' else R/'v64/data'/(c+'.pq') if (R/'v64/data'/(c+'.pq')).exists() else R/'v64/raw'/(c+'.pq')
 T=pq.ParquetFile(p).read(columns=['timestamp','open','high','low','close','volume','turnover']).to_pandas();T['date']=T.timestamp.dt.strftime('%Y-%m-%d');T=T[T.date.isin(wanted)].copy();T['time']=T.timestamp.dt.strftime('%H:%M');raw[c]=T
 manifest.append(dict(code=c,source=p.name,bytes=p.stat().st_size,sha=hashlib.file_digest(p.open('rb'),'sha256').hexdigest(),window_rows=len(T)))
(O/'source_manifest.json').write_text(json.dumps(manifest,indent=2))
# Same action policy and run function as original old true5m source, without computing continuous whole market.
H=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str,'date':str,'payment':str});actions={(z.code,z.date):z for z in H.itertuples()}
listing={('002084','2020-06-05'):(1,'2020-06-05'),('600570','2022-08-18'):(3,'2022-08-19'),('002881','2022-06-10'):(3,'2022-06-10'),('002030','2021-05-19'):(6,'2021-05-19'),('000625','2021-07-01'):(4,'2021-07-01')}
oldsrc=(R/'dot_native_old_true_5m_calibration_20270102/study.py').read_text(encoding='utf8');a=oldsrc.index("p=R/'dot_native_late_true_5m_rounds_20270102/study.py'");b=oldsrc.index('for e in P0.itertuples():',a)
orders=[];daily=[];issues=[];checks=[];results=[];qa=[];exec(compile(oldsrc[a:b],'frozen_original_old_execution','exec'),globals());from types import SimpleNamespace
expected=[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 09:30','2020-01-01 11:30',freq='min')]+[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 13:01','2020-01-01 15:00',freq='min')]
for ev in P0.itertuples():
 j0=globaldi[ev.date];hold=12 if ev.mode=='dip' else 3;days=cal[j0:j0+hold+6];di={d:j for j,d in enumerate(days)};C=['510300']+sorted(set((ev.base+' '+ev.restored).split()));ci={c:k for k,c in enumerate(C)};n=len(days)
 bars=np.full((n,48,len(C),6),np.nan,np.float32);price=np.full((n,len(C)),np.nan);ref=price.copy();qual=np.zeros((n,len(C)),bool);obs=qual.copy();active=qual.copy();st=qual.copy()
 J=np.array([ad[d] for d in days]);F=F0.reindex(pd.to_datetime(days));E=F.adj.to_numpy();price[:,0]=F.close;ref[:,0]=F.close/(F.adj/F.adj.shift(1));ref[0,0]=float(F0.close.loc[pd.Timestamp(days[0])]/(F0.adj.loc[pd.Timestamp(days[0])]/F0.adj.shift(1).loc[pd.Timestamp(days[0])]))
 active[:,0]=True
 for k,c in enumerate(C):
  if c!='510300':
   z=ai[sym(c)];price[:,k]=fields['close'][J,z];ref[:,k]=fields['preclose'][J,z];active[:,k]=fields['trade'][J,z]==1;st[:,k]=fields['st'][J,z]==1;v=fields['volume'][J,z];amt=fields['amount'][J,z]
  else:v=F.volume.to_numpy();amt=F.amount.to_numpy()
  for i,d in enumerate(days):
   if c=='000977':
    f=R/'dot_original_pool_exclusion_2020_source_20270102'/'raw'/('sz.000977_'+ev.date+'.csv')
    u=pd.read_csv(f,dtype={'time':str});u=u[u.date==d]
    if len(u)!=48 or not np.array_equal(u.time.str[8:10].astype(int)*60+u.time.str[10:12].astype(int),grid):
     qa.append(dict(event=ev.date,code=c,date=d,quality=False,reason='missing actual 5m grid'));continue
    z=u[['open','high','low','close','volume','amount']].to_numpy(float);z[:,:4]=z[:,:4].round(2)
   else:
    T=raw[c][raw[c].date==d].sort_values('timestamp')
    if len(T)!=241 or T.time.tolist()!=expected:
     qa.append(dict(event=ev.date,code=c,date=d,quality=False,reason='missing 241 grid'));continue
    m=T.timestamp.dt.hour*60+T.timestamp.dt.minute;T=T.copy();T['tick']=np.where(m<=690,np.maximum(575,570+((m-570+4)//5)*5),780+((m-780+4)//5)*5);Q=T.groupby('tick',sort=True).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),amount=('turnover','sum')).reset_index();assert Q.tick.tolist()==grid.tolist()
    z=Q[['open','high','low','close','volume','amount']].to_numpy(float);z[:,:4]=z[:,:4].round(3 if c=='510300' else 2)
   bars[i,:,k]=z;obs[i,k]=True
   ce=abs(z[-1,3]-price[i,k]);ve=abs(z[:,4].sum()/max(v[i],1)-1);ae=abs(z[:,5].sum()/max(amt[i],1)-1);ok=active[i,k] and ce<(.0011 if c=='510300' else .0051) and ve<=.01 and ae<=.01
   if c in ['000977','600745','600837']:
    zz=ai[sym(c)];actual=np.array([z[0,0],z[:,1].max(),z[:,2].min(),z[-1,3]]);official=np.array([fields[f][J[i],zz] for f in ['open','high','low','close']]);ok=ok and np.max(abs(actual-official))<=.0051
   qual[i,k]=ok;qa.append(dict(event=ev.date,code=c,date=d,quality=bool(ok),reason='verified' if ok else 'daily disagreement',close_error=ce,volume_error=ve,amount_error=ae))
 for label,picks in [('original',ev.base),('restored',ev.restored)]:
  zz=SimpleNamespace(date=ev.date,mode=ev.mode,picks=picks)
  for cap in [30000,50000]:
   for sc in ['normal','joint']:
    before=len(orders);d0=len(daily);c0=len(checks);v=run(zz,cap,sc);v['arm']=label;results.append(v)
    for x in orders[before:]:x['arm']=label
    for x in daily[d0:]:x['arm']=label
    for x in checks[c0:]:x['arm']=label
 print(ev.date,'completed',flush=True)
for n,x in [('results',results),('orders',orders),('daily',daily),('issues',issues),('ledger_checks',checks),('source_quality',qa)]:pd.DataFrame(x).to_csv(O/(n+'.csv'),index=False)
V=pd.DataFrame(results);Z=V[V.arm=='original'].merge(B,on=['date','capital','scenario','mode'],suffixes=('_new','_old'),validate='one_to_one');assert len(Z)==8
r=dict(paths=len(V),settled=int(V.settled.sum()),fully_marked=int(V.all_held_5m_marked.sum()),orders=len(orders),base_paths=len(Z),base_max_ret_error=float((Z.ret_new-Z.ret_old).abs().max()),base_max_dd_error=float((Z.marked_dd_new-Z.marked_dd_old).abs().max()),base_seats_equal=int((Z.firstseats_new==Z.firstseats_old).sum()))
print(r);(O/'result.json').write_text(json.dumps(r,indent=2))
P=V[V.arm=='restored'].merge(V[V.arm=='original'],on=['date','mode','capital','scenario'],suffixes=('_new','_base'),validate='one_to_one');P['delta']=P.ret_new-P.ret_base;P['risk_delta']=P.marked_dd_new-P.marked_dd_base;P.to_csv(O/'paired.csv',index=False);print(P.query("capital==50000 and scenario=='joint'")[['date','mode','picks_new','picks_base','ret_new','ret_base','delta','settled_new','all_held_5m_marked_new']].round(6).to_string(index=False))
