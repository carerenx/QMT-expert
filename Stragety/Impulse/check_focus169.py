# 离线核验 python Stragety/Impulse/check_focus169.py。无实盘入口，见V169.md。
# 在E池两种排名下仅切换002150的上涨一价卖出规则，复算全账户并核对该段净损益。
import numpy as np
import pandas as pd
from main_data import ROOT,times
from capital_core import BASE,compare,folder,sample
from contribution_core import contributions
from fixed_pool_core import decisions
from intraday_risk_core import account_window,drawdown
from rank_control_core import alternate,orders
from restart_core import case
from selection_core import calendar,market_cache,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v169/focus"
CODE = "002150"


def test_case(m,cache,marks,grid,experiment,adds,rule,mask,codes):
    root = OUT/mask
    row = case(m,experiment,root,rule,50000,"confirmed",add_days=adds,
               entry_cap=.25,flat_rule="sell",flat_codes=codes)
    path = folder(root,rule,50000,"E",row["key"])
    if mask in ("all","none"):
        ref = ROOT/("v169" if mask=="all" else "v168")
        compare(path,folder(ref,rule,50000,"E",row["key"]))
    targets = experiment[0].copy()
    targets.index = targets.index.strftime("%Y-%m-%d")
    arrays,_ = account_window("E",cache,marks,m.days,grid,path,targets,50000)
    row["minute_dd"] = drawdown(np.r_[50000.,arrays["nav"]])[3]
    row["peak"] = (arrays["largest"]/arrays["nav"]).max()
    details = contributions(path,50000,cache,m.days)
    stock = details[(details.code==CODE)&details.day.between("2022-11-15","2022-12-06")]
    orders = pd.read_csv(path/"fills.csv",dtype={"code":str})
    sales = orders[(orders.code==CODE)&orders.date.between("2022-11-15","2022-12-06")&(orders.qty<0)]
    for fill in orders.itertuples():
        i = m.days.get_loc(fill.date)
        price = cache[fill.code]["bars"][i,fill.minute]
        ref = cache[fill.code]["reference"][i]
        if price[1]==price[2] and abs(price[3]/ref-1)>.045:
            assert fill.code in codes and fill.qty<0 and price[3]>ref
    if rule=="next":
        assert -sales.qty.sum()==1400 and stock.held.iloc[-1]==0
    row.update(mask=mask,rule=rule,profit=stock.profit.sum(),residual=((stock.held>0)&
               (stock.day>="2022-11-18")).sum(),last_sale=sales.date.max() if len(sales) else "",
               qty=-sales.qty.sum(),avg_price=np.average(sales.price,weights=-sales.qty) if len(sales) else 0.)
    row.pop("flat_codes")
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)["E"].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(members),OUT,marks)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}==set(marks)
    m = assemble_pool("E",members,cache,days)
    plans,signals = decisions(m)
    experiment,_,adds = sample(m,plans,signals,"20210104","continuous")
    grid = times(calendar())[-len(plans)*241:].to_numpy().reshape(-1,241)
    rankings = orders(m,signals)
    results = []
    for rule in ("original","next"):
        chosen,_ = alternate(experiment,rankings,rule,3,0)
        for mask,codes in dict(none=set(),only={CODE},others=set(members)-{CODE},all=set(members)).items():
            results.append(test_case(m,cache,marks,grid,chosen,adds,rule,mask,codes))
    table = pd.DataFrame(results)
    table.to_csv(OUT/"results.csv",index=False)
    print(table[["rule","mask","final","minute_dd","peak","profit","residual","last_sale"]].round(4).to_string(index=False))
