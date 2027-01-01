from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dynamic_industry_value_20270102';O.mkdir(exist_ok=True)
src=R/'dot_wide_daily_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'wide_source','exec'),globals());O=R/'dot_dynamic_industry_value_20270102'
A=np.load(R/'dot_dynamic_industry_index_20270102'/'asof_membership.npz');assert list(A['codes'])==C and list(A['dates'][:len(d)])==list(d.strftime('%Y-%m-%d'));dyn=A['industry'][:len(d)]
B=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');T=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');assert list(B['codes'])==C and list(T['codes'])==C and list(B['dates'])==list(d.strftime('%Y-%m-%d'))
cap=rawclose*T['total'];book=B['FN271']/cap;cash=B['FN307']/cap;D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
static=np.array([int(I.get(c[3:],'0')) if str(I.get(c[3:],'0')).isdigit() else 0 for c in C]);static0=dyn[0];n=len(C)
# Keep only same eligible pool under all 3 industry systems; iterative min-size pruning avoids changing cohort, not strategy.
anchor=d.searchsorted('2021-01-01');P=[];states=[]
for h in [20,40]:
 ret=np.zeros(shape,dtype=np.float32);filled=np.zeros(shape,bool);settled=np.zeros(shape,bool)
 for j in range(61,len(d)-h-6):
  entry=j+1;v=buy[entry];price=ho[entry];filled[j]=v;out=np.full(n,np.nan)
  for k in range(entry+h,entry+h+6):
   q=v&np.isnan(out)&sell[k];out[q]=ho[k,q];settled[j,q]=True
  miss=v&~settled[j]
  for k in range(entry+h+5,entry-1,-1):
   q=miss&np.isnan(out)&np.isfinite(hc[k]);out[q]=hc[k,q]
  rr=np.divide(out,price,out=np.zeros(n),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1;ret[j,v]=rr[v]-.006
 for clock in [0,h//2]:
  for g in range(5):
   peer=G!=g;target=~peer
   for j in range(anchor+clock,len(d)-h-6,h+1):
    q=eligible[j];p=q&peer&np.isfinite(r20[j]);m=q&target&(cap[j]>0)&np.isfinite(cap[j])&np.isfinite(book[j])&np.isfinite(cash[j])&(B['report'][j]>0)&(static>0)&~np.isin(static,[66,67,68,69])&(dyn[j]>0)&(static0>0)&~np.isin(dyn[j]%100,[66,67,68,69])&~np.isin(static0%100,[66,67,68,69])&np.isfinite(r20[j])
    if p.sum()<300:continue
    ix=np.flatnonzero(m);z=pd.DataFrame(dict(original=static[ix],dynamic=dyn[j,ix],frozen2019=static0[ix],book=book[j,ix],cash=cash[j,ix]),index=ix)
    for _ in range(100):
     before=len(z)
     for col in ['original','dynamic','frozen2019']:z=z[z.groupby(col)[col].transform('size')>=5]
     if len(z)==before:break
    ix=z.index.to_numpy()
    if len(ix)<100:continue
    bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    order=np.array(sorted(ix,key=lambda k:(cap[j,k],C[k])));buckets=np.array_split(order,5)
    pick=lambda score:np.array([k for a in buckets for k in sorted(a,key=lambda k:(-score[k],C[k]))[:2]])
    picks={}
    for col in ['original','dynamic','frozen2019']:
     score=z.groupby(col)[['book','cash']].rank(pct=True).mean(axis=1).reindex(range(n)).to_numpy();picks[col]=pick(score)
    picks['lowvol']=pick(-vol[j]);picks['whole']=ix
    ef=float(etf.adj_open.iloc[j+1+h]/etf.adj_open.iloc[j+1]-1-.002);states.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,n=len(ix),overlap_dynamic_original=len(set(picks['original'])&set(picks['dynamic'])),overlap_dynamic_frozen=len(set(picks['dynamic'])&set(picks['frozen2019']))))
    for pol,a in picks.items():
     active=st!='bear';nn=float(ret[j,a].mean()) if active else 0.;P.append(dict(h=h,clock=clock,group=g,date=str(d[j].date()),state=st,policy=pol,invested=active,net=nn,etf=ef*active,filled=int(filled[j,a].sum()) if active else 0,settled=int(settled[j,a].sum()) if active else 0,n=len(a) if active else 0))
P=pd.DataFrame(P);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);out=[]
for (h,clock,policy),W in P.groupby(['h','clock','policy']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('independent',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','invested']].mean();a=Q.net-Q.etf
   out.append(dict(h=h,clock=clock,policy=policy,period=per,group=g,dates=len(Q),n=len(Z),invested=Q.invested.mean(),net=Q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False)
M=P.pivot(index=['h','clock','group','date','state'],columns='policy',values='net').reset_index();M['diff_original']=M.dynamic-M.original;M['diff_frozen']=M.dynamic-M.frozen2019;M=M.groupby(['h','clock','date'])[['diff_original','diff_frozen']].mean().reset_index();m=[]
for (h,clock),W in M.groupby(['h','clock']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('all',W)]:
  for k in ['diff_original','diff_frozen']:m.append(dict(h=h,clock=clock,period=per,comparator=k,n=len(V),mean=V[k].mean(),trim3=np.sort(V[k])[:-3].mean() if len(V)>3 else np.nan))
pd.DataFrame(m).to_csv(O/'paired_summary.csv',index=False)
U=pd.DataFrame(states);(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(U),mean_overlap_dynamic_original=U.overlap_dynamic_original.mean(),mean_overlap_dynamic_frozen=U.overlap_dynamic_frozen.mean(),min_pool=int(U.n.min())),indent=2));print(S.query("group=='ALL' and period=='all'")[['h','clock','policy','dates','net','alpha','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True);print(pd.DataFrame(m).to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

