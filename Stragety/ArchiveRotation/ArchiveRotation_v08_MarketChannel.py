"""Use a causal market breakout to route exposure into liquid stocks.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v08_MarketChannel --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v08

Enter after the market's cumulative median return crosses its prior 60-day
high. Close exposure below the prior 20-day low, based on completed sessions.
Compare beta-ranked and inverse-volatility baskets with an ungated beta
baseline. Use 12 slots, 20-session replacement and next-session minute fills.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.index_history import read_index_close
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = (
    Rule('beta_ungated', 'beta', 12, 20, 0),
    Rule('beta_channel', 'beta', 12, 20, .5, daily_gate=True),
    Rule('low_vol_channel', 'low_vol', 12, 20, .5, daily_gate=True),
)


def exposure_state(market):
    peak = market.rolling(60).max().shift()
    trough = market.rolling(20).min().shift()
    # Keep the existing state between breakout and breakdown.
    switches = pd.Series(np.nan, index=market.index)
    switches.loc[market.lt(trough)] = 0.
    switches.loc[market.gt(peak)] = 1.
    return switches.ffill().fillna(0.)


def scores_for(panel):
    valid = panel.loc[panel.trading.eq(1) & panel.execution_preclose.gt(0)]
    wide = {key: valid.pivot(index='day', columns='code', values=key)
            for key in ('close', 'execution_preclose', 'turnover_proxy', 'risk_warning')}
    close = wide['close']
    daily = (close / wide['execution_preclose'] - 1).clip(-.10, .10)
    liquid = wide['turnover_proxy'].rolling(20).median().ge(200_000)
    market_return = daily.where(liquid & wide['risk_warning'].eq(0)).median(axis=1)
    market = np.log1p(market_return).cumsum()
    state = exposure_state(market)
    beta = daily.rolling(60).cov(market_return).div(market_return.rolling(60).var(), axis=0)
    volatility = daily.rolling(20).std()
    eligible = liquid & close.ge(5) & wide['risk_warning'].eq(0)
    scores = {'beta': beta.where(eligible), 'low_vol': (-volatility).where(eligible)}
    days = pd.Index(sorted(panel.day.unique()))
    return {key: value.reindex(days) for key, value in scores.items()}, state.reindex(days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--index-archive', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    panel = load_panel(args.cache, years, args.supplement)
    reference = read_reference(args.daily_reference, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspensions = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                      .itertuples(index=False, name=None))
    scores, state = scores_for(panel)
    if args.index_archive:
        state = exposure_state(read_index_close(args.index_archive, years, state.index))
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    run_splits(panel, scores, state, RULES, splits, 100_000, args.output,
               'development', suspensions)
    state.rename('risk_on').to_csv(args.output / 'market_exposure.csv')


if __name__ == '__main__':
    main()
