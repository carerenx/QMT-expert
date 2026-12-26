# 离线核验 python Stragety/Impulse/Impulse_v118_cap.py。无交易入口，见 V118.md。
# 10点510300十日跌超4%优先高波动五股12日、三日涨超2.5%滞后动量五股3日。
# 前20日成交额中位至少1亿，3至90元、有量、涨跌绝对值低于9.3%。核实参考价后限查5、10只或全量递补。
# V109延后5分钟、前两根报价、每侧20分钟，缺位留现金。
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from priority_core import rankings,feasible,resolve_prefix
from validation_core import check_lock
from wallet_core import replay
from verify92 import verify
from batch_check import replay_batches

OUT = ROOT/"v118"
CAPS = (0,5,10)


def schedules(m):
    n = len(m.days)
    plan = {k:np.full((n,5),-1,dtype=int) for k in CAPS}
    left = dict.fromkeys(CAPS,0)
    indices = {c:j for j,c in enumerate(m.codes)}
    amount = m.amount.to_numpy()
    for i in range(21,n):
        prior = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],turnover=amount[i-20:i])
        ratios = prior["close"][:,0]/prior["reference"][:,0]
        px = m.bars[i,30,:,3]
        ref = m.reference[i]
        etf = px[0]/ref[0]
        assert m.bars[i,30,0,4]>0
        mode = None
        if np.prod(ratios[-9:])*etf-1<-.04:
            mode = "dip"
        elif np.prod(ratios[-2:])*etf-1>.025:
            mode = "jump"
        if mode:
            order = feasible(rankings(prior)[mode],dict(zip(m.codes,ref)))
        def valid(code):
            j = indices[code]
            return bool(m.bars[i,30,j,4]>0 and 3<px[j]<90 and abs(px[j]/ref[j]-1)<.093)
        for k in CAPS:
            if left[k]:
                plan[k][i] = plan[k][i-1]
                left[k] -= 1
            elif mode:
                picks = resolve_prefix(order[:k or None],valid)["targets"]
                if picks:
                    plan[k][i,:len(picks)] = [indices[c] for c in picks]
                    left[k] = 11 if mode=="dip" else 2
    return plan


def run(m):
    start = m.days.searchsorted("2021")
    expected = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",dtype=str,index_col=0,parse_dates=True)
    assert len(expected)==1355 and expected.index.equals(m.days[start:])
    plans = schedules(m)
    names = np.array(m.codes+["cash"])
    assert np.array_equal(names[plans[0][start:]],expected.values)
    baseline = {}
    for cap,plan in plans.items():
        table = pd.DataFrame(names[plan[start:]],index=expected.index)
        targets = {d:set(r)-{-1} for d,r in zip(expected.index,plan[start:])}
        changed = (plan[start:]!=plans[0][start:]).any(axis=1)
        for stress in (False,True):
            result,orders,daily = replay(m,plan,100000,stress,5,5,latency=5,age=2)
            key = f"{int(stress)}_{cap}"
            folder = OUT/m.pool/key
            folder.mkdir(parents=True,exist_ok=True)
            orders.to_csv(folder/"orders.csv",index=False)
            daily.to_csv(folder/"daily.csv",index=False)
            table.to_csv(folder/"targets.csv")
            result.update(key=key,cap=cap,latency=5,age=2,changed=int(changed.sum()),
                          empty_target=int(((plan[start:,0]<0)&(plans[0][start:,0]>=0)).sum()),
                          slots=int((plan[start:]>=0).sum()))
            verify(m,targets,SimpleNamespace(**result),OUT)
            replay_batches(m,stress,folder,2,plan_path=folder/"targets.csv")
            if not cap:
                ref = ROOT/"v109"/m.pool/f"{int(stress)}_2"
                for file in ("orders.csv","daily.csv"):
                    pd.testing.assert_frame_equal(pd.read_csv(folder/file),pd.read_csv(ref/file),check_exact=True)
                baseline[stress] = daily.nav
            relative = daily.nav/baseline[stress]
            result["end_relative"] = relative.iloc[-1]-1
            result["min_relative"] = relative.min()-1
            result["first_diff"] = str(expected.index[changed][0].date()) if changed.any() else ""
            result["weight"] = ((daily.nav-daily.cash-daily.due)/daily.nav).mean()
            yield result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    rows = []
    for label in "AEFBCD":
        rows.extend(run(market(label)))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
