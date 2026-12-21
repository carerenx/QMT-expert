"""Offline minute validation. See DayT_v0647_BreakoutDayT.md."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from backtest.dayt_0646 import CODES, CHECK, LOCAL, OUT, SRC, run
from backtest.dayt_0646 import prepare as prepare_recent

HISTORY = 'archive2020_24'
UNSEEN = ['601828.SH', '002149.SZ', '600708.SH', '002506.SZ', '000681.SZ',
          '002757.SZ', '601106.SH', '601588.SH', '000912.SZ', '603696.SH',
          '002086.SZ', '601975.SH', '600151.SH', '000551.SZ', '002303.SZ',
          '601388.SH', '600162.SH', '002285.SZ', '603260.SH', '600152.SH']
HOLDOUT = ['000546.SZ', '000767.SZ', '600853.SH', '600990.SH', '600477.SH',
           '600664.SH', '002811.SZ', '002497.SZ', '002426.SZ', '002256.SZ',
           '600868.SH', '600829.SH', '600376.SH', '002489.SZ', '002589.SZ',
           '003016.SZ', '000700.SZ', '002300.SZ', '600307.SH', '600589.SH']
LONG = [code for code in CODES + CHECK if code not in ('000559.SZ', '600345.SH')]


def prepare():
    path = OUT / HISTORY
    path.mkdir(parents=True, exist_ok=True)
    reference = None
    daily = {}
    minutes = [t for start in ['09:31', '13:01']
               for t in pd.date_range('20250101 ' + start, periods=120, freq='min').strftime('%H%M')]
    for code in LONG:
        ticker = code[-2:].lower() + code[:6]
        parts = []
        for year in range(2020, 2025):
            frame = pd.read_csv(LOCAL / f'{year}_1min' / f'{ticker}_{year}.txt', header=0,
                                names=['ticker','day','minute','open','high','low','close','volume'],
                                dtype={'day': str, 'minute': str})
            assert frame.ticker.eq(ticker).all() and frame.day.str.startswith(str(year)).all()
            parts.append(frame[frame.minute != '0930'])
        f = pd.concat(parts).sort_values(['day', 'minute'])
        days = sorted(f.day.unique())
        if reference is None:
            reference = days
        assert days == reference and len(days) == 1212
        assert list(f.minute) == minutes * len(days)
        assert (f.volume >= 0).all() and (f.low > 0).all()
        for field in ['open', 'close']:
            assert f[field].between(f.low, f.high).all()
        bars = f.groupby('day').agg(dict(open='first', high='max', low='min', close='last', volume='sum'))
        assert bars.volume.gt(0).all() and bars.close.pct_change().abs().max() <= .105
        daily[code] = bars
        f.index = f.day + f.minute + '00'
        f.loc[f.day >= days[60], ['open','high','low','close','volume']].to_csv(
            path / (code + '_1m_full.csv'), index_label='time')
        print(code, days[60], days[-1], len(days) - 60, flush=True)
    for name in ['daily_front', 'candidate_daily_raw']:
        pd.to_pickle(daily, path / (name + '.pkl'))
    pd.to_pickle({c: pd.DataFrame() for c in LONG}, path / 'candidate_factors.pkl')
    (path / 'candidate_details.json').write_bytes((SRC / 'candidate_details.json').read_bytes())
    (path / 'daily_coverage.json').write_text(json.dumps(dict(valid_by_day=dict.fromkeys(reference[60:], len(LONG)),
        minute_source='local unadjusted minutes, no distributions, price diagnostic')))


def audit(job, core=False, dynamic=False):
    name, code, slip = job
    path = OUT / name
    prices = pd.read_csv(path / (code + '_1m_full.csv'), dtype={'time': str})
    daily = prices.groupby(prices.time.str[:8]).close.last()
    actions = pd.read_pickle(path / 'candidate_factors.pkl')[code].to_dict('index')
    initial = 2141.58 + 200 * prices.open.iloc[0]
    rows = []
    modes = ['base', 'trend', 'guard', 'breakout', 'breakoutT', 'trail', 'trailT', 'strong', 'strongT']
    if name == 'continuous':
        modes = ['base', 'strongT', 'guard', 'strong']
    elif name != 'holdout':
        modes.append('dayt')
    if core:
        modes = ['base', 'core', 'coreT']
    if dynamic:
        modes = ['base', 'dynamic', 'dynamicT']
    for mode in modes:
        folder = path / (code + '_' + mode + str(slip))
        r = json.loads((folder / 'result.json').read_text(encoding='utf8'))
        assert abs(r['initial_equity'] - initial) < .001, folder
        values = pd.read_csv(folder / 'equity.csv', usecols=['equity']).equity
        assert len(values) == len(prices) and values.notna().all(), folder
        drawdown = (1 - values / values.cummax().clip(lower=initial)).max()
        assert abs(drawdown - r['max_drawdown']) < 1e-8, folder
        eod = values.to_numpy()[239::240]
        fills = {}
        if r['fills']:
            data = pd.read_csv(folder / 'fills.csv')
            assert len(data) == r['fills']
            for f in data.itertuples():
                fills.setdefault(f.time[:10].replace('-', ''), []).append(f)
        cash = 2141.58
        hold = cash
        shares = 200
        flat = 0
        fees = 0
        t_sales = 0
        balances = []
        for i, (day, close) in enumerate(daily.items()):
            dividend = float(actions.get(day, {}).get('interest', 0)) * .8
            cash += dividend * shares
            hold += dividend * 200
            available = shares
            for f in fills.pop(day, []):
                assert f.shares % 100 == 0 and f.price > 0
                if f.shares < 0:
                    available += f.shares
                shares += f.shares
                cash -= f.price * f.shares + f.fee
                balances.append(cash)
                fees += f.fee
                t_sales += int(f.label == 'T-sell')
                assert cash >= -.001 and available >= 0 and shares == f.position, (folder, f)
            assert abs(cash + shares * close - eod[i]) < .011, (folder, day, cash, shares, close, eod[i])
            flat += int(shares == 0)
        assert not fills and abs(eod[-1] - r['final_equity']) < .001
        if balances:
            data['cash'] = balances
            data.to_csv(folder / 'fills_reconciled.csv', index=False, float_format='%.6f')
        assert abs(eod[-1] / initial - 1 - r['return']) < 1e-8
        hold_return = (hold + 200 * close) / initial - 1
        if mode == 'base':
            assert abs(hold_return - r['hold_return']) < 1e-8
        rows.append(dict(period=name, code=code, slip=slip, mode=mode, initial=initial, end=eod[-1],
                         net=r['return'] * 100, hold=hold_return * 100, dd=drawdown * 100,
                         fills=r['fills'], fees=fees, shares=shares, flat_days=flat, t_sales=t_sales))
    return rows


def report():
    jobs = [(name, code, slip) for name, codes in [(HISTORY, LONG), ('local', CODES + CHECK),
            ('recent', CODES + CHECK), ('holdout', HOLDOUT)]
            for code in codes for slip in ([0, 1] if name == 'recent' else [0])]
    with ProcessPoolExecutor(4) as pool:
        table = pd.DataFrame(row for batch in pool.map(audit, jobs) for row in batch)
    index = ['period', 'code', 'slip']
    base = table[table['mode'] == 'base'].set_index(index).net
    table = table.join(base.rename('baseline'), on=index, validate='many_to_one')
    table['improvement'] = table.net - table.baseline
    table['beat'] = table.improvement > 0
    table.to_csv(OUT / 'validated.csv', index=False, float_format='%.6f')
    groups = table.groupby(['period', 'slip', 'mode'])
    stats = groups[['net','dd','hold','improvement','flat_days']].median()
    stats['wins'] = groups.beat.sum()
    stats['mean'] = groups.net.mean()
    stats['worst_dd'] = groups.dd.max()
    stats['n'] = groups.size()
    stats.to_csv(OUT / 'validation_stats.csv', float_format='%.5f')
    print(stats.round(2).to_string())


def plot():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
    plt.rcParams['axes.unicode_minus'] = False
    fig, axes = plt.subplots(3, 1, figsize=(12, 10), constrained_layout=True)
    modes = ['hold', 'base', 'guard', 'breakoutT', 'trailT', 'strongT']
    labels = ['持有', 'v0628', 'v0646', 'v0647', 'v0648', 'v0649']
    colors = ['#808998', '#0c2548', '#078871', '#a13c52', '#9157b2', '#ec8a29']
    for ax, name in zip(axes, [HISTORY, 'local', 'recent']):
        source = OUT / name
        for mode, label, color in zip(modes, labels, colors):
            directory = source / ('601869.SH_' + ('base' if mode == 'hold' else mode) + '0')
            initial = json.loads((directory / 'result.json').read_text(encoding='utf8'))['initial_equity']
            field = 'hold_equity' if mode == 'hold' else 'equity'
            frame = pd.read_csv(directory / 'equity.csv', usecols=['time', field]).iloc[239::240]
            returns = frame[field] / initial - 1
            dates = pd.to_datetime(frame.time)
            ax.plot(dates, returns, color=color, lw=1.5, label=f'{label}  {returns.iloc[-1]:+.1%}')
        ax.set_title(f'{dates.iloc[0]:%Y-%m-%d} 至 {dates.iloc[-1]:%Y-%m-%d}', loc='left')
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis='y', alpha=.22)
        ax.spines[['top', 'right']].set_visible(False)
        ax.legend(loc='center left', bbox_to_anchor=(1, .5), frameon=False)
    fig.suptitle('长飞光纤  ·  各段独立从 200 股及 2141.58 元起步，日末累计收益（前两段不含分红）')
    fig.savefig(OUT / '601869_comparison.png', dpi=130)
    plt.close(fig)


def continuous():
    code = '601869.SH'
    path = OUT / 'continuous'
    path.mkdir(exist_ok=True)
    filename = code + '_1m_full.csv'
    frames = [pd.read_csv(OUT / n / filename, dtype={'time': str}) for n in [HISTORY, 'local', 'recent']]
    f = pd.concat(frames, ignore_index=True)
    assert f.time.is_monotonic_increasing and f.time.is_unique and len(f) == 1610 * 240
    bars = f.groupby(f.time.str[:8]).agg(dict(open='first', high='max', low='min', close='last', volume='sum'))
    assert len(bars) == 1610 and bars.volume.gt(0).all()
    warmup = pd.read_pickle(OUT / HISTORY / 'candidate_daily_raw.pkl')[code].iloc[:60]
    raw = pd.concat([warmup, bars])
    assert raw.index.is_unique and raw.index.is_monotonic_increasing
    factors = pd.read_pickle(OUT / 'recent' / 'candidate_factors.pkl')[code]
    front = raw.copy()
    for day, action in factors.sort_index().iterrows():
        prior = raw.loc[raw.index < day].close.iloc[-1]
        front.loc[front.index < day, ['open', 'high', 'low', 'close']] *= (prior - action.interest) / prior
    f.to_csv(path / filename, index=False)
    pd.to_pickle({code: raw}, path / 'candidate_daily_raw.pkl')
    pd.to_pickle({code: front}, path / 'daily_front.pkl')
    pd.to_pickle({code: factors}, path / 'candidate_factors.pkl')
    (path / 'candidate_details.json').write_bytes((SRC / 'candidate_details.json').read_bytes())
    (path / 'daily_coverage.json').write_text(json.dumps(dict(valid_by_day=dict.fromkeys(bars.index, 1),
        minute_source='local through 20251215, then QMT, incomplete historic distributions')))
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(run, [('continuous', code, 0, m) for m in ['base', 'strongT', 'guard', 'strong']]))
    rows = audit(('continuous', code, 0))
    pd.DataFrame(rows).to_csv(OUT / 'continuous.csv', index=False)
    print(pd.DataFrame(rows).round(2).to_string())


if __name__ == '__main__':
    task = sys.argv[1]
    if task == 'prepare':
        prepare()
    elif task == 'continuous':
        continuous()
    elif task == 'stress':
        with ProcessPoolExecutor(2) as pool:
            list(pool.map(run, [('continuous', '601869.SH', 1, mode)
                                for mode in ['base', 'strongT', 'strong', 'guard']]))
        print(pd.DataFrame(audit(('continuous', '601869.SH', 1))).round(3).to_string())
    elif task == 'report':
        report()
        plot()
    elif task == 'holdout':
        prepare_recent(HOLDOUT)
        with ProcessPoolExecutor(5) as pool:
            list(pool.map(run, [('holdout', c, 0, 'base') for c in HOLDOUT]))
    elif task == 'baseline':
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(run, [(HISTORY, c, 0, 'base') for c in LONG]))
    elif task == 'dynamic':
        prepare_recent(UNSEEN, 'unseen')
        jobs = [('continuous', '601869.SH', s) for s in (0, 1)]
        jobs += [(n, '601869.SH', 0) for n in (HISTORY, 'local', 'recent')]
        jobs += [('recent', '601869.SH', 1)]
        jobs += [('unseen', c, 0) for c in UNSEEN]
        with ProcessPoolExecutor(4) as pool:
            list(pool.map(run, [(n, c, s, m) for n, c, s in jobs
                                for m in (['base', 'dynamic', 'dynamicT'] if n == 'unseen' else ['dynamic', 'dynamicT'])]))
        table = pd.DataFrame(row for job in jobs for row in audit(job, dynamic=True))
        table.to_csv(OUT / 'dynamic.csv', index=False)
        print(table.groupby(['period', 'slip', 'mode'])[['net','dd','hold']].median().round(3).to_string())
    elif task == 'core':
        jobs = [('continuous', '601869.SH', s) for s in (0, 1)]
        jobs += [(n, '601869.SH', 0) for n in (HISTORY, 'local', 'recent')]
        jobs += [('recent', '601869.SH', 1)]
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(run, [(n, c, s, m) for n, c, s in jobs for m in ('coreT', 'core')]))
        table = pd.DataFrame(row for job in jobs for row in audit(job, core=True))
        table.to_csv(OUT / 'core.csv', index=False)
        print(table.round(3).to_string())
    elif task == 'strong':
        jobs = [(name, c, slip, m) for name, codes in [('recent', CODES + CHECK), ('local', CODES + CHECK),
                (HISTORY, LONG), ('holdout', HOLDOUT)] for c in codes
                for slip in ([0, 1] if name == 'recent' else [0]) for m in ['strong', 'strongT']]
        with ProcessPoolExecutor(4) as pool:
            list(pool.map(run, jobs))
    elif task == 'trailing':
        jobs = [(name, c, slip, mode) for name in ['recent', 'local', HISTORY]
                for c in (LONG if name == HISTORY else CODES + CHECK)
                for slip in ([0, 1] if name == 'recent' else [0])
                for mode in ['trail', 'trailT']]
        jobs += [('holdout', c, 0, m) for c in HOLDOUT
                 for m in ['trend', 'guard', 'breakout', 'breakoutT', 'trail', 'trailT']]
        with ProcessPoolExecutor(5) as pool:
            list(pool.map(run, jobs))
    elif task == 'compare':
        jobs = [(name, c, slip, mode) for name in ['recent', 'local', HISTORY]
                for c in (LONG if name == HISTORY else CODES + CHECK)
                for slip in ([0, 1] if name == 'recent' else [0])
                for mode in ['breakout', 'breakoutT', 'trend', 'guard', 'dayt']]
        with ProcessPoolExecutor(7) as pool:
            list(pool.map(run, jobs))
    else:
        raise SystemExit('expected prepare, baseline, holdout, compare, trailing, strong, continuous, stress, core, dynamic or report')
