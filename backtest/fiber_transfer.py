"""python -m backtest.fiber_transfer screen | collect | verify. No broker access."""
import sys
import numpy as np
import pandas as pd

from backtest.dayt_0646 import LOCAL
from backtest.fiber_cycle import CASH, ROOT, KEYS, strategy, run

OUT = ROOT / 'transfer'
PEERS = ['600487.SH', '600522.SH', '600498.SH', '000070.SZ', '600105.SH']
END = '20261215'
CUT = '20251216'


def path_for(code, year):
    return LOCAL / f'{year}_1min' / f'{code[-2:].lower()}{code[:6]}_{year}.txt'


def daily(path):
    chunks = path.read_bytes().split(b',1500,')
    dates = [x[-8:].decode() for x in chunks[:-1]]
    prices = [float(x.split(b',', 4)[3]) for x in chunks[1:]]
    return pd.Series(prices, index=dates)


def screen():
    OUT.mkdir(exist_ok=True, parents=True)
    calendar = daily(path_for('601869.SH', 2024)).index
    assert len(calendar) == 242 and calendar.is_unique and calendar.is_monotonic_increasing
    rows = []
    for path in sorted((LOCAL / '2024_1min').glob('*_2024.txt')):
        if not path.name.startswith(('sh60', 'sz00')):
            continue
        code = path.name[2:8] + '.' + path.name[:2].upper()
        if code == '601869.SH':
            continue
        prices = daily(path)
        if prices.index.equals(calendar) and prices.gt(0).all():
            rows.append([code, prices.iloc[-1], (prices / prices.rolling(80).min()).max()-1])
    pool = pd.DataFrame(rows, columns=['code','price','peak']).set_index('code')
    pool.to_csv(OUT/'pool.csv')
    others = pool.drop(PEERS, errors='ignore')
    jumps = others[others.peak >= .8].nlargest(24, 'peak')
    controls = others[others.peak < .4]
    selected = []
    for price in jumps.price:
        pick = (controls.price - price).abs().idxmin()
        selected.append(pick)
        controls = controls.drop(pick)
    sample = pd.concat([pool.reindex(PEERS).assign(group='peer'),
                        jumps.assign(group='jump'), pool.loc[selected].assign(group='control')])
    sample.to_csv(OUT/'sample.csv')
    print(len(pool), sample.round(2))


def collect(out=OUT, cut=CUT):
    from backtest.prepare_v0628_qmt import BigQmtRpcClient, BigQmtXtData, load_client_config
    cfg = load_client_config()
    assert cfg['redis_config']['transport'] == 'pipe' and not cfg['redis_config']['redis_enabled']
    client = BigQmtRpcClient(account_id=cfg['account_id'], timeout_seconds=25)
    api = BigQmtXtData(client)

    def read(code, period, start):
        return api.get_market_data_ex(field_list=['open','high','low','close','volume'],
            stock_list=[code], period=period, start_time=start, end_time=END, count=-1,
            dividend_type='none', fill_data=False, chunk_size=0, timeout_seconds=30,
            use_formula=False, heal=False, subscribe=False).get(code)

    dates = api.get_trading_dates('SH', start_time='20240101', end_time=END)
    assert list(daily(path_for('601869.SH', 2024)).index) == [d for d in dates if d < '20250101']
    pd.Series(dates).to_csv(out/'dates.csv', index=False, header=False)
    recent = [d for d in dates if d >= cut]
    for code in pd.read_csv(out/'sample.csv').code:
        target = out / (code+'.pkl')
        if target.exists():
            continue
        name = api.get_instrument_detail(code)['InstrumentName']
        raw = read(code, '1d', '20240901')
        factors = api.get_divid_factors(code, '20240901', END)
        minute = read(code, '1m', cut)
        existing = set(minute.index.str[:8]) if minute is not None and len(minute) else set()
        missing = sorted(set(recent) - existing)
        if missing:
            client.call('download_history_data2', {'stock_list':[code], 'period':'1m',
                        'start_time':missing[0], 'end_time':missing[-1]}, timeout_seconds=60, use_formula=False)
            minute = read(code, '1m', cut)
        print(code, name, len(minute), len(raw), flush=True)
        pd.to_pickle((name, raw, factors, minute), target)


