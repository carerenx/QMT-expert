"""Offline 601869 research. Run from the repository root, see DayT_v0652_FiberCycle.md."""
import itertools
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT import DayT_v0652_FiberCycle as strategy
from Stragety.MiniQMT_Stragety.DayT import DayT_v0653_FiberDualCycle as dual
from Stragety.MiniQMT_Stragety.DayT import DayT_v0654_StagedCycle as staged

ROOT = Path('output/fiber_1216')
SOURCE = Path('output/dayt_1216/continuous')
CODE = '601869.SH'
END = '20261124'
CASH = 2141.58
KEYS = ['window', 'rise', 'stop', 'reset', 'confirm', 'floor', 'reinvest']


def load(add_new=False, legacy=False):
    f = pd.read_csv(SOURCE / (CODE + '_1m_full.csv'), dtype={'time':str})
    days = sorted(json.loads((SOURCE / 'daily_coverage.json').read_text())['valid_by_day'])
    assert (days[0], days[-1], len(days)) == ('20200403', END, 1610)
    if add_new:
        new = pd.read_csv(ROOT / '1m.csv', dtype={'time':str})
        daily = pd.read_csv(ROOT / '1d.csv', dtype={'time':str}).set_index('time')
        assert len(daily) == 16 and daily.index[0] == END and daily.index[-1] == '20261215'
        by_day = new.groupby(new.time.str[:8])
        assert by_day.size().eq(241).all()
        assert (by_day.close.last() - daily.close).abs().lt(.011).all()
        assert (by_day.volume.sum() - daily.volume).abs().lt(.01).all()
        assert abs(f.close.iloc[-1] - daily.close.iloc[0]) < .011
        new = new[(new.time.str[:8] > END) & (new.time.str[8:] != '093000')]
        f = pd.concat([f, new[f.columns]], ignore_index=True)
        days += daily.index[1:].tolist()
    stamps = [x for t in ['09:31', '13:01']
              for x in pd.date_range('20250102 ' + t, periods=120, freq='min').strftime('%H%M%S')]
    assert f.time.tolist() == [d + t for d in days for t in stamps]
    assert (f.low > 0).all() and (f.volume >= 0).all()
    assert f.open.between(f.low, f.high).all() and f.close.between(f.low, f.high).all()
    groups = f.groupby(f.time.str[:8])
    assert groups.volume.sum().gt(0).all()
    raw = pd.read_pickle(SOURCE / 'candidate_daily_raw.pkl')[CODE]
    assert (groups.close.last().loc[:END] - raw.loc[days[0]:].close).abs().lt(.011).all()
    warm = raw.loc['20200101':].iloc[:60]
    assert len(warm) == 60 and warm.index[-1] < days[0]
    closes = pd.concat([warm.close, groups.close.last()])
    actions = pd.read_csv(ROOT / 'factors.csv', dtype={'date':str}).set_index('date')
    assert not actions[['stockGift','stockBonus','allotNum']].any().any()
    payments = actions.interest.to_dict()
    if legacy:
        payments = {k:v for k,v in payments.items() if k >= '20260101'}
    else:
        payments.update({'20200814':.318, '20210813':.216, '20220819':.281})
    assert set(payments) <= set(days)
    dividends = pd.Series(payments).reindex(closes.index, fill_value=0.)
    prev = closes.shift(1)
    adjusted = closes * (prev / (prev - dividends)).fillna(1.).cumprod()
    bars = {k:f[k].to_numpy().reshape(-1,240) for k in ['open','close','volume']}
    # Exchange ignores prints with no volume, including stale session-open quotes.
    bars['mark'] = f.close.where(f.volume.gt(0)).ffill().to_numpy().reshape(-1,240)
    assert np.isfinite(bars['mark']).all()
    np.testing.assert_allclose(bars['mark'][:,-1], bars['close'][:,-1])
    bars['days'] = np.array(days)
    bars['previous'] = (prev - dividends).loc[days].to_numpy()
    bars['div'] = dividends.loc[days].to_numpy() * .8
    bars['history'] = adjusted.iloc[:-1]
    return bars


def grid():
    rows = itertools.product([20,40,60,120,200], [.25,.4,.6,.8,1.,1.5,2.],
                             [.05,.10,.15,.20,.25,.30], [.15,.25,.35,.45,.55,.65],
                             [1,5,10], [0,100], [False,True])
    return pd.DataFrame([r for r in rows if r[3] > r[2]], columns=KEYS)


