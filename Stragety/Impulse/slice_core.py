import numpy as np
import pandas as pd


def replay(m, plan, year, capital, length, stress, folder=None, stop=None, return_curve=False, *, execution="legacy", participation=.05, on_target=None, order_window=None):
    assert 0 < participation <= .05
    if execution not in ("legacy","prior","directional","board","wide_buy","wide_sell"):
        raise ValueError(execution)
    reform = m.days.searchsorted("2020-08-24")
    if hasattr(m, "codes"):
        codes = m.codes
    else:
        from total_core import POOL
        codes = POOL
    levies = getattr(m, "levies", None)
    cash = capital
    claims = {}
    held = -1
    shares = 0
    start = m.days.searchsorted(str(year))
    stop = len(m.days) if stop is None else stop
    curve = []
    ledger = []
    incomplete = 0
    partial = 0
    cost = 2 if stress == "double" else 1
    for i in range(start, stop):
        cash += claims.pop(i, 0)
        if held >= 0:
            opening_shares = shares
            shares = int(shares*m.split[i, held]+1e-8)
            if m.div[i, held]:
                pay = m.pay[i, held]
                claims[pay] = claims.get(pay, 0) + opening_shares*m.div[i, held]
                if pay == i:
                    cash += claims.pop(i)
        target = plan[i, held if held >= 0 else len(codes)]
        if on_target is not None:
            target = on_target(i, held, target)
            assert -1 <= target < len(codes)
        minute = plan[i, -1]
        cursor = minute+2
        unfinished = False
        for side in (-1, 1):
            if side < 0 and (held < 0 or held == target):
                continue
            if side > 0 and (target < 0 or held != target and held >= 0):
                break
            j = held if side < 0 else target
            cursor = max(cursor, minute+(3 if side > 0 else 2))
            for t in range(cursor, cursor+length):
                if order_window is not None and order_window.blocked(i,t):
                    continue
                prev = m.bars[i, t-1, j]
                bar = m.bars[i, t, j]
                limit = prev[3]*1.01
                floor = 0.
                if execution!="legacy":
                    wide = execution=="board" or (execution=="wide_buy" and side>0) or (execution=="wide_sell" and side<0)
                    width = .195 if wide and codes[j].startswith("30") and i>=reform else .095
                    ref = m.reference[i,j]
                    if execution=="prior" and abs(prev[3]/ref-1)>=width:
                        continue
                    scale = 100 if codes[j].startswith(("30","00","60")) else 1000
                    limit = np.floor(min(limit,ref*(1+width))*scale+1e-8)/scale
                    floor = np.ceil(max(prev[3]*.99,ref*(1-width))*scale-1e-8)/scale
                levy = 0 if levies is None else levies[i, int(side < 0)]
                if np.ndim(levy):
                    levy = levy[j]
                budget = min(cash/(1+(.0008+levy)*cost), (cash-5*cost)/(1+(.0005+levy)*cost))
                need = shares if side < 0 else int(budget/limit/100)*100
                if need <= 0:
                    break
                capacity = int(prev[4]*participation)
                if length == 1 and capacity < need:
                    break
                submitted = need if capacity >= need else capacity//100*100
                if not submitted:
                    continue
                if order_window is not None:
                    order_window.submit(i,t,codes[j],side,submitted,limit if side>0 else floor)
                if bar[5] <= 0:
                    continue
                price = bar[0] if stress != "adverse" else bar[1 if side > 0 else 2]
                if execution=="legacy" and abs(price/m.reference[i,j]-1) >= .095:
                    continue
                if (side>0 and price>limit+1e-10) or (side<0 and price<floor-1e-10):
                    continue
                volume = int(bar[4]*participation)
                if length == 1 and volume < submitted:
                    break
                filled = submitted if volume >= submitted else volume//100*100
                if not filled:
                    continue
                if order_window is not None:
                    order_window.fill(filled)
                partial += int(filled < submitted)
                value = price*filled
                fee = cost*(max(5, .0003*value)+(.0005+levy)*value)
                shares += side*filled
                cash -= side*value+fee
                held = j if shares else -1
                assert cash >= -1e-6 and shares >= 0
                ledger.append([m.days[i], minute, t, codes[j], side*filled, submitted, price, fee, cash])
                cursor = t+1
                if side < 0 and not shares:
                    break
            if side < 0 and shares:
                unfinished = True
                break
            if side > 0 and cash > 100*m.bars[i, t, j, 3]*1.02+10:
                unfinished = True
        incomplete += int(unfinished)
        curve.append(cash+sum(claims.values())+(shares*m.close[i, held] if held >= 0 else 0))
    days = m.days[start:stop]
    nav = pd.Series(curve, index=days)
    path = np.r_[capital, nav]
    years = (days[-1]-m.days[start-1]).days/365.25
    if return_curve:
        return nav
    if folder is None:
        return (path[-1]/capital)**(1/years)-1
    book = pd.DataFrame(ledger, columns="date signal minute code qty submitted price fee cash".split())
    key = f"{year}_{capital}_{length}_{stress}"
    book.to_csv(folder/(key+".csv"), index=False)
    nav.to_csv(folder/(key+"_nav.csv"), header=["nav"])
    annual = nav.groupby(nav.index.year).last()
    result = dict(year=year, capital=capital, length=length, scenario=stress,
                  cagr=(nav.iloc[-1]/capital)**(1/years)-1,
                  drawdown=(path/np.maximum.accumulate(path)-1).min(),
                  turnover=(book.qty.abs()*book.price).sum()/nav.mean(),
                  trades=len(book), incomplete=incomplete, partial=partial, fees=book.fee.sum())
    result.update((annual/annual.shift(fill_value=capital)-1).to_dict())
    return result
