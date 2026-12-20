# 离线检查：python Stragety/Impulse/Impulse_v91_pending.py。无实盘，见 V91.md。
# V72广度55/35%切换，强市10点涨超3%且强度>1.10选最强，>0.88续持；弱市3/10日跌超3/5%
# 且早盘倍数>0.97选反弹股最多8天。每侧40分钟，5%参与。余单确认前不再申报，压力等待0/2/5/40根。另测股息延迟1/5日。
from copy import copy
import pandas as pd
import main_core as core
from breadth_core import market
from main_data import ROOT

OUT = ROOT/"v91"


class OrderWindow:
    """No additional fills during the simulated cancellation interval."""
    def __init__(self,wait):
        self.wait = wait
        self.log = []
        self.skips = 0

    def blocked(self,day,t):
        if self.log:
            last = self.log[-1]
            if last["day"]==day and last["filled"]<last["qty"] and t<=last["minute"]+self.wait:
                self.skips += 1
                return True
        return False

    def submit(self,day,t,code,side,qty,price):
        self.log.append(dict(day=day,minute=t,code=code,side=side,qty=qty,limit=price,filled=0))

    def fill(self,qty):
        assert 0<qty<=self.log[-1]["qty"]
        self.log[-1]["filled"] = qty


def check(m,pool,plan,wait,case,year,lag):
    folder = OUT/pool/f"wait{wait}_lag{lag}"
    if lag:
        m = copy(m)
        m.pay = m.pay.copy()
        m.pay[:,1:] += lag
    folder.mkdir(parents=True,exist_ok=True)
    w = OrderWindow(wait)
    row = core.replay(m,plan,year,100000,40,case,folder,execution="directional",order_window=w)
    core.verify(m,next(pd.DataFrame([row]).itertuples()),folder,execution="directional")
    stem = f"{year}_100000_40_{case}"
    book = pd.read_csv(folder/(stem+".csv"),dtype={"code":str})
    if lag==0 and wait==0 and pool in "AB":
        reference = ROOT/("v72/fixed" if pool=="A" else "audit72/peer")
        for tail in (".csv","_nav.csv"):
            assert (folder/(stem+tail)).read_bytes()==(reference/(stem+tail)).read_bytes()
    trace = pd.DataFrame(w.log)
    trace["date"] = m.days[trace.day].strftime("%Y-%m-%d")
    assert not trace.duplicated(["date","minute"]).any()
    next_t = trace.groupby("date").minute.shift(-1)
    outstanding = trace.filled<trace.qty
    assert ((~outstanding)|next_t.isna()|(next_t>trace.minute+wait)).all()
    filled = trace[trace.filled>0].reset_index(drop=True)
    assert all(filled[k].equals(book[k]) for k in ["date","minute","code"])
    assert (filled.side*filled.filled).equals(book.qty)
    assert (filled.qty==book.submitted).all()
    assert ((book.price-filled.limit)*filled.side<=1e-8).all()
    trace.to_csv(folder/(stem+"_orders.csv"),index=False)
    row.update(pool=pool,lag=lag,wait=wait,attempts=len(trace),empty=int((trace.filled==0).sum()),
               blocked=w.skips,outstanding=int(outstanding.sum()))
    return row


if __name__=="__main__":
    rows = []
    seen = set()
    for pool in "ABCDEF":
        m = market(pool)
        assert not seen.intersection(m.codes[1:])
        seen.update(m.codes[1:])
        plan = core.fixed(m)
        for year in (2021,2024):
            for case in ("normal","adverse"):
                for wait,lag in [(0,0),(2,0),(5,0),(40,0),(0,1),(0,5),(5,5)]:
                    rows.append(check(m,pool,plan,wait,case,year,lag))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        print(pool,len(rows),flush=True)
        del m
