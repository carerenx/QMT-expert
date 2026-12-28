# 离线归因 python Stragety/Impulse/Impulse_v235_origin.py。无实盘，先运行V234，见V235.md。
# 各5万元，十点ETF急跌高波动五股12日、急涨滞后动量五股3日。原信号、费用、上市与成交不变。
# 只用共同结清的51段，按双方名单及该段目标归类，复核分红、库存及净额差，未模拟替补。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from block_names_core import account,group,summarize
from main_data import ROOT
from omission_core import load

SOURCE = ROOT/"v234"
OUT = ROOT/"v235"
POOLS = ("original","turn7","combined")


def run(pool):
    m = load(pool,OUT).market
    universe = set(m.codes[1:])
    assert len(universe)==105
    old = pd.read_csv(SOURCE/"blocks.csv",float_precision="round_trip")
    rows = old[(old.pool==pool)&(old["first"]!="2021-07-27")]
    assert len(rows)==102 and rows.flat.all()
    result = {}
    days = m.days.strftime("%Y-%m-%d").tolist()
    for item in rows.itertuples():
        folder = SOURCE/pool/item.rule/item.first
        result[item.rule,item.first] = account(m,folder,item,days)
    assert len(result)==102
    return universe,result


def compare(pools):
    source = pd.read_csv(SOURCE/"matched51/spreads.csv",float_precision="round_trip")
    left,ref = pools["original"]
    changes = []
    for row in source[source.other.isin(POOLS[1:])].itertuples():
        right,current = pools[row.other]
        assert len(left&right)==(66 if row.other=="turn7" else 68)
        a = ref[row.rule,row.first]
        b = current[row.rule,row.first]
        total = 0.
        for c in sorted(a.keys()|b.keys()):
            kind = group(c,left,right,a.keys(),b.keys())
            gain = a.get(c,{}).get("pnl",0.)
            cost = b.get(c,{}).get("pnl",0.)
            total += gain-cost
            changes.append(dict(other=row.other,rule=row.rule,first=row.first,stage=row.stage,mode=row.kind,
                                code=c,kind=kind,original=gain,alternative=cost,change=gain-cost))
        assert abs(total-row.delta)<1e-6
    return pd.DataFrame(changes)


def report(data):
    prior = pd.read_csv(SOURCE/"matched51/summary.csv").set_index(["other","rule"])
    result = []
    for (other,rule),block in data.groupby(["other","rule"]):
        old = prior.loc[(other,rule)]
        deltas = block.groupby("first").change.sum()
        assert len(deltas)==51 and deltas.idxmax()==old.best and abs(deltas.sum()-old.net)<1e-6
        parts = {"full":block,"except_best":block[block["first"]!=old.best],"best":block[block["first"]==old.best]}
        for key in ("stage","mode"):
            parts.update(dict(tuple(block.groupby(key))))
        for label,part in parts.items():
            stats = summarize(part.groupby("kind").change.sum())
            assert abs(part.change.sum()-stats["net"])<1e-6
            result.append(dict(other=other,rule=rule,section=label,blocks=part["first"].nunique(),**stats))
    table = pd.DataFrame(result)
    table.to_csv(OUT/"summary.csv",index=False)
    exposures = data.groupby(["other","rule","code"]).change.agg(total="sum",blocks="size").reset_index()
    exposures.to_csv(OUT/"by_code.csv",index=False)
    focus = table[table.section.isin(["full","except_best","best"])]
    print(focus[["other","rule","section","distinct","shared","both","net","share"]].round(3).to_string(index=False))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=3) as workers:
        pools = dict(zip(POOLS,workers.map(run,POOLS),strict=True))
    accounts = pd.DataFrame([dict(pool=p,rule=rule,first=first,code=c,**detail)
                             for p,(_,lookup) in pools.items() for (rule,first),records in lookup.items()
                             for c,detail in records.items()])
    accounts.to_csv(OUT/"accounts.csv",index=False)
    data = compare(pools)
    assert not data.duplicated(["other","rule","first","code"]).any()
    data.to_csv(OUT/"changes.csv",index=False)
    report(data)
