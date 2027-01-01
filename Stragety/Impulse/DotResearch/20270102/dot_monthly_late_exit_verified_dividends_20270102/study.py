from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_monthly_late_exit_minute_20270102';O=R/'dot_monthly_late_exit_verified_dividends_20270102';M=json.loads((SRC/'source_manifest.json').read_text());Q=pd.read_csv(SRC/'frozen_plans_local.csv');assert len(Q)==15
A=np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz');D=pd.DatetimeIndex(pd.to_datetime(A['date'].astype(str),format='%Y%m%d'));C=list(A['codes']);cm={c:k for k,c in enumerate(C)};Z=np.load(R/'dot_baostock_status_20270102'/'verified_extended_2026.npz');nd=pd.DatetimeIndex(pd.to_datetime(Z['dates']));assert list(Z['codes'])==C;expected=list(range(571,691))+list(range(781,898))+[900]
raws={x:A[x] for x in ['open','high','low','close']}; Z={k:Z[k] for k in Z.files}
rows=[];tables={};source=[];divmap={(q['code'],pd.Timestamp(q['ex'])):q for q in json.loads((O/'dividend_evidence.json').read_text())}
for e in M['files']:
 c=e['code'];p=SRC/'raw'/(c.replace('.','')+'.json');b=p.read_bytes();assert len(b)==e['bytes'] and hashlib.sha256(b).hexdigest()==e['sha256'];q=pd.DataFrame(json.loads(b));q.day=pd.to_datetime(q.day);q[['open','high','low','close','volume','amount']]=q[['open','high','low','close','volume','amount']].astype(float);assert not q.day.duplicated().any();q['date']=q.day.dt.normalize();q['minute']=q.day.dt.hour*60+q.day.dt.minute;k=cm[c]
 for day,P in q.groupby('date'):
  if day not in nd:continue
  j=nd.get_loc(day);i=D.get_loc(day);v=sorted(P.minute.tolist())==expected;P=P.sort_values('minute');ohl=np.array([P.open.iloc[0],P.high.max(),P.low.min(),P.close.iloc[-1]]);official=np.array([raws[x][i,k] for x in ['open','high','low','close']]);m=abs(ohl-official).max()<.0051 if np.isfinite(official).all() else False;vol=P.volume.sum()/Z['actual_volume'][j,k] if Z['actual_volume'][j,k]>0 else np.nan;amt=P.amount.sum()/Z['amount'][j,k] if Z['amount'][j,k]>0 else np.nan
  window=set(range(610,631)).issubset(set(P.minute));good=bool(window and m and .99<=vol<=1.01 and .99<=amt<=1.01 and Z['raw_valid'][j,k] and Z['trading'][j,k]);rows.append(dict(code=c,date=str(day.date()),bars=len(P),complete=v,window_complete=window,ohlc_match=m,volume_ratio=vol,amount_ratio=amt,good=good))
  if good:tables[c,day]=P.set_index('minute')
