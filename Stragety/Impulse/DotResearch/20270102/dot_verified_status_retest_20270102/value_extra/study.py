from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';NEW=R/'dot_tdx_daily_20270102';OUT=R/'dot_verified_status_retest_20270102'/'value_extra'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT;Eall=ns['F']['510300'];N=len(d)
Z=np.load(R/'dot_baostock_status_20270102'/'verified_extended_2026.npz');assert list(Z['codes'])==C;nd=pd.DatetimeIndex(pd.to_datetime(Z['dates']));old_d=d;d=d.append(nd);etf=Eall.reindex(d);assert etf.adj.notna().all()
bad=set(json.loads((NEW/'adjustment_disagreement_local.json').read_text()));badk=np.array([c in bad for c in C])
valid=Z['raw_valid']&np.isfinite(Z['adj_close'])&np.isfinite(Z['adj_open']);nonst=(Z['status']=='0')&Z['listed'];newok=valid&nonst
H=np.concatenate([hc,np.where(newok,Z['adj_close'],np.nan)]);raw=np.concatenate([rawclose,Z['raw_close']]);AM=np.concatenate([np.where(ok,amt,np.nan),np.where(newok,Z['amount'],np.nan)])
AHO=np.concatenate([ho,Z['adj_open']]);AHC=np.concatenate([hc,Z['adj_close']]);guard=np.isfinite(Z['ref'])&(Z['ref']>0)&(np.abs(Z['raw_open']/Z['ref']-1)<.047)&valid
BUY=np.concatenate([buy,guard&nonst]);SELL=np.concatenate([sell,guard])
D=pd.DataFrame(H);v=np.log(D).diff().rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(AM).rolling(20,min_periods=20).median().shift(1).to_numpy();r20=(D/D.shift(20)-1).to_numpy()
elig=np.concatenate([eligible,np.isfinite(H[N:])&(liq[N:]>=1e8)&(raw[N:]>=3)&(raw[N:]<=90)&np.isfinite(v[N:])&(v[N:]>0)])
elig[d>=pd.Timestamp('2026-12-09'),:]&=~badk
primary=elig.copy();primary[N:]&=Z['status_age']<=10
# Copy 64 financial features and extend as-of only actual already published latest fields; source maximum 2026-11-13.
F=np.load(R/'dot_quarterly_fundamental_states_20270102'/'asof_features.npz');assert list(F['codes'])==C and list(F['dates'])==list(old_d.strftime('%Y-%m-%d'))
book0=F['FN271'];cf0=F['FN307'];rep0=F['report'];last=rep0[-1];age=pd.to_datetime(pd.Series(np.where(last>0,last,19000101)).astype(str),format='%Y%m%d')
repnew=np.tile(last,(len(nd),1));booknew=np.tile(book0[-1],(len(nd),1));cfnew=np.tile(cf0[-1],(len(nd),1))
for k,t in enumerate(nd):
 m=(t-age).dt.days.to_numpy()>200;repnew[k,m]=-1;booknew[k,m]=np.nan;cfnew[k,m]=np.nan
rep=np.concatenate([rep0,repnew]);book=np.concatenate([book0,booknew]);cf=np.concatenate([cf0,cfnew])
A=np.load(R/'dot_share_turnover_size_20270102'/'shares_asof.npz');T=A['total'];assert list(A['codes'])==C and list(A['dates'])==list(old_d.strftime('%Y-%m-%d'))
# Recompute exact lagged share records for 29 genuinely new dates.
GB=pq.read_table(R/'dot_tdx_gbbq_20270102'/'gbbq_latest.parquet').to_pandas();GB=GB[GB.category.isin([2,3,5,7,8,9,10])&GB.market.isin([0,1])&(GB.datetime<=20261231)].copy();GB['instrument']=np.where(GB.market==1,'sh.','sz.')+GB.code;GB['date']=pd.to_datetime(GB.datetime.astype(str),format='%Y%m%d',errors='coerce');GB['float']=GB.songgu_qianzongguben*1e4;GB['total']=GB.peigu_houzongguben*1e4;GB=GB[GB.instrument.isin(C)&GB.date.notna()&np.isfinite(GB['float'])&np.isfinite(GB.total)&(GB['float']>0)&(GB.total>=GB['float'])]
GB=GB.drop_duplicates(['instrument','date','float','total']);cnt=GB.groupby(['instrument','date']).size();GB=GB[~pd.MultiIndex.from_frame(GB[['instrument','date']]).isin(cnt[cnt>1].index)].sort_values(['instrument','date'])
Tnew=np.full((len(nd),len(C)),np.nan);Cmap={c:i for i,c in enumerate(C)}
for c,Q in GB.groupby('instrument'):
 ii=pd.DatetimeIndex(Q.date+pd.Timedelta(days=120)).searchsorted(nd,side='right')-1;m=ii>=0;Tnew[m,Cmap[c]]=Q.total.to_numpy()[ii[m]]
