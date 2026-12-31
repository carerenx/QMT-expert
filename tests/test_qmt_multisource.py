from datetime import datetime
from unittest.mock import Mock

import pytest
from integrations import free_market as free
from tools.qmt_multisource import minute_closes, reconcile

CODE = free.CODES[0]
NOW = datetime(2026, 12, 28, 9, 38, 25, tzinfo=free.CN)


def sample():
    quote = dict(stamp='20261228093822',price=10,previous=9.5)
    minutes = {f'09{i}':10 for i in range(30,40)}
    return {
        'tencent':{'data':{CODE:quote}},
        'pipe':{'data':{CODE:dict(quote,day='20261228',ref=9.5,low=9,high=11)}},
        'day_'+CODE:{'data':{'20261225':{'close':9.5},'20261228':{'close':10}}},
        'minutes_'+CODE:{'data':{k:{'price':v} for k,v in minutes.items()}},
        'kline_'+CODE:{'data':{k:{'close':v} for k,v in minutes.items()}},
        'pipe_1m':{'data':{CODE:minutes}},
    }


def test_source_selection_and_incomplete_bar():
    feeds = sample()
    check = reconcile(CODE,feeds,NOW)
    assert check['source']==check['close_source']=='QMT'
    feeds['pipe_1m']['data'][CODE]['0932'] = 9
    check = reconcile(CODE,feeds,NOW)
    assert check['conflicts']==['0932'] and '东财' in check['close_source']
    rows = minute_closes(dict(comparison={CODE:check},feeds=feeds),CODE)
    assert rows['0932']==10 and len(rows)==7 and max(rows)=='0937'


def test_missing_or_conflicting_bars_not_spliced():
    feeds = sample()
    del feeds['pipe_1m']['data'][CODE]['0934']
    feeds['kline_'+CODE]['data']['0935']['close']=11
    check = reconcile(CODE,feeds,NOW)
    assert check['close_source'] is None
    assert minute_closes(dict(comparison={CODE:check}),CODE)=={}


def test_stale_quote_and_missing_source():
    feeds = sample()
    feeds['pipe']['data'][CODE]['day']='20261214'
    assert reconcile(CODE,feeds,NOW)['source']=='腾讯'
    feeds['tencent']['data'][CODE]['stamp']='20261228093000'
    assert reconcile(CODE,feeds,NOW)['source'] is None
    assert reconcile(CODE,{},NOW)['source'] is None


def test_quote_divergence():
    feeds = sample()
    feeds['pipe']['data'][CODE]['price']=10.2
    assert reconcile(CODE,feeds,NOW)['quote'] is None


def test_wrong_fund_id(monkeypatch):
    reply = Mock()
    reply.json.return_value={'Data':[{'FUNDCODE':'000001'}]}
    monkeypatch.setattr(free,'fetch',lambda *args: reply)
    with pytest.raises(ValueError,match='代码'):
        free.fund_notices()


def test_wrong_company(monkeypatch):
    codes = Mock()
    codes.json.return_value={'stockList':[dict(code='601869',zwjc='长飞光纤',orgId='issuer')]}
    news = Mock()
    news.json.return_value={'announcements':[dict(secCode='301617')]}
    monkeypatch.setattr(free,'fetch',Mock(side_effect=[codes,news]))
    with pytest.raises(ValueError,match='标的'):
        free.notices()
