"""Risk and affordability reconciliation for frozen-weight experiment."""
from pathlib import Path
import sys,pandas as pd,numpy as np
p=Path(sys.argv[1]);x=pd.read_csv(p/"summary.csv");k=["date","group","mode","capital","scenario","fresh","weight_status"]
q=x.pivot(index=k,columns="arm",values=["ret","marked_dd","firstseats","cash"]).reset_index()
q.columns=["_".join(c).rstrip("_") for c in q.columns]
rows=[]
for arm in ("inverse_vol","bounded_erc"):
    q["ret_delta"]=q["ret_"+arm]-q.ret_equal
    q["dd_delta"]=q["marked_dd_"+arm]-q.marked_dd_equal
    q["seats_delta"]=q["firstseats_"+arm]-q.firstseats_equal
    for key,g in q.groupby(["capital","scenario","mode"]):
      for pe,v in [("all",g),("fresh_valid",g[g.fresh&(g.weight_status=="valid")])]:
        if len(v):rows.append(dict(capital=key[0],scenario=key[1],mode=key[2],period=pe,arm=arm,groups=len(v),ret_delta=v.groupby("date").ret_delta.mean().mean(),dd_delta=v.groupby("date").dd_delta.mean().mean(),seats_delta=v.groupby("date").seats_delta.mean().mean(),lose_seats=int((v.seats_delta<0).sum()),gain_seats=int((v.seats_delta>0).sum()),zero_equal=int((v.firstseats_equal==0).sum()),zero_candidate=int((v["firstseats_"+arm]==0).sum())))
S=pd.DataFrame(rows);S.to_csv(p/"risk_seat_diagnostics.csv",index=False)
print(S[(S.scenario=="joint")&(S.period=="fresh_valid")].round(5).to_string(index=False))

