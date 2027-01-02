from pathlib import Path
import pandas as pd,json,numpy as np
O=Path('research/dot_dynamic_constituent_independent_hf_20270102');A=pd.read_csv(O/'tdx_window_daily.csv',dtype={'code':str});Q=pd.read_csv(O/'qtrade_status_window.csv',dtype={'instrument':str,'is_st':str,'tradestatus':str});Q=Q.rename(columns={'instrument':'symbol','open':'q_open','high':'q_high','low':'q_low','close':'q_close','preclose':'q_preclose','amount':'q_amount','volume':'q_volume'});assert not Q[['symbol','date']].duplicated().any()
Z=A.merge(Q,on=['symbol','date'],how='left',validate='one_to_one',indicator=True);Z['present']=Z._merge=='both';Z['raw_match']=np.max(np.abs(Z[['open','high','low','close']].to_numpy()-Z[['q_open','q_high','q_low','q_close']].to_numpy()),axis=1)<=.0051;Z['ref_match']=(Z.reference-Z.q_preclose).abs()<=.0051;Z['status_known']=Z.is_st.isin(['0','1']);Z['advisory_nonst_trade']=Z.present&Z.raw_match&(Z.tradestatus=='1')&(Z.is_st=='0')&(Z.list_state=='LISTED');Z.drop(columns='_merge').to_csv(O/'status_crosscheck.csv',index=False)
W=pd.read_csv(O/'frozen_windows.csv',dtype={'code':str});K=W.merge(Z[['symbol','date','present','raw_match','ref_match','advisory_nonst_trade','is_st','historical_pit_certified']],on=['symbol','date'],how='left');K.to_csv(O/'frozen_status_crosscheck.csv',index=False)
R=[];cal=sorted(pd.read_csv('data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
for key,T in W.groupby(['date','group']):
 a,g=key;states=[];unknown=0;flagged=0
 for z in T.itertuples():
  V=Z[(Z.symbol==z.symbol)&(Z.date>=a)&(Z.date<=z.last)]
  if V.empty:states.append(False);continue
  states.append(bool(V.advisory_nonst_trade.all()));unknown+=int((~V.present).sum());flagged+=int((V.is_st=='1').sum())
 R.append(dict(date=a,group=g,status_all_days=all(states),status_unknown_days=unknown,status_st_days=flagged))
pd.DataFrame(R).to_csv(O/'group_advisory_status.csv',index=False);res=dict(window_rows=len(Z),present=int(Z.present.sum()),raw_match=int(Z.raw_match.sum()),ref_match=int(Z.ref_match.sum()),known_nonst_trade=int(Z.advisory_nonst_trade.sum()),known_ST=int((Z.is_st=='1').sum()),frozen_seats=len(K),frozen_present=int(K.present.sum()),frozen_nonst=int(K.advisory_nonst_trade.sum()),fully_covered_groups=sum(x['status_all_days'] for x in R),historical_pit_certified=Z.historical_pit_certified.astype(str).value_counts().to_dict(),note='qtrade status advisory not independent BaoStock exact; retain this distinction')
(O/'status_audit_result.json').write_text(json.dumps(res,indent=2));print(res,flush=True)
