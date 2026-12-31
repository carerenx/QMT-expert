import json
from decimal import Decimal as D

import pytest

from tools.qmt_account_preflight import buy_budget, check, observe


def test_sampled_drawdown(tmp_path):
    day = tmp_path/'20261231'
    day.mkdir()
    seed = dict(recorded_at='2026-12-31 09:05:01', account_id='demo', preopen_asset=100)
    (day/'preopen_readonly.json').write_text(json.dumps(seed), encoding='utf8')
    observe(tmp_path, 'demo', '2026-12-31 09:30:00', D('120'))
    assert observe(tmp_path, 'demo', '2026-12-31 09:31:00', D('78')) == (120, D('.35'), D('.35'))
    assert observe(tmp_path, 'demo', '2026-12-31 09:32:00', D('108')) == (120, D('.10'), D('.35'))
    with pytest.raises(ValueError):
        observe(tmp_path, 'demo', '2026-12-31 09:32:00', D('107'))
    with pytest.raises(ValueError):
        observe(tmp_path, 'another', '2026-12-31 09:32:00', D('108'))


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
