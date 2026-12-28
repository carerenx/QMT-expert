"""Offline event delivery and independent replay. See V136.md and V137.md."""
from delayed_core import match


class Router:
    def __init__(self,window,early=False):
        self.early = early
        self.starts = {}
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

    def available(self, t, item, remaining):
        # Offline hooks may only restrict executable shares, never the submitted order.
        return remaining

    def step(self,t,item,events):
        start = item["start"]
        key,c,side,submit,limit = item["request"]
        j = self.indices[c]
        left = submit-item["qty"]
        allowed = self.available(t, item, left)
        if not 0 <= allowed <= left or (allowed != left and (type(allowed) is not int or allowed % 100)):
            raise ValueError("invalid execution cap")
        req = (key,c,side,allowed,limit)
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
            terminal = t+1 if full and (t==start or self.early) else start+11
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
                eligible = not hasattr(x,"flat_codes") or a.code in x.flat_codes
                if not eligible or getattr(x,"flat_rule","strict")!="sell" or a.side>0 or b[3]<ref:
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
        terminal = t+(1 if full_at_start else 11)
        if self.early and remaining==0:
            terminal = fills[-1][0]+1
        end = max(terminal,fills[-1][0]+2 if fills else 0)
        self.until[a.code] = (day,end,a.side)
        return sum(n*px for when,n,px in fills)/abs(a.qty) if fills else 0.
