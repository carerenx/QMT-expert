"""Matched strict event proxy-account comparison; no extrapolation."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
a=Path(sys.argv[1]);p=a.parent
W=pd.read_csv(a/"event_components.csv",dtype={"code":str})
b=pd.read_csv(p/"dot_v2_market_breadth_thrust_strategy_20270102"/"event_returns.csv",dtype={"code":str})
b=b[(b.scope=="all")&(b.capital==50000)&b.pressure&b.flat];b["family"]="breadth";b["shock_date"]=b.date
s=pd.read_csv(p/"dot_v2_standardized_shock_repair_20270102"/"event_returns.csv")
s=s[(s.scope=="all")&(s.capital==50000)&s.pressure&s.flat_end&s.policy.str.startswith("repair")]
s["family"]="shock_repair";s["shock_date"]=s.date;s["state"]=s.trend;s["code"]=np.where(s.policy.eq("repair300"),"510300","510500")
E=pd.concat([b,s],ignore_index=True)[["family","state","code","shock_date","ret"]]
Q=W.merge(E,on=["family","state","code","shock_date"],validate="one_to_one");assert len(Q)==len(W)
Q["account_log"]=np.log1p(Q.ret);Q["account_minus_gross_open"]=Q.account_log-Q.hold_total
Q.to_csv(a/"matched_account_components.csv",index=False)
S=Q.groupby(["family","state","code"]).agg(n=("ret","size"),open_proxy=("hold_total","mean"),actual_net=("account_log","mean"),difference=("account_minus_gross_open","mean")).reset_index()
S.to_csv(a/"matched_summary.csv",index=False);print(S.round(5).to_string(index=False))


