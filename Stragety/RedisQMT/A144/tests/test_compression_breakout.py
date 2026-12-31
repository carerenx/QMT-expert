import pandas as pd

from Stragety.RedisQMT.A144.A144_v18_CompressionBreakout import features


def test_breakout_does_not_include_signal_day_in_pressure_or_prior_range():
    close = [10 + i * .03 for i in range(70)]
    frame = pd.DataFrame({'close': close, 'high': [p + .3 for p in close],
                          'low': [p - .3 for p in close], 'amount': 50_000_000, 'volume': 1000})
    for i in range(64, 69):
        frame.loc[i, ['high', 'low']] = [close[i] + .04, close[i] - .04]
    frame.loc[69, ['close', 'high', 'low', 'amount']] = [15., 15.1, 12., 80_000_000]
    day = features(frame).iloc[-1]
    assert day.breakout
    assert day.compressed


def test_turnover_spike_is_checked_against_previous_sessions():
    close = [10 + i * .03 for i in range(71)]
    frame = pd.DataFrame({'close': close, 'high': [p + .7 for p in close],
                          'low': [p - .3 for p in close], 'amount': 50_000_000, 'volume': 1000})
    frame.loc[70, ['close', 'high', 'amount']] = [15., 15.1, 65_000_000]
    assert features(frame).iloc[-1].breakout
