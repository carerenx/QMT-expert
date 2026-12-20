# 离线账本检查：python Stragety/Impulse/verify_slices.py，先运行 v12。无实盘入口。
# 核对前一分钟申报上限、本分钟成交、T+1、费用、分红和净值。见 StrategicResearchDirectionsAndEffectivenessRecords.md
import numpy as np
import pandas as pd





def verify(m, row, folder, *, execution="legacy", participation=.05):
    assert 0 < participation <= .05
    if hasattr(m, "codes"):
        codes = m.codes
    else:
        from total_core import POOL
        codes = POOL
    key = f"{row.year}_{int(row.capital)}_{int(row.length)}_{row.scenario}"
    book = pd.read_csv(folder/(key+".csv"), parse_dates=["date"], dtype={"code": str})
    nav = pd.read_csv(folder/(key+"_nav.csv"), parse_dates=[0], index_col=0).nav
    days = m.days[m.days.searchsorted(str(row.year)):]
    assert days.equals(nav.index) and len(book) == row.trades
    cash = row.capital
    portfolio = np.zeros(len(codes))
    due = np.zeros(len(m.days))
    unpaid = 0
    groups = {date: list(block.itertuples()) for date, block in book.groupby("date")}
    reconstructed = []
    for date in days:
        i = m.days.get_loc(date)

        cash += due[i]
        unpaid -= due[i]
        for j in np.flatnonzero(m.div[i]*portfolio):
            dividend = m.div[i,j]*portfolio[j]
            if m.pay[i,j] == i:
                cash += dividend
            else:
                unpaid += dividend
                if m.pay[i,j]<len(due):
                    due[m.pay[i,j]] += dividend
        portfolio = np.floor(portfolio*m.split[i]+1e-8)
        previous = 0
        first_buy = 0
        for order in groups.get(date, []):
            j = codes.index(order.code)
            t = order.minute
            assert previous < t <= 235
            previous = t
            bar = m.bars[i,t,j]
            prior = m.bars[i,t-1,j]
            assert 0 < abs(order.qty) <= order.submitted <= prior[4]*participation
            assert abs(order.qty) <= bar[4]*participation and bar[5] > 0
            if row.length == 1:
                assert abs(order.qty) == order.submitted
            if order.qty > 0:
                assert not portfolio.any() or portfolio[j] > 0
                assert order.price <= prior[3]*1.01+1e-8
                assert order.qty % 100 == 0 and order.submitted % 100 == 0
                assert t >= order.signal+3
                first_buy = first_buy or t
                assert t-first_buy < row.length
            else:
                assert not first_buy and portfolio[j] >= order.submitted
                assert order.qty % 100 == 0 or portfolio[j] == -order.qty
                assert order.signal+2 <= t < order.signal+2+row.length
            index = (1 if order.qty > 0 else 2) if row.scenario == "adverse" else 0
            assert abs(bar[index]-order.price) < 1e-8
            ref = m.reference[i,j]
            if execution=="legacy":
                assert abs(order.price/ref-1) < .095
            else:
                wide = execution in ("board","wide_buy" if order.qty>0 else "wide_sell")
                width = .195 if wide and order.code.startswith("30") and date>=pd.Timestamp("2020-08-24") else .095
                if execution=="prior":
                    assert abs(prior[3]/ref-1)<width
                if order.qty>0:
                    assert order.price<=ref*(1+width)+1e-8
                else:
                    assert order.price>=max(ref*(1-width),prior[3]*.99)-1e-8
            gross = order.price*order.qty
            fee = max(5, .0003*abs(gross)) + .0005*abs(gross)
            if hasattr(m, "levies") and order.code.startswith(("30","00","60")):
                fee += abs(gross)*.00002
                if gross < 0:
                    fee += abs(gross)*(.001 if date < pd.Timestamp("2023-08-28") else .0005)
            if row.scenario == "double":
                fee *= 2
            cash -= gross + fee
            portfolio[j] += order.qty
            assert abs(fee-order.fee) < 1e-7 and abs(cash-order.cash) < 1e-5 and cash >= -1e-6, (key, order, fee, cash)
        reconstructed.append(cash+unpaid+np.nansum(portfolio*m.close[i]))
    np.testing.assert_allclose(nav, reconstructed, atol=1e-5, rtol=0)
    path = np.r_[row.capital, reconstructed]
    years = (days[-1]-m.days[m.days.get_loc(days[0])-1]).days/365.25
    assert abs((path[-1]/path[0])**(1/years)-1-row.cagr) < 1e-9
    assert abs((path/np.maximum.accumulate(path)-1).min()-row.drawdown) < 1e-9


if __name__ == "__main__":
    from total_core import Market, ROOT
    market = Market()

    for version, expected in [("v12", 180), ("v13", 12), ("v14", 18)] + [(f"v{i}", 18) for i in range(15, 22)]:
        folder = ROOT / version
        table = pd.read_csv(folder/"summary.csv")
        assert len(table) == expected
        for case in table.itertuples():
            verify(market, case, folder)
        nav = pd.read_csv(folder/"2021_100000_12_normal_nav.csv", index_col=0).nav
        returns = nav.div(nav.shift(fill_value=100000))-1
        largest = returns.nlargest(5)
        largest.to_csv(folder/"top_five.csv", header=["daily_return"])
        print(version, "without top five", (1+returns.drop(largest.index)).prod()-1)
        print(version, len(table), "paths checked", table.trades.sum(), "fills")