cap=raw*np.concatenate([T,Tnew]);er20=etf.adj.pct_change(20)
I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
ind=np.array([I.get(c[3:],'unknown') for c in C]);validind=~np.isin(ind,['unknown','66','67','68','69'])
folders=[('original','v64/data'),('E','v73/E/data'),('F','v73/F/data'),('C','v73/C/data'),('D','v73/D/data'),('V84','v84/data'),('peer72','audit72/peer/data')]
groups={};loc={}
for g,p in folders:
 au=pd.read_csv(R/p/'audit.csv',dtype={'code':str});codes=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');groups[g]=codes;loc.update({c:g for c in codes})
match={c[3:]:i for i,c in enumerate(C) if c[3:] in loc};assert len(match)==830;peer=np.array([c[3:] not in match for c in C]);assert peer.sum()==3592
def label(j,h,a):
 entry=j+1;due=entry+h;end=len(d)-1;full=due<=end
 b=BUY[entry,a];out=np.full(len(a),np.nan);st=np.zeros(len(a),bool)
 if full:
  for k in range(due,min(end,due+5)+1):
   q=b&np.isnan(out)&SELL[k,a];out[q]=AHO[k,a[q]];st[q]=True
 last=min(end,due+5) if full else end
 for k in range(last,entry-1,-1):
  q=b&~st&np.isnan(out)&np.isfinite(AHC[k,a]);out[q]=AHC[k,a[q]]
 r=np.zeros(len(a));r[b]=out[b]/AHO[entry,a[b]]-1-.006;assert np.isfinite(r).all()
 return float(r.mean()),int(b.sum()),int(st.sum()),full,last
rows=[];start=d.searchsorted('2021-01-01')
for scope,E in [('actual_status',primary)]:
 for h in [20,40]:
  for clock in [0,h//2]:
   for j in range((start+clock)%(h+1),len(d)-1,h+1):
    if j<60:continue
    date=d[j]
    if date<pd.Timestamp('2021-01-01') and j+h+1<start:per='2020_extra'
    elif date>pd.Timestamp('2026-08-06'):per='late_2026'
    else:continue
    p=E[j]&peer&np.isfinite(r20[j]);e=er20.iloc[j]
    if p.sum()<300:continue
    bb=float((r20[j,p]>0).mean());st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
    m=E[j]&validind&(rep[j]>0)&np.isfinite(book[j])&np.isfinite(cf[j])&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(r20[j])
    by=book[j]/cap[j];cy=cf[j]/cap[j];score=np.full(len(C),np.nan)
    for sec in np.unique(ind[m]):
     x=m&(ind==sec);a=np.flatnonzero(x&peer);z=np.flatnonzero(x&~peer)
     if len(a)<10 or len(z)==0:continue
     score[z]=(np.searchsorted(np.sort(by[a]),by[z],side='right')/len(a)+np.searchsorted(np.sort(cy[a]),cy[z],side='right')/len(a))/2
    for g,codes in groups.items():
     cand=[c for c in codes if c in match and np.isfinite(score[match[c]])]
     if len(cand)<10:continue
     bins=np.array_split(sorted(cand,key=lambda c:(cap[j,match[c]],c)),5)
     val=np.array([match[sorted(a,key=lambda c:(-score[match[c]],c))[0]] for a in bins]);low=np.array([match[sorted(a,key=lambda c:(v[j,match[c]],c))[0]] for a in bins])
     due=j+1+h;full=due<len(d);ef=(etf.adj_open.iloc[due] if full else etf.adj.iloc[-1])/etf.adj_open.iloc[j+1]-1-.002
     for pol,a in [('value',val),('nonbear_value',val),('nonbear_lowvol',low),('nonbear_etf',np.array([],int))]:
      active=pol=='value' or st!='bear'
      if not active:r=f=s=0
      elif pol=='nonbear_etf':r=ef;f=s=0
      else:r,f,s,_,_=label(j,h,a)
      rows.append(dict(scope=scope,period=per,h=h,clock=clock,group=g,date=str(date.date()),state=st,policy=pol,complete=full,net=r,etf=ef*active,filled=f,settled=s,seats=len(a)*active,affected=int(badk[a].sum())*active,picks=" ".join(C[k] for k in a),asof_finance=int(np.max(rep[j,a])) if len(a) else -1))
P=pd.DataFrame(rows);P.to_csv(O/'paths.csv',index=False)
Q=P.groupby(['scope','period','h','clock','date','state','policy','complete']).agg(groups=('group','size'),net=('net','mean'),etf=('etf','mean'),filled=('filled','sum'),settled=('settled','sum'),seats=('seats','sum'),affected=('affected','sum')).reset_index();Q['alpha']=Q.net-Q.etf;Q.to_csv(O/'date_summary.csv',index=False)
S=Q.groupby(['scope','period','h','clock','policy','complete']).agg(dates=('date','size'),net=('net','mean'),alpha=('alpha','mean'),filled=('filled','sum'),settled=('settled','sum'),seats=('seats','sum'),affected=('affected','sum')).reset_index();S.to_csv(O/'summary.csv',index=False)
print(S.to_string(index=False,float_format=lambda x:f'{x*100:.3f}'));(O/'result.json').write_text(json.dumps(dict(paths=len(P),dates=len(d),last=str(d[-1].date()),unique_dates=P.date.nunique()),indent=2))
