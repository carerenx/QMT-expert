from tools.qmt_quote_reference import assess, checked_previous


def test_opening_reference_requires_verified_dates_and_prices():
    previous = dict(stime='20261225', close=208.89, volume=10)
    today = dict(stime='20261228', preClose=208.89, volume=3)
    first = dict(stime='20261228093000', preClose=208.89000000001, volume=2)

    def read(prior=previous, current=today, minute=first):
        return checked_previous('20261228', '20261225', [prior, current], [minute])

    assert read() == 208.89
    assert read(prior=dict(previous, stime='20261224')) is None
    assert read(current=dict(today, preClose=250.88)) is None
    assert read(minute=dict(first, stime='20261228093100')) is None
    assert read(minute=dict(first, volume=0)) is None
    assert read(prior=dict(previous, close=float('nan'))) is None
    assert checked_previous('20261228', '20261225', [], []) is None


def test_stale_contract_blocks_even_when_price_inside_range():
    tick = dict(lastPrice=10, lastClose=10)
    detail = dict(TradingDay=20261214, PreClose=10, DownStopPrice=9, UpStopPrice=11, PriceTick=.01)
    assert assess('20261228', tick, detail, 10) == ['stale_contract']
    detail['TradingDay'] = 20261228
    assert assess('20261228', tick, detail, 10) == []
    assert assess('20261228', tick, detail, None) == ['unverified_reference']
    assert assess('20261228', tick, detail, 9.5) == ['reference_conflict']
    assert assess('20261228', dict(tick, lastPrice=12), detail, 10) == ['outside_limits']
    for high in (10, 11.005, float('inf'), 0):
        assert assess('20261228', tick, dict(detail, UpStopPrice=high), 10) == ['outside_limits']
