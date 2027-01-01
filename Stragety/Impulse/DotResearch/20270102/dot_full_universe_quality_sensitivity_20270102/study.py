from pathlib import Path
import pandas as pd,numpy as np,json,sys,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_full_universe_quality_sensitivity_20270102';O.mkdir(exist_ok=True);U=R/'dot_all_monthly_universe_20270102';sys.path.insert(0,str(R/'lib'));import pyarrow.parquet as pq
A=np.load(U/'raw_daily.npz');B=np.load(U/'monthly.npz');Z=np.load(U/'adjusted_daily.npz');C=list(A['codes']);cm={c:k for k,c in enumerate(C)};assert list(B['codes'])==C and list(Z['codes'])==C;d=pd.DatetimeIndex(pd.to_datetime(A['dates']));md=pd.DatetimeIndex(pd.to_datetime(B['dates']));mi=d.get_indexer(md);fixed=A['fixed'];n=len(C);shape=(len(d),n);raw=A['close'];open0=A['open'];valid=A['valid'];amount=A['amount'];vol0=A['vol_raw'];unit=A['units'];volume=np.where(unit==1,vol0,np.where(unit==2,vol0*100,np.nan));AC=Z['adj_close'];AO=Z['adj_open'];ref=Z['ref'];seg=Z['segment'];buy=valid&np.isfinite(ref)&(ref>0)&(abs(open0/ref-1)<.047)&np.isfinite(AO);sell=buy.copy();Q=pd.DataFrame(np.where(valid,AC,np.nan));r20=Q.pct_change(20,fill_method=None).to_numpy();lr=np.log(Q).diff();vol=lr.rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(np.where(valid,amount,np.nan)).rolling(20,min_periods=20).median().shift(1).to_numpy()
# Reconstruct monthly float using actual provided turnover, available from next session. Existing research 120-day total share event lag for size bins.
mt=B['turn'];mf=np.divide(B['volume'],mt,out=np.full(mt.shape,np.nan),where=(mt>0)&(B['volume']>0));mf=np.where((mf>=1e6)&(mf<=1e12),mf,np.nan);FL=np.full(shape,np.nan,np.float32)
for k,j in enumerate(mi):
 end=mi[k+1] if k+1<len(mi) else len(d)-1;FL[j+1:end+1]=mf[k]
turn=np.divide(volume,FL,out=np.full(shape,np.nan,np.float64),where=valid&(FL>0));turn=pd.DataFrame(turn).rolling(20,min_periods=18).median().shift(1).to_numpy()
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(cm)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])]
GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);TC=np.full((len(md),n),np.nan)
for c,W in GB.groupby('instrument'):
 ix=pd.DatetimeIndex(W.date+pd.Timedelta(days=120)).searchsorted(md,side='right')-1;q=ix>=0;TC[q,cm[c]]=W.total.to_numpy()[ix[q]]
# Historical industry by query date (strict next trading session), no future snapshot used.
D0=R/'dot_dynamic_industry_index_20270102';m=json.loads((D0/'source_manifest.json').read_text());ind=np.zeros((len(md),n),np.int16)
for i,dd in enumerate(m['dates']):
 j0=md.searchsorted(dd,side='right');j1=md.searchsorted(m['dates'][i+1],side='right') if i+1<len(m['dates']) else len(md);q=pd.read_csv(D0/'raw'/f'industry_{dd}.csv',dtype=str).fillna('');q=q[q.code.isin(cm)];q['ind']=q.industry.str.extract(r'^([A-Z][0-9]{2})',expand=False);q=q[q.ind.notna()]
 for z in q.itertuples():ind[j0:j1,cm[z.code]]=(ord(z.ind[0])-64)*100+int(z.ind[1:])
