"""Exact bond P&L decomposition and same-stock signal check, no future use."""
from pathlib import Path
import argparse,pandas as pd,numpy as np
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 R=pd.read_csv(o/"daily.csv");O=pd.read_csv(o/"bond_orders.csv",dtype={"code":str});S=pd.read_csv(o/"summary.csv");E=pd.read_csv(o/"events.csv");acts=pd.read_csv(r/"dot_cross_asset_20270102"/"actions.csv",dtype={"code":str});rows=[]
 for z in S[S.policy.str.startswith("511")].itertuples():
    code=z.policy[:6];x=O[(O.start_capital==z.start_capital)&(O.scenario==z.scenario)&(O.policy==z.policy)];v=R[(R.start_capital==z.start_capital)&(R.scenario==z.scenario)&(R.policy==z.policy)];b=S[(S.start_capital==z.start_capital)&(S.scenario==z.scenario)&(S.policy=="cash")].iloc[0]
    qty=0;div=0.;gross=0.;fee=0.
    for d in v.itertuples():
      ac=acts[(acts.code==code)&(acts.date==d.date)];assert len(ac)<=1
      if len(ac):assert ac.iloc[0].split==1;div+=qty*float(ac.iloc[0].cash)
      z0=x[x.date==d.date]
      for t in z0.itertuples():qty+=int(t.side*t.qty);gross-=t.side*t.qty*t.price;fee+=t.fee;assert qty>=0
      assert qty==d.bond,(z.policy,d.date,qty,d.bond)
    final=v.bond_value.iloc[-1];pnl=gross-fee+div+final;delta=z.start_capital*(z.net-b.net);total=z.start_capital*z.net
    dates=set(E[(E.start_capital==z.start_capital)&(E.scenario==z.scenario)&(E.policy==z.policy)].date);base_dates=set(E[(E.start_capital==z.start_capital)&(E.scenario==z.scenario)&(E.policy=="cash")].date)
    rows.append(dict(capital=z.start_capital,scenario=z.scenario,policy=z.policy,events=len(dates),same_dates=dates==base_dates,bond_trade_cashflow=gross,bond_dividends=div,final_bond_value=final,bond_gross_pnl=gross+div+final,bond_fees=fee,bond_net_pnl=pnl,total_pnl=total,delta_vs_cash=delta,stock_and_timing_residual=delta-pnl))
 Q=pd.DataFrame(rows);Q.to_csv(o/"bond_pnl_attribution.csv",index=False);print(Q[(Q.capital==50000)&(Q.scenario=="joint")].round(3).to_string(index=False))
if __name__=="__main__":main()
