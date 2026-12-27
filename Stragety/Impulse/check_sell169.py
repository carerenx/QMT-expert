# 离线核验 python Stragety/Impulse/check_sell169.py。无实盘入口，见V169.md。
# 比较V168和V169相同目标，核查首个新增卖出及其当分钟量价。所有新路径已通过独立分笔复算。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS,BASE,folder
from main_data import ROOT
from selection_core import market_cache

OUT = ROOT/"v169"
STRICT = ROOT/"v168"


def first_change(old,new,cache,days):
    fields = ("fills.csv","orders.csv","daily.csv")
    if (old/fields[0]).read_bytes()==(new/fields[0]).read_bytes():
        assert all((old/f).read_bytes()==(new/f).read_bytes() for f in fields[1:])
        return dict(changed=False)
    def tape(path):
        frame = pd.read_csv(path/fields[0],dtype={"code":str})
        return set(frame.itertuples(index=False,name=None))
    a = tape(old)
    b = tape(new)
    day,t = min((x[0],x[3]) for x in a^b)
    assert not [x for x in a-b if (x[0],x[3])==(day,t)]
    extras = [x for x in b-a if (x[0],x[3])==(day,t)]
    assert extras
    def submissions(path):
        frame = pd.read_csv(path/fields[1],dtype={"code":str})
        prefix = (frame.date<day)|((frame.date==day)&(frame.minute<=t))
        return frame.loc[prefix,["date","minute","code","side","submit","limit"]]
    early = submissions(old)
    pd.testing.assert_frame_equal(early,submissions(new),rtol=0,atol=0)
    i = days.get_loc(day)
    codes = []
    for date,code,start,minute,qty,price,fee,detail in sorted(extras):
        bar = cache[code]["bars"][i,t]
        ref = cache[code]["reference"][i]
        order = early[(early.date==date)&(early.code==code)&(early.minute==start)]
        assert len(order)==1 and order.side.iloc[0]==-1 and order.limit.iloc[0]<=price+1e-9
        assert 0<=minute-start<=10 and detail==t+2 and fee>=0
        assert qty<0 and -qty<=int(.01*bar[4]) and bar[4]>0 and bar[5]>0
        assert bar[1]==bar[2] and abs(price-bar[3])<1e-8 and bar[3]/ref-1>.045
        assert abs(bar[5]/bar[4]-price)<=.011
        codes.append(code)
    return dict(changed=True,day=day,minute=t,codes=" ".join(codes))


def pool_check(pool):
    assert (OUT/"checks"/pool/"orders.csv").read_bytes()==(STRICT/"checks"/pool/"orders.csv").read_bytes()
    dest = OUT/"audit"/pool
    dest.mkdir(parents=True,exist_ok=True)
    codes = set(pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna())
    cache,days = market_cache(codes,dest)
    assert set(cache)==codes|{"510300"} and len(days)==1437
    rows = []
    data = pd.read_csv(OUT/"checks"/pool/"results.csv")
    for x in data.itertuples():
        old = folder(STRICT,x.start,x.capital,pool,x.key)
        new = folder(OUT,x.start,x.capital,pool,x.key)
        rows.append(dict(pool=pool,start=x.start,**first_change(old,new,cache,days)))
    return rows


def summary():
    assert (OUT/"picks.csv").read_bytes()==(STRICT/"picks.csv").read_bytes()
    keys = ["pool","start","rule","trial","capital","key","first","last","events","target_days"]
    strict = pd.read_csv(STRICT/"results.csv")
    sell = pd.read_csv(OUT/"results.csv")
    assert len(strict)==len(sell)==520 and sell.flat_rule.eq("sell").all()
    pd.testing.assert_frame_equal(strict[keys],sell[keys])
    with ProcessPoolExecutor(max_workers=5) as workers:
        rows = [x for part in workers.map(pool_check,POOLS) for x in part]
    result = pd.DataFrame(rows)
    pd.testing.assert_frame_equal(result[["pool","start"]],sell[["pool","start"]])
    for name in ("rule","trial"):
        result[name] = sell[name]
    for name in ("cagr","minute_dd","final","peak","lost","stranded","fees","before","after"):
        result["strict_"+name] = strict[name]
        result["sell_"+name] = sell[name]
        result["delta_"+name] = sell[name]-strict[name]
        assert result.loc[~result.changed,"delta_"+name].abs().max()<1e-8
    result.to_csv(OUT/"pairs.csv",index=False)
    stats = []
    for pool,g in sell.groupby("pool"):
        random = g[g.rule=="random"]
        top = g[g.rule=="original"].iloc[0]
        nxt = g[g.rule=="next"].iloc[0]
        assert len(random)==100
        stats.append(dict(pool=pool,original=top.cagr,next=nxt.cagr,median=random.cagr.median(),
                          p95=random.cagr.quantile(.95),peak=g.peak.max(),over=(g.peak>.30).sum(),
                          tie_or_higher=(random.final>=top.final).sum(),
                          both=((random.final>=top.final)&(random.minute_dd<=top.minute_dd)).sum()))
    pd.DataFrame(stats).to_csv(OUT/"summary.csv",index=False)
    print("first sell difference",result.changed.sum(),len(result))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    summary()
