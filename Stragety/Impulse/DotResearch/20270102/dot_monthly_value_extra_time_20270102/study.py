from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_monthly_value_extra_time_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_monthly_value_extra_time_20270102'
A=np.load(R/'dot_baostock_monthly_valuation_20270102'/'monthly_actual.npz');B=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');D0=np.load(R/'dot_dynamic_industry_index_20270102'/'asof_membership.npz');assert list(A['codes'])==C and list(B['codes'])==C and list(T['codes'])==C and list(D0['codes'])==C and list(D0['dates'][:len(d)])==list(d.strftime('%Y-%m-%d'))
# Extend with true 29 new daily verified status, prices, reference and volume.
N=len(d);Z=np.load(R/'dot_baostock_status_20270102'/'verified_extended_2026.npz');assert list(Z['codes'])==C;nd=pd.DatetimeIndex(pd.to_datetime(Z['dates']));d=d.append(nd);etf=ns['F']['510300'].reindex(d);assert etf.adj.notna().all()
newok=Z['raw_valid']&np.isfinite(Z['adj_close'])&np.isfinite(Z['adj_open'])&(Z['status']=='0')&Z['listed']&Z['trading']
guard=np.isfinite(Z['ref'])&(Z['ref']>0)&(np.abs(Z['raw_open']/Z['ref']-1)<.047)&Z['raw_valid']&np.isfinite(Z['adj_open'])
old_ho=ho;old_hc=hc;hc=np.concatenate([hc,np.where(newok,Z['adj_close'],np.nan)]);ho=np.concatenate([ho,Z['adj_open']]);rawclose=np.concatenate([rawclose,Z['raw_close']]);amt=np.concatenate([np.where(ok,amt,np.nan),np.where(newok,Z['amount'],np.nan)]);ok=np.concatenate([ok,newok]);buy=np.concatenate([buy,guard&newok]);sell=np.concatenate([sell,guard]);shape=hc.shape
D=pd.DataFrame(hc);vol=np.log(D).diff().rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(amt).rolling(20,min_periods=20).median().shift(1).to_numpy()
eligible=np.concatenate([eligible,newok&(liq[N:]>=1e8)&(rawclose[N:]>=3)&(rawclose[N:]<=90)&np.isfinite(vol[N:])&(vol[N:]>0)])
bad=set(json.loads((R/'dot_baostock_status_20270102'/'adjustment_disagreement_local.json').read_text()));badk=np.array([c in bad for c in C]);eligible[d>=pd.Timestamp('2026-12-09'),:]&=~badk
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(C)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])]
GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date']);Tnew=np.full((len(nd),len(C)),np.nan);Fnew=Tnew.copy();cm={c:k for k,c in enumerate(C)}
for c,Q in GB.groupby('instrument'):
 ii=pd.DatetimeIndex(Q.date+pd.Timedelta(days=120)).searchsorted(nd,side='right')-1;m=ii>=0;Tnew[m,cm[c]]=Q.total.to_numpy()[ii[m]];Fnew[m,cm[c]]=Q['float'].to_numpy()[ii[m]]
cap=rawclose*np.concatenate([T['total'],Tnew]);oldF=np.concatenate([T['float_shares'],Fnew]);book=B['FN271'];cfo=B['FN307'];last=B['report'][-1];age=pd.to_datetime(pd.Series(np.where(last>0,last,19000101)).astype(str),format='%Y%m%d');bk=np.tile(book[-1],(len(nd),1));cf=np.tile(cfo[-1],(len(nd),1))
for k,t in enumerate(nd):
 m=(t-age).dt.days.to_numpy()>200;bk[k,m]=np.nan;cf[k,m]=np.nan
