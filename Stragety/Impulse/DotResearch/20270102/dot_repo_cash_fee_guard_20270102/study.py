from pathlib import Path
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_repo_cash_fee_guard_20270102';O.mkdir(exist_ok=True)
U=R/'dot_repo_cash_overlay_20270102';rate=pd.read_csv(U/'R001_daily.csv',index_col=0,parse_dates=[0]);dates=rate.index
C=pd.read_csv(R/'dot_cash_overlay_20270102'/'cash_calendar.csv',parse_dates=['day']).set_index('day');# next day's thresholds depend only on today's closed index and prior history.
rr=[];curves=[]
for capital in [20000,30000,50000]:
 p=R/'dot_pulse_capital_replay_20270102'/str(capital);Q=pd.read_csv(p/'daily.csv',parse_dates=['day']).set_index('day');B=pd.read_csv(p/'orders.csv',parse_dates=['date']);d=Q.index;lo=B.groupby('date').cash.min();prev=Q.cash.shift(1).fillna(capital);mnc=np.minimum(np.minimum(Q.cash,prev),lo.reindex(d).fillna(np.inf)).to_numpy();pos=dates.get_indexer(d);assert (pos>=0).all();sd=rate.reindex(d);lo_rate=np.maximum(sd.low.to_numpy()-.2,0);days=(dates[pos+2]-dates[pos+1]).days.to_numpy();known_next=C.reindex(d)[['need_dip','need_jump']].shift(-1).to_numpy();safe=(known_next[:,0]<-.02)&(known_next[:,1]>.02)
 cash=Q.cash.to_numpy();pc=prev.to_numpy();nav=Q.nav.to_numpy();eligible=(Q.targets==0)&(Q.due==0)&(Q.stranded==0)&(Q.missing==0)&~Q.blocked.astype(bool);eligible=eligible.to_numpy()
 for gate in ['positive_net','multi_day','safe2_positive','safe2_multi_day','safe2_5pct']:
  for fraction in [.25,.5,1.]:
   for fee,minfee in [(1e-5,0),(2e-5,0),(1e-5,5)]:
    for delay in [1,2]:
     extra=0.;due=[];trades=0;conflicts=0;mg=0.;gross=fees=0.;amountsum=0.;reject=0;peak=capital;mdd=0.
     for i,day in enumerate(d):
      for t,a,profit in due:
       if t<=i:extra+=profit
      due=[a for a in due if a[0]>i];locked=sum(x[1] for x in due)
      gap=max(0.,locked-mnc[i]-extra);mg=max(mg,gap);conflicts+=gap>1e-6
      avail=max(0.,min(cash[i],pc[i])+extra-locked);a=0.;profit=0.
      allow=eligible[i] and i+delay<len(d) and (not gate.startswith('safe2') or safe[i]) and ('multi_day' not in gate or days[i]>=2)
      if allow:
       ff=min(.05,fraction) if gate=='safe2_5pct' else fraction
       a=np.floor(max(0.,avail*ff-max(minfee,0.))/ (1000*(1+fee)))*1000;fr=max(a*fee,minfee) if a>0 else 0.;profit=a*lo_rate[i]/100*days[i]/365-fr
       if a<=0 or profit<=0 or a+fr>avail+1e-8:reject+=1;a=0.;profit=0.
       else:due.append((i+delay,a,profit));gross+=profit+fr;fees+=fr;trades+=1;amountsum+=a
      cur=nav[i]+extra+sum(a[2] for a in due);peak=max(peak,cur);mdd=min(mdd,cur/peak-1)
      if capital==50000 and fraction==1 and fee==1e-5:curves.append(dict(date=str(day.date()),gate=gate,fee=fee,minfee=minfee,delay=delay,nav=cur,base_nav=nav[i],net=profit,principal=a,gap=gap))
     assert not due;rr.append(dict(capital=capital,gate=gate,fraction=fraction,fee=fee,minfee=minfee,delay=delay,trades=trades,conflicts=conflicts,max_gap=mg,gross=gross,fees=fees,net=extra,rejected=reject,principal_sum=amountsum,cagr=(nav[-1]+extra)/capital,annual=((nav[-1]+extra)/capital)**(252/len(d))-1,base_annual=(nav[-1]/capital)**(252/len(d))-1,dd=mdd))
S=pd.DataFrame(rr);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(curves).to_csv(O/'selected_curves.csv',index=False);(O/'result.json').write_text(json.dumps(dict(accounts=len(S),fixed_pricing='daily actual low minus 0.2 percentage point conditional stress proxy, not actual order quote',fee_gate='positive expected after fee using assumed rate, known actual calendar; safety derived from only previous close'),indent=2));print(S.query("capital==50000 and fraction==1 and fee==.00001")[['gate','minfee','delay','trades','conflicts','max_gap','net','annual','dd']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

