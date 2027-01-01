from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_ths_minute_probe_20270102';p=O/'510300_2026-08-07_2026-12-31.csv';Q=pd.read_csv(p,parse_dates=['time','date']);days=pd.DatetimeIndex(Q.date.unique());assert len(days)==53;ts=pd.DatetimeIndex(Q.time);assert (days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit='m')).equals(ts)
ns={};src=R/'dot_etf_new_time_20270102'/'study.py';exec(compile(src.read_text(encoding='utf8').split('common=pd.DatetimeIndex')[0],'etf_reader','exec'),ns);F=ns['F']['510300'];D=Q.groupby('date').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),volume=('volume','sum'),amount=('amount','sum'));J=D.join(F[['open','high','low','close','volume','amount']],lsuffix='_ths',rsuffix='_other');assert (abs(J[['open_ths','high_ths','low_ths','close_ths']].to_numpy()-J[['open_other','high_other','low_other','close_other']].to_numpy()).max(1)<.00051).all()
ten=Q[Q.time.dt.strftime('%H:%M')=='10:00'].set_index('date');z=ten.close*F.adj.reindex(days)/F.close.reindex(days);r10=z/F.adj.shift(9).reindex(days).shift(0)-1 # native uses 9 previous ratios plus current -> from t-10 close; check below.
r10=z/F.adj.shift(10).reindex(days)-1;r3=z/F.adj.shift(3).reindex(days)-1
state0=set([('cash',0)]+[('dip',v) for v in range(12)]+[('jump',v) for v in range(3)])
out=[];state=state0
for i,dd in enumerate(days):
 dip=bool(r10.iloc[i]<-.04);jump=bool(r3.iloc[i]>.025) and not dip;new=set();fresh=[]
 for mode,left in state:
  if left:new.add((mode,left-1));fresh.append(False)
  else:
   # Until 105 actual eligibility is checked, assume either valid ≥5 or no fresh when raw threshold crossed.
   if dip:new.add(('dip',11));new.add(('cash',0));fresh.append(True)
   elif jump:new.add(('jump',2));new.add(('cash',0));fresh.append(True)
   else:new.add(('cash',0));fresh.append(False)
 out.append(dict(date=str(dd.date()),price10=float(ten.close.loc[dd]),volume10=float(ten.volume.loc[dd]),r10=float(r10.iloc[i]),r3=float(r3.iloc[i]),raw='dip' if dip else 'jump' if jump else 'none',possible_before=len(state),possible_after=len(new),all_can_start=all(fresh),any_can_start=any(fresh),certain_flat_before=all(left==0 for mode,left in state),states_after=';'.join(f'{m}:{n}' for m,n in sorted(new))))
 state=new
S=pd.DataFrame(out);S.to_csv(O/'new_etf_trigger_audit.csv',index=False);print(S[(S.raw!='none')|S.certain_flat_before][['date','price10','r10','r3','raw','possible_before','possible_after','certain_flat_before','all_can_start']].to_string(index=False,float_format=lambda x:f'{x:.5f}'));print('first',days[0],len(days),'all exact OHLC',len(J));print('states end',state,flush=True)