oldby=np.concatenate([book,bk])/cap;oldcy=np.concatenate([cfo,cf])/cap;newby=np.divide(1,A['pb'],out=np.full(A['pb'].shape,np.nan),where=A['pb']>0);newcy=np.divide(1,A['pcf'],out=np.full(A['pcf'].shape,np.nan),where=A['pcf']!=0)
F0=np.load(R/'dot_baostock_monthly_valuation_20270102'/'monthly_financial_matched.npz');assert list(F0['codes'])==C and list(F0['dates'])==list(A['dates'])
ma=pd.DatetimeIndex(pd.to_datetime(A['dates']));mapped=d.get_indexer(ma);dyn=D0['industry'][:len(d)]
# Use actual published monthly turnover to infer float shares, conservatively available the following day through the next month.
float0=A['float_implied'];newF=np.full(shape,np.nan,np.float32);ixs=np.flatnonzero(mapped>=0)
for k,mi in enumerate(ixs):
 j=mapped[mi];last=mapped[ixs[k+1]] if k+1<len(ixs) else len(d)-1;newF[j+1:last+1]=float0[mi]
V=[]
for e in sorted(meta['files'],key=lambda x:x['path']):
 p=R/'dot_wide_daily_20270102'/Path(e['path']).name;z=pq.read_table(p,columns=['instrument','date','volume']).to_pandas().sort_values(['date','instrument']);assert z.instrument.to_numpy().reshape(-1,len(C))[0].tolist()==C;V.append(z.volume.to_numpy(dtype=np.float32).reshape(-1,len(C)))
