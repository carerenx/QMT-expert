# 离线可信度检查：python Stragety/Impulse/audit72.py。需要v72/fixed原账本。无实盘入口。见 V72_audit.md。
# 固定20日广度55%开35%关，10点涨3%且动量>1.10，续持>0.88，弱市3/10日跌3/5%后修复8日。
# 独立逐日生成目标，按分钟量分批重算，对比成交、时点偏移及组合压力，不选参。
import math
import numpy as np
import pandas as pd
from main_core import Market, OUT, fixed, primary

BASE = OUT.parent/"v72"/"fixed"
DEST = OUT.parent/"audit72"


def decisions(m,minute=30,open_index=1):
    total = np.cumprod(m.close/m.reference,axis=0)
    plan = np.full((len(m.days),len(m.codes)+1),-1,dtype=int)
    trend = False
    end = 0
    chosen = -1
    for i in range(20,len(total)):
        liquid = np.median(m.amount.iloc[i-20:i],axis=0)>=100000000
        liquid[0] = False
        last = total[i-1]
        above = last>total[i-20:i].mean(axis=0)
        breadth = above[liquid].mean()
        if breadth>.55:
            trend = True
        elif breadth<.35:
            trend = False
        if i<21:
            continue
        price = m.bars[i,minute,:,3]
        rebound = price/m.bars[i,open_index,:,0]
        eligible = liquid & (m.bars[i,minute,:,4]>0) & (abs(price/m.reference[i]-1)<.095)
        if trend:
            end = 0
            series = [last/total[i-k-1] for k in (5,10,20)]
            relative = np.median([r/r[0] for r in series],axis=0)
            ranks = np.where(eligible & (rebound>1.03) & (relative>1.10),relative,-1)
            chosen = ranks.argmax() if ranks.max()>0 else -1
            plan[i,:-1] = np.where(liquid & (relative>.88),np.arange(len(last)),chosen)
            plan[i,-1] = chosen
        else:
            if i>=end:
                chosen = -1
                if np.median((last/total[i-4])[liquid])<.97 or np.median((last/total[i-11])[liquid])<.95:
                    score = rebound**1.5/(last/total[i-6])
                    ranks = np.where(eligible & (rebound>.97),score,-1)
                    if ranks.max()>0:
                        chosen = ranks.argmax()
                        end = i+8
            plan[i] = chosen
    return plan


def simulate(m,plan,minute=30,delay=0,part=.05,price_mode="open",extra=0,start=2021,spacing=1):
    cash = 100000.
    qty = 0
    held = -1
    path = []
    orders = []
    invalid = 0
    begin = m.days.searchsorted(str(start))
    for i in range(begin,len(m.days)):
        day = m.days[i]
        target = plan[i,held]
        if qty:
            cash += qty*m.div[i,held]
            qty = math.floor(qty*m.split[i,held]+1e-8)
        next_bar = minute+2+delay
        for sell in (True,False):
            if sell and (qty==0 or target==held):
                continue
            if not sell and (target<0 or (qty and held!=target)):
                continue
            j = held if sell else target
            assert primary(m.codes[j])
            start_bar = max(next_bar,minute+(2 if sell else 3)+delay)
            for t in range(start_bar,start_bar+40,spacing):
                previous = m.bars[i,t-1,j]
                bar = m.bars[i,t,j]
                if min(previous[4],bar[4],bar[5])<=0:
                    continue
                tax = (.001 if day<pd.Timestamp("2023-08-28") else .0005) if sell else 0.
                cost = .00052+tax+extra
                if sell:
                    limit = math.ceil(max(previous[3]*.99,m.reference[i,j]*.905)*100-1e-8)/100
                    need = qty
                else:
                    limit = math.floor(min(previous[3]*1.01,m.reference[i,j]*1.095)*100+1e-8)/100
                    need = int(min((cash-5)/(1+cost),cash/(1+cost+.0003))/limit/100)*100
                if need<=0:
                    break
                allowed = int(previous[4]*part)
                submitted = need if need<=allowed else allowed//100*100
                full = int(bar[4]*part)
                done = submitted if submitted<=full else full//100*100
                if not done:
                    continue
                avg = bar[5]/bar[4]
                outside = avg<bar[2]-.011 or avg>bar[1]+.011
                if price_mode=="vwap" and outside:
                    invalid += 1
                    continue
                if price_mode=="open":
                    px = bar[0]
                elif price_mode=="vwap":
                    px = min(bar[1],max(bar[2],avg))
                else:
                    px = bar[2 if sell else 1]
                if (sell and px<limit-1e-10) or (not sell and px>limit+1e-10):
                    continue
                signed = -done if sell else done
                fee = max(5,done*px*.0003)+done*px*cost
                cash -= signed*px+fee
                qty += signed
                held = j if qty else -1
                assert cash>=-1e-6 and qty>=0
                orders.append([day,minute,t,m.codes[j],signed,submitted,px,fee,cash])
                next_bar = t+spacing
                if not qty:
                    break
        path.append(cash+(qty*m.close[i,held] if qty else 0))
    book = pd.DataFrame(orders,columns="date signal minute code qty submitted price fee cash".split())
    nav = pd.Series(path,index=m.days[begin:])
    years = (nav.index[-1]-m.days[begin-1]).days/365.25
    levels = np.r_[100000,path]
    row = dict(year=start,minute=minute,delay=delay,part=part,price_mode=price_mode,extra=extra,
               spacing=spacing,cagr=(levels[-1]/100000)**(1/years)-1,drawdown=min(levels/np.maximum.accumulate(levels)-1),
               fills=len(book),bad_vwap=invalid,final=path[-1])
    return row,book,nav


