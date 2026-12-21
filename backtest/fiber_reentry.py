"""Research only. See DayT_v0655_Reentry.md."""
import sys
import pandas as pd

from backtest import fiber_staged as previous
from backtest import fiber_transfer as source
from backtest.fiber_cycle import ROOT, load
from Stragety.MiniQMT_Stragety.DayT import DayT_v0655_Reentry as model

OUT = ROOT / 'reentry'


def sample():
    pool = pd.read_csv(source.OUT/'pool.csv')
    used = set(pd.read_csv(previous.NEW/'sample.csv').code)
    used.update(pd.read_csv(source.OUT/'sample.csv').code)
    used.add('601869.SH')
    return pool[~pool.code.isin(used)].nlargest(60, 'peak')


def collect():
    OUT.mkdir(parents=True, exist_ok=True)
    sample().to_csv(OUT/'sample.csv', index=False)
    source.collect(OUT, previous.CUT)


def entries(fills):
    sold = 0
    proceeds = 0.
    for trade in fills.itertuples():
        if trade.quantity < 0:
            sold -= trade.quantity
            proceeds -= trade.quantity*trade.price
        elif sold:
            yield trade, proceeds/sold
            sold = 0
            proceeds = 0.


def orders_stats(fills):
    flags = [buy.price > sale for buy, sale in entries(fills)]
    return dict(entries=len(flags), higher=sum(flags))


def diagnose():
    events = []
    for mode in ['develop','validate']:
        fills = pd.read_csv(OUT/(mode+'_fills.csv'), dtype={'day':str})
        for code, trades in fills[fills.rule=='original'].groupby('code'):
            buys = list(entries(trades))
            if not buys:
                continue
            path = next(p for f in [source.OUT,previous.NEW,OUT] if (p:=f/(code+'.pkl')).exists())
            name, raw, factors, _ = pd.read_pickle(path)
            for buy, sale in buys:
                prices = raw.close.loc[buy.day:source.END]
                row = dict(mode=mode,code=code,name=name,day=buy.day,sale=sale,
                           price=buy.price,higher=buy.price>sale)
                for n in [20,60]:
                    if len(prices) > n:
                        days = prices.index[1:n+1]
                        div = factors.interest.reindex(days).sum() if len(factors) else 0.
                        row[f'r{n}'] = (prices.iloc[n]+.8*div)/buy.price-1
                events.append(row)
    data = pd.DataFrame(events)
    data.to_csv(OUT/'events.csv', index=False, encoding='utf-8-sig')
    for n in ['r20','r60']:
        print(data.groupby(['mode','higher'])[n].agg(['count','mean','median','min','max',
                                                     lambda s: (s<0).sum()]))


def evaluate(b, rule, **options):
    if rule in ('hold','original'):
        return previous.evaluate(b, rule, **options)
    history = b['history']
    daily = pd.Series(b['volume'].sum(axis=1), index=b['days']).reindex(history.index)
    signals = list(model.targets(history, daily, rule))
    return previous.evaluate(b, 'original', instructions=signals[-len(b['days']):], **options)


def study(dev, out=OUT, candidates=model.RULES, replay=evaluate, selection=sample, extra=None):
    mode = 'develop' if dev else 'validate'
    choice = out/'selected.txt'
    old = pd.read_csv(previous.NEW/'validate.csv')
    groups = [(source.OUT, pd.read_csv(source.OUT/'results.csv')),
              (previous.NEW, old[old.rule=='original'])]
    if dev:
        rules = ['original', *candidates]
        if extra is not None:
            groups.extend(extra if isinstance(extra,list) else [extra])
    else:
        fresh = pd.read_csv(out/'sample.csv')
        assert fresh.code.tolist() == selection().code.tolist()
        groups = [(out, fresh)]
        rules = ['original', 'hold', choice.read_text().strip()]
    results = []
    fills = []
    excluded = []
    for folder, stocks in groups:
        dates = pd.Index(pd.read_csv(folder/'dates.csv', header=None, dtype=str)[0])
        assert dates.is_unique and dates.is_monotonic_increasing and dates[-1] == source.END
        assert (dates >= '20250101').sum() == 473
        cut = source.CUT if folder == source.OUT else previous.CUT
        for item in stocks.itertuples():
            code = item.code
            name, raw, factors, minute = pd.read_pickle(folder/(code+'.pkl'))
            try:
                b, close, div = source.prepare(code, raw, factors, minute, dates, cut)
            except (ValueError, FileNotFoundError) as exc:
                if dev:
                    raise
                excluded.append(dict(code=code,name=name,reason=str(exc)))
                continue
            for rule in rules:
                row, trades = replay(b, rule)
                if rule == 'original':
                    if dev:
                        assert abs(row['net']-item.net) < 1e-9
                    else:
                        source.check_state(b,close,div,trades,row)
                if not dev:
                    row['stress'] = replay(b,rule,slip=1,fee_scale=2.,strict_volume=True)[0]['net']
                    row['late'] = replay(b,rule,offset=14)[0]['net']
                results.append(dict(code=code,name=name,rule=rule,flat=int(row['shares']==0),
                                    **row,**orders_stats(trades)))
                if len(trades):
                    fills.append(trades.assign(code=code,rule=rule))
    frame = pd.DataFrame(results)
    frame.to_csv(out/(mode+'.csv'), index=False, encoding='utf-8-sig')
    pd.concat(fills).to_csv(out/(mode+'_fills.csv'), index=False)
    group = frame.groupby('rule')
    metrics = ['net','dd','before26','in26'] + ([] if dev else ['stress','late'])
    totals = group[metrics].mean().join(group[['entries','higher','flat']].sum())
    totals['n'] = group.size()
    totals.to_csv(out/(mode+'_summary.csv'))
    print(totals.round(5).to_string())
    if dev:
        assert frame.code.nunique() == sum(len(stocks) for _, stocks in groups)
        valid = totals.loc[list(candidates)]
        winner = valid[valid.dd<=totals.at['original','dd']+.03].net.idxmax()
        choice.write_text(winner)
        print('locked',winner)
    else:
        pd.DataFrame(excluded).to_csv(out/'excluded.csv', index=False, encoding='utf-8-sig')
        long = load(add_new=True)
        rows = []
        for rule in rules:
            row, trades = replay(long,rule)
            rows.append(dict(rule=rule,**row,**orders_stats(trades)))
            trades.to_csv(out/('fiber_'+rule+'.csv'), index=False)
        pd.DataFrame(rows).to_csv(out/'fiber.csv', index=False)
        print(pd.DataFrame(rows)[['rule','net','dd','shares']])


if __name__ == '__main__':
    if sys.argv[1] == 'collect':
        collect()
    elif sys.argv[1] == 'diagnose':
        diagnose()
    elif sys.argv[1] in ('develop','validate'):
        study(sys.argv[1] == 'develop')