FIELDS = ['open','high','low','close','volume']
TIMES = [x for t in ['09:31', '13:01']
         for x in pd.date_range('20250102 '+t, periods=120, freq='min').strftime('%H%M%S')]


def prepare(code, raw, factors, minute, dates, cut=CUT):
    days = dates[dates >= '20250101']
    warm = dates[dates < '20250101'][-60:]
    sessions = warm.append(days)
    missing = sessions.difference(raw.index)
    if len(missing):
        raise ValueError(f'daily missing {len(missing)} from {missing[0]}')
    if factors is None:
        raise ValueError('no factor response')
    div = pd.Series(0., index=sessions)
    if len(factors):
        active = factors.loc[warm[0]:END]
        if active[['stockGift','stockBonus','allotNum','gugai']].ne(0).any().any():
            raise ValueError('noncash corporate action')
        assert active.index.is_unique and active.index.isin(sessions).all()
        div.loc[active.index] = active.interest
    warm_close = daily(path_for(code, 2024)).reindex(warm)
    local = pd.read_csv(path_for(code, 2025), header=0, names=['ticker','day','minute']+FIELDS,
                        dtype={'day':str,'minute':str})
    local = local[local.day < cut]
    local.index = local.day + local.minute + '00'
    frame = pd.concat([local[FIELDS], minute[FIELDS]])
    day = frame.index.str[:8]
    if not frame.groupby(day).volume.sum().reindex(days).sub(raw.loc[days].volume).abs().le(1).all():
        raise ValueError('volume mismatch or missing day')
    frame = frame[frame.index.str[8:] != '093000']
    if frame.index.tolist() != [d+t for d in days for t in TIMES]:
        raise ValueError('minute grid')
    if not (frame.low.gt(0) & frame.volume.ge(0) & frame.open.between(frame.low,frame.high)
            & frame.close.between(frame.low,frame.high)).all():
        raise ValueError('bad bars')
    group = frame.groupby(frame.index.str[:8])
    close = pd.concat([warm_close, group.close.last()])
    if not (close - raw.loc[sessions].close).abs().lt(.011).all():
        raise ValueError('close mismatch')
    if not group.volume.sum().gt(0).all() or (close.pct_change().abs() > .105).any():
        raise ValueError('zero volume or price discontinuity')
    previous = close.shift()
    adjusted = close * (previous / (previous-div)).fillna(1.).cumprod()
    bars = {k:frame[k].to_numpy().reshape(-1,240) for k in ['open','close','volume']}
    mark = frame.close.where(frame.volume.gt(0)).ffill().to_numpy().reshape(-1,240)
    if not np.isfinite(mark).all() or not np.allclose(mark[:,-1], bars['close'][:,-1]):
        raise ValueError('stale mark')
    bars.update(mark=mark, days=days.to_numpy(), previous=(previous-div).loc[days].to_numpy(),
                div=div.loc[days].to_numpy()*.8, history=adjusted.iloc[:-1])
    return bars, close, div