def run():
    DEST.mkdir(exist_ok=True,parents=True)
    m = Market()
    plan = decisions(m)
    first = m.days.searchsorted("2021")
    np.testing.assert_array_equal(plan[first:],fixed(m)[first:,:-1])
    baseline = simulate(m,plan)
    row = baseline[0]
    book = baseline[1]
    nav = baseline[2]
    original = pd.read_csv(BASE/"2021_100000_40_normal.csv",parse_dates=["date"],dtype={"code":str})
    pd.testing.assert_frame_equal(book,original,check_dtype=False,rtol=0,atol=.00001)
    reference = pd.read_csv(BASE/"2021_100000_40_normal_nav.csv",index_col=0,parse_dates=True).nav
    pd.testing.assert_series_equal(nav,reference,check_names=False,rtol=0,atol=.00001)
    print("verified",len(nav),len(book),row,flush=True)
    rows = [dict(test="reference",**row)]
    for minute in [25,28,29,31,32,35]:
        changed = decisions(m,minute)
        result = simulate(m,changed,minute)[0]
        rows.append(dict(test="timing",signals_changed=int((plan[first:,-1]!=changed[first:,-1]).sum()),**result))
    alt = decisions(m,30,0)
    rows.append(dict(test="auction",signals_changed=int((plan[first:,-1]!=alt[first:,-1]).sum()),**simulate(m,alt)[0]))
    for start in (2021,2024):
        for test,args in [("vwap",dict(price_mode="vwap")),("slow",dict(price_mode="vwap",delay=3,part=.01,spacing=2,extra=.001)),
                          ("joint",dict(price_mode="adverse",delay=5,part=.01,spacing=2,extra=.002))]:
            rows.append(dict(test=test,**simulate(m,plan,start=start,**args)[0]))
    table = pd.DataFrame(rows)
    table.to_csv(DEST/"audit.csv",index=False)
    print(table[["test","minute","year","cagr","drawdown","bad_vwap","signals_changed"]].round(4).to_string(index=False))
    rows = []
    for year in range(2021,2027):
        selection = book[book.date.dt.year!=year]
        daily = nav.div(nav.shift(fill_value=100000))-1
        remaining = daily[daily.index.year!=year]
        rows.append(dict(removed=year,annual=(1+remaining).prod()**(242/len(remaining))-1,remaining_fills=len(selection)))
    pd.DataFrame(rows).to_csv(DEST/"years.csv",index=False)
    daily = nav.div(nav.shift(fill_value=100000))-1
    removed = []
    for k in (1,5,10,20,30):
        muted = daily.copy()
        muted.loc[daily.nlargest(k).index] = 0
        removed.append(dict(days=k,cagr=(1+muted).prod()**(365.25/(nav.index[-1]-m.days[first-1]).days)-1))
    pd.DataFrame(removed).to_csv(DEST/"concentration.csv",index=False)


if __name__=="__main__":
    run()
