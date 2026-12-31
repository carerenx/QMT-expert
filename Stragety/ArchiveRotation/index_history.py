"""Read verified daily index closing bars from the local minute archive."""

from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days, validate_years


def read_index_close(archive, years, days, symbol='000905'):
    years = tuple(years)
    validate_years(years)
    series = []
    for year in years:
        with ZipFile(archive / f'{year}_1min.zip') as bundle:
            with bundle.open(f'{symbol}_{year}.txt') as stream:
                frame = pd.read_csv(stream, header=0,
                                    names=('code', 'day', 'minute', 'open', 'high', 'low', 'close', 'volume'),
                                    usecols=['day', 'minute', 'close'])
        validate_days(frame.day)
        closing = frame.loc[frame.minute.eq(1500)].set_index('day').close
        if closing.index.has_duplicates or not np.isfinite(closing).all() or not closing.gt(0).all():
            raise ValueError(f'invalid index {symbol} closing bars in {year}')
        series.append(closing)
    price = pd.concat(series).reindex(days)
    if price.isna().any():
        raise ValueError(f'index {symbol} archive does not cover all equity trading sessions')
    return price
