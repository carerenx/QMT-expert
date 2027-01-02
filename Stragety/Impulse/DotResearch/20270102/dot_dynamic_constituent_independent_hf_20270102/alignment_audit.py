from pathlib import Path
import pandas as pd,numpy as np,json
O=Path('research/dot_dynamic_constituent_independent_hf_20270102')
S=pd.read_csv(O/'hf_signal_crosscheck.csv',dtype={'code':str});rows=[]
for sym,G in S.groupby('symbol'):
 T=pd.read_parquet(O/'windows'/(sym+'.parquet'));T['time']=T.timestamp.dt.strftime('%H:%M')
 for a in G.itertuples():
  V=T[T.date==a.date].sort_values('timestamp').reset_index(drop=True)
  for time in ['09:58','09:59','10:00','10:01','10:02']:
   ix=V.index[V.time==time]
   if len(ix)!=1:continue
   j=ix[0];p=V.close.iloc[j];v=V.volume.iloc[j-4:j+1].sum() if j>=4 else np.nan;pdif=abs(p-a.price_frozen);vdif=abs(v/a.vol_frozen-1)
   rows.append(dict(symbol=sym,date=a.date,group=a.group,offset=time,price_frozen=a.price_frozen,actual=p,price_diff=pdif,volume_rel=vdif,price_exact=pdif<=.0051,price_tick=pdif<=.0101,volume_match=vdif<=.01,both_exact=pdif<=.0051 and vdif<=.01,both_tick=pdif<=.0101 and vdif<=.01))
Q=pd.DataFrame(rows);Q.to_csv(O/'time_alignment.csv',index=False);A=Q.groupby('offset').agg(seats=('symbol','size'),price_exact=('price_exact','sum'),price_one_tick=('price_tick','sum'),volume_match=('volume_match','sum'),joint_exact=('both_exact','sum'),joint_one_tick=('both_tick','sum')).reset_index();A.to_csv(O/'time_alignment_summary.csv',index=False);print(A.to_string(index=False),flush=True)
