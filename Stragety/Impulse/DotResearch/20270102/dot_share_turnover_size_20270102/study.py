from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';G0=R/'dot_tdx_gbbq_20270102';OUT=R/'dot_share_turnover_size_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
f=G0/'gbbq_latest.parquet';assert hashlib.sha256(f.read_bytes()).hexdigest()==json.loads((G0/'source.json').read_text())['parquet_sha256']
GB=pq.read_table(f).to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(C)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])]
GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();conflict=cnt[cnt>1];GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(conflict.index)];GB=GB.sort_values(['instrument','date'])
T=np.full(shape,np.nan,np.float64);F=T.copy();age=np.full(shape,9999,np.int16);Cmap={c:i for i,c in enumerate(C)}
for c,Q in GB.groupby('instrument'):
 j=Cmap[c];avail=pd.DatetimeIndex(Q.date+pd.Timedelta(days=120));ii=avail.searchsorted(d,side='right')-1;m=ii>=0
 T[m,j]=Q.total.to_numpy()[ii[m]];F[m,j]=Q['float'].to_numpy()[ii[m]];age[m,j]=np.minimum(9999,((d[m]-pd.DatetimeIndex(Q.date.iloc[ii[m]])).days)).astype(np.int16)
assert np.all(T[np.isfinite(F)]>=F[np.isfinite(F)])
np.savez_compressed(O/'shares_asof.npz',codes=np.array(C),dates=np.array(d.strftime('%Y-%m-%d'),dtype='U10'),total=T,float_shares=F,age=age)
# Unit crosscheck against established 2020 profile; as-of observation dates are NOT used as disclosure times.
H=GB[GB.date<=pd.Timestamp('2020-09-30')].drop_duplicates('instrument',keep='last').copy();H['code']=H.instrument.str[3:];Q=pd.read_csv(R/'v84'/'ranking.csv',encoding='utf8',dtype={'code':str});A=H.merge(Q[['code','TOTAL_SHARES']],on='code');A=A[np.isfinite(A.TOTAL_SHARES)&(A.TOTAL_SHARES>0)]
err=np.abs(A.total/A.TOTAL_SHARES-1)
audit=dict(source_rows=len(GB),conflicting_code_dates=len(conflict),mapped=int(GB.instrument.nunique()),profile_pairs=len(A),profile_within_0_1pct=int((err<=.001).sum()),profile_within1pct=int((err<=.01).sum()),profile_within10pct=int((err<=.10).sum()),median_abs_error=float(err.median()),valid_float_rows=int(np.isfinite(F).sum()),latest_eligible_source_date=str(GB.date.max().date()),lag_days=120)
(O/'share_audit.json').write_text(json.dumps(audit,indent=2));print(audit,flush=True)
VOL=[]
for e in sorted(meta['files'],key=lambda x:x['path']):
 p=SRC/Path(e['path']).name;Q=pq.read_table(p,columns=['instrument','date','volume']).to_pandas().sort_values(['date','instrument']);assert Q.instrument.to_numpy().reshape(-1,len(C))[0].tolist()==C;VOL.append(Q.volume.to_numpy(dtype=np.float32).reshape(-1,len(C)))
