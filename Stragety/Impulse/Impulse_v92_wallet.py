# 离线检查：python Stragety/Impulse/Impulse_v92_wallet.py。无实盘，见 V92.md。
# 冻结V81：510300前9日至10点跌超4%选高波动五股持12天，否则前2日至今涨超2.5%选滞后动量五股持3天。
# 20日成交额中位数≥1亿、10点价格3至90元。每侧20分钟，先卖后买，单股余单确认前不重报。
# 测试每池1/3/5/10/50万元，买高卖低时延后3分钟、1%参与、单边再加10基点。
import numpy as np
import pandas as pd
from breadth_core import market, MarketSignals
from horizon_core import build
from validation_core import check_lock
from main_data import ROOT

OUT = ROOT/"v92"


def replay(m,plan,capital,stress,wait,lag,year=2021):
    start = m.days.searchsorted(str(year))
    cash = float(capital)
    due = np.zeros(len(m.days)+lag)
    unpaid = 0.
    pos = np.zeros(len(m.codes),dtype=int)
    orders = []
    daily = []
    rate = .01 if stress else .02
    delay = 3 if stress else 0
    for i in range(start,len(m.days)):
        rights = pos@m.div[i]
        due[i+lag] += rights
        unpaid += rights-due[i]
        cash += due[i]
        pos = np.floor(pos*m.split[i]+1e-8).astype(int)
        overnight = pos.copy()
        wanted = set(plan[i]) - {-1}
        assert 0 not in wanted and len(wanted)<=5
        sales = set(np.flatnonzero(pos))-wanted
        blocked = False
        for side in (-1,1):
            if side>0 and any(pos[j] for j in sales):
                blocked = bool(wanted-set(np.flatnonzero(pos)))
                break
            names = sorted(sales if side<0 else wanted-set(np.flatnonzero(pos)))
            if not names:
                continue
            begin = 30+delay+(2 if side<0 else (22 if sales else 3))
            tax = m.sell_tax[i] if side<0 else 0
            costs = .00052+tax+(.001 if stress else 0.)
            slot = cash/max(1,5-np.count_nonzero(pos))
            budget = dict.fromkeys(names,slot)
            ready = dict.fromkeys(names,begin)
            for t in range(begin,begin+20):
                for j in names:
                    if t<ready[j] or (side<0 and not pos[j]):
                        continue
                    prev = m.bars[i,t-1,j]
                    ref = m.reference[i,j]
                    if prev[4]<=0:
                        continue
                    if side>0:
                        assert not overnight[j]
                        limit = np.floor(min(ref*1.095,prev[3]*1.01)*100+1e-8)/100
                        affordable = min(budget[j]/(1+costs+.0003),(budget[j]-5)/(1+costs))
                        need = int(affordable/limit/100)*100
                        if need<=0:
                            ready[j] = begin+20
                            continue
                    else:
                        limit = np.ceil(max(ref*.905,prev[3]*.99)*100-1e-8)/100
                        need = pos[j]
                    cap = int(prev[4]*rate)
                    sent = need if cap>=need else cap//100*100
                    if not sent:
                        continue
                    if side>0:
                        reserved = sent*limit
                        assert reserved*(1+costs)+max(5,reserved*.0003)<=budget[j]+1e-6
                    bar = m.bars[i,t,j]
                    qty = 0
                    price = 0.
                    fee = 0.
                    if bar[4]>0 and bar[5]>0 and not (bar[1]==bar[2] and abs(bar[3]/ref-1)>.045):
                        avg = bar[5]/bar[4]
                        if bar[2]-.011<=avg<=bar[1]+.011:
                            px = bar[1 if side>0 else 2] if stress else np.clip(avg,bar[2],bar[1])
                            if side*(px-limit)<=1e-9:
                                can = int(bar[4]*rate)
                                qty = sent if sent<=can else can//100*100
                                if qty:
                                    price = px
                                    value = price*qty
                                    fee = max(5.,.0003*value)+costs*value
                                    cash -= side*value+fee
                                    budget[j] -= side*value+fee
                                    pos[j] += side*qty
                                    assert min(cash,budget[j],pos[j])>=-1e-5
                    if qty<sent:
                        ready[j] = t+wait+1
                    orders.append((m.days[i],t,m.codes[j],side,sent,limit,side*qty,price,fee,cash))
        actual = set(np.flatnonzero(pos))
        assert len(actual)<=5 and unpaid>=-1e-6
        daily.append((m.days[i],cash,unpaid,cash+unpaid+pos@m.close[i],len(wanted),len(wanted-actual),
                      len(actual-wanted),blocked))
    book = pd.DataFrame(orders,columns="date minute code side submit limit qty price fee cash".split())
    frame = pd.DataFrame(daily,columns="day cash due nav targets missing stranded blocked".split())
    path = np.r_[capital,frame.nav]
    years = (m.days[-1]-m.days[start-1]).days/365.25
    result = dict(pool=m.pool,capital=capital,stress=stress,wait=wait,lag=lag,year=year,
                  cagr=(path[-1]/capital)**(1/years)-1,dd=(path/np.maximum.accumulate(path)-1).min(),
                  coverage=1-frame.missing.sum()/frame.targets.sum(),blocked=frame.blocked.sum(),
                  stranded=frame.stranded.gt(0).sum(),partial=((book.qty!=0)&(book.qty.abs()<book.submit)).sum(),
                  empty=(book.qty==0).sum(),attempts=len(book),fees=book.fee.sum(),final=path[-1])
    return result,book,frame


def check(m,plan,capital,stress,wait,lag,year):
    row,book,frame = replay(m,plan,capital,stress,wait,lag,year)
    key = f"{year}_{capital}_{int(stress)}_{wait}_{lag}"
    folder = OUT/m.pool/key
    folder.mkdir(parents=True,exist_ok=True)
    if not wait and not lag and year==2021 and capital==100000:
        ref = ROOT/"v81"/m.pool/("stress" if stress else "base")
        expected = pd.read_csv(ref/"book.csv",dtype={"code":str},parse_dates=["date"])
        columns = ["date","minute","code","qty","submit","price","fee"]
        sort = columns[:3]
        observed = book[book.qty!=0][columns].sort_values(sort).reset_index(drop=True)
        pd.testing.assert_frame_equal(observed,expected[columns].sort_values(sort).reset_index(drop=True),
                                      check_dtype=False,atol=1e-6,rtol=0)
        np.testing.assert_allclose(frame.nav,pd.read_csv(ref/"nav.csv").nav,rtol=0,atol=1e-5)
    book.to_csv(folder/"orders.csv",index=False)
    frame.to_csv(folder/"daily.csv",index=False)
    row["key"] = key
    return row


if __name__=="__main__":
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    rows = []
    seen = set()
    for label in "EFABCD":
        m = market(label)
        assert not seen.intersection(m.codes[1:])
        seen.update(m.codes[1:])
        plan = build(MarketSignals(m))
        ref = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
        assert np.array_equal(np.array(m.codes+["cash"])[plan[m.days.searchsorted("2021"):]],ref.values)
        for stressed in (False,True):
            for wait,lag in [(0,0),(2,0),(5,0),(20,0),(0,5),(5,5)]:
                rows.append(check(m,plan,100000,stressed,wait,lag,2021))
            for capital in (10000,30000,50000,500000):
                rows.append(check(m,plan,capital,stressed,5,5,2021))
            rows.append(check(m,plan,100000,stressed,5,5,2024))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        print(label,len(rows),flush=True)
        del m
