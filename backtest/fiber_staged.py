"""Offline research. See DayT_v0654_StagedCycle.md."""
import sys
import numpy as np
import pandas as pd

from backtest import fiber_transfer as source
from Stragety.MiniQMT_Stragety.DayT import DayT_v0654_StagedCycle as staged
from backtest.fiber_cycle import ROOT, CASH, KEYS, load, run, strategy

NEW = ROOT / 'staged'
CUT = '20251217'


def collect():
    NEW.mkdir(parents=True, exist_ok=True)
    pool = pd.read_csv(source.OUT/'pool.csv')
    old = pd.read_csv(source.OUT/'sample.csv')
    eligible = pool[~pool.code.isin(old.code) & pool.peak.between(.8, 2.)]
    sample = eligible.sample(40, random_state=654)
    assert '601869.SH' not in sample.code.values
    sample.to_csv(NEW/'sample.csv', index=False)
    source.collect(NEW, CUT)


def evaluate(b, rule, **options):
    params = pd.DataFrame([strategy.PARAMETERS], columns=KEYS)
    if rule == 'hold':
        params['rise'] = 100.
    elif rule != 'original':
        signals = list(staged.targets(b['history'], RULES[rule]))
        options['instructions'] = signals[-len(b['days']):]
    result, trades, curve = run(b, params, trace=True, **options)
    cut = int((b['days'] < '20260101').sum()) * 240
    row = result.iloc[0].to_dict()
    row['before26'] = curve[cut] / curve[0] - 1
    row['in26'] = curve[-1] / curve[cut] - 1
    return row, trades


def study(mode):
    dev = mode == 'develop'
    folder = source.OUT if dev else NEW
    dates = pd.Index(pd.read_csv(folder/'dates.csv', header=None, dtype=str)[0])
    assert dates.is_unique and dates.is_monotonic_increasing and dates[-1] == source.END
    assert (dates >= '20250101').sum() == 473
    choice = NEW/'selected.txt'
    if dev:
        expected = pd.read_csv(folder/'results.csv').set_index('code')
        codes = expected.index
        candidates = list(RULES)
    else:
        codes = pd.read_csv(folder/'sample.csv').code
        assert set(codes).isdisjoint(pd.read_csv(source.OUT/'sample.csv').code)
        candidates = [choice.read_text().strip()]
    rows = []
    orders = []
    excluded = []
    for code in codes:
        name, raw, factors, minute = pd.read_pickle(folder/(code+'.pkl'))
        try:
            b = source.prepare(code, raw, factors, minute, dates, source.CUT if dev else CUT)[0]
        except (ValueError, FileNotFoundError) as exc:
            if dev:
                raise
            excluded.append(dict(code=code,name=name,reason=str(exc)))
            continue
        for rule in ['original','hold'] + candidates:
            row, trades = evaluate(b, rule)
            if dev and rule == 'original':
                assert abs(row['net'] - expected.at[code,'net']) < 1e-9
            if not dev:
                row['stress'] = evaluate(b, rule, slip=1, fee_scale=2., strict_volume=True)[0]['net']
                row['late'] = evaluate(b, rule, offset=14)[0]['net']
            rows.append(dict(code=code,name=name,rule=rule,**row))
            if len(trades):
                orders.append(trades.assign(code=code,rule=rule))
    frame = pd.DataFrame(rows)
    frame.to_csv(NEW/(mode+'.csv'), index=False, encoding='utf-8-sig')
    pd.concat(orders).to_csv(NEW/(mode+'_fills.csv'), index=False)
    summary = frame.groupby('rule')[['net','dd','fills','before26','in26'] + ([] if dev else ['stress','late'])].mean()
    print(summary.round(5))
    if dev:
        valid = summary.loc[candidates]
        valid = valid[valid.dd <= summary.at['original','dd']+.03]
        winner = valid.net.idxmax()
        choice.write_text(winner)
        print('locked', winner)
    else:
        pd.DataFrame(excluded).to_csv(NEW/'excluded.csv', index=False, encoding='utf-8-sig')
        print('valid', len(codes)-len(excluded))
        long = load(add_new=True)
        reference = []
        for rule in ['original','hold'] + candidates:
            row, trades = evaluate(long, rule)
            reference.append(dict(rule=rule,**row))
            trades.to_csv(NEW/('fiber_'+rule+'.csv'), index=False)
        pd.DataFrame(reference).to_csv(NEW/'fiber.csv', index=False)
        print(pd.DataFrame(reference)[['rule','net','dd','fills']])


RULES = {
    'trend': staged.Rule(trend=True),
    'trim': staged.Rule(trim=True),
    'scale': staged.Rule(scale_in=True),
    'both': staged.Rule(trim=True, scale_in=True),
    'trend_trim': staged.Rule(trend=True, trim=True),
    'trend_scale': staged.Rule(trend=True, scale_in=True),
    'all': staged.Rule(trend=True, trim=True, scale_in=True),
}


if __name__ == '__main__':
    if sys.argv[1] == 'collect':
        collect()
    elif sys.argv[1] in ('develop','validate'):
        study(sys.argv[1])
