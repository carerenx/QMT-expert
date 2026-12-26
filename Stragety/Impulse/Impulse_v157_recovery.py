# 离线分钟验证 python Stragety/Impulse/Impulse_v157_recovery.py。无实盘入口，见 V157.md。
# 10点510300十日跌超4%优先选五只20日高波动股持12日，三日涨超2.5%选滞后动量五股3日。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿，到期再评估，纯退出最长60分钟。
# 急跌前三日半预算，第3日宽基收盘高于第1日10点调整价则第4日按等权差额加仓一次。
import numpy as np
import pandas as pd
from fixed_pool_core import decisions,simulate
from intraday_risk_core import account,drawdown,measure
from main_data import ROOT,times
from selection_core import market_cache,calendar,assemble_pool
from recovery_core import budgets
from validation_core import check_lock

OUT = ROOT/"v157"


def members():
    table = pd.read_csv(ROOT/"v147/members.csv",dtype=str)
    pools = {k:table[k].tolist() for k in ("original","combined","turn7")}
    for k in ("E","F"):
        audit = pd.read_csv(ROOT/"v73"/k/"data/audit.csv",dtype={"code":str})
        pools[k] = audit.loc[audit.accepted & audit.code.ne("510300"),"code"].tolist()
        assert set(pools[k]).isdisjoint(pools["original"])
    assert len(pools["E"])==134 and len(pools["F"])==123 and set(pools["E"]).isdisjoint(pools["F"])
    return pools


def check_plans(plans,pool):
    if pool in ("E","F"):
        path = ROOT/"v81"/pool/"base/targets.csv"
    else:
        path = ROOT/"v147"/(pool+"_targets.csv")
    old = pd.read_csv(path,index_col=0,parse_dates=True,dtype=str)
    assert plans.index.equals(old.index)
    if pool in ("E","F"):
        old.iloc[:2,:] = "cash"
    assert plans.values.tolist()==old.values.tolist(),pool


def validate_inputs(m,table,arms):
    assert len(table)==23 and table.complete.sum()==22
    for item in table.itertuples():
        i = m.days.get_loc(item.day)
        assert m.days[i+2]==item.asof and m.days[i+3]==item.refill
        start = m.adjusted.iloc[i-1,0]*m.bars[i,30,0,3]/m.reference[i,0]
        move = m.adjusted.iloc[i+2,0]/start-1
        assert abs(item.change-move)<1e-10 and abs(move)>1e-12
        assert (item.refill in arms["confirmed"][1])==(move>0)
    assert len(arms["fixed"][1])==len(table)


def verify_baseline(pool,arm,name,key):
    if pool in ("E","F") or arm not in ("full","half"):
        return
    original = pool+("_half" if arm=="half" else "")
    for f in ("orders.csv","fills.csv","daily.csv"):
        old = pd.read_csv(ROOT/"v147/strict/10"/original/key/f,dtype={"code":str})
        current = pd.read_csv(OUT/"strict/10"/name/key/f,dtype={"code":str})
        pd.testing.assert_frame_equal(old,current,rtol=0,atol=1e-7)


def replay(m,cache,marks,days,grid,output):
    pool = m.pool
    plans,signals = decisions(m)
    check_plans(plans,pool)
    arms,events = budgets(m,plans,signals)
    validate_inputs(m,events,arms)
    events.to_csv(OUT/(pool+"_decisions.csv"),index=False)
    cut = int((plans.index.year<=2025).sum())
    for rule,config in arms.items():
        limits = config[0]
        add_days = config[1]
        name = pool+"_"+rule
        m.pool = name
        plans.to_csv(OUT/(name+"_targets.csv"))
        for stress in (True,False):
            row = simulate(m,plans,OUT,stress,"strict",10,baseline=pool+"_full",limits=limits,add_days=add_days)
            verify_baseline(pool,rule,name,row["key"])
            arrays,df = account(name,cache,marks,days,grid,OUT,row["key"])
            risk = measure(name,arrays,df,grid)
            assert abs(risk["close_dd"]+row["dd"])<1e-8 and abs(row["final"]-risk["final"])<1e-5
            prefix = np.r_[30000.,arrays["nav"][:cut*241]]
            row.update(universe=pool,rule=rule,minute_dd=risk["minute_dd"],peak=risk["peak"],
                       trough=risk["trough"],low_return=risk["worst"],days5=risk["days5"],
                       dd_2025=drawdown(prefix)[3],until_2025=prefix[-1],added=len(add_days))
            output.append(row)
        pd.DataFrame(output).to_csv(OUT/"results.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = members()
    pd.DataFrame({k:pd.Series(v) for k,v in pools.items()}).to_csv(OUT/"members.csv",index=False)
    codes = set().union(*pools.values())
    marks = {}
    cache,days = market_cache(codes,OUT,marks=marks)
    assert set(cache)==set(marks)==codes|{"510300"} and len(codes)==400
    for c in marks:
        assert marks[c]["price"].shape==(len(days),241)
        assert np.array_equal(marks[c]["price"][:,-1],cache[c]["close"])
    print("coverage",len(cache),days[0],days[-1],flush=True)
    index = times(calendar())
    grid = index[index.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    output = []
    for k,codes in pools.items():
        m = assemble_pool(k,codes,cache,days)
        replay(m,cache,marks,days,grid,output)
        del m
    assert len(output)==40