V=np.concatenate([np.concatenate(V),Z['actual_volume']]);turn_new=np.divide(V,newF,out=np.full(shape,np.nan,np.float32),where=(newF>0)&ok);turn_old=np.divide(V,oldF,out=np.full(shape,np.nan,np.float64),where=(oldF>0)&ok)
turn_new=pd.DataFrame(turn_new).rolling(20,min_periods=18).median().shift(1).to_numpy();turn_old=pd.DataFrame(turn_old).rolling(20,min_periods=18).median().shift(1).to_numpy();r20=pd.DataFrame(hc).pct_change(20,fill_method=None).to_numpy();er20=etf.adj.pct_change(20)
out=[];stats=[];n=len(C)
for h in [20,40]:
 rt=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-1):
  entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;outp=np.full(n,np.nan)
  for k in range(entry+h,min(len(d),entry+h+6)):
   q=v&np.isnan(outp)&sell[k];outp[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(min(len(d)-1,entry+h+5),entry-1,-1):
   q=miss&np.isnan(outp)&np.isfinite(hc[k]);outp[q]=hc[k,q]
  rr=np.divide(outp,price,out=np.zeros(n),where=v&np.isfinite(outp)&np.isfinite(price)&(price>0))-1;rt[j,v]=rr[v]-.006
 for g in range(5):
  peer=G!=g;target=~peer
  for mi,j in enumerate(mapped):
   if j<61 or j>=len(d)-h-1 or not (ma[mi]<pd.Timestamp('2021-01-01') and d[j+h+1]<pd.Timestamp('2021-01-01') or ma[mi]>pd.Timestamp('2026-08-06')):continue
   clock=mi%2 if h==40 else 0
   q=eligible[j];p=q&peer&np.isfinite(r20[j]);ix=np.flatnonzero(q&target&A['quality'][mi]&(A['st'][mi]==0)&(cap[j]>0)&np.isfinite(cap[j])&np.isfinite(oldby[j])&np.isfinite(oldcy[j])&np.isfinite(newby[mi])&np.isfinite(newcy[mi])&np.isfinite(turn_new[j])&np.isfinite(turn_old[j])&(turn_new[j]>0)&(turn_new[j]<=1)&(turn_old[j]>0)&(turn_old[j]<=1)&np.isfinite(F0['book'][mi])&np.isfinite(F0['ncf'][mi])&(F0['book'][mi]>0)&np.isfinite(A['turn'][mi])&(A['turn'][mi]>0)&(dyn[j]>0)&~np.isin(dyn[j]%100,[66,67,68,69]))
   if p.sum()<300 or len(ix)<100:continue
   z=pd.DataFrame(dict(ind=dyn[j,ix],oldby=oldby[j,ix],oldcy=oldcy[j,ix],newby=newby[mi,ix],newcy=newcy[mi,ix],matchby=F0['book'][mi,ix]/cap[j,ix],matchcy=F0['ncf'][mi,ix]/cap[j,ix]),index=ix);z=z[z.groupby('ind').ind.transform('size')>=5];ix=z.index.to_numpy()
   if len(ix)<100:continue
   order=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));buckets=np.array_split(order,10);pick=lambda score,sg:np.array([sorted(a,key=lambda k:(sg*score[k],C[k]))[0] for a in buckets])
   rank=z.groupby('ind')[['oldby','oldcy','newby','newcy','matchby','matchcy']].rank(pct=True)
   oldv=rank[['oldby','oldcy']].mean(axis=1).reindex(range(n)).to_numpy();newv=rank[['newby','newcy']].mean(axis=1).reindex(range(n)).to_numpy()
   matchv=rank[['matchby','matchcy']].mean(axis=1).reindex(range(n)).to_numpy();hybrid=rank[['newby','oldcy']].mean(axis=1).reindex(range(n)).to_numpy();book_actual=rank['newby'].reindex(range(n)).to_numpy();book_tdx=rank['matchby'].reindex(range(n)).to_numpy()
   arms=dict(matched_value=pick(matchv,-1),hybrid_cfo_value=pick(hybrid,-1),actual_book=pick(book_actual,-1),tdx_book=pick(book_tdx,-1),old_value=pick(oldv,-1),actual_value=pick(newv,-1),old_low_turn=pick(turn_old[j],1),implied_low_turn=pick(turn_new[j],1),actual_day_low_turn=pick(A['turn'][mi],1),actual_day_high_turn=pick(A['turn'][mi],-1),implied_high_turn=pick(turn_new[j],-1),lowvol=pick(vol[j],1),whole=ix)
   bb=(r20[j,p]>0).mean();e=er20.iloc[j];st='bull' if e>0 and bb>=.6 else 'bear' if e<0 and bb<=.4 else 'mixed';invest=st!='bear';ef=etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002
   stats.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,n=len(ix),value_overlap=len(set(arms['old_value'])&set(arms['actual_value'])),turn_overlap=len(set(arms['old_low_turn'])&set(arms['implied_low_turn']))))
   for pol,a in arms.items():
    out.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,invested=invest,net=float(rt[j,a].mean()) if invest else 0.,etf=ef*invest,filled=int(filled[j,a].sum()) if invest else 0,settled=int(settled[j,a].sum()) if invest else 0,n=len(a) if invest else 0,affected=int(badk[a].sum()) if invest and d[j+h+1]>=pd.Timestamp('2026-11-21') else 0,picks=' '.join(C[k] for k in a) if pol!='whole' and invest else '',due=str(d[j+h+1].date()),full_exit_window=bool(j+h+6<len(d))))
P=pd.DataFrame(out);P.to_csv(O/'paths_local.csv',index=False);U=pd.DataFrame(stats);U.to_csv(O/'states.csv',index=False)
Q=P.groupby(['h','clock','date','state','due','full_exit_window','policy']).agg(groups=('group','size'),net=('net','mean'),etf=('etf','mean'),affected=('affected','sum'),filled=('filled','sum'),settled=('settled','sum'),seats=('n','sum')).reset_index();Q['alpha']=Q.net-Q.etf;Q.to_csv(O/'date_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(U),dates=int(P.date.nunique()),new_price_days=len(nd),affected_paths=int((P.affected>0).sum())),indent=2));print(Q.query("policy in ['actual_value','matched_value','old_value','implied_low_turn','lowvol']")[['h','clock','date','state','due','policy','net','alpha','affected','filled','settled']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)
