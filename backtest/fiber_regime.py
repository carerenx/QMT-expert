"""Offline research. See DayT_v0657_Regime.md."""
import sys
from functools import cache
from zipfile import ZipFile

import pandas as pd

from backtest import fiber_guard as guard
from backtest import fiber_reentry as prior
from backtest import fiber_staged as staged
from backtest import fiber_transfer as source
from backtest.fiber_cycle import ROOT
from Stragety.MiniQMT_Stragety.DayT import DayT_v0657_Regime as regime

OUT = ROOT / 'regime'
OLD = guard.OLD + [guard.OUT, guard.REPEAT]


def sample():
    pool = pd.read_csv(source.OUT/'pool.csv')
    used = {'601869.SH'}
    for folder in OLD:
        used.update(pd.read_csv(folder/'sample.csv').code)
    return pool[~pool.code.isin(used) & pool.peak.ge(.8)].sample(60, random_state=657)


@cache
def index_history():
    root = source.LOCAL.parent/'1分钟_指数_按年汇总'
    parts = []
    for year in range(2020,2026):
        with ZipFile(root/f'{year}_1min.zip') as archive:
            with archive.open(f'000001_{year}.txt') as handle:
                bars = pd.read_csv(handle,header=0,names=['code','day','minute']+source.FIELDS,
                                   dtype={'day':str,'minute':str})
        parts.append(bars[bars.minute=='1500'].set_index('day').close)
    local = pd.concat(parts)
    qmt = pd.read_csv(guard.OUT/'index.csv',dtype={'day':str}).set_index('day').close
    overlap = qmt.index[qmt.index < staged.CUT]
    assert (local.loc[overlap]-qmt.loc[overlap]).abs().lt(.011).all()
    result = pd.concat([local[local.index < staged.CUT], qmt[qmt.index >= staged.CUT]])
    assert result.index.is_unique and result.index.is_monotonic_increasing and result.gt(0).all()
    return result


def evaluate(b, rule, **options):
    if rule in ('original','hold'):
        return staged.evaluate(b,rule,**options)
    history = b['history']
    index = index_history().loc[history.index]
    signals = list(regime.targets(history,index,rule))[-len(b['days']):]
    row, trades = staged.evaluate(b,'original',instructions=signals,**options)
    row['half_days'] = sum(abs(state)==1 for state in signals)
    return row, trades


def attribution():
    rule = (OUT/'selected.txt').read_text().strip()
    data = pd.read_csv(OUT/'validate.csv')
    days = pd.Index(pd.read_csv(OUT/'dates.csv',header=None,dtype=str)[0])
    rows = []
    for code, group in data.groupby('code'):
        name, raw, factors, minute = pd.read_pickle(OUT/(code+'.pkl'))
        b = source.prepare(code,raw,factors,minute,days,staged.CUT)[0]
        pair = group.set_index('rule')
        net = pair.at[rule,'net'] - pair.at['original','net']
        gross = evaluate(b,rule,fee_scale=0.)[0]['net'] - evaluate(b,'original',fee_scale=0.)[0]['net']
        rows.append(dict(code=code,name=name,net=net,zero_fee=gross,fee_effect=net-gross,
                         dd=pair.at[rule,'dd']-pair.at['original','dd']))
    result = pd.DataFrame(rows)
    result.to_csv(OUT/'attribution.csv',index=False,encoding='utf-8-sig')
    print(result.describe().round(5))
    print(result.nlargest(3,'net'),result.nsmallest(3,'net'))
    print('wins',sum(result.net>0),'ties',sum(result.net==0),'lower DD',sum(result.dd<0),
          'excluding top three',result.nsmallest(len(result)-3,'net').net.mean())


if __name__ == '__main__':
    if sys.argv[1] == 'collect':
        guard.collect(OUT, sample)
    elif sys.argv[1] == 'attribution':
        attribution()
    elif sys.argv[1] in ('develop','validate'):
        extra = []
        for folder in OLD[2:]:
            old = pd.read_csv(folder/'validate.csv')
            extra.append((folder,old[old.rule=='original']))
        assert sum(len(group) for _, group in extra) == 115
        prior.study(sys.argv[1]=='develop', OUT, regime.RULES, evaluate, sample, extra)
