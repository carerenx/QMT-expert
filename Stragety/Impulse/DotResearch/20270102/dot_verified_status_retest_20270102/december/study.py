from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';NEW=R/'dot_tdx_daily_20270102';OUT=R/'dot_verified_status_retest_20270102'/'december'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT;Eall=ns['F']['510300']
# Retain enough history for frozen 60-day risk/20-day salience calculations.
start=len(d)-150;old_dates=d[start:];Z=np.load(R/'dot_baostock_status_20270102'/'verified_extended_2026.npz');assert list(Z['codes'])==C
nd=pd.DatetimeIndex(pd.to_datetime(Z['dates']));d=old_dates.append(nd);etf=Eall.reindex(d);assert etf.adj.notna().all()
bad=set(json.loads((NEW/'adjustment_disagreement_local.json').read_text()));badk=np.array([c in bad for c in C])
newvalid=Z['raw_valid']&np.isfinite(Z['adj_close'])&np.isfinite(Z['adj_open']);nonst=(Z['status']=='0')&Z['listed'];newok=newvalid&nonst&~badk
H=np.concatenate([hc[start:],np.where(newok,Z['adj_close'],np.nan)]);raw=np.concatenate([rawclose[start:],Z['raw_close']]);AM=np.concatenate([np.where(ok[start:],amt[start:],np.nan),np.where(newok,Z['amount'],np.nan)])
AHO=np.concatenate([ho[start:],Z['adj_open']]);AHC=np.concatenate([hc[start:],Z['adj_close']]);N=len(old_dates);assert len(nd)==29
guard=np.isfinite(Z['ref'])&(Z['ref']>0)&(np.abs(Z['raw_open']/Z['ref']-1)<.047)&newvalid
BUY=np.concatenate([buy[start:],guard&nonst&~badk]);SELL=np.concatenate([sell[start:],guard&~badk])
D=pd.DataFrame(H);Y=np.log(D).diff();v=Y.rolling(20,min_periods=20).std().shift(1).to_numpy();liq=pd.DataFrame(AM).rolling(20,min_periods=20).median().shift(1).to_numpy();r5=(D/D.shift(5)-1).to_numpy();r20=(D/D.shift(20)-1).to_numpy();r60=(D/D.shift(60)-1).to_numpy();old10=(D.shift(10)/D.shift(20)-1).to_numpy()
elig=np.isfinite(H)&(liq>=1e8)&(raw>=3)&(raw<=90)&np.isfinite(v)&(v>0)&np.isfinite(r5);primary=elig.copy();primary[N:]&=Z['status_age']<=10
M=np.log(etf.adj).diff().to_numpy();X=pd.DataFrame(np.where(Y.notna(),M[:,None],np.nan));roll=lambda z:z.rolling(60,min_periods=50).mean().shift(1).to_numpy();my=roll(Y);mx=roll(X);vx=np.maximum(roll(X*X)-mx*mx,1e-12);cov=roll(X*Y)-mx*my;systemic=cov/np.sqrt(vx)
I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;IND=np.array([I.get(c[3:],'') for c in C]);daily=Y.to_numpy();er20=etf.adj.pct_change(20)
raw10=Eall.adj.pct_change(10);raw3=Eall.adj.pct_change(3);cash_by={};pulse_by={};remain=0
for date in Eall.index:
 if remain>0:cash_by[date]=False;remain-=1
 elif raw10.loc[date]<-.04:cash_by[date]=False;pulse_by[date]='dip';remain=11
 elif raw3.loc[date]>.025:cash_by[date]=False;pulse_by[date]='jump';remain=2
 else:cash_by[date]=True
def label(j,h,a):
 entry=j+1;due=entry+h;last=min(len(d)-1,due+5);b=BUY[entry,a];out=np.full(len(a),np.nan);st=np.zeros(len(a),bool)
 for k in range(due,last+1):
  q=b&np.isnan(out)&SELL[k,a];out[q]=AHO[k,a[q]];st[q]=True
 miss=b&~st
 for k in range(last,entry-1,-1):
  q=miss&np.isnan(out)&np.isfinite(AHC[k,a]);out[q]=AHC[k,a[q]]
 r=np.zeros(len(a));r[b]=out[b]/AHO[entry,a[b]]-1-.006;assert np.isfinite(r).all()
 return float(r.mean()),int(b.sum()),int(st.sum())
