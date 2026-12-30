"""只读检查 python -m Stragety.StockPickingStrategy.Market_v0719_ThreeRoutes
61 日完整、20 日均额至少 1 亿、收盘 > MA20 > MA60、60 至 5 日前动量正。
放量破前 20 日高、强行业前三内前 10% 回升、三季报双增长各最多五只。
次日破信号 MA20 记失效，无实盘命令。见 Market_v0719_ThreeRoutes.md。
"""
from datetime import datetime

import numpy as np
import pandas as pd
import requests

from tools.qmt_close_watch import ROOT, collect, connect, screen, shortlist, snapshot


def earnings(period):
    params = dict(reportName='RPT_LICO_FN_CPD', pageSize=500, sortColumns='SECURITY_CODE',
                  sortTypes='1', source='WEB', client='WEB', filter=f"(REPORTDATE='{period}')",
                  columns='SECUCODE,SECURITY_NAME_ABBR,REPORTDATE,NOTICE_DATE,UPDATE_DATE,'
                          'TOTAL_OPERATE_INCOME,PARENT_NETPROFIT,YSTZ,SJLTZ')
    rows = []
    with requests.Session() as session:
        while True:
            params['pageNumber'] = len(rows) // 500 + 1
            response = session.get('https://datacenter-web.eastmoney.com/api/data/v1/get',
                                   params=params, timeout=15)
            response.raise_for_status()
            result = response.json()['result']
            rows.extend(result['data'])
            if params['pageNumber'] == result['pages']:
                break
            if len(result['data']) != 500:
                raise ValueError('财报分页缺失')
    if len(rows) != result['count']:
        raise ValueError('财报总数不符')
    return pd.DataFrame(rows)


def sectors(client):
    names = """交通运输 传媒 公用事业 农林牧渔 医药生物 商贸零售 国防军工 基础化工 家用电器
    建筑材料 建筑装饰 房地产 有色金属 机械设备 汽车 煤炭 环保 电力设备 电子 石油石化 社会服务
    纺织服饰 综合 美容护理 计算机 轻工制造 通信 钢铁 银行 非银金融 食品饮料""".split()
    rows = []
    for label in names:
        name = 'SW1' + label
        codes = client.call('get_stock_list_in_sector', {'sector_name':name}, use_formula=False)
        if not codes:
            raise ValueError(name)
        rows.extend((code, name) for code in set(codes))
    return pd.DataFrame(rows, columns=['code', 'industry'])


def positive(frame, year, day):
    f = frame.drop_duplicates('SECUCODE', keep=False).set_index('SECUCODE')
    ok = pd.to_datetime(f.REPORTDATE).eq(pd.Timestamp(f'{year}-09-30'))
    for key in ['NOTICE_DATE', 'UPDATE_DATE']:
        date = pd.to_datetime(f[key], errors='coerce')
        ok &= date.ge(pd.to_datetime(f.REPORTDATE)) & date.lt(pd.Timestamp(day))
    values = f[['TOTAL_OPERATE_INCOME', 'PARENT_NETPROFIT']].astype(float)
    return values[ok & (values > 0).all(axis=1)]


def rank_routes(bars, codes, days, members, current, previous):
    base = screen(bars, codes, days)
    f = bars[bars.day.isin(days)].pivot(index='day', columns='code', values=['close', 'amount'])
    close = f.close.reindex(index=days, columns=base.index)
    amounts = f.amount.reindex(index=days, columns=base.index)
    high = close.iloc[-21:-1].max()
    ratio = amounts.iloc[-1] / amounts.iloc[-21:-1].mean()
    industry = members.drop_duplicates('code', keep=False).set_index('code').industry.reindex(base.index)
    group = industry.where(base.valid)
    stats = (base['last']/close.iloc[-21]-1).groupby(group).agg(['size', 'median'])
    leaders = stats.loc[stats['size'] >= 10, 'median'].nlargest(3)
    top = base.momentum.groupby(group).rank(method='max', ascending=False, pct=True) <= .10
    rebound = group.isin(leaders.index) & top & (base['last'] < base.high20) & (base['last'] > close.iloc[-2])
    now = positive(current, 2026, days[-1])
    prior = positive(previous, 2025, days[-1])
    growth = (now / prior - 1).min(axis=1, skipna=False).reindex(base.index)
    pool = base[base.eligible].assign(industry=industry, ratio=ratio, growth=growth,
                                     notice=current.drop_duplicates('SECUCODE', keep=False)
                                     .set_index('SECUCODE').NOTICE_DATE)
    routes = {'基准': pool,
              'A': pool.loc[(base['last'] > high) & (ratio > 1)].sort_values('ratio', ascending=False, kind='stable'),
              'B': pool.loc[rebound],
              'C': pool.loc[growth > 0].sort_values('growth', ascending=False, kind='stable')}
    return routes, leaders, int(base.valid.sum()), int(industry.notna().sum())