U=pd.DataFrame(rows);U.to_csv(O/'daily_audit_local.csv',index=False);entry=pd.Timestamp('2026-12-01');due=pd.Timestamp('2026-12-29');a0=nd.get_loc(entry);a1=nd.get_loc(due);last=len(nd)-1;rawopen=Z['raw_open'];ref=Z['ref'];close=Z['raw_close'];res=[]
for p in Q.itertuples():
 for capital in [30000,50000]:
  for capv,slip in [(.01,.002),(.005,.003)]:
   budget=capital/10
   for c in p.picks.split():
    k=cm[c];px0=rawopen[a0,k];r0=ref[a0,k];buyok=bool(Z['raw_valid'][a0,k] and Z['trading'][a0,k] and Z['status'][a0,k]=='0' and r0>0 and abs(px0/r0-1)<.047)
    qty=0;spent=0.;entryfee=0.;sale=0.;sold=0;corp=False;missing=0;endday='';divnet=0.;price0=px0*(1+slip) if buyok else np.nan;exit_daily=np.nan;exit_moment=np.nan
    if buyok:
     qty=max(0,math.floor((budget-5)/(price0*(1+.00082))/100)*100)
     if qty:
      g=qty*price0;entryfee=max(5,g*.0003)+g*.00052;spent=g+entryfee;assert spent<=budget+1e-5
    # After entry, identify any known reference change, split or rights. Unknown corporate accounting is guarded.
    if qty:
     for j in range(a0+1,last+1):
      if Z['raw_valid'][j,k] and np.isfinite(close[j-1,k]) and abs(ref[j,k]-close[j-1,k])>.0051:
       ds=divmap.get((c,nd[j]))
       if ds is None or abs(close[j-1,k]-ref[j,k]-ds['cash'])>.0051 or pd.Timestamp(ds['pay'])>nd[-1]:corp=True
       else:divnet+=qty*ds['cash']*.8
     if not corp:
      remain=qty;gross=0.;exitfee=0.
      for j in range(a1,last+1):
       day=nd[j];data=tables.get((c,day))
       if data is None:missing+=1;continue
       r=ref[j,k]
       if not (r>0 and Z['trading'][j,k]):continue
       # same-day actual reference; at fixed 10:11 after 10:10, each next finished minute as conservative execution opportunity.
       for t in range(611,631):
        if t-1 not in data.index or t not in data.index:continue
        prev=data.loc[t-1];bar=data.loc[t]
        # Sell limit based on last completed minute with conservative guard; actual bar low minus slip cannot be below submitted floor.
        limit=math.ceil(max(prev.close*.99,r*.953)*100-1e-8)/100;px=math.floor(bar.low*(1-slip)*100+1e-8)/100
        if bar.volume<=0 or prev.volume<=0 or px<limit or bar.high==bar.low and abs(bar.close/r-1)>.045:continue
        cap_qty=int(min(prev.volume,bar.volume)*capv);n=min(remain,cap_qty//100*100)
        if n<=0:continue
        g=n*px;fee=max(5,g*.0003)+g*.00102;sale+=g-fee;sold+=n;remain-=n;endday=str(day.date())
        if remain==0:break
       if remain==0:break
      exit_daily=float(rawopen[a1,k]);exit_moment=(sale/sold if sold else np.nan)
    # Do not fabricate corporate cash or unresolved sales. mark only for diagnostics.
    if qty and corp:ret=np.nan;cashret=np.nan
    elif qty:
     mark=(qty-sold)*close[last,k] if np.isfinite(close[last,k]) else 0.;cashret=(budget-spent+sale+divnet)/budget-1;ret=(budget-spent+sale+mark+divnet)/budget-1
    else:ret=0.;cashret=0.
    res.append(dict(group=int(p.group),policy=p.policy,capital=capital,participation=capv,slip=slip,stock=c,budget=budget,bought=qty,sold=sold,spent=spent,sale=sale,entryfee=entryfee,corporate_unknown=corp,verified_dividend_net=divnet,missing_days=missing,settled=qty==sold and not corp,endday=endday,ret_mark=ret,ret_cash=cashret,exit_daily_open=exit_daily,exit_net_price=exit_moment))
P=pd.DataFrame(res);P.to_csv(O/'seats_local.csv',index=False)
out=[]
for keys,W in P.groupby(['capital','participation','slip','policy']):
 for g,X in [('ALL',W)]+list(W.groupby('group')):
  out.append(dict(zip(['capital','participation','slip','policy'],keys),group=g,seats=len(X),bought=int((X.bought>0).sum()),settled=int(X.settled.sum()),corp_unknown=int(X.corporate_unknown.sum()),missing_days=int(X.missing_days.sum()),net_mark=X.ret_mark.mean(),cash_return=X.ret_cash.mean(),verified_dividend=X.verified_dividend_net.sum(),used_budget=X.spent.sum()/X.budget.sum(),all_settled=bool(X.settled.all())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_files=len(M['files']),frozen_codes=M['frozen_count'],good_stock_days=int(U.good.sum()),stock_days=len(U),paths=len(P),unknown_corp=int(P.corporate_unknown.sum()),unsettled=int((~P.settled).sum()),entry='daily open only, not actual entry minute; strict real 10:10-10:30 window completeness, daily OHL+volume audit and issuer cash events net 20% tax; no 241-grid reconstruction'),indent=2));print(S.query("group=='ALL'").to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

