"""Reconcile each stock's currency P&L to economic NAV. V167.md."""
from collections import defaultdict
from math import floor
import numpy as np
import pandas as pd
from intraday_risk_core import account_window,drawdown


def contributions(source,cash,cache,days):
    book = pd.read_csv(source/"daily.csv",index_col="day")
    tape = pd.read_csv(source/"fills.csv",dtype={"code":str})
    groups = {d:list(g.itertuples()) for d,g in tape.groupby("date")}
    positions = {}
    previous = float(cash)
    rows = []
    for daily in book.itertuples():
        day = daily.Index
        i = days.get_loc(day)
        assert i>=1
        intraday = defaultdict(list)
        for t in groups.pop(day,[]):
            intraday[t.code].append(t)
        total = 0.
        for c in sorted(set(positions)|set(intraday)):
            line = cache[c]
            old = positions.get(c,0)
            qty = floor(old*line["split"][i]+1e-8)
            dividend = old*line["div"][i]
            close = line["close"][i]
            carry = qty*close-old*line["close"][i-1]+dividend
            trading = 0.
            cost = 0.
            change = 0
            for leg in intraday[c]:
                trading += leg.qty*(close-leg.price)
                cost += leg.fee
                change += leg.qty
            end = qty+change
            assert end>=0
            if end:
                positions[c] = end
            else:
                positions.pop(c,None)
            profit = carry+trading-cost
            total += profit
            rows.append(dict(day=day,code=c,old=old,opening=qty,change=change,held=end,dividend=dividend,
                             carry=carry,trading=trading,fee=cost,profit=profit,contribution=profit/cash,
                             invested=end*close/daily.nav))
        assert abs(previous+total-daily.nav)<1e-5
        previous = daily.nav
    table = pd.DataFrame(rows)
    assert not groups and abs(table.contribution.sum()-(previous/cash-1))<1e-9
    assert abs(table.fee.sum()-tape.fee.sum())<1e-5
    return table


def contrast(center,side):
    joined = center.merge(side,on=["day","code"],how="outer",suffixes=("_center","_side"),
                          validate="one_to_one").fillna(0).sort_values(["day","code"])
    joined["delta"] = joined.contribution_side-joined.contribution_center
    joined["different"] = joined.held_side!=joined.held_center
    joined["absent"] = (joined.held_side==0)^(joined.held_center==0)
    assert abs(joined.delta.sum()-(side.contribution.sum()-center.contribution.sum()))<1e-9
    return joined


def first_order(center,side):
    keys = ["date","minute","code","side"]
    def get(path):
        return pd.read_csv(path/"orders.csv",dtype={"code":str})[keys+["submit","limit"]]
    orders = get(center).merge(get(side),on=keys,how="outer",suffixes=("_base","_near"),
                               validate="one_to_one").fillna(0)
    changes = orders[(orders.submit_base!=orders.submit_near)|(orders.limit_base!=orders.limit_near)]
    if changes.empty:
        return dict(date="",minute=-1,code="",base=0,near=0)
    first = changes.sort_values(keys).iloc[0]
    return dict(date=first.date,minute=int(first.minute),code=first.code,
                base=int(first.submit_base),near=int(first.submit_near))


def risk(pool,path,cash,targets,cache,marks,days,grid,expected):
    arrays,_ = account_window(pool,cache,marks,days,grid,path,targets,cash)
    values = np.r_[cash,arrays["nav"]]
    peak,trough,after,depth = drawdown(values)
    assert abs(depth-expected)<1e-8
    stamps = grid.ravel()
    def stamp(i):
        return str(pd.Timestamp(stamps[i-1])) if i else "initial"
    return dict(peak=stamp(peak),trough=stamp(trough),depth=depth,prior=values[peak],low=values[trough],
                recovered=stamp(after) if after else "open")
