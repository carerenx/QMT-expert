"""Offline diagnostic: python -m backtest.fiber_peak_attribution. See DayT_v0707_Attribution.md."""
import numpy as np
import pandas as pd

from backtest.fiber_peak_budget import OUT as PRIOR, PeakTrim, cost, jobs, load_sample

OUT = cost.ROOT / 'peak_attribution'
KEY = ['group', 'code', 'start', 'slip']
PARTS = ['fixed', 'initial_gap', 'buys', 'sells', 'fees']


def ledger(days, close, dividends, base, half):
    """Daily changes in half minus base equity, in yuan. Both start with 200 shares."""
    frame = pd.DataFrame({'close':close, 'dividend':dividends}, index=days)
    frame['move'] = frame.close.diff().fillna(0.) + frame.dividend
    frame['fees'] = 0.
    for side in ('buy', 'sell'):
        frame[side] = 0.
        frame[side+'_mark'] = 0.
    for trades, sign in [(base, -1), (half, 1)]:
        t = trades.set_index('day').reindex(days, fill_value=0.)
        frame['fees'] -= sign * t.fee
        for side, qty in [('buy', t.quantity.clip(lower=0)), ('sell', t.quantity.clip(upper=0))]:
            frame[side] += sign * qty
            frame[side+'_mark'] += sign * qty * (frame.close - t.price)
    frame['shares'] = (frame.buy + frame.sell).cumsum()
    frame['carry'] = frame.shares.shift(fill_value=0.) * frame.move
    frame['gap'] = (frame.carry + frame.buy_mark + frame.sell_mark + frame.fees).cumsum()
    return frame


def decompose(frame, release, missing):
    """Rebase after release close. Each later fill contributes its mark and subsequent moves."""
    j = frame.index.get_loc(release)
    after = frame.iloc[j+1:].copy()
    after['fixed'] = -missing * after.move
    after['initial_gap'] = (frame.shares.iloc[j] + missing) * after.move
    for side in ('buy', 'sell'):
        after[side+'s'] = after[side+'_mark'] + after[side].cumsum().shift(fill_value=0.) * after.move
    np.testing.assert_allclose(after[PARTS].sum(axis=1).cumsum(), after.gap - frame.gap.iloc[j], atol=1e-7, rtol=0)
    return after


def replay(row, folder):
    historical = row.group.startswith('pool')
    b = load_sample('history' if historical else row.group, row.code, folder)
    start = list(b['days']).index(row.start)
    end = start + 480 if historical else len(b['days'])
    b['div'][start] = 0.
    assert end <= len(b['days']) and (b['history'].index[59:] < b['days']).all()
    trades = []
    curves = []
    for name, policy in [('base', None), ('half', PeakTrim())]:
        result, fills, curve = cost.run(b, cost.PARAMS, start=start, end=end, trace=True,
                                         strict_volume=True, slip=row.slip, guard=policy, timing=policy)
        assert abs(result.net.iloc[0] - row[name]) < 1e-9
        trades.append(fills)
        curves.append(curve[::240])
    initial = curves[0][0]
    frame = ledger(b['days'][start:end], b['close'][start:end,-1], b['div'][start:end], *trades)
    np.testing.assert_allclose(frame.gap, (curves[1] - curves[0])[1:], atol=1e-7, rtol=0)
    release = str(int(row.release))
    info = row[KEY + ['release','reason','short','missing']].to_dict()
    info['release_gap'] = frame.at[release,'gap'] / initial
    info['end_gap'] = frame.gap.iloc[-1] / initial
    info['release_shares'] = frame.at[release,'shares']
    if row.reason == 'break':
        after = decompose(frame, release, row.missing)
        frame[PARTS[:-1]] = after[PARTS[:-1]]
        assert abs(info['release_gap'] - row.gap) < 1e-9
        if len(after) >= 20:
            values = after.iloc[:20][PARTS].sum() / initial
            np.testing.assert_allclose([values.fixed, values.sum()], [row.exposure20, row.change20], atol=1e-9)
            info.update(values.to_dict(), change20=values.sum())
    frame.index.name = 'day'
    return info, frame.assign(**row[KEY].to_dict())


def main():
    OUT.mkdir(exist_ok=True)
    data = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    samples = data[data.reason.notna() & ~data.group.isin(['extended','fiber'])]
    paths = {(group, code):folder for group, code, folder in jobs()}
    rows, frames = zip(*(replay(row, paths[row.group,row.code]) for _, row in samples.iterrows()))
    events = pd.DataFrame(rows)
    events.to_csv(OUT/'events.csv', index=False)
    pd.concat(frames).to_csv(OUT/'daily.csv')
    complete = events.dropna(subset=['change20'])
    print((100*complete.groupby(['slip','missing'])[PARTS+['change20']].mean()).round(4).to_string())


if __name__ == '__main__':
    main()
