"""python -m backtest.fiber_recent [--fetch] ; see DayT_v0652_Recent.md."""
from copy import deepcopy
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from backtest.fiber_cycle import CASH, CODE, KEYS, SOURCE, load, run, strategy

ROOT = Path('output/fiber_1228')
FIRST = '20261026'
END = '20261225'
SNAPSHOT = '20261228144000'
STARTS = ['20261221', '20261214', '20261126', FIRST]


def fetch():
    sys.path.insert(0, 'integrations/bigqmt_pipe/src')
    from bigqmt_signal_trader.xtquant_compat import configure, load_client_config
    if load_client_config()['redis_config']['transport'] != 'pipe':
        raise RuntimeError('Pipe transport required')
    _, data = configure()
    ROOT.mkdir(exist_ok=True, parents=True)
    dates = data.get_trading_dates('SH', FIRST, END)
    (ROOT / 'days.txt').write_text('\n'.join(dates))
    data.get_divid_factors(CODE, FIRST, SNAPSHOT[:8]).to_csv(ROOT / 'actions.csv')
    for period, end in [('1d', END), ('1m', SNAPSHOT)]:
        frame = data.get_market_data_ex(
            ['open', 'high', 'low', 'close', 'volume'], [CODE], period=period,
            start_time=FIRST, end_time=end, fill_data=False, dividend_type='none')[CODE]
        frame.to_csv(ROOT / (period + '.csv'), index_label='time')


def checked_data():
    days = (ROOT / 'days.txt').read_text().splitlines()
    assert days == pd.bdate_range(FIRST, END).strftime('%Y%m%d').tolist()
    daily = pd.read_csv(ROOT / '1d.csv', dtype={'time': str}).set_index('time')
    assert daily.index.tolist() == days
    bars = pd.read_csv(ROOT / '1m.csv', dtype={'time': str})
    times = ['093000'] + [stamp for start in ['09:31', '13:01']
                          for stamp in pd.date_range('20261225 ' + start, periods=120,
                                                     freq='min').strftime('%H%M%S')]
    assert bars.time.tolist() == [d + t for d in days + [SNAPSHOT[:8]] for t in times if d + t <= SNAPSHOT]
    assert (bars.low > 0).all() and (bars.volume >= 0).all()
    assert bars.open.between(bars.low, bars.high).all() and bars.close.between(bars.low, bars.high).all()
    groups = dict(list(bars.groupby(bars.time.str[:8])))
    for day in days:
        f = groups[day]
        np.testing.assert_allclose([f.open.iloc[0], f.high.max(), f.low.min(), f.close.iloc[-1], f.volume.sum()],
                                   daily.loc[day], atol=.001)
    actions = pd.read_csv(ROOT / 'actions.csv', index_col=0)
    assert not actions[['stockBonus', 'stockGift', 'allotNum', 'gugai']].any().any()
    assert actions.interest.to_dict() == {20261110: 1.06}
    return groups, {'20261110': 1.06}


def history(groups, dividends):
    b = load(True)
    params = pd.DataFrame([strategy.PARAMETERS], columns=KEYS)
    cycle = strategy.FiberCycle()
    warm = pd.read_pickle(SOURCE / 'candidate_daily_raw.pkl')[CODE].loc['20200101':].close.iloc[:60]
    for day, close in warm.items():
        cycle.close_session(day, close)
    states = {}
    for i, day in enumerate(b['days']):
        if day >= FIRST:
            states[day] = deepcopy(cycle)
            f = groups[day].iloc[1:]
            for field in ['open', 'close', 'volume']:
                np.testing.assert_allclose(f[field], b[field][i], atol=.001)
        cycle.close_session(day, b['close'][i, -1], b['div'][i] / .8)
    assert vars(cycle) == vars(strategy.live_cycle())
    for day, f in groups.items():
        if day > cycle.day:
            states[day] = deepcopy(cycle)
            if day <= END:
                cycle.close_session(day, f.close.iloc[-1], dividends.get(day, 0.))
    prefix = run(b, params, end=list(b['days']).index(FIRST), strict_volume=True).iloc[0]
    full, trades, _ = run(b, params, trace=True, strict_volume=True)
    cash = prefix.end - prefix.shares * states[FIRST].previous
    print('Original fills', trades[trades.day >= FIRST].to_string(index=False))
    return states, int(prefix.shares), cash, full.end.iloc[0]


def simulate(groups, dividends, states, start, shares, cash, slip=0):
    curve = []
    fills = []
    snapshots = {}
    for day, f in groups.items():
        if day < start:
            continue
        model = deepcopy(states[day])
        dividend = dividends.get(day, 0.)
        cash += shares * dividend * .8
        snapshots[day] = (shares, cash)
        marks = f.close.where(f.volume > 0).ffill().to_numpy()
        assert np.isfinite(marks).all()
        curve.extend(cash + shares * marks[:6])
        signal = f.iloc[5]
        next_bar = f.iloc[6]
        size, limit = model.plan(day, 935, signal.close, shares, shares, cash)
        capacity = int(min(signal.volume, next_bar.volume) // 100) * 100
        size = max(-capacity, min(size, capacity))
        price = round(next_bar.open + np.sign(size) * slip, 2)
        reference = model.previous - dividend
        if (size and all(abs(p / reference - 1) < .095 for p in (signal.close, limit, next_bar.open))
                and size * (price - limit) <= 0):
            value = abs(size) * price
            fee = max(5., value * .00025) + value * (.00001 if size > 0 else .00051)
            cash -= size * price + fee
            shares += size
            assert cash >= 0 and shares >= 0
            fills.append((day, size, price, round(fee, 2)))
        curve.extend(cash + shares * marks[6:])
        if day == '20261215' and start == FIRST and slip == 0:
            snapshots['checkpoint'] = curve[-1]
        if day == END:
            complete = np.array(curve)
            final = (shares, cash)
    initial = complete[0]
    hold = initial + snapshots[start][0] * (
        groups[END].close.iloc[-1] - groups[start].open.iloc[0] +
        sum(v * .8 for d, v in dividends.items() if start < d <= END))
    drawdown = (complete / np.maximum.accumulate(complete) - 1).min()
    print(f'{start} initial={initial:.2f} end={complete[-1]:.2f} PnL={complete[-1]-initial:.2f} '
          f'net={complete[-1]/initial-1:.2%} dd={drawdown:.2%} hold={hold/initial-1:.2%} '
          f'intraday_net={curve[-1]/initial-1:.2%} shares={final[0]} cash={final[1]:.2f}')
    for day, size, price, fee in fills:
        print(f'  {day} {size:+d} @ {price:.2f} fee={fee:.2f}')
    return snapshots


def main():
    if sys.argv[1:] == ['--fetch']:
        fetch()
    groups, dividends = checked_data()
    states, shares, cash, expected = history(groups, dividends)
    print('Continuous', shares, cash)
    past = simulate(groups, dividends, states, FIRST, shares, cash)
    np.testing.assert_allclose(past['checkpoint'], expected, atol=.001, rtol=0)
    for start in STARTS[:-1]:
        simulate(groups, dividends, states, start, *past[start])
    for slip in [0., .01]:
        print('Independent, slip', slip)
        for start in STARTS:
            simulate(groups, dividends, states, start, 200, CASH, slip)
    model = states[SNAPSHOT[:8]]
    print('Today invested/peak/activation', model.invested, model.peak,
          min(list(model.closes)[1:]) * 1.8 * model.previous / model.closes[-1])


if __name__ == '__main__':
    main()
