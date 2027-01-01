from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_monthly_same_definition_value_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_monthly_same_definition_value_20270102'
A=np.load(R/'dot_baostock_monthly_valuation_20270102'/'monthly_actual.npz');B=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');D0=np.load(R/'dot_dynamic_industry_index_20270102'/'asof_membership.npz');assert list(A['codes'])==C and list(B['codes'])==C and list(T['codes'])==C and list(D0['codes'])==C and list(D0['dates'][:len(d)])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*T['total'];oldby=B['FN271']/cap;oldcy=B['FN307']/cap;newby=np.divide(1,A['pb'],out=np.full(A['pb'].shape,np.nan),where=A['pb']>0);newcy=np.divide(1,A['pcf'],out=np.full(A['pcf'].shape,np.nan),where=A['pcf']!=0)
F0=np.load(R/'dot_baostock_monthly_valuation_20270102'/'monthly_financial_matched.npz');assert list(F0['codes'])==C and list(F0['dates'])==list(A['dates'])
ma=pd.DatetimeIndex(pd.to_datetime(A['dates']));mapped=d.get_indexer(ma);dyn=D0['industry'][:len(d)]
# Use actual published monthly turnover to infer float shares, conservatively available the following day through the next month.
float0=A['float_implied'];newF=np.full(shape,np.nan,np.float32);oldF=T['float_shares'];ixs=np.flatnonzero(mapped>=0)
for k,mi in enumerate(ixs):
 j=mapped[mi];last=mapped[ixs[k+1]] if k+1<len(ixs) else len(d)-1;newF[j+1:last+1]=float0[mi]
V=[]
for e in sorted(meta['files'],key=lambda x:x['path']):
 p=R/'dot_wide_daily_20270102'/Path(e['path']).name;z=pq.read_table(p,columns=['instrument','date','volume']).to_pandas().sort_values(['date','instrument']);assert z.instrument.to_numpy().reshape(-1,len(C))[0].tolist()==C;V.append(z.volume.to_numpy(dtype=np.float32).reshape(-1,len(C)))
V=np.concatenate(V);turn_new=np.divide(V,newF,out=np.full(shape,np.nan,np.float32),where=(newF>0)&ok);turn_old=np.divide(V,oldF,out=np.full(shape,np.nan,np.float64),where=(oldF>0)&ok)
turn_new=pd.DataFrame(turn_new).rolling(20,min_periods=18).median().shift(1).to_numpy();turn_old=pd.DataFrame(turn_old).rolling(20,min_periods=18).median().shift(1).to_numpy();r20=pd.DataFrame(hc).pct_change(20,fill_method=None).to_numpy();er20=etf.adj.pct_change(20)
out=[];stats=[];n=len(C)
for h in [20,40]:
 rt=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;outp=np.full(n,np.nan)
  for k in range(entry+h,entry+h+6):
   q=v&np.isnan(outp)&sell[k];outp[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(entry+h+5,entry-1,-1):
   q=miss&np.isnan(outp)&np.isfinite(hc[k]);outp[q]=hc[k,q]
  rr=np.divide(outp,price,out=np.zeros(n),where=v&np.isfinite(outp)&np.isfinite(price)&(price>0))-1;rt[j,v]=rr[v]-.006
 for g in range(5):
  peer=G!=g;target=~peer
  for mi,j in enumerate(mapped):
   if j<61 or j>=len(d)-h-6 or ma[mi]<pd.Timestamp('2021-01-01'):continue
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
    out.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,invested=invest,net=float(rt[j,a].mean()) if invest else 0.,etf=ef*invest,filled=int(filled[j,a].sum()) if invest else 0,settled=int(settled[j,a].sum()) if invest else 0,n=len(a) if invest else 0))
P=pd.DataFrame(out);P.to_csv(O/'paths.csv',index=False);U=pd.DataFrame(stats);U.to_csv(O/'states.csv',index=False);summary=[]
for (h,clock,pol),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','invested']].mean();a=Q.net-Q.etf;summary.append(dict(h=h,clock=clock,policy=pol,period=per,group=g,dates=len(Q),net=Q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,invested=Q.invested.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(summary);S.to_csv(O/'summary.csv',index=False)
M=P.pivot(index=['h','clock','group','date'],columns='policy',values='net').reset_index();M['value_actual_minus_matched']=M.actual_value-M.matched_value;M['book_actual_minus_tdx']=M.actual_book-M.tdx_book;M['hybrid_minus_old']=M.hybrid_cfo_value-M.old_value;M['value_actual_minus_old']=M.actual_value-M.old_value;M['turn_implied_minus_old']=M.implied_low_turn-M.old_low_turn;M['turn_day_minus_old']=M.actual_day_low_turn-M.old_low_turn;M=M.groupby(['h','clock','date'])[['value_actual_minus_matched','book_actual_minus_tdx','hybrid_minus_old','value_actual_minus_old','turn_implied_minus_old','turn_day_minus_old']].mean().reset_index();x=[]
for (h,clock),W in M.groupby(['h','clock']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  for k in ['value_actual_minus_matched','book_actual_minus_tdx','hybrid_minus_old','value_actual_minus_old','turn_implied_minus_old','turn_day_minus_old']:x.append(dict(h=h,clock=clock,period=per,comparison=k,n=len(V),mean=V[k].mean(),trim3=np.sort(V[k])[:-3].mean() if len(V)>3 else np.nan))
pd.DataFrame(x).to_csv(O/'paired_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(U),average_value_overlap=U.value_overlap.mean(),average_turn_overlap=U.turn_overlap.mean(),min_pool=int(U.n.min())),indent=2));print(S.query("group=='ALL' and period=='all'")[['h','clock','policy','dates','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True);print(pd.DataFrame(x).to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