def run(b, params, start=0, end=None, offset=4, slip=0, trace=False, fee_scale=1.,
        cash_start=CASH, fast=None, one=False, strict_volume=False, instructions=None, guard=None,
        intraday=None, carry=None, budget=None, timing=None, add_minute=None, cap_add=False, secondary=None,
        release=None, shares_start=200):
    days = b['days']
    end = end or len(days)
    low_windows, low_idx = np.unique(params.window, return_inverse=True)
    averages, avg_idx = np.unique(params.confirm, return_inverse=True)
    history = b['history']
    lows = np.array([history.rolling(int(w)).min().to_numpy()[59:] for w in low_windows]).T
    ma = np.array([history.rolling(int(w)).mean().to_numpy()[59:] for w in averages]).T
    past = history.to_numpy()[59:]
    assert len(past) == len(days)
    rise, stop, reset, floor, reinvest = [params[k].to_numpy() for k in KEYS[1:4]+KEYS[5:]]
    n = len(params)
    if secondary is not None:
        assert n==1 and trace and strict_volume and offset==4 and fee_scale==1.
        assert np.array_equal(secondary.bank['days'],days)
    if add_minute is not None:
        assert n == 1 and offset == 4 and trace and strict_volume
        assert all(x is None for x in (budget,timing,carry,intraday,guard,instructions,fast))
    if carry is not None:
        assert intraday is None and instructions is None and guard is None and fast is None
        intraday = carry.session
    if intraday is not None:
        assert trace and n == 1 and offset in (4,7) and fee_scale == 1. and strict_volume
    if guard is not None:
        assert n == 1 and instructions is None and fast is None
    if instructions is not None:
        assert n == 1 and fast is None and len(instructions) == len(days)
        last_state = 2
        half = 0
    invested = np.ones(n, dtype=bool)
    peak = np.zeros(n)
    shares = np.full(n, float(shares_start))
    cash = np.full(n, cash_start, dtype=float)
    initial = cash_start + shares_start * b['open'][start,0]
    if fast is not None:
        fast_low = history.rolling(fast[0]).min().to_numpy()[59:]
        fast_avg = history.rolling(fast[4]).mean().to_numpy()[59:]
        fast_state = np.ones(n, dtype=bool)
        fast_peak = np.zeros(n)
        reserved = np.zeros(n)
    high = np.full(n, initial)
    dd = np.zeros(n)
    count = np.zeros(n)
    fees = np.zeros(n)
    trades = []
    equity = []
    yearly = {}
    for i in range(start, end):
        if intraday is not None:
            settled = shares[0]
        if guard is not None:
            was_full = invested[0]
            prior_peak = peak[0]
        invested, peak = strategy.transition(invested, peak, past[i], lows[i,low_idx], ma[i,avg_idx], rise, stop, reset)
        if guard is not None:
            invested[0], peak[0] = guard.close(past[i], prior_peak, was_full, invested[0], peak[0])
        target = invested
        minimum = floor
        if fast is not None:
            state, fast_peak = dual.overlay(fast_state, fast_peak, peak, past[i], fast_low[i], fast_avg[i], *fast[1:4])
            reserved = np.where(fast_state & ~state, np.maximum(0, shares - 100), reserved)
            fast_state = state
            target = invested & state
            if one:
                minimum = np.where(state, floor, reserved)
        cash += shares * b['div'][i]
        if carry is not None:
            carry.morning(b,i,target[0])
        if add_minute is not None:
            offset = 4
            if target[0] and shares[0] > 0 and b['volume'][i,4] >= 100:
                planned = strategy.quantity(target, shares, cash, b['close'][i,4], minimum, reinvest)
                if planned[0] > 0:
                    offset = add_minute(b,i)
        quote = b['close'][i,offset]
        opening = b['open'][i,offset+1]
        volume = b['volume'][i,offset]
        if instructions is not None:
            state = instructions[i]
            target = state > 0
            if abs(state) == 1 and state != last_state:
                affordable = strategy.quantity(True, shares, cash, quote, floor, reinvest)[0]
                half = staged.half_target(state, shares[0], affordable)
            last_state = state
        if secondary is not None:
            exit_bank = np.asarray(target).item()
            if release is not None:
                exit_bank = release.exit_bank(exit_bank,past[i],peak[0])
            session = secondary.session(i,cash[0],shares[0],exit_bank,slip)
            cash[0] = session[0]
            fees += session[2]
            count += session[2]>0
        if trace:
            before = cash[0] + shares[0] * b['mark'][i,:offset+1]
        if timing is not None:
            planned = strategy.quantity(target, shares, cash, quote, minimum, reinvest)
            planned = timing.orders(i, planned, shares, cash, quote)
        if volume >= 100 and b['volume'][i,offset+1] > 0 and abs(opening / b['previous'][i] - 1) < .095:
            if timing is None:
                available = cash if budget is None else budget(cash,quote)
                qty = strategy.quantity(target, shares, available, quote, minimum, reinvest)
            else:
                qty = planned
            if carry is not None and carry.pending:
                qty[0] = 0
            if add_minute is not None and offset != 4:
                qty = np.minimum(qty, planned)
            if instructions is not None and abs(state) == 1:
                qty = np.clip(half - shares, np.minimum(qty, 0.), np.maximum(qty, 0.))
            buy = qty > 0
            price = np.round(opening + np.sign(qty) * .01 * slip, 2)
            marketable = np.where(buy, price <= np.round(quote * 1.003,2), price >= np.round(quote * .997,2))
            if cap_add and add_minute is not None and offset != 4:
                marketable &= price <= np.round(b['close'][i,4] * 1.003,2)
            capacity = int(volume // 100) * 100
            if strict_volume:
                # A fill constraint, never used to choose a signal, side or limit.
                capacity = min(capacity, int(b['volume'][i,offset+1] // 100) * 100)
            qty = np.where(marketable, np.clip(qty, -capacity, capacity), 0.)
            value = np.abs(qty) * price
            fee = np.where(qty != 0, np.maximum(5., value * .00025) + value * np.where(buy,.00001,.00051), 0.) * fee_scale
            reject = buy & (cash < value + fee)
            qty[reject] = 0
            fee[reject] = 0
            cash -= qty * price + fee
            shares += qty
            if guard is not None and qty[0] > 0:
                guard.buy(price[0] * past[i] / b['previous'][i])
            fees += fee
            count += qty != 0
            if trace and qty[0]:
                trades.append([days[i], int(qty[0]), price[0], fee[0], cash[0], int(shares[0])])
        if trace:
            after = cash[0] + shares[0] * b['mark'][i,offset+1:]
        if intraday is not None and np.asarray(target).item() and settled >= 100 and shares[0] >= 100:
            for minute, size, fill, cost in intraday(b,i,cash[0],slip,settled):
                cash[0] -= size*fill + cost
                shares[0] += size
                fees[0] += cost
                count[0] += 1
                after[minute-offset-1:] = cash[0]+shares[0]*b['mark'][i,minute:]
                trades.append([days[i],size,fill,cost,cash[0],int(shares[0])])
        value = cash + shares * b['close'][i,-1]
        if secondary is not None:
            before += session[1][:offset+1]
            after += session[1][offset+1:]
            value += session[1][-1]
        high = np.maximum(high, value)
        dd = np.maximum(dd, 1 - value / high)
        if i+1 == end or days[i+1][:4] != days[i][:4]:
            yearly[days[i][:4]] = value.copy()
        if trace:
            equity.extend([before, after])
    result = pd.DataFrame(dict(net=value/initial-1, dd=dd, end=value, fills=count, fees=fees, shares=shares, **yearly))
    if trace:
        assert n == 1
        curve = np.r_[initial, np.concatenate(equity)]
        result['dd'] = (1-curve/np.maximum.accumulate(curve)).max()
        result['hold'] = (cash_start + shares_start*(b['div'][start:end].sum()+b['close'][end-1,-1]))/initial-1
        return result, pd.DataFrame(trades,columns=['day','quantity','price','fee','cash','shares']), curve
    return result


def search():
    b = load()
    p = grid()
    print('candidates',len(p),flush=True)
    out = pd.concat([p,run(b,p)],axis=1)
    out.to_csv(ROOT/'grid.csv',index=False)
    print(out.nlargest(5,'net').round(3).to_string(),flush=True)


def verify(parameters=strategy.FROZEN, name='verified'):
    from backtest.replay_v0628_qmt import Broker, Clock, SharedExchange
    extend = parameters in (strategy.FROZEN, strategy.PARAMETERS)
    b = load(add_new=extend)
    days = list(b['days'])
    f = pd.read_csv(SOURCE / (CODE + '_1m_full.csv'), dtype={'time':str})
    extra = pd.read_csv(ROOT/'1m.csv', dtype={'time':str})
    extra = extra[(extra.time.str[:8] > END) & (extra.time.str[8:] != '093000')]
    frame = (pd.concat([f,extra[f.columns]]) if extend else f).set_index('time')
    frame.index = frame.index.astype(object)
    raw = pd.read_pickle(SOURCE / 'candidate_daily_raw.pkl')[CODE]
    if extend:
        raw = pd.concat([raw,pd.read_csv(ROOT/'1d.csv',dtype={'time':str}).set_index('time').iloc[1:]])
    broker = Broker(None, {CODE:raw}, {CODE:frame}, {}, days, CASH)
    broker.raw_daily = {CODE:raw}
    dividends = dict(zip(days, b['div'] / .8))
    broker.actions = {CODE:{d:dict(interest=v) for d,v in dividends.items() if v}}
    ex = SharedExchange(broker.account)
    broker.exchanges[CODE] = ex
    ex.shares = 200
    algo = strategy.FiberCycle(parameters)
    for day, close in raw.close.iloc[:60].items():
        algo.close_session(day, close)
    pending = None
    marks = [CASH + 200 * b['open'][0,0]]
    signals = []
    while broker.cursor < len(broker.events):
        if broker.advance() != 'CLOSE':
            continue
        if pending:
            broker.cancel_order(pending)
            pending = None
        tick = broker.ticks[CODE]
        minute = Clock.current.hour * 100 + Clock.current.minute
        day = broker.day
        marks.append(ex.equity)
        if minute == 935 and tick['time'] == Clock.time()*1000:
            qty, limit = algo.plan(day, minute, tick['lastPrice'], ex.shares, ex.sellable, ex.cash)
            signals.append([day, algo.invested, algo.peak, qty, limit, ex.cash, ex.shares])
            if qty:
                pending = broker.submit(CODE, qty, 'FIX', limit)
        if minute == 1500:
            algo.close_session(day, tick['lastPrice'], dividends[day])
        assert ex.cash >= 0 and ex.shares >= ex.sellable >= 0
    params = pd.DataFrame([parameters],columns=KEYS)
    r, trades, curve = run(b,params,trace=True)
    actual = pd.DataFrame(broker.fills)
    assert actual.time.str[:10].str.replace('-','').tolist() == trades.day.tolist()
    for field, original in [('shares','quantity'),('price','price'),('position','shares'),('fee','fee'),('cash','cash')]:
        np.testing.assert_allclose(actual[field],trades[original],atol=.0001)
    np.testing.assert_allclose(marks,curve,atol=.001)
    actual.to_csv(ROOT/f'{name}_trades.csv',index=False)
    pd.DataFrame(signals,columns=['day','invested','peak_index','order','limit','cash','shares']).to_csv(
        ROOT/f'{name}_signals.csv',index=False)
    pd.DataFrame(dict(time=frame.index,equity=marks[1:])).to_csv(ROOT/f'{name}_equity.csv',index=False)
    print('verified',len(marks)-1,'marks',len(actual),'fills')
    print(r.to_string())
    if extend:
        print('new window',r.end.iloc[0]/curve[1610*240]-1,
              'hold',b['close'][-1,-1]/b['close'][1609,-1]-1)


def baseline():
    from backtest.dayt_0646 import run as replay
    b = load(add_new=True)
    root = ROOT / 'baseline'
    root.mkdir(exist_ok=True)
    f = pd.read_csv(SOURCE/(CODE+'_1m_full.csv'), dtype={'time':str})
    extra = pd.read_csv(ROOT/'1m.csv',dtype={'time':str})
    extra = extra[(extra.time.str[:8] > END) & (extra.time.str[8:] != '093000')]
    pd.concat([f,extra[f.columns]]).to_csv(root/(CODE+'_1m_full.csv'),index=False)
    raw = pd.read_pickle(SOURCE/'candidate_daily_raw.pkl')[CODE]
    raw = pd.concat([raw,pd.read_csv(ROOT/'1d.csv',dtype={'time':str}).set_index('time').iloc[1:]])
    pd.to_pickle({CODE:raw},root/'candidate_daily_raw.pkl')
    front = raw.copy()
    factors = pd.DataFrame({'interest':b['div']/.8}, index=b['days'])
    factors = factors[factors.interest>0]
    for day, payment in factors.interest.items():
        previous = raw.loc[raw.index < day].close.iloc[-1]
        front.loc[front.index < day,['open','high','low','close']] *= (previous-payment)/previous
    pd.to_pickle({CODE:front},root/'daily_front.pkl')
    pd.to_pickle({CODE:factors},root/'candidate_factors.pkl')
    (root/'candidate_details.json').write_bytes((SOURCE/'candidate_details.json').read_bytes())
    (root/'daily_coverage.json').write_text(json.dumps(dict(valid_by_day=dict.fromkeys(b['days'],1),
        minute_source='local through 20251215, QMT Pipe thereafter, augmented dividends')))
    replay((root.resolve(),CODE,0,'base'))


def evaluate(selected=False):
    b = load()
    fresh = load(add_new=True)
    p = pd.DataFrame([strategy.PARAMETERS if selected else strategy.FROZEN],columns=KEYS)
    full = pd.read_csv(ROOT/'grid.csv')
    assert tuple(full.loc[full.net.idxmax(),KEYS]) == strategy.FROZEN
    if not selected:
        one_change = full[full[KEYS].eq(p.iloc[0]).sum(axis=1) == len(KEYS)-1]
        one_change.to_csv(ROOT/'neighbors.csv',index=False)
        print('one change',one_change.net.describe().round(4).to_dict())
    rows = []

    def case(label, data=b, params=p, **kwargs):
        result, trades, curve = run(data,params,trace=True,**kwargs)
        start = kwargs.get('start',0)
        end = kwargs.get('end',len(data['days']))
        index = data['days'][start:end]
        initial = curve[0]
        hold = initial + 200 * (data['mark'][start:end] - data['open'][start,0]
                                + np.cumsum(data['div'][start:end])[:,None])
        hold = np.r_[initial,hold.ravel()]
        assert abs(hold[-1]/initial-1-result.hold.iloc[0]) < 1e-8
        assert (trades.cash >= 0).all() and (trades.shares >= 0).all()
        turnover = (trades.quantity.abs()*trades.price).sum() / curve.mean()
        rows.append(dict(case=label,first=index[0],last=index[-1],initial=initial,
                         hold_dd=(1-hold/np.maximum.accumulate(hold)).max(),turnover=turnover,
                         **result.drop(columns=[k for k in result if k.isdigit()]).iloc[0].to_dict()))

    case('reference')
    case('extended',fresh)
    case('legacy',load(legacy=True))
    case('recent',start=1368)
    case('recent_extended',fresh,start=1368)
    case('last_year',fresh,start=int(fresh['days'].searchsorted('20251216')))
    case('no_exit',params=p.assign(rise=100.))
    case('two_lots',params=p.assign(reinvest=False))
    case('core',params=p.assign(floor=100))
    case('short',params=pd.DataFrame([dual.FAST],columns=KEYS))
    case('through_2024',end=1152)
    case('from_2025',start=1152)
    for tick in [1,2,3]:
        case('slip'+str(tick),slip=tick)
    case('double',fee_scale=2,slip=1)
    case('thin',strict_volume=True)
    case('combined',strict_volume=True,fee_scale=2,slip=3)
    case('extended_combined',fresh,strict_volume=True,fee_scale=2,slip=3)
    for minute in [5,9,14,29,59,89,120,149,179,209,224]:
        case('minute'+str(minute+1),offset=minute)
    for cash in [0,500,1000,1500,2000,2100,2200,2500,3000,5000,10000]:
        case('cash'+str(cash),cash_start=cash)
    for start in range(0,len(b['days'])-241,20):
        case('rolling',start=start,end=start+242)
    for start in range(0,len(b['days'])-100,60):
        case('shift',start=start)
    walk = []
    for year in range(2023,2027):
        start = int(b['days'].searchsorted(str(year)))
        end = int(b['days'].searchsorted(str(year+1)))
        # Previous year-end net value is causal for each independent grid row.
        leader = full[str(year-1)].idxmax()
        trained = full.loc[[leader],KEYS]
        case('walk',params=trained,start=start,end=end)
        walk.append(dict(leader=leader,**trained.iloc[0].to_dict(),**rows[-1]))
        case('fixed',start=start,end=end)
    pd.DataFrame(walk).to_csv(ROOT/'walk.csv',index=False)
    table = pd.DataFrame(rows)
    table.to_csv(ROOT/('selected_cases.csv' if selected else 'cases.csv'),index=False)
    print(table[~table.case.isin(['rolling','shift'])][['case','first','last','net','dd','hold','hold_dd','fills']].round(4).to_string())
    for name in ['rolling','shift']:
        group = table[table.case == name]
        excess = group.net-group.hold
        print(name, len(group), (excess > .00001).sum(),(excess < -.00001).sum(),
              'median/worst excess',excess.median(),excess.min())


def refine():
    b = load()
    combos = itertools.product([80,100,120,140,160,180,200],
                               [.8,.9,1.,1.1,1.2], [.15,.175,.20,.225,.25],
                               [.35,.375,.4,.425,.45,.475,.50,.525,.55], [3,5,7,10], [0], [True])
    p = pd.DataFrame(combos,columns=KEYS)
    metrics = {}
    for offset, cash in itertools.product([4,9,29],[2000.,CASH,2500.]):
        for ticks in (0,1):
            label = f'bar{offset+1}_cash{cash}_slip{ticks}'
            metrics[label] = run(b,p,offset=offset,cash_start=cash,slip=ticks).net
    scores = pd.DataFrame(metrics)
    p['base'] = scores['bar5_cash2141.58_slip0']
    p['worst'] = scores.min(axis=1)
    p['median'] = scores.median(axis=1)
    p['best'] = scores.max(axis=1)
    fixed = p[p[KEYS].eq(pd.Series(strategy.FROZEN,index=KEYS)).all(axis=1)]
    print('fixed',fixed.to_string(index=False))
    for label in ['base','worst','median']:
        print(label,p.nlargest(3,label).round(4).to_string(index=False))
    pd.concat([p,scores],axis=1).to_csv(ROOT/'refine.csv',index=False)


def finalists():
    b = load()
    rows = []
    for name, params in [('frozen',strategy.FROZEN), ('leader',strategy.RETURN_LEADER),
                         ('stress',strategy.STRESS_LEADER), ('adjacent',strategy.PARAMETERS)]:
        variants = [params]
        for idx, delta in enumerate([10,.05,.025,.025,1]):
            for direction in (-1,1):
                other = list(params)
                other[idx] = round(other[idx] + direction*delta, 4)
                variants.append(tuple(other))
        p = pd.DataFrame(variants, columns=KEYS)
        sample = []
        for offset, cash, ticks in itertools.product([4,9,29],[2000.,CASH,2500.],[0,1]):
            sample.append(run(b,p,offset=offset,slip=ticks,cash_start=cash).net)
        scenarios = np.array(sample).ravel()
        first = p.iloc[:1]
        result = run(b,first,trace=True)[0].iloc[0]
        recent = run(b,first,start=1368,trace=True)[0].iloc[0]
        extra = []
        for start in range(0,len(b['days'])-241,20):
            r = run(b,first,start=start,end=start+242).net.iloc[0]
            hold = (CASH+200*(b['close'][start+241,-1]+b['div'][start:start+242].sum()))/(CASH+200*b['open'][start,0])-1
            extra.append(r-hold)
        rows.append(dict(name=name,net=result.net,dd=result.dd,fees=result.fees,fills=result.fills,
                         recent=recent.net,recent_dd=recent.dd,minimum=scenarios.min(),
                         p10=np.quantile(scenarios,.1),median=np.median(scenarios),
                         win=sum(x>1e-6 for x in extra),loss=sum(x< -1e-6 for x in extra)))
        p['net'] = sample[2]
        p['worst'] = np.min(sample,axis=0)
        p.to_csv(ROOT/f'{name}_perturb.csv',index=False)
    table = pd.DataFrame(rows)
    table.to_csv(ROOT/'finalists.csv',index=False)
    print(table.round(5).to_string(index=False))


def chart():
    import hashlib
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    from matplotlib.dates import YearLocator, DateFormatter

    equity = pd.read_csv(ROOT/'selected_equity.csv',dtype={'time':str})
    reference = pd.read_csv(ROOT/'baseline'/(CODE+'_base0')/'equity.csv')
    assert len(equity) == len(reference) == 390000
    dates = pd.to_datetime(equity.time,format='%Y%m%d%H%M%S')
    # The baseline runner polls simulated order status for a few seconds.
    assert dates.equals(pd.to_datetime(reference.time,format='ISO8601').dt.floor('min'))
    trades = pd.read_csv(ROOT/'selected_trades.csv')
    assert trades.shares.sum() + 200 == trades.position.iloc[-1]
    assert (trades.position >= 0).all()
    positions = np.full(len(dates),200)
    for trade in trades.itertuples():
        positions[dates.searchsorted(pd.Timestamp(trade.time),side='right'):] = trade.position
    daily = np.arange(239,len(dates),240)
    teal = '#067768'
    navy = '#132944'
    amber = '#c85d18'
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei','SimHei']
    plt.rcParams['axes.unicode_minus'] = False
    fig, axes = plt.subplots(3,1,figsize=(12,8),sharex=True, height_ratios=[2.5,1.1,1],layout='constrained')
    series = [(equity.equity,'v0652',teal),(reference.hold_equity,'持有 200 股',amber),
              (reference.equity,'v0628',navy)]
    for values, label, color in series:
        axes[0].plot(dates.iloc[daily],values.iloc[daily],lw=1.8,color=color,label=f'{label}   {values.iloc[-1]:,.0f} 元')
        dd = values / values.cummax().clip(lower=8557.58) - 1
        axes[1].plot(dates.iloc[daily],dd.groupby(np.arange(len(dd))//240).min(),color=color,lw=1)
    axes[0].set_yscale('log')
    axes[0].set_yticks([5000,10000,20000,50000,100000,200000,400000],['0.5','1','2','5','10','20','40'])
    axes[0].set_ylabel('日末权益（万元，对数轴）')
    axes[0].legend(frameon=False,loc='upper left')
    axes[1].set_ylabel('当日最深回撤')
    axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[2].fill_between(dates.iloc[daily],positions[daily],step='post',alpha=.16,color=teal)
    axes[2].step(dates.iloc[daily],positions[daily],where='post',color=teal,lw=1.5)
    axes[2].set_ylabel('v0652 股数')
    axes[2].set_yticks([0,300,600,900])
    axes[2].xaxis.set_major_locator(YearLocator())
    axes[2].xaxis.set_major_formatter(DateFormatter('%Y'))
    for ax in axes:
        ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='y',alpha=.18)
        ax.margins(x=.01)
    fig.suptitle('长飞光纤   |   2020-04-03 至 2026-12-15     起始 200 股 + 2,141.58 元     期间无入金',color=navy)
    fig.savefig(ROOT/'comparison.png',dpi=125)
    plt.close(fig)
    paths = [SOURCE/(CODE+'_1m_full.csv'), SOURCE/'candidate_daily_raw.pkl',
             SOURCE/'daily_coverage.json',ROOT/'1d.csv',ROOT/'1m.csv',ROOT/'factors.csv',
             Path(strategy.__file__),Path(__file__),Path(strategy.transition.__code__.co_filename)]
    hashes = {str(p.resolve().relative_to(Path.cwd())):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    (ROOT/'sha256.json').write_text(json.dumps(hashes,indent=2))


if __name__ == '__main__':
    if sys.argv[1] == 'search':
        search()
    elif sys.argv[1] == 'verify':
        verify()
        verify(strategy.RETURN_LEADER, 'leader')
        verify(strategy.STRESS_LEADER, 'stress')
        verify(strategy.PARAMETERS, 'selected')
    elif sys.argv[1] == 'baseline':
        baseline()
    elif sys.argv[1] == 'evaluate':
        evaluate()
        evaluate(selected=True)
    elif sys.argv[1] == 'refine':
        refine()
    elif sys.argv[1] == 'finalists':
        finalists()
    elif sys.argv[1] == 'chart':
        chart()
    elif sys.argv[1] == 'dual':
        b = load()
        params = pd.DataFrame([dual.SLOW], columns=KEYS)
        results = []
        for one in (True, False):
            for slip in (0, 1):
                for offset in (4, 9, 29):
                    result, trades, _ = run(b, params, fast=dual.FAST, one=one, trace=True, slip=slip, offset=offset)
                    results.append(result.assign(one=one, slip=slip, offset=offset))
                    if offset == 4 and not slip:
                        trades.to_csv(ROOT / f'dual_{one}.csv', index=False)
        table = pd.concat(results)
        table.to_csv(ROOT / 'dual.csv', index=False)
        print(table[['one','slip','offset','net','hold','dd','fills','2024']].round(3).to_string())
    else:
        raise SystemExit('expected search, dual, refine, finalists, evaluate, baseline, verify or chart')
