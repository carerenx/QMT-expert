from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,sys
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_listing_age_regime_20270102';O.mkdir(exist_ok=True)
src=R/'dot_full_universe_regime_20270102'/'study.py';s=src.read_text(encoding='utf8').split('P=[];strows=[];')[0].replace("O=R/'dot_full_universe_regime_20270102'","O=R/'dot_listing_age_regime_20270102'")
exec(compile(s,'point_in_time_features','exec'),globals());basic=pd.read_csv(R/'dot_historical_listing_age_20270102'/'stock_basic.csv',dtype=str).set_index('code');IPO=pd.to_datetime(basic.loc[C].ipoDate).to_numpy();assert not pd.isna(IPO).any()
age=(md.to_numpy()[:,None]-IPO[None,:]).astype('timedelta64[D]').astype(np.int32)
cap=raw[mi]*TC;states=[];out=[];matchaudit=[]
for m,j in enumerate(mi):
 if j<61:continue
 elig=match0=B['price_match'][m]&(B['st'][m]==0)&valid[j]&(raw[j]>=3)&(raw[j]<=90)&np.isfinite(vol[j])&(vol[j]>0)&(liq[j]>=1e8)&np.isfinite(r20[j])
 e=j+1; y=(age[m]>=183)&(age[m]<730);old=age[m]>=1095
 for g in range(5):
  pa=elig&(G!=g);b=(r20[j,pa]>0).mean();ert=er20.iloc[j];state='bull' if ert>0 and b>=.6 else 'bear' if ert<0 and b<=.4 else 'mixed';states.append(dict(date=str(md[m].date()),group=g,state=state,breadth=b,young=int((pa&y).sum()),old=int((pa&old).sum())))
  q=elig&(G==g)&np.isfinite(cap[m])&(cap[m]>0)&(ind[m]>0)
  lc=np.log(np.maximum(cap[m],1));ll=np.log(np.maximum(liq[j],1));lv=np.log(np.maximum(vol[j],1e-10))
  for mt in ['size_liq','size_liq_vol']:
   pairs=[]
   for sector in np.unique(ind[m,q]):
    a=np.flatnonzero(q&y&(ind[m]==sector));b0=np.flatnonzero(q&old&(ind[m]==sector));free=np.ones(len(b0),bool)
    for a0 in sorted(a,key=lambda k:(lc[k],C[k])):
     x=abs(lc[b0]-lc[a0]);l=abs(ll[b0]-ll[a0]);v=abs(lv[b0]-lv[a0]);ok=free&(x<=np.log(2))&(l<=np.log(2))
     if mt=='size_liq_vol':ok&=v<=np.log(1.5)
     z=np.flatnonzero(ok)
     if not len(z):continue
     score=(x[z]**2+l[z]**2+(v[z]**2 if mt=='size_liq_vol' else 0))
     pos=z[np.argmin(score)];b1=b0[pos];free[pos]=False;pairs.append((a0,b1,x[pos],l[pos],v[pos]))
   if len(pairs)<10:continue
   P=np.array(pairs);P=P[np.argsort(lc[P[:,0].astype(int)])];assert len(set(P[:,0]))==len(P) and len(set(P[:,1]))==len(P)
   pick=[P[i[len(i)//2]] for i in np.array_split(np.arange(len(P)),10)];pick=np.array(pick)
   matchaudit.append(dict(date=str(md[m].date()),group=g,state=state,matching=mt,pairs=len(P),size_log=float(P[:,2].mean()),liq_log=float(P[:,3].mean()),vol_log=float(P[:,4].mean()),young_age=float(age[m,P[:,0].astype(int)].mean()),old_age=float(age[m,P[:,1].astype(int)].mean())))
   for h in [20,40]:
    t=e+h
    if t>=len(d):continue
    end=min(len(d)-1,t+5);clock=m%2 if h==40 else 0;fill=buy[e];settle=np.zeros(n,bool);pr=np.full(n,np.nan);seg0=seg[e]
    for k in range(t,end+1):
     use=fill&~settle&sell[k]&(seg[k]==seg0);pr[use]=AO[k,use];settle[use]=True
    for k in range(end,e-1,-1):
     use=fill&~settle&np.isnan(pr)&np.isfinite(AC[k])&(seg[k]==seg0);pr[use]=AC[k,use]
    ret=np.zeros(n);ret[fill]=pr[fill]/AO[e,fill]-1-.006;assert np.isfinite(ret[fill]).all();ef=float(etf.adj_open.iloc[t]/etf.adj_open.iloc[e]-1-.002)
    for scope,PP in [('all_pairs',P),('ten_pairs',pick)]:
     aa,bb=PP[:,0].astype(int),PP[:,1].astype(int)
     out.append(dict(h=h,clock=clock,date=str(md[m].date()),group=g,state=state,matching=mt,scope=scope,pairs=len(aa),young=float(ret[aa].mean()),old=float(ret[bb].mean()),etf=ef,young_filled=int(fill[aa].sum()),old_filled=int(fill[bb].sum()),young_settled=int(settle[aa].sum()),old_settled=int(settle[bb].sum()),new_young=int((~fixed[aa]).sum()),new_old=int((~fixed[bb]).sum())))
F=pd.DataFrame(out);F.to_csv(O/'paths.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False);pd.DataFrame(matchaudit).to_csv(O/'match_audit.csv',index=False)
summary=[]
for keys,W in F.groupby(['h','clock','matching','scope']):
 for per,V in [('2020',W[W.date<'2021-01-01']),('early',W[(W.date>='2021-01-01')&(W.date<'2024-01-01')]),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('late',W[W.date>'2026-08-06']),('all',W)]:
  for state,Q0 in [('all',V)]+list(V.groupby('state')):
   if Q0.empty:continue
   Q=Q0.groupby('date')[['young','old','etf']].mean();D=Q.young-Q.old;summary.append(dict(zip(['h','clock','matching','scope'],keys),period=per,state=state,dates=len(Q),young=Q.young.mean(),old=Q.old.mean(),etf=Q.etf.mean(),delta=D.mean(),trim3=np.sort(D)[:-3].mean() if len(D)>3 else np.nan,old_over_young_trim3=np.sort(-D)[:-3].mean() if len(D)>3 else np.nan,mean_pairs=Q0.pairs.mean(),young_settled=Q0.young_settled.sum(),old_settled=Q0.old_settled.sum()))
S=pd.DataFrame(summary);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(ipo_source='actual 5457 matched, 1698 IPOs after 2020 start exact first raw trade',rows=len(F),dates=int(F.date.nunique()),states=len(states),matched_groups=len(matchaudit),algorithm='exact historical industry, cap and liquidity within factor2; additional vol within1.5; no replacement; young183-729 calendar days vs mature1095+'),indent=2))
print(S.query("period=='all' and scope=='ten_pairs'")[['h','clock','matching','state','dates','young','old','delta','trim3','old_over_young_trim3','mean_pairs']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