def check_state(b, close, div, trades, row):
    model = strategy.FiberCycle()
    fills = trades.set_index('day').to_dict('index')
    cash = CASH
    shares = 200
    exits = 0
    for day, price in close.iloc[:60].items():
        model.close_session(day, price, div[day])
    for i, day in enumerate(b['days']):
        cash += shares * div[day] * .8
        qty, limit = model.plan(day, 935, b['close'][i,4], shares, shares, cash)
        opening = b['open'][i,5]
        capacity = int(b['volume'][i,4]//100)*100
        if (not b['volume'][i,5] or abs(opening/b['previous'][i]-1) >= .095
                or (qty and qty*(opening-limit)>0)):
            qty = 0
        qty = max(-capacity, min(qty, capacity))
        assert qty == fills.get(day, {}).get('quantity', 0), day
        if qty:
            value = abs(qty)*opening
            cash -= qty*opening + max(5., value*.00025) + value*(.00051 if qty<0 else .00001)
            shares += qty
            assert shares == fills[day]['shares'] and abs(cash-fills[day]['cash']) < .001
        prior = model.invested
        model.close_session(day, close[day], div[day])
        exits += int(prior and not model.invested)
    assert abs(row['end'] - cash - shares*close.iloc[-1]) < .001
    return exits


def evaluate(b, close, div):
    assert strategy.PARAMETERS == (80, .8, .175, .475, 6, 0, True)
    params = pd.DataFrame([strategy.PARAMETERS], columns=KEYS)
    base = params.assign(rise=100.)
    result, trades, curve = run(b, params, trace=True)
    full, _, benchmark = run(b, base, trace=True)
    row = result.iloc[0].to_dict()
    row['signals'] = check_state(b, close, div, trades, row)
    row['sells'] = (trades.quantity < 0).sum()
    row['returns_after_sell'] = ((trades.quantity > 0) & (trades.quantity.shift() < 0)).sum()
    row['base'] = full.net.iat[0]
    row['base_dd'] = full.dd.iat[0]
    row['edge'] = row['net'] - row['base']
    row['vs_hold'] = row['net'] - row['hold']
    cut = (b['days'] < '20260101').sum()*240
    row['edge25'] = (curve[cut]-benchmark[cut])/curve[0]
    row['edge26'] = curve[-1]/curve[cut]-benchmark[-1]/benchmark[cut]
    for key, options in [('restart26',dict(start=int(cut//240))),
                         ('later',dict(offset=14)),
                         ('stress',dict(slip=1, strict_volume=True, fee_scale=2.)),
                         ('no_cash',dict(cash_start=0.))]:
        pair = run(b, pd.concat([params,base],ignore_index=True), **options)
        row[key] = pair.net.iat[0] - pair.net.iat[1]
    return row, trades


def verify():
    dates = pd.read_csv(OUT/'dates.csv', header=None, dtype=str)[0]
    dates = pd.Index(dates)
    assert dates[-1] == END and dates.is_unique and dates.is_monotonic_increasing
    results = []
    fills = []
    excluded = []
    for item in pd.read_csv(OUT/'sample.csv').itertuples():
        name, raw, factors, minute = pd.read_pickle(OUT/(item.code+'.pkl'))
        info = dict(code=item.code, name=name, group=item.group)
        try:
            bars = prepare(item.code, raw, factors, minute, dates)
        except (ValueError, FileNotFoundError) as exc:
            excluded.append(dict(**info, reason=str(exc)))
            continue
        row, trades = evaluate(*bars)
        results.append(dict(**info, **row))
        if len(trades):
            fills.append(trades.assign(**info))
    frame = pd.DataFrame(results)
    print(pd.DataFrame(excluded))
    pd.DataFrame(excluded).to_csv(OUT/'excluded.csv', index=False, encoding='utf-8-sig')
    frame.to_csv(OUT/'results.csv', index=False, encoding='utf-8-sig')
    pd.concat(fills).to_csv(OUT/'fills.csv', index=False, encoding='utf-8-sig')
    metrics = ['net','base','hold','edge','dd','base_dd','edge25','edge26','restart26','later','stress','no_cash']
    groups = dict(list(frame.groupby('group')))
    groups['all'] = frame
    groups['sold'] = frame[frame.sells > 0]
    groups['without_top3'] = frame.nsmallest(len(frame)-3, 'edge')
    summary = []
    for label, group in groups.items():
        summary.append(dict(group=label, n=len(group), wins=(group.edge>0).sum(),
                            losses=(group.edge<0).sum(), median=group.edge.median(),
                            lower_dd=(group.dd<group.base_dd).sum(), **group[metrics].mean()))
    pd.DataFrame(summary).to_csv(OUT/'summary.csv', index=False)
    print(pd.DataFrame(summary).round(4).to_string(index=False))


if __name__ == '__main__':
    {'screen': screen, 'collect': collect, 'verify': verify}[sys.argv[1]]()
