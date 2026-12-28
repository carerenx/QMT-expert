# 离线补充检查 python Stragety/Impulse/Impulse_v234_extension.py。先跑V234重开，后跑check_resets234.py。
# 2021-07-27急跌段至8月13日仍未清，另追踪至下段前。原目标、费用、25%买入上限及纯退出60分钟不变。
# 保留8月12日未清的两条E池账本，保证此前路径一致，禁止按收盘价虚拟成交。无实盘，见V234.md。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from block_reset_core import CAPITAL,base_for,measure,settled
from block_spread_core import comparisons
from capital_core import POOLS
from main_data import ROOT
from omission_core import load
from paired_replay_core import simulate

SOURCE = ROOT/"v234"
OUT = SOURCE/"tail"
FIRST = "2021-07-27"
CUT = "2021-08-12"
NEXT = "2021-08-13"
LAST = "2021-08-24"


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    assert m.days.get_loc(CUT)+1==m.days.get_loc(NEXT)
    assert str(m.days[m.days.get_loc(LAST)+1].date())=="2021-08-25"
    rows = []
    for rule in ("strict","sell"):
        base,_ = base_for(pool,rule)
        old = pd.read_csv(SOURCE/"blocks.csv",float_precision="round_trip")
        item = old[(old.pool==pool)&(old.rule==rule)&(old["first"]==FIRST)]
        assert len(item)==1 and item.end.iloc[0]==CUT
        row = item.iloc[0].to_dict()
        assert bool(row["flat"])==(pool!="E")
        dest = OUT/pool/rule/FIRST
        dest.mkdir(exist_ok=True,parents=True)
        for label,cash in (("prior",row["opening"]),("fixed",CAPITAL)):
            with TemporaryDirectory(dir=dest) as tmp:
                frames = simulate(Path(tmp)/"day.db",m,rule,FIRST,capital=cash,through=LAST)
            for k,table in frames.items():
                key = "date" if "date" in table else "day"
                if key=="date":
                    table = table.assign(date=table.date.dt.strftime("%Y-%m-%d"))
                if label=="prior":
                    ref = base[k]
                    expected = ref[ref[key].between(FIRST,LAST)].reset_index(drop=True)
                else:
                    original = SOURCE/pool/rule/FIRST/(k+".csv")
                    expected = pd.read_csv(original,dtype={"code":str},keep_default_na=False,float_precision="round_trip")
                    table = table.loc[table[key]<=CUT].reset_index(drop=True)
                pd.testing.assert_frame_equal(table,expected,check_exact=True,check_dtype=False)
            follow = frames["minutes"].set_index("day").loc[NEXT:]
            assert follow.index[-1]==LAST and follow["mode"].eq("cash").all() and follow.picks.eq("").all()
            balances = frames["daily"].set_index("day").loc[NEXT:]
            if label=="prior" or pool!="E":
                assert follow.orders.sum()==follow.fills.sum()==0 and all(settled(r) for r in balances.itertuples())
            else:
                assert not settled(balances.loc[NEXT]) and not settled(balances.loc["2021-08-16"])
                assert all(settled(r) for r in balances.loc["2021-08-17":].itertuples())
            assert settled(frames["daily"].iloc[-1])
        if pool=="E":
            fills = frames["fills"]
            extra = fills[fills.date>pd.Timestamp(CUT)]
            assert extra.date.tolist()==[pd.Timestamp("2021-08-17")]
            assert extra.code.tolist()==["601566"] and extra.qty.tolist()==[-100]
            change = -float((extra.price*extra.qty+extra.fee).sum())
            assert abs(row["cash"]+change-frames["daily"].cash.iloc[-1])<1e-6
            print(rule,extra.to_string(index=False),flush=True)
        else:
            assert abs(row["cash"]-frames["daily"].cash.iloc[-1])<1e-6
        row.update(measure(inputs,dest,frames))
        row["end"] = LAST
        row["days"] += len(balances)
        row["next_flat"] = settled(balances.loc[NEXT])
        row["next_nav"] = balances.at[NEXT,"nav"]
        row["cleared"] = next(r.Index for r in balances.itertuples() if settled(r)) if pool=="E" else CUT
        rows.append(row)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    base = pd.read_csv(SOURCE/"blocks.csv",float_precision="round_trip")
    keep = base[base["first"]!=FIRST]
    assert len(keep)==510 and keep.flat.all()
    comparisons(keep,SOURCE/"matched51")
    with ProcessPoolExecutor(max_workers=5) as workers:
        new = pd.DataFrame([row for group in workers.map(run,POOLS) for row in group])
    assert len(new)==10 and new.flat.all() and new.next_flat.sum()==8
    new.to_csv(OUT/"detail.csv",index=False)
    print(new[["pool","rule","next_flat","next_nav","cleared","cash"]].to_string(index=False))
