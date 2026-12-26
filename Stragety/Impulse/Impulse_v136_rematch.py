# 离线分钟回放 python Stragety/Impulse/Impulse_v136_rematch.py。无实盘入口，见 V136.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V134仅空目标延长、长延迟，余单原限价额外保留0、1或10分钟。明细与终态齐后才可重报。
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from delayed_core import run,match
from exit_core import separate
from exposure131 import exposure

OUT = ROOT/"v136"


class Router:
    def __init__(self,window):
        assert window in (0,1,10)
        self.window = window
        self.trades = []
        self.audit = {}
        self.until = {}

    def begin(self,m,i,stress,indices):
        self.m = m
        self.i = i
        self.day = m.days[i]
        self.stress = stress
        self.indices = indices
        self.live = {}
        self.book = []

    def place(self,t,request,rule,events):
        item = dict(start=t,request=request,rule=rule,qty=0,gross=0.,fee=0.,fills=[])
        self.book.append(item)
        self.live[request[0]] = item
        self.step(t,item,events)

    def advance(self,t,events):
        for item in list(self.live.values()):
            self.step(t,item,events)

    def step(self,t,item,events):
        start = item["start"]
        key,c,side,submit,limit = item["request"]
        j = self.indices[c]
        left = submit-item["qty"]
        req = (key,c,side,left,limit)
        n,px,fee = match(req,self.m.bars[self.i,t,j],self.m.reference[self.i,j],
                         self.m.sell_tax[self.i],self.stress,item["rule"])
        if n:
            if item["qty"]:
                gross = item["gross"]+n*px
                rate = .00052+(.001 if self.stress else 0.)+(float(self.m.sell_tax[self.i]) if side<0 else 0.)
                fee = max(5.,gross*.0003)+gross*rate-item["fee"]
            item["qty"] += n
            item["gross"] += n*px
            item["fee"] += fee
            item["fills"].append((t,n,px))
            self.trades.append((self.day,c,start,t,side*n,px,fee,t+2))
            events[t+2].append((key,"trade",n,f"{key}/{t}",px,fee))
        full = item["qty"]==submit
        if t==start and not full:
            events[t+1].append((key,"cancel_requested"))
        if full or t==start+self.window:
            terminal = start+(1 if full and t==start else 11)
            events[terminal].append((key,"filled" if full else "canceled",item["qty"]))
            del self.live[key]

    def close(self,cash):
        assert not self.live
        rows = []
        for item in self.book:
            key,c,side,submit,limit = item["request"]
            start = item["start"]
            qty = item["qty"]
            fills = item["fills"]
            px = 0.
            if fills:
                px = fills[0][2] if len(fills)==1 else item["gross"]/qty
            cash -= side*qty*px+item["fee"]
            rows.append((self.day,start,c,side,submit,limit,side*qty,px,item["fee"],cash))
            self.audit[self.day,start,c] = fills
        return rows,cash

    def reprice(self,m,i,j,a,x):
        # Independent minute-by-minute quantity, price, and receipt timing.
        t = a.minute
        day = m.days[i]
        active = {c:s for c,(d,end,s) in self.until.items() if d==day and end>t}
        assert a.code not in active
        if active:
            assert set(active.values())=={-1} and a.side==-1 or all(
                self.starts[c]==t and active[c]==a.side for c in active)
        if not hasattr(self,"starts"):
            self.starts = {}
        self.starts[a.code] = t
        remaining = a.submit
        ref = m.reference[i,j]
        fills = []
        for when in range(t,t+self.window+1):
            b = m.bars[i,when,j]
            if remaining==0:
                break
            if b[4]<=0 or b[5]<=0 or not b[2]-.011<=b[5]/b[4]<=b[1]+.011:
                continue
            if b[1]==b[2] and abs(b[3]/ref-1)>.045:
                if getattr(x,"flat_rule","strict")!="sell" or a.side>0 or b[3]<ref:
                    continue
            px = b[1 if a.side==1 else 2] if x.stress else max(b[2],min(b[1],b[5]/b[4]))
            if (px-a.limit)*a.side>1e-9:
                continue
            cap = int(b[4]*(.01 if x.stress else .02))
            n = remaining if cap>=remaining else 100*(cap//100)
            if n:
                fills.append((when,n,px))
                remaining -= n
        assert self.audit.pop((day,t,a.code))==fills
        assert abs(a.qty)==a.submit-remaining
        full_at_start = fills and fills[0][1]==a.submit
        end = max(t+(1 if full_at_start else 11),fills[-1][0]+2 if fills else 0)
        self.until[a.code] = (day,end,a.side)
        return sum(n*px for when,n,px in fills)/abs(a.qty) if fills else 0.


def inspect(m,plans,stress,rule,window):
    output = OUT/rule/str(window)
    router = Router(window)
    row = run(m,stress,"long",plans,output,separate,lambda names:not names,flat_rule=rule,router=router)
    assert not router.audit
    folder = output/m.pool/row["key"]
    trades = pd.DataFrame(router.trades,columns="date code start minute qty price fee detail".split())
    trades.to_csv(folder/"fills.csv",index=False)
    source = ROOT/"v134/empty"/rule/m.pool/row["key"]
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    base = pd.read_csv(source/"daily.csv",index_col="day")
    late = trades[trades.minute>trades.start]
    if late.empty:
        for name in ("daily.csv","orders.csv"):
            assert (source/name).read_bytes()==(folder/name).read_bytes()
    else:
        first = str(late.date.min().date())
        pd.testing.assert_frame_equal(base.loc[base.index<first],daily.loc[daily.index<first],check_exact=True)
    w = exposure(m,output,row["key"],plans.rename(index=lambda d:str(d.date())))
    row.update(window=window,flat_rule=rule,late=len(late),late_orders=len(late.drop_duplicates(["date","code","start"])),
               late_days=late.date.nunique(),miss=int((daily.missing>0).sum()),fees=trades.fee.sum(),
               peak=w.max(),relative=row["final"]/base.nav.iloc[-1]-1)
    return row


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    for label in "ABCDEF":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
        for stress in (True,False):
            for rule in ("strict","sell"):
                for window in (0,1,10):
                    rows.append(inspect(m,plans,stress,rule,window))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
