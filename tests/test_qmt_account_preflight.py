from decimal import Decimal as D

from tools.qmt_account_preflight import buy_budget, check


def test_budget():
    def room(peak, held='0', pending=False, cash='500'):
        return buy_budget(D('650'), D(cash), D(held), peak, pending)

    assert room(None) == 0
    assert room(D('1000')) == 0
    assert room(D('999')) == D('162.50')
    assert room(D('700'), '163') == 0
    assert room(D('700'), '150') == D('12.50')
    assert room(D('700'), pending=True) == 0
    assert room(D('700'), cash='11') == 11
    assert room(D('NaN')) == 0


def test_limit_only():
    def accepts(side, kind='LIMIT', volume=100, permission=True):
        return check(side, kind, D('10'), volume, 100, D('1005'), D('5'), permission)

    assert accepts('BUY')
    assert accepts('SELL')
    assert not accepts('BUY', 'MARKET')
    assert not accepts('BUY', volume=101)
    assert not accepts('BUY', permission=False)
    assert not accepts('MARGIN_BUY')
    assert not accepts('SELL', volume=101)
