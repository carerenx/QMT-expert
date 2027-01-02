
"""Study 449: exact continuous ETF P&L attribution, fixed-lot counterfactual cost."""
from pathlib import Path
import argparse,importlib.util,json,hashlib,math
import numpy as np,pandas as pd
KEY=["offset","capital","pressure","policy"]
def module(p):
 s=importlib.util.spec_from_file_location("study448",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_global_vol_curve_regime_20270102"
 m=module(src/"strategy.py");base=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,_=base.load(r);m.repair_sources(r,o,cl,bars,q)
 pd.testing.assert_frame_equal(pd.read_csv(o/"source_recovery.csv"),pd.read_csv(src/"source_recovery.csv"))
 A=pd.read_csv(src/"daily.csv",dtype={"pos":str,"target":str}).fillna({"pos":"","target":""});B=pd.read_csv(src/"orders.csv",dtype={"code":str})
 D=cl.index.tolist();di={d:i for i,d in enumerate(D)};P=[];F=[];S=[];Z=[]
 for key,g in A.groupby(KEY,sort=False):
  b=B[(B.offset==key[0])&(B.capital==key[1])&(B.pressure==key[2])&(B.policy==key[3])];bm={d:v for d,v in b.groupby("date")};cap=key[1];previous=cap;prevqty=0;prevpos="";cumfee=0.;cumdrag=0.;cumovernight=0.;cumtrade=0.;sw=0;rows=[];lastcf=cap
  for x in g.itertuples():
   j=di[x.date];div=0.;q0=prevqty;opening=0.
   if prevpos:
    action=acts[prevpos].get(x.date,(0.,1.,None));dv,split,pay=action
    div=prevqty*dv;q0=math.ceil(prevqty*split-1e-8)
    opening=q0*cl.loc[x.date,prevpos]-prevqty*cl.iloc[j-1][prevpos]+div
   trade=0.;drag=0.;fees=0.;signed=0.;has_sell=False;has_buy=False
   for t in bm.get(x.date,pd.DataFrame()).itertuples():
    k=int(np.flatnonzero(m.GRID==t.minute)[0]);assert k>0 and q[t.code][j]
    reference=bars[t.code][j,k-1,3];end=cl.loc[x.date,t.code]
    drag0=t.side*t.qty*(t.price-reference);trade0=t.side*t.qty*(end-reference)
    trade+=trade0;drag+=drag0;fees+=t.fee;signed+=t.side*t.qty
    has_sell|=t.side<0;has_buy|=t.side>0
    F.append(dict(**dict(zip(KEY,key)),date=x.date,signal_date=t.signal_date,code=t.code,side=t.side,qty=t.qty,price=t.price,prior_bar_close=reference,fee=t.fee,price_drag=drag0,trade_mark=trade0))
   predicted=opening+trade-drag-fees;err=abs(x.nav-previous-predicted);assert err<1e-5,(key,x.date,err,x.nav,previous,predicted)
   assert abs(fees-x.fees)<1e-6
   cumfee+=fees;cumdrag+=drag;cumovernight+=opening;cumtrade+=trade
   cf=x.nav+cumfee+cumdrag
   assert abs(cf-(cap+cumovernight+cumtrade))<1e-5
   if has_sell and has_buy:sw+=1
   row=dict(**dict(zip(KEY,key)),date=x.date,state=x.state,nav=x.nav,opening_mark=opening,trade_mark=trade,price_drag=drag,fees=fees,pnl=predicted,error=err,cf_nav=cf,cf_ret=cf/lastcf-1,actual_ret=x.ret,fee_free_nav=x.nav+cumfee,switch_day=has_sell and has_buy)
   rows.append(row);P.append(row);previous=x.nav;prevqty=x.qty;prevpos=x.pos;lastcf=cf
  L=pd.DataFrame(rows)
  for period,v in [("all",L),("pre2024",L[L.date<"2024-01-01"]),("2024+",L[L.date>="2024-01-01"])]:
   if len(v):
    x=dict(**dict(zip(KEY,key)),period=period,days=len(v),net_pnl=v.pnl.sum()/cap,opening_mark=v.opening_mark.sum()/cap,trade_mark=v.trade_mark.sum()/cap,price_drag=v.price_drag.sum()/cap,fees=v.fees.sum()/cap,frictionless_fixed_lot=(v.opening_mark+v.trade_mark).sum()/cap,switch_days=int(v.switch_day.sum()),max_error=v.error.max())
    S.append(x)
 P=pd.DataFrame(P);F=pd.DataFrame(F);S=pd.DataFrame(S)
 for key,g in S.groupby(["offset","capital","pressure","period"]):
  d=g.set_index("policy");a0=d.loc["mapped"]
  for c in ["same300","same500","same_momentum","same_reversal","inverse","passive300","passive500"]:
   b0=d.loc[c];Z.append(dict(offset=key[0],capital=key[1],pressure=key[2],period=key[3],control=c,net_delta=a0.net_pnl-b0.net_pnl,gross_delta=a0.frictionless_fixed_lot-b0.frictionless_fixed_lot,fee_delta=a0.fees-b0.fees,price_drag_delta=a0.price_drag-b0.price_drag))
 Z=pd.DataFrame(Z);assert np.allclose(Z.net_delta,Z.gross_delta-Z.fee_delta-Z.price_drag_delta,atol=1e-10)
 for n,v in [("daily_attribution",P),("fill_attribution",F),("summary",S),("paired",Z)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(ledger_rows=len(P),fills=len(F),max_error=float(P.error.max()),daily_sha=sha(src/"daily.csv"),orders_sha=sha(src/"orders.csv"),recovered_source_exact=True,counterfactual_fixed_lots_not_compounding=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S[(S.capital==50000)&S.pressure&(S.period=="all")].round(4).to_string(index=False));print(Z[(Z.capital==50000)&Z.pressure&(Z.period=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