def review(watch, bars, days):
    horizon = len(days) - 1
    if horizon not in (1, 20):
        raise ValueError('仅复核第 1 或第 20 个交易日')
    pair = bars[bars.day.isin([days[0], days[-1]]) & bars.code.isin(watch.code)]
    valid = (pair.close > 0) & (pair.amount > 0) & np.isfinite(pair.close) & np.isfinite(pair.amount)
    quotes = pair[valid].pivot(index='code', columns='day', values='close').reindex(
        index=watch.code, columns=[days[0], days[-1]])
    start = quotes.iloc[:, 0].to_numpy()
    end = quotes.iloc[:, 1].to_numpy()
    lines = [f'## {days[0]} 名单第 {horizon} 日复核', '']
    for code in quotes.index[quotes.isna().any(axis=1)].unique():
        lines.append(f'- {code} 缺有效报价')
    if horizon == 1:
        for code in watch.code[end < watch.ma20.to_numpy() * start / watch['last'].to_numpy()]:
            lines.append(f'- {code} 失效')
        lines.append(f'- 共 {len(watch)} 个席位，失效按当期复权比例折算 MA20。')
    elif quotes.isna().any().any() or '基准' not in watch.route.values:
        lines.append('缺报价或基准，暂停比较。')
    else:
        means = watch.assign(change=end/start-1).groupby('route').change.mean()
        for route, value in means.items():
            lines.append(f"- {route} 等权涨幅 {value:.2%}，相对基准 {(value-means['基准'])*100:+.2f} 个百分点")
    return lines


def run(client, md, bars, codes, days, out, members, current, previous):
    day = days[-1]
    if day != datetime.now().strftime('%Y%m%d') or (out/'watch.csv').exists():
        raise ValueError('仅生成当日首次快照')
    routes, leaders, valid, covered = rank_routes(bars, codes, days, members, current, previous)
    budget = snapshot(client)[0]['cash']/5
    lines = [f'# {day} 日线观察', '', '仅观察，无实盘委托。35% 回撤约束尚未验证。',
             f'清单 {len(codes)}，有效 {valid}，行业唯一匹配 {covered}。行业前三 ' +
             '、'.join(f'{k} {v:.2%}' for k, v in leaders.items()), '',
             '排序值为基准及 B 区间涨幅、A 成交额倍数、C 双增长较低值。', '',
             '|路线|代码|名称|收盘|MA20|排序值|行业|本期公告|','|---|---|---|---:|---:|---:|---|---|']
    selected = []
    for route, pool in routes.items():
        chosen = shortlist(md, pool, day, budget)
        print(route, len(pool), len(chosen))
        for code, name in chosen:
            r = pool.loc[code]
            value = f'{r.momentum:.2%}'
            if route == 'A':
                value = f'{r.ratio:.2f}倍'
            if route == 'C':
                value = f'{r.growth:.2%}'
            notice = str(r.notice)[:10] if route == 'C' else ''
            lines.append(f"|{route}|{code}|{name}|{r['last']:.2f}|{r.ma20:.2f}|{value}|"
                         f"{r.industry if pd.notna(r.industry) else '缺失'}|{notice}|")
            selected.append(dict(route=route, code=code, name=name, last=r['last'], ma20=r.ma20))
    lines.extend(['', '各路初筛 ' + '、'.join(f'{k} {len(v)}' for k,v in routes.items())])
    for horizon in (1, 20):
        prior = out.parents[1]/days[-1-horizon]/'routes'/'watch.csv'
        if prior.exists():
            lines.extend([''] + review(pd.read_csv(prior), bars, days[-1-horizon:]))
    pd.DataFrame(selected, columns=['route','code','name','last','ma20']).to_csv(out/'watch.csv', index=False, mode='x')
    (out/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf8')


if __name__ == '__main__':
    client, md = connect()
    bars, codes, days = collect(client, md, datetime.now(), False)
    out = ROOT/'output'/'pipe_watch'/days[-1]/'routes'
    if (out/'watch.csv').exists():
        raise SystemExit('已有当日名单')
    out.mkdir(parents=True, exist_ok=True)
    members = sectors(client)
    current = earnings('2026-09-30')
    previous = earnings('2025-09-30')
    members.to_csv(out/'sw.csv', index=False)
    current.to_csv(out/'2026.csv', index=False)
    previous.to_csv(out/'2025.csv', index=False)
    run(client, md, bars, codes, days, out, members, current, previous)
