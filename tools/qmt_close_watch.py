"""收盘只读观察：python -m tools.qmt_close_watch。可选 --refresh 补缺失日线。
无委托入口。仅限交易日 15:10 后，规则及限制见 qmt_close_watch.md。
"""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def connect():
    sys.path.insert(0, str(ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure, load_client_config
    config = load_client_config()
    if config['redis_config']['transport'] != 'pipe':
        raise RuntimeError('需要 QMT Pipe')
    trader, md = configure(timeout_seconds=15)
    client = trader.client
    ping = client.call('ping')
    if not ping.get('pong') or str(ping.get('account_id')) != str(config['account_id']):
        raise RuntimeError('账户核验失败')
    return client, md


def collect(client, md, now, refresh):
    end = now.strftime('%Y%m%d')
    start = (now-timedelta(days=120)).strftime('%Y%m%d')
    days = list(md.get_trading_dates('SH', start, end))[-61:]
    if now.strftime('%H%M') < '1510' or len(days) != 61 or days[-1] != end:
        raise RuntimeError('仅支持已收盘交易日')
    codes = sorted(set(client.call('get_stock_list_in_sector', {'sector_name':'沪深京A股'}, use_formula=False)))
    if {c[-2:] for c in codes} != {'SH','SZ','BJ'}:
        raise RuntimeError('沪深京清单不完整')
    frames = {}
    for size in ([100,60] if refresh else [100]):
        needed = [c for c in codes if c not in frames or not set(days).issubset(frames[c].index)]
        for i in range(0, len(needed), size):
            batch = needed[i:i+size]
            if size == 60:
                client.call('download_history_data2', dict(stock_list=batch, period='1d',
                            start_time=start, end_time=end), timeout_seconds=40, use_formula=False)
            frames.update(md.get_market_data_ex(['close','amount'], batch, period='1d',
                          start_time=start, end_time=end, dividend_type='front', fill_data=False,
                          subscribe=False, heal=False, use_formula=False, chunk_size=size, timeout_seconds=30))
    bars = pd.concat([f.assign(code=c) for c,f in frames.items() if len(f)]).rename_axis('day').reset_index()
    return bars, codes, days


def screen(bars, codes, days):
    if len(days) != 61 or days != sorted(set(days)):
        raise ValueError('需要连续 61 个交易日的日历')
    f = bars[bars.day.isin(days)]
    close = f.pivot(index='day', columns='code', values='close').reindex(index=days, columns=codes)
    amount = f.pivot(index='day', columns='code', values='amount').reindex(index=days, columns=codes)
    valid = ((close > 0) & (amount > 0) & np.isfinite(close) & np.isfinite(amount)).all()
    result = pd.DataFrame(dict(valid=valid, last=close.iloc[-1], ma20=close.tail(20).mean(),
                               ma60=close.tail(60).mean(), turnover=amount.tail(20).mean(),
                               high20=close.tail(20).max(), momentum=close.iloc[-6]/close.iloc[0]-1))
    result['eligible'] = (valid & (result.turnover >= 1e8) & (result['last'] > result.ma20)
                          & (result.ma20 > result.ma60) & (result.momentum > 0))
    return result.sort_values('momentum', ascending=False, kind='stable')


def snapshot(client):
    asset = client.call('query_stock_asset')
    positions = client.call('query_stock_positions')
    trades = client.call('query_stock_trades')
    orders = client.call('query_stock_orders', {'cancelable_only':True})
    if abs(sum(p['market_value'] for p in positions)-asset['market_value']) > .02:
        raise RuntimeError('持仓和市值未对平')
    if not np.isfinite(asset['total_asset']) or asset['total_asset'] <= 0:
        raise RuntimeError('无有效资产')
    if abs(asset['cash'] + asset['frozen_cash'] + asset['market_value'] - asset['total_asset']) > .02:
        raise RuntimeError('资金和总资产未对平')
    return asset, positions, trades, orders


def shortlist(md, ranks, day, cash):
    chosen = []
    for code, r in ranks[ranks.eligible].iterrows():
        name = (md.get_instrument_detail(code) or {}).get('InstrumentName', '')
        if not name or 'ST' in name.upper() or '退' in name or name.startswith(('N','C')):
            continue
        tick = md.get_full_tick([code]).get(code) or {}
        tag = tick.get('timetag','')
        if (tag[:8] != day or tag[9:14] < '15:00' or not np.isfinite(tick['lastPrice'])
                or abs(tick['lastPrice']-r['last']) > .005):
            continue
        lot = 200 if code.startswith(('688','689')) else 100
        if lot * r['last'] * 1.00026 + 5 > cash:
            continue
        chosen.append((code, name))
        if len(chosen) == 5:
            break
    return chosen


def follow(previous, bars, days):
    lines = []
    for code, r in previous.iterrows():
        pair = bars[(bars.code == code) & bars.day.isin(days[-2:])].sort_values('day')
        if len(pair) != 2 or not (pair.amount > 0).all() or not (pair.close > 0).all():
            status = '数据不足'
        elif abs(pair.close.iat[0] - r['last']) > .005:
            status = '复权口径变化，暂停比较'
        elif pair.close.iat[1] > r.high20:
            status = '突破'
        elif pair.close.iat[1] < r.ma20:
            status = '失效'
        else:
            status = '未触发'
        lines.append(f'- {code} {status}')
    return lines


def report(client, md, bars, codes, days, out):
    ranks = screen(bars, codes, days)
    asset, positions, trades, orders = snapshot(client)
    nav = asset['total_asset']
    day = days[-1]
    lines = [f'# {day} 收盘观察｜只读', '',
             f"总资产 {nav:,.2f} 元，可用现金 {asset['cash']:,.2f} 元，冻结现金 {asset['frozen_cash']:,.2f} 元。",
             f"持仓市值 {asset['market_value']:,.2f} 元，仓位 {asset['market_value']/nav:.2%}。可撤委托 {len(orders)} 笔。",
             '风险上限为净值高点回撤 35%。尚未接入出入金校正后的高点，当前回撤未知，不生成可执行订单。', '',
             '|持仓|代码|份额或股数|可用|在途|账户标价|市值|快照核验|',
             '|---|---|---:|---:|---:|---:|---:|---|']
    for p in positions:
        c = p['stock_code']
        tick = md.get_full_tick([c]).get(c) or {}
        ok = (tick.get('timetag','')[:8] == day and tick['timetag'][9:14] >= '15:00'
              and abs(tick['lastPrice']*p['volume']-p['market_value']) < .02)
        lines.append(f"|{p['stock_name']}|{c}|{p['volume']}|{p['available']}|{p['on_road_volume']}|"
                     f"{p['price']:.3f}|{p['market_value']:.2f}|{'一致' if ok else '待查'}|")
    lines.extend(['', '## 当日成交', '', '|时间|代码|方向|数量|价格|金额|列示佣金|','|---|---|---|---:|---:|---:|---:|'])
    for t in trades:
        lines.append(f"|{t['traded_at']}|{t['stock_code']}|{t['action']}|{t['volume']}|"
                     f"{t['price']:.3f}|{t['amount']:.2f}|{t['commission']:.4f}|")
    if trades:
        for c, g in pd.DataFrame(trades).groupby('stock_code'):
            sign = g.action.map({'BUY':-1,'SELL':1})
            if sign.notna().all() and (sign*g.volume).sum() == 0 and g.commission.notna().all():
                net = (sign*g.amount).sum() - g.commission.sum()
                lines.extend(['', f'{c} 等量买卖现金差扣列示佣金后 {net:.2f} 元，未核实其他费用。'])
    prior = out.parent/days[-2]/'watch.csv'
    if prior.exists():
        lines.extend(['', '## 上一交易日观察结果', ''])
        lines.extend(follow(pd.read_csv(prior, index_col='code'), bars, days))
    lines.extend(['', '## 下一交易日观察池', '',
                  f'沪深京清单 {len(codes)} 只，61 日完整且成交额每日为正 {ranks.valid.sum()} 只，量价初筛 {ranks.eligible.sum()} 只。',
                  '按 60 日前至 5 日前涨幅排序，逐只核对名称和当日收盘快照。未核验账户交易权限。',
                  '下一交易日收盘突破表中 20 日最高收盘价时记录信号，低于表中 MA20 时撤销观察。只作研究，未验证盈利能力。',
                  '', '|代码|名称|收盘|区间涨幅|20 日均额（亿元）|20 日最高收盘|MA20|','|---|---|---:|---:|---:|---:|---:|'])
    chosen = shortlist(md, ranks, day, asset['cash'])
    for code, name in chosen:
        r = ranks.loc[code]
        lines.append(f"|{code}|{name}|{r['last']:.2f}|{r.momentum:.2%}|{r.turnover/1e8:.2f}|{r.high20:.2f}|{r.ma20:.2f}|")
    out.mkdir(parents=True, exist_ok=True)
    ranks.to_csv(out/'screen.csv')
    ranks.loc[[c for c,_ in chosen]].to_csv(out/'watch.csv')
    (out/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(out/'report.md')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    trader, data = connect()
    now = datetime.now()
    report(trader, data, *collect(trader, data, now, args.refresh), ROOT/'output/pipe_watch'/now.strftime('%Y%m%d'))
