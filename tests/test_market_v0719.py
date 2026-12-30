import pandas as pd
import pytest

from Stragety.StockPickingStrategy.Market_v0719_ThreeRoutes import positive, rank_routes, review


def reports(year):
    return pd.DataFrame(dict(SECUCODE=['X'], REPORTDATE=[f'{year}-09-30'],
                             NOTICE_DATE=[f'{year}-10-20'], UPDATE_DATE=[f'{year}-10-21'],
                             TOTAL_OPERATE_INCOME=[100], PARENT_NETPROFIT=[10]))


@pytest.mark.parametrize('key,value', [('NOTICE_DATE','2026-12-30'), ('UPDATE_DATE','2026-12-31'),
                                       ('NOTICE_DATE',None), ('PARENT_NETPROFIT',-1)])
def test_unavailable(key, value):
    frame = reports(2026)
    frame[key] = value
    assert positive(frame, 2026, '20261230').empty


def test_routes():
    days = pd.bdate_range(end='20261230', periods=61).strftime('%Y%m%d').tolist()
    codes = ['X'] + list('ABCDEFGHI')
    bars = pd.DataFrame([(day, code, 100+i if code == 'X' else 100+i/2, 2e8 if i == 60 else 1e8)
                         for i,day in enumerate(days) for code in codes],
                        columns=['day','code','close','amount'])
    members = pd.DataFrame(dict(code=codes, industry='SW'))
    now = reports(2026).assign(TOTAL_OPERATE_INCOME=150, PARENT_NETPROFIT=12)
    prev = reports(2025)
    routes = rank_routes(bars, codes, days, members, now, prev)[0]
    assert routes['A'].loc['X','ratio'] == 2
    assert routes['C'].loc['X','growth'] == pytest.approx(.2)
    bars.loc[(bars.day == days[-3]) & (bars.code == 'X'), 'close'] = 161
    routes = rank_routes(bars, codes, days, members, now, prev)[0]
    assert 'X' not in routes['A'].index
    assert list(routes['B'].index) == ['X']
    duplicate = pd.concat([members, members.iloc[:1]])
    assert rank_routes(bars, codes, days, duplicate, now, prev)[0]['B'].empty


def test_review():
    watch = pd.DataFrame(dict(route=['基准','A','B'], code=['X','Y','X'], last=100, ma20=90))
    bars = pd.DataFrame(dict(code=['X','Y','X','Y'], day=[0,0,20,20], close=[50,100,55,120], amount=1))
    days = list(range(21))
    assert 'A 等权涨幅 20.00%，相对基准 +10.00' in ''.join(review(watch, bars, days))
    assert '失效按' in ''.join(review(watch, bars, [0,20]))
    assert 'X 失效' not in ''.join(review(watch, bars, [0,20]))
    bars.loc[2,'close'] = 44
    assert 'X 失效' in ''.join(review(watch, bars, [0,20]))
    bars.loc[2,'amount'] = 0
    assert '暂停比较' in ''.join(review(watch, bars, days))