G=np.array([int.from_bytes(hashlib.sha256(('wide_state/'+c).encode()).digest()[:8],'little')%5 for c in C]);ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);etf=ns['F']['510300'].reindex(d);er20=etf.adj.pct_change(20)
mask=np.load(R/'dot_all_monthly_universe_20270102'/'disagreement_mask.npz');assert list(mask['codes'])==C and list(mask['dates'])==list(A['dates']);bad=mask['disagreement'];P=[];strows=[];cap=raw[mi]*TC;by=np.divide(1,B['pb'],out=np.full(B['pb'].shape,np.nan),where=B['pb']>0);cy=np.divide(1,B['pcf'],out=np.full(B['pcf'].shape,np.nan),where=B['pcf']!=0);match=B['price_match'];bst=B['st']
for h in [20,40]:
 for m,j in enumerate(mi):
  if j<61 or j+h+1>=len(d) or md[m]<pd.Timestamp('2020-01-01'):continue
  e=j+1;t=e+h;end=min(len(d)-1,t+5);affected=bad[max(0,j-20):end+1].any(axis=0);fill=buy[e];settle=np.zeros(n,bool);out=np.full(n,np.nan);seg0=seg[e]
  for k in range(t,end+1):
   q=fill&~settle&sell[k]&(seg[k]==seg0);out[q]=AO[k,q];settle[q]=True
  miss=fill&~settle
  for k in range(end,e-1,-1):
   q=miss&np.isnan(out)&np.isfinite(AC[k])&(seg[k]==seg0);out[q]=AC[k,q]
  ret=np.zeros(n);ret[fill]=out[fill]/AO[e,fill]-1-.006
  assert np.isfinite(ret[fill]).all()
  clock=m%2 if h==40 else 0
  eligible=match[m]&(bst[m]==0)&valid[j]&(raw[j]>=3)&(raw[j]<=90)&np.isfinite(vol[j])&(vol[j]>0)&(liq[j]>=1e8)&np.isfinite(r20[j])
  z0=eligible&(cap[m]>0)&np.isfinite(cap[m])&np.isfinite(by[m])&np.isfinite(cy[m])&np.isfinite(turn[j])&(turn[j]>0)&(turn[j]<=1)&np.isfinite(mt[m])&(mt[m]>0)&(ind[m]>0)&~np.isin(ind[m]%100,[66,67,68,69])
  for g in range(5):
   peer=G!=g;target=~peer;pa=eligible&peer;pf=pa&fixed
   if pa.sum()<300 or pf.sum()<300:continue
   b=(r20[j,pa]>0).mean();b0=(r20[j,pf]>0).mean();ert=er20.iloc[j];state='bull' if ert>0 and b>=.6 else 'bear' if ert<0 and b<=.4 else 'mixed';state0='bull' if ert>0 and b0>=.6 else 'bear' if ert<0 and b0<=.4 else 'mixed'
   strows.append(dict(h=h,clock=clock,date=str(md[m].date()),group=g,state=state,fixed_state=state0,all_peer=int(pa.sum()),fixed_peer=int(pf.sum()),breadth=b,fixed_breadth=b0))
   for scope,mask in [('full',np.ones(n,bool)),('fixed',fixed),('added',~fixed)]:
    ix=np.flatnonzero(z0&target&mask)
    if len(ix)<50:continue
    z=pd.DataFrame(dict(ind=ind[m,ix],book=by[m,ix],cash=cy[m,ix]),index=ix);z=z[z.groupby('ind').ind.transform('size')>=5];ix=z.index.to_numpy()
    if len(ix)<50:continue
    order=np.array(sorted(ix,key=lambda k:(cap[m,k],C[k])));bins=np.array_split(order,10)
    value=z.groupby('ind')[['book','cash']].rank(pct=True).mean(axis=1).reindex(range(n)).to_numpy();pick=lambda v,sg:np.array([sorted(a,key=lambda k:(sg*v[k],C[k]))[0] for a in bins])
    arms=dict(actual_value=pick(value,-1),implied_low_turn=pick(turn[j],1),high_turn=pick(mt[m],-1),lowvol=pick(vol[j],1),whole=ix)
    invest=state!='bear';ef=float(etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002)
    for pol,a in arms.items():
     P.append(dict(h=h,clock=clock,date=str(md[m].date()),scope=scope,group=g,state=state,policy=pol,invested=invest,net=float(ret[a].mean()) if invest else 0.,etf=ef*invest,seats=len(a)*invest,filled=int(fill[a].sum())*invest,settled=int(settle[a].sum())*invest,added_seats=int((~fixed[a]).sum())*invest,n_pool=len(ix),affected=int(affected[a].sum())*invest,full_exit_window=t+5<len(d)))
P=pd.DataFrame(P);P.to_csv(O/'paths.csv',index=False);old=pd.read_csv(R/'dot_full_universe_regime_20270102'/'paths.csv');pd.testing.assert_frame_equal(P.drop(columns='affected'),old,check_dtype=False,rtol=0,atol=1e-10)
M=P[P.scope.isin(['full','fixed'])].pivot(index=['h','clock','date','group','state','policy'],columns='scope',values=['net','affected']).dropna().reset_index();M.columns=['h','clock','date','group','state','policy','affected_fixed','affected_full','net_fixed','net_full'] if list(M.columns[6:])==[('affected','fixed'),('affected','full'),('net','fixed'),('net','full')] else ['h','clock','date','group','state','policy','net_fixed','net_full','affected_fixed','affected_full'];M['delta']=M.net_full-M.net_fixed;out=[]
for scope,W0 in [('all',M),('both_clean',M[(M.affected_fixed==0)&(M.affected_full==0)])]:
 for (h,c,pol),W in W0.groupby(['h','clock','policy']):
  for per,V in [('early',W[(W.date>='2021-01-01')&(W.date<'2024-01-01')]),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W[W.date>='2021-01-01'])]:
   Q=V.groupby('date')[['delta','net_fixed','net_full']].mean();a=Q.delta
   out.append(dict(h=h,clock=c,policy=pol,scope=scope,period=per,dates=len(Q),groups=len(V),full=Q.net_full.mean(),fixed=Q.net_fixed.mean(),delta=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan))
S=pd.DataFrame(out);S.to_csv(O/'paired_quality_summary.csv',index=False);P.groupby(['scope','policy']).agg(paths=('net','size'),affected_paths=('affected',lambda x:int((x>0).sum())),affected_seats=('affected','sum')).reset_index().to_csv(O/'affected_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),affected_paths=int((P.affected>0).sum()),affected_seats=int(P.affected.sum()),original_paths_exact=True),indent=2));print(S.query("period=='all' and policy in ['actual_value','implied_low_turn','lowvol']").to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)