V=np.concatenate(VOL);del VOL
turn=np.where(ok&np.isfinite(F)&(F>0)&(V>0),V/F,np.nan);turn20=pd.DataFrame(turn).rolling(20,min_periods=18).median().shift(1).to_numpy();cap=rawclose*T
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
for h in [20,40]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;out=np.full(len(C),np.nan)
  for k in range(entry+h,entry+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(entry+h+5,entry-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,price,out=np.zeros(len(C)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=rr[v]-.006
 labels[h]=(ret,filled,settled)
paths=[];states=[];anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'))
for g in range(5):
 peer=G!=g;target=G==g;liq_m=np.nanmedian(np.where(eligible[:,peer],turn20[:,peer],np.nan),axis=1);low_thr=pd.Series(liq_m).rolling(120,min_periods=100).quantile(.2).shift(1).to_numpy();high_thr=pd.Series(liq_m).rolling(120,min_periods=100).quantile(.8).shift(1).to_numpy()
 for h in [20,40]:
  rt,filled,settled=labels[h]
  for clock in [0,h//2]:
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);ix=np.flatnonzero(q&target&np.isfinite(turn20[j])&(turn20[j]>0)&(turn20[j]<=1)&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(r20[j]))
    if p.sum()<300 or len(ix)<100 or not np.isfinite([liq_m[j],low_thr[j],high_thr[j]]).all():continue
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed';activity='high' if liq_m[j]>=high_thr[j] else 'low' if liq_m[j]<=low_thr[j] else 'normal'
    oc=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));ot=np.array(sorted(ix,key=lambda k:(turn20[j,k],C[k])));cb=np.array_split(oc,10);tb=np.array_split(ot,10);lo=ot[:len(ot)//3];hi=ot[-len(ot)//3:];mom=r20[j]/np.maximum(vol[j],1e-8)
    pick=lambda z,sg:np.array(sorted(z,key=lambda k:(sg*mom[k],C[k]))[:10])
    A=dict(small=oc[:10],large=oc[-10:],low_turn=ot[:10],high_turn=ot[-10:],size_low_turn=np.array([sorted(z,key=lambda k:(turn20[j,k],C[k]))[0] for z in cb]),size_high_turn=np.array([sorted(z,key=lambda k:(-turn20[j,k],C[k]))[0] for z in cb]),turn_small=np.array([sorted(z,key=lambda k:(cap[j,k],C[k]))[0] for z in tb]),turn_large=np.array([sorted(z,key=lambda k:(-cap[j,k],C[k]))[0] for z in tb]),low_turn_loser=pick(lo,1),low_turn_winner=pick(lo,-1),high_turn_loser=pick(hi,1),high_turn_winner=pick(hi,-1),lowvol=np.array(sorted(ix,key=lambda k:(vol[j,k],C[k]))[:10]),whole=ix)
    Rr={k:float(rt[j,a].mean()) for k,a in A.items()};ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002;Rr.update(etf=ef,cash=0.)
    arm='high_turn_winner' if st=='bull' and activity=='high' else 'low_turn_loser' if st=='mixed' and activity!='high' else 'cash'
    ch={k:k for k in A};ch.update(etf='etf',regime=arm,nonbear_low_turn='size_low_turn' if st!='bear' else 'cash',nonbear_lowvol='lowvol' if st!='bear' else 'cash',regime_etf='etf' if arm!='cash' else 'cash',nonbear_etf='etf' if st!='bear' else 'cash')
    states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,activity=activity,median_turn=liq_m[j],n=len(ix)))
    for pol,a in ch.items():
     z=A.get(a,np.array([],int));exp=a!='cash';paths.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,activity=activity,policy=pol,arm=a,invested=exp,net=Rr[a],etf=ef*exp,whole=Rr['whole']*exp,n=len(z),mean_cap=float(np.mean(cap[j,z])) if len(z) else np.nan,turn=float(np.mean(turn20[j,z])) if len(z) else np.nan,filled=int(filled[j,z].sum()),settled=int(settled[j,z].sum())))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,VV in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',VV)]+list(VV.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','whole','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),whole_alpha=(Q.net-Q.whole).mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,mean_cap=Z.mean_cap.mean(),turn=Z.turn.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
U=P.groupby(['h','clock','policy','state','activity','date'])[['net','etf','whole','invested']].mean().reset_index().groupby(['h','clock','policy','state','activity']).agg(dates=('date','size'),net=('net','mean'),etf=('etf','mean'),whole=('whole','mean'),invested=('invested','mean')).reset_index();U.to_csv(O/'state_summary.csv',index=False)
print(S.query("group=='ALL' and policy in ['small','large','low_turn','high_turn','size_low_turn','size_high_turn','low_turn_loser','high_turn_winner','regime','nonbear_low_turn','nonbear_lowvol']")[['h','clock','policy','period','dates','net','alpha','trim3','mean_cap','turn']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(states),stocks=len(C),dates=len(d)),indent=2))