rows=[];anchor=d.get_loc('2026-12-09')
for scope,eligible in [('actual_status',primary)]:
 for g in range(5):
  target=np.flatnonzero((G==g)&(IND!=''));res=np.full((len(d),len(target)),np.nan);sal=res.copy()
  for k in sorted(set(IND)-{''}):
   p=np.flatnonzero((G!=g)&(IND==k));q=np.flatnonzero(IND[target]==k)
   if len(p)<10 or not len(q):continue
   U=np.where(eligible[:,p],daily[:,p],np.nan);cnt=np.isfinite(U).sum(axis=1);med=np.nanmedian(U,axis=1);mad=np.nanmedian(np.abs(U-med[:,None]),axis=1);rr=daily[:,target[q]]-med[:,None];rr[cnt<10,:]=np.nan;res[:,q]=rr;sal[:,q]=np.abs(rr)/np.maximum(mad[:,None],.005)
  sm=pd.DataFrame(sal).rolling(20,min_periods=15).mean().to_numpy();sr=pd.DataFrame(res).rolling(20,min_periods=15).sum().to_numpy()
  for h,clocks in [(5,[0,2]),(12,[0,6])]:
   for clock in clocks:
    for j in range(anchor+clock,len(d)-h-1,h+1):
     p=eligible[j]&(G!=g)&np.isfinite(r20[j]);i=np.flatnonzero(eligible[j,target]&np.isfinite(sm[j])&np.isfinite(sr[j])&np.isfinite(r60[j,target]))
     if p.sum()<300 or len(i)<40:continue
     bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.6 else 'bear' if e<0 and bb<=.4 else 'mixed'
     order=i[np.argsort(sm[j,i],kind='stable')];lo=order[:len(order)//3];hi=order[-len(order)//3:]
     choose=lambda ix,sg:target[np.array(sorted(ix,key=lambda k:(sg*sr[j,k],C[target[k]]))[:5])]
     A=dict(low_winner=choose(lo,-1),high_winner=choose(hi,-1),high_loser=choose(hi,1),lowvol=np.array(sorted(target[i],key=lambda k:(v[j,k],C[k]))[:5]),reversal=np.array(sorted(target[i],key=lambda k:(r5[j,k]/v[j,k],C[k]))[:5]),momentum=np.array(sorted(target[i],key=lambda k:(-r60[j,k]/v[j,k],C[k]))[:5]))
     ef=etf.adj_open.iloc[j+h+1]/etf.adj_open.iloc[j+1]-1-.002
     for arm,a in A.items():
      r,f,s=label(j,h,a);rows.append(dict(scope=scope,h=h,clock=clock,group=g,date=str(d[j].date()),state=st,cash=cash_by[d[j]],policy=arm,net=r,etf=ef,filled=f,settled=s,n=5))
     arm='low_winner' if st=='bull' else 'high_loser' if st=='mixed' else 'cash'
     r,f,s=label(j,h,A[arm]) if arm!='cash' else (0.,0,0)
     rows.append(dict(scope=scope,h=h,clock=clock,group=g,date=str(d[j].date()),state=st,cash=cash_by[d[j]],policy='frozen_state',net=r,etf=ef*(arm!='cash'),filled=f,settled=s,n=5 if arm!='cash' else 0))
     arm=arm if cash_by[d[j]] else 'cash';r,f,s=label(j,h,A[arm]) if arm!='cash' else (0.,0,0)
     rows.append(dict(scope=scope,h=h,clock=clock,group=g,date=str(d[j].date()),state=st,cash=cash_by[d[j]],policy='frozen_cash_state',net=r,etf=ef*(arm!='cash'),filled=f,settled=s,n=5 if arm!='cash' else 0))
  # Frozen daily analogue of actual broad-index pulses; actual jump analogue uses older ten-day cumulative return, not prior-10 volatility.
  for date,st in pulse_by.items():
   if date<d[anchor] or date not in d:continue
   j=d.get_loc(date);h=12 if st=='dip' else 3
   if j+h+1>=len(d):continue
   rank=v[j] if st=='dip' else old10[j];i=np.flatnonzero(eligible[j]&(G==g)&np.isfinite(rank)&np.isfinite(systemic[j]))
   if len(i)<30:continue
   A=dict(pulse_base=np.array(sorted(i,key=lambda k:(-rank[k],C[k]))[:5]),pulse_high_systemic=np.array(sorted(i,key=lambda k:(-systemic[j,k],C[k]))[:5]))
   ef=etf.adj_open.iloc[j+h+1]/etf.adj_open.iloc[j+1]-1-.002
   for arm,a in A.items():
    r,f,s=label(j,h,a);rows.append(dict(scope=scope,h=h,clock=-1,group=g,date=str(date.date()),state=st,cash=False,policy=arm,net=r,etf=ef,filled=f,settled=s,n=5))
P=pd.DataFrame(rows);P.to_csv(O/'group_paths.csv',index=False);S=P.groupby(['scope','h','clock','policy','date','state'],dropna=False).agg(groups=('group','size'),net=('net','mean'),etf=('etf','mean'),filled=('filled','sum'),settled=('settled','sum'),seats=('n','sum')).reset_index();S['alpha']=S.net-S.etf;S.to_csv(O/'date_summary.csv',index=False)
U=S.groupby(['scope','h','clock','policy']).agg(dates=('date','size'),net=('net','mean'),alpha=('alpha','mean'),filled=('filled','sum'),settled=('settled','sum'),seats=('seats','sum')).reset_index();U.to_csv(O/'summary.csv',index=False);print(U.to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print('pulses',[(str(t.date()),s) for t,s in pulse_by.items() if t>=d[anchor]])
(O/'result.json').write_text(json.dumps(dict(paths=len(P),first_signal=str(d[anchor].date()),last=str(d[-1].date()),new_price_dates=int((nd>pd.Timestamp('2026-12-09')).sum()),excluded_adjustment_mismatch=len(bad)),indent=2))
