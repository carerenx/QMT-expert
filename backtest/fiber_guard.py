"""Offline validation. See DayT_v0656_BreakoutGuard.md."""
import sys
from zipfile import ZipFile
import pandas as pd

from backtest import fiber_reentry as prior
from backtest import fiber_staged as staged
from backtest import fiber_transfer as source
from backtest.fiber_cycle import ROOT
from Stragety.MiniQMT_Stragety.DayT.DayT_v0656_BreakoutGuard import BreakoutGuard, RULES

OUT = ROOT / 'guard'
REPEAT = OUT / 'repeat'
OLD = [source.OUT, staged.NEW, prior.OUT]


def sample(extra=False):
    pool = pd.read_csv(source.OUT/'pool.csv')
    used = {'601869.SH'}
    for folder in OLD + ([OUT] if extra else []):
        used.update(pd.read_csv(folder/'sample.csv').code)
    eligible = pool[~pool.code.isin(used)]
    if extra:
        return eligible[eligible.peak.ge(.8)].sample(60, random_state=656)
    return eligible.nlargest(60,'peak')


def replicate():
    return sample(extra=True)


def collect(folder, selection):
    folder.mkdir(parents=True, exist_ok=True)
    selection().to_csv(folder/'sample.csv', index=False)
    source.collect(folder, staged.CUT)


def evaluate(b, rule, **options):
    if rule in ('original','hold'):
        return staged.evaluate(b,rule,**options)
    guard = BreakoutGuard(*RULES[rule])
    row, trades = staged.evaluate(b,'original',guard=guard,**options)
    row['starts'] = guard.starts
    row['stops'] = guard.stops
    return row, trades


def market():
    if not (OUT/'index.csv').exists():
        from backtest.prepare_v0628_qmt import BigQmtRpcClient, BigQmtXtData, load_client_config
        cfg = load_client_config()
        assert cfg['redis_config']['transport'] == 'pipe' and not cfg['redis_config']['redis_enabled']
        client = BigQmtRpcClient(account_id=cfg['account_id'],timeout_seconds=25)
        frame = BigQmtXtData(client).get_market_data_ex(
            field_list=['open','high','low','close','volume'],stock_list=['000001.SH'],
            period='1d',start_time='20240901',end_time=source.END,count=-1,
            dividend_type='none',fill_data=False,chunk_size=0,timeout_seconds=30,
            use_formula=False,heal=False,subscribe=False)['000001.SH']
        frame.to_csv(OUT/'index.csv',index_label='day')
    index = pd.read_csv(OUT/'index.csv',dtype={'day':str}).set_index('day').close
    dates = pd.read_csv(OUT/'dates.csv',header=None,dtype=str)[0]
    assert index.index.tolist() == dates[dates >= '20240901'].tolist()
    root = source.LOCAL.parent / '1分钟_指数_按年汇总'
    for year in [2024,2025]:
        with ZipFile(root/f'{year}_1min.zip') as archive:
            with archive.open(f'000001_{year}.txt') as src:
                bars = pd.read_csv(src,header=0,names=['code','day','minute']+source.FIELDS,
                                   dtype={'day':str,'minute':str})
        local = bars[bars.minute=='1500'].set_index('day').close
        days = index.index[(index.index.str.startswith(str(year))) & (index.index<staged.CUT)]
        assert (local.loc[days]-index.loc[days]).abs().lt(.011).all()
        index.loc[days] = local.loc[days]
    strong = (index >= index.rolling(20).mean()).shift()
    rows = []
    for folder, mode in [(OUT,'develop'),(OUT,'validate'),(REPEAT,'validate')]:
        fills = pd.read_csv(folder/(mode+'_fills.csv'),dtype={'day':str})
        for code, trades in fills[fills.rule=='original'].groupby('code'):
            for buy, sale in prior.entries(trades):
                if buy.price <= sale:
                    continue
                path = next(f/(code+'.pkl') for f in OLD+[OUT,REPEAT] if (f/(code+'.pkl')).exists())
                name, raw, factors, _ = pd.read_pickle(path)
                prices = raw.close.loc[buy.day:source.END]
                if len(prices) <= 20:
                    continue
                div = factors.interest.reindex(prices.index[1:21]).sum() if len(factors) else 0.
                rows.append(dict(group='repeat' if folder==REPEAT else mode, code=code, name=name,
                                 day=buy.day, strong=strong[buy.day], r20=(prices.iloc[20]+.8*div)/buy.price-1))
    events = pd.DataFrame(rows)
    events.to_csv(OUT/'market.csv',index=False, encoding='utf-8-sig')
    print(events.groupby(['group','strong']).r20.agg(['count','mean','median',lambda s:(s<0).sum()]))


if __name__ == '__main__':
    if sys.argv[1] == 'collect':
        collect(OUT,sample)
    elif sys.argv[1] == 'market':
        market()
    elif sys.argv[1] == 'repeat':
        collect(REPEAT,replicate)
        assert (OUT/'selected.txt').read_text() == '20_0'
        (REPEAT/'selected.txt').write_text('20_0')
        prior.study(False, REPEAT, RULES, evaluate, replicate)
    elif sys.argv[1] in ('develop','validate'):
        old = pd.read_csv(prior.OUT/'validate.csv')
        extra = old[old.rule=='original']
        assert len(extra) == 37
        prior.study(sys.argv[1]=='develop', OUT, RULES, evaluate, sample, (prior.OUT,extra))
