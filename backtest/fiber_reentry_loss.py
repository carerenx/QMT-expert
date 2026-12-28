"""Offline paired minute replay. See DayT_v0697_ReentryLoss.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_start_trend import WINDOWS, cost, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0697_ReentryLoss import ReentryLoss

OUT = cost.ROOT / 'reentry_loss'
RULES = {'base': None, 'half8': .08, 'half10': .10, 'half12': .12, 'half15': .15, 'flat10': .10}


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    assert b['history'].index.min() >= '20200101'
    assert (b['history'].index[59:] < b['days']).all()
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start + 480 if historical else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0, 1):
            row = dict(group=group, code=code, start=first, last=days[end-1], slip=slip)
            for name, loss in RULES.items():
                if name not in ('base', 'half8') and not row['half8_count']:
                    for suffix in ('', '_dd', '_count', '_early'):
                        row[name+suffix] = row['base'+suffix]
                    continue
                policy = ReentryLoss(loss, name == 'flat10') if loss else None
                result, trades, curve = cost.run(
                    local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                    guard=policy, timing=policy, slip=slip)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iloc[0]) < 1e-5
                row[name] = result.net.iloc[0]
                row[name+'_dd'] = result.dd.iloc[0]
                row[name+'_count'] = len(policy.triggers) if policy else 0
                row[name+'_early'] = curve[-60*240-1] / curve[0] - 1
            rows.append(row)
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [row for batch in workers.map(sample, jobs()) for row in batch]
    data = pd.DataFrame(rows)
    prior = pd.read_csv(cost.ROOT/'recovery_age/accounts.csv', dtype={'start':str}).query("account=='fixed'")
    check = data.merge(prior, on=['group','code','start','slip'], validate='one_to_one')
    assert len(check) == len(data) == len(prior) == 1310
    for col in ('base','base_dd','base_early'):
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    data.to_csv(OUT/'accounts.csv', index=False)
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100 * means[['base','base_dd','half10','half10_dd','flat10','flat10_dd']]).round(3))


def extend(fetch=False):
    """Append completed sessions after the frozen cross-stock endpoint, for 601869 only."""
    from backtest.fiber_cycle import CODE
    days = pd.bdate_range('20261216', '20261228').strftime('%Y%m%d').tolist()
    if fetch:
        import sys
        sys.path.insert(0, 'integrations/bigqmt_pipe/src')
        from bigqmt_signal_trader.xtquant_compat import configure, load_client_config
        if load_client_config()['redis_config']['transport'] != 'pipe':
            raise RuntimeError('Pipe transport required')
        _, data = configure()
        OUT.mkdir(exist_ok=True)
        assert data.get_trading_dates('SH', days[0], days[-1]) == days
        actions = data.get_divid_factors(CODE, '20261110', days[-1])
        assert actions.interest.to_dict() == {'20261110': 1.06}
        for period in ('1m', '1d'):
            data.get_market_data_ex(['open','high','low','close','volume'], [CODE], period=period,
                                    start_time=days[0], end_time=days[-1], dividend_type='none',
                                    fill_data=False)[CODE].to_csv(OUT/(period+'.csv'), index_label='time')
    f = pd.read_csv(OUT/'1m.csv', dtype={'time':str})
    daily = pd.read_csv(OUT/'1d.csv', dtype={'time':str}).set_index('time')
    times = ['093000'] + [t for s in ('09:31', '13:01')
                          for t in pd.date_range('20261228 '+s, periods=120, freq='min').strftime('%H%M%S')]
    assert f.time.tolist() == [d+t for d in days for t in times]
    assert daily.index.tolist() == days
    assert f.low.gt(0).all() and f.volume.ge(0).all()
    assert f.open.between(f.low, f.high).all() and f.close.between(f.low, f.high).all()
    g = f.groupby(f.time.str[:8])
    check = g.agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'})
    np.testing.assert_allclose(check, daily[check.columns], atol=.001, rtol=0)
    b = cost.load(True)
    assert b['days'][-1] == '20261215'
    closes = pd.Series(np.r_[b['close'][-1,-1], daily.close.to_numpy()[:-1]],
                       index=['20261215']+days[:-1])
    ratio = b['history'].iloc[-1] / b['previous'][-1]
    b['history'] = pd.concat([b['history'], closes * ratio])
    b['previous'] = np.r_[b['previous'], closes]
    b['days'] = np.concatenate([b['days'], days])
    b['div'] = np.r_[b['div'], np.zeros(len(days))]
    minutes = f[f.time.str[8:] != '093000'].copy()
    minutes['mark'] = minutes.close.where(minutes.volume > 0).ffill()
    for key in ('open','close','volume','mark'):
        values = minutes[key].to_numpy().reshape(-1,240)
        assert np.isfinite(values).all()
        b[key] = np.vstack([b[key], values])
    return b


def latest(fetch=False):
    b = extend(fetch)
    for name, loss in RULES.items():
        policy = ReentryLoss(loss, name == 'flat10') if loss else None
        result, trades, curve = cost.run(b, cost.PARAMS, trace=True, strict_volume=True,
                                         guard=policy, timing=policy)
        trades.to_csv(OUT/(name+'.csv'), index=False)
        print(name, result[['net','dd','end','shares']].round(5).to_dict('records'),
              b['days'][policy.triggers] if policy else [])
        if name == 'base':
            assert abs(curve[-241] - 158425.97237) < .001
            print('12/25 and 12/28 equity', curve[-241], curve[-1])
    # Hold the original pre-December capital fixed to isolate the last decision.
    start = list(b['days']).index('20261130')
    for loss in (.08, .10, .12, .15):
        policy = ReentryLoss(loss)
        policy.pending = True
        result, trades, _ = cost.run(b, cost.PARAMS, start=start, trace=True, strict_volume=True,
                                      shares_start=0, cash_start=179819.54135, guard=policy, timing=policy)
        print('Nov 30 onward', loss, result.end.iloc[0], trades.to_dict('records'))


if __name__ == '__main__':
    import sys
    if '--latest' in sys.argv:
        latest('--fetch' in sys.argv)
    else:
        main()
