from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_cash_overlay_20270102';dates=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_tdx_daily_20270102'/'official_fixed_2020_2026.npz')['date'].astype(str),format='%Y%m%d'))
rates={k:pd.read_csv(O/(k+'_daily.csv'),parse_dates=[0],index_col=0) for k in ['GC001','R001']};assert all(r.index.equals(dates) for r in rates.values())
# R001 minimum 1000 throughout (historical rule), use only R001 across all sample; SSE 1000 valid from 2022-05-16? use conservatively 2023+ only.
# 1-day contractual maturity next exchange day, economic interest actual days first settlement to following settlement.
# Base equity trades fixed exactly; don't add repo interest to equity order sizing. Extra interest kept in repo overlay separate.
rows=[];sumr=[]
for capital in [20000,30000,50000]:
 p=R/'dot_pulse_capital_replay_20270102'/str(capital);Q=pd.read_csv(p/'daily.csv',parse_dates=['day']).set_index('day');B=pd.read_csv(p/'orders.csv',parse_dates=['date']);d=Q.index;assert dates.get_indexer(d).min()>=0
 # cash checkpoints taken from actual simulated order log, prior and same day closing cash.
 lo=B.groupby('date').cash.min();mincash=np.minimum(Q.cash,Q.cash.shift(1).fillna(capital));mincash=np.minimum(mincash,lo.reindex(d).fillna(np.inf))
 for product in ['R001','GC001_2023_on']:
  rate=rates['R001' if product=='R001' else 'GC001']
  for scope in ['flat_only','all_idle']:
   for fraction in [.25,.5,1.]:
    for ref in ['low','close','low_minus_20bp']:
     for fee,min_fee in [(1e-5,0),(2e-5,0),(1e-5,5)]:
      for delay in [1,2]:
       extra=0.;due=[];trades=0;conflicts=0;maxgap=0.;gross=0.;fees=0.;lockmax=0.;amount_sum=0.;skip=0
       for i,day in enumerate(d):
        # In scenario one, previous principal usable before actual equity trades; delay2 is a stress, not broker fact.
        released=[a for a in due if a[0]<=i]
        for _,principal,profit in released:extra+=profit
        due=[a for a in due if a[0]>i];locked=sum(x[1] for x in due)
        gap=max(0.,locked-mincash.iloc[i]-extra);conflicts+=gap>1e-6;maxgap=max(maxgap,gap)
        # never add equity capital; analyze delayed scenario without assuming original trades feasible when gaps occur.
        cur=Q.iloc[i];available=max(0.,min(cur.cash,Q.cash.iloc[i-1] if i>0 else capital)+extra-locked)
        eligible=not bool(cur.blocked) and cur.missing==0 and cur.stranded==0 and cur.due==0 and (scope!='flat_only' or cur.targets==0)
        a=0.;profit=0.;fr=0.;m=dates.get_loc(day)
        if i+delay<len(d) and m+2<len(dates) and eligible and (product=='R001' or day>=pd.Timestamp('2023-01-01')) and rate.loc[day,'valid']:
         z=rate.loc[day];r=float(z['low' if ref=='low_minus_20bp' else ref]);r=max(0.,r-.2) if ref=='low_minus_20bp' else r;interest_days=(dates[m+2]-dates[m+1]).days;assert interest_days>=1
         # No future prices / equities. Day low and published close are scenario pricing diagnostics, not available executable quote.
         a=np.floor(available*fraction/(1000*(1+fee)))*1000
         if a>0:
          fr=max(a*fee,min_fee);profit=a*r/100*interest_days/365-fr
          if not np.isfinite(profit) or a+fr>available+1e-6:skip+=1;a=0.;profit=0.;fr=0.
         if a>0:
          due.append((i+delay,a,profit));gross+=profit+fr;fees+=fr;trades+=1;amount_sum+=a
        locked=sum(x[1] for x in due);lockmax=max(lockmax,locked);nav=float(cur.nav+extra+sum(x[2] for x in due));rows.append(dict(capital=capital,product=product,scope=scope,fraction=fraction,rate_ref=ref,fee=fee,minfee=min_fee,delay=delay,date=str(day.date()),nav=nav,base_nav=cur.nav,principal=a,interest_net=profit,locked=locked,available=available,gap=gap))
       assert not due
       sumr.append(dict(capital=capital,product=product,scope=scope,fraction=fraction,rate_ref=ref,fee=fee,minfee=min_fee,delay=delay,trades=trades,conflicts=conflicts,max_gap=maxgap,principal_sum=amount_sum,gross=gross,fees=fees,net=extra,net_ann_cap=extra/capital*252/len(d),end_nav=Q.nav.iloc[-1]+extra,base_end_nav=Q.nav.iloc[-1],lockmax=lockmax,skip=skip))
S=pd.DataFrame(sumr);S.to_csv(O/'summary.csv',index=False);P=pd.DataFrame(rows)
# Curves only for fixed core fee and conservative 3/5w comparisons; aggregate all arms monthly to constrain file.
P[P.fee.eq(1e-5)&P.minfee.eq(0)&P.rate_ref.isin(['low','low_minus_20bp'])].to_csv(O/'selected_curves.csv',index=False)
P['month']=P.date.str[:7];M=P.groupby(['capital','product','scope','fraction','rate_ref','fee','minfee','delay','month']).agg(net=('interest_net','sum'),principal=('principal','sum'),gap_days=('gap',lambda x:int((x>0).sum())),max_gap=('gap','max'),nav=('nav','last')).reset_index();M.to_csv(O/'monthly_summary.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(accounts=len(S),days=len(P),base_accounts=3,rate_days=len(dates),strict_release_assumption='one-day maturity principal usable by next session 10:00; must verify broker, two-day delay stress'),indent=2))
print(S.query("capital==50000 and product=='R001' and scope=='flat_only' and fee==.00001 and minfee==0")[['fraction','rate_ref','delay','trades','conflicts','max_gap','net','net_ann_cap']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

