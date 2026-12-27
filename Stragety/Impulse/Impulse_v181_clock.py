# 离线核验 python Stragety/Impulse/Impulse_v181_clock.py。无实盘入口，见V181.md。
# 10点宽基十日跌超4%优先选20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期重评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。只用截至前夜的潜在方向恢复空仓等待日数，
# 结果不唯一时停止。仅检查何时能参与下一轮，不能重建持仓、订单、加仓或资金。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from clock_recovery_core import LEFT,step,possible,minimum,before
from main_data import ROOT
from omission_core import load
from restart_signal_core import opportunities

OUT = ROOT/"v181"
WINDOWS = (12,20,40,60,120)


def source(pool):
    inputs = load(pool,OUT)
    mapping = opportunities(inputs.market)
    dates = inputs.experiment[0].index.strftime("%Y-%m-%d").tolist()
    modes = [mapping[d]["mode"] if d in mapping else "cash" for d in dates]
    original = pd.read_csv(ROOT/"v177"/pool/"strict/minutes.csv")
    assert original.day.tolist()==dates[2:] and len(dates)==1355
    assert modes[0]==modes[1]=="jump"
    reference = [2,1,0]+original.left.tolist()[:-1]
    assert len(reference)==len(dates)
    for i in range(len(dates)-1):
        assert step({reference[i]},modes[i])=={reference[i+1]}
    assert step({reference[-1]},modes[-1])=={original.left.iloc[-1]}
    return pd.DataFrame(dict(day=dates,mode=modes,reference=reference))


def recover(frame):
    dates = frame.day.tolist()
    modes = frame["mode"].tolist()
    starts = pd.read_csv(ROOT/"v180/dates.csv",index_col="first")
    estimates = []
    miss = []
    forward = LEFT
    history = []
    for i,day in enumerate(dates):
        known = modes[:i]
        n,value = minimum(known)
        ref = int(frame.reference.iloc[i])
        assert ref in forward and (n is None)==(len(forward)>1)
        if n is not None:
            assert value==ref and possible(known[-n:])=={ref}
            assert len(possible(known[len(known)-n+1:]))>1
            calendar = dates[i-n:i]
            assert before(calendar,dict(zip(calendar,known[-n:],strict=True)),day)==ref
        row = dict(day=day,ref=ref,observations=i,resolved=n is not None,length=n,
                   states=" ".join(str(x) for x in sorted(forward)),
                   in_grid=day in starts.index,changed=False)
        if day in starts.index:
            item = starts.loc[day]
            row["changed"] = item.advance>0
            if value is not None:
                # The future first eligible signal is an evaluation target only.
                index = next(j for j in range(i+value,len(dates)) if modes[j]!="cash")
                assert item.wait==dates[index]
        for k in WINDOWS:
            if i>=k:
                candidate = possible(known[-k:])
                assert ref in candidate and (len(candidate)==1)==(n is not None and n<=k)
                row["n"+str(k)] = len(candidate)
        estimates.append(row)
        if n is not None:
            for offset in range(1,min(i,20)+1):
                missing = step(history[i-offset],"unknown")
                for observed in known[i-offset+1:]:
                    missing = step(missing,observed)
                assert ref in missing
                miss.append(dict(day=day,gap=dates[i-offset],offset=offset,options=len(missing),
                                 uncertain=len(missing)>1,changed=row["changed"],in_grid=row["in_grid"]))
        history.append(forward)
        forward = step(forward,modes[i])
    return pd.DataFrame(estimates),pd.DataFrame(miss)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        tables = list(workers.map(source,POOLS))
    for table in tables:
        pd.testing.assert_frame_equal(tables[0],table)
    frame = tables[0]
    frame.to_csv(OUT/"calendar.csv",index=False)
    estimates,miss = recover(frame)
    estimates.to_csv(OUT/"recovery.csv",index=False)
    miss.to_csv(OUT/"gaps.csv",index=False)
    print(estimates.groupby(["in_grid","changed","resolved"],dropna=False).length.agg(["size","median","max"]))
    print(miss.groupby("offset").uncertain.agg(["size","sum"]).to_string())
