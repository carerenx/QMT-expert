"""大 QMT Pipe 盘前检查。无交易调用，不切换服务器。
python -m tools.qmt_preopen --check       只读单次核验
python -m tools.qmt_preopen --scheduled   09:05-09:14，缺日线只补前一交易日一次
"""
import argparse
from datetime import datetime, timedelta
import html
import json
import math
import os
from pathlib import Path
import sys
import time

from tools.qmt_quote_reference import valid_limits

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get('LOCALAPPDATA', ROOT / 'output')) / 'QmtWatch20261228'


def window(now):
    return (now.weekday() < 5 and '20261228' <= now.strftime('%Y%m%d') <= '20261231'
            and '0905' <= now.strftime('%H%M') < '0915')


def prior_close(frame, previous):
    if frame is None or len(frame) != 1:
        return None
    row = frame.iloc[0]
    if str(row['stime']) != previous or not float(row['volume']) > 0:
        return None
    value = float(row['close'])
    return value if math.isfinite(value) and value > 0 else None


def check_market(market, call, codes, day, attempted, repair):
    since = (datetime.strptime(day, '%Y%m%d') - timedelta(days=20)).strftime('%Y%m%d')
    result = {}
    for exchange in sorted({c.split('.')[-1] for c in codes}):
        group = [c for c in codes if c.endswith('.' + exchange)]
        if exchange not in ('SH', 'SZ'):
            result[exchange] = {'issue': '未支持的市场'}
            continue
        dates = market.get_trading_dates(exchange, since, day)
        if not dates or len(dates) < 2 or dates[-1] != day or not since <= dates[-2] < day:
            result[exchange] = {'issue': '未确认今日交易日或上一交易日'}
            continue
        previous = dates[-2]

        def daily():
            params = dict(field_list=['close', 'volume'], stock_list=group, period='1d',
                          start_time=previous, end_time=previous, count=-1,
                          dividend_type='none', fill_data=False, subscribe=False)
            return call('get_market_data_ex', params, use_formula=False, timeout_seconds=5)

        frames = daily()
        missing = [c for c in group if prior_close(frames.get(c), previous) is None and c not in attempted]
        if missing and repair:
            attempted.update(missing)
            market.download_history_data2(missing, '1d', previous, previous,
                                          download_timeout_seconds=15, data_wait_seconds=3)
            frames = daily()
        for code in group:
            ref = prior_close(frames.get(code), previous)
            info = market.get_instrument_detail(code) or {}
            date = str(info.get('TradingDay', ''))
            issue = []
            if date != day:
                issue.append('合约日期过期或缺失')
            if info.get('InstrumentID') != code.split('.')[0]:
                issue.append('合约代码不符')
            if ref is None:
                issue.append('前一交易日收盘未核实')
            elif any(not math.isclose(float(v or 0), ref, rel_tol=0, abs_tol=1e-7)
                     for v in (info.get('PreClose'), market.get_last_close(code))):
                issue.append('昨收不一致，需核实除权或缓存')
            if not valid_limits(info):
                issue.append('涨跌停区间或价格步长异常')
            result[code] = dict(contract=date, previous=previous, close=ref,
                                low=info.get('DownStopPrice'), high=info.get('UpStopPrice'),
                                issue=' / '.join(issue))
    return result


def inspect_pipe(now, attempted, repair):
    sys.path.insert(0, str(ROOT / 'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure, load_client_config
    cfg = load_client_config()
    account = str(cfg['account_id'])
    ids = [s.strip() for s in (ROOT / 'trading_account.txt').read_text(encoding='utf-8-sig').splitlines()
           if s.strip().isdigit()]
    if cfg['redis_config']['transport'] != 'pipe' or ids != [account] or not account.endswith('7593'):
        raise ValueError('配置不符')
    trader, market = configure(account_id=account, timeout_seconds=5)
    call = trader.client.call
    ping = call('ping')
    if not ping.get('pong') or str(ping['account_id']) != account or ping.get('account_type') != 'STOCK':
        raise ValueError('账户不符')
    if abs((datetime.fromisoformat(ping['server_time']) - now).total_seconds()) > 60:
        raise ValueError('服务器时间异常')
    codes = {'562590.SH', '601869.SH'}
    codes.update(p['stock_code'] for p in call('query_stock_positions') if p['volume'] > 0)
    return check_market(market, call, sorted(codes), now.strftime('%Y%m%d'), attempted, repair)


def publish(record):
    HOME.mkdir(exist_ok=True, parents=True)
    with (HOME / 'preopen.jsonl').open('a', encoding='utf8') as log:
        print(json.dumps(record, ensure_ascii=False), file=log)
    text = html.escape(json.dumps(record, indent=2, ensure_ascii=False))
    page = ('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="10">'
            '<title>QMT 盘前检查</title><body style="background:#091624;color:#dae5ee;padding:4vw">'
            '<h2>QMT 盘前检查 · ' + record['status'] + '</h2><pre>' + text + '</pre>'
            '只核验合约和前收，开盘后另行核验实时行情。异常时不采信相关字段。</body>')
    names = ['preopen.html']
    if window(datetime.now()):
        names.append('live.html')
    for name in names:
        temp = HOME / (name + '.tmp')
        temp.write_text(page, encoding='utf8')
        temp.replace(HOME / name)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--scheduled', action='store_true')
    args = parser.parse_args()
    attempted = set()
    while args.check or window(datetime.now()):
        now = datetime.now()
        try:
            details = inspect_pipe(now, attempted, args.scheduled)
        except Exception as exc:
            details = {'Pipe': {'issue': type(exc).__name__ + '，连接或数据校验失败'}}
        ok = bool(details) and not any(row['issue'] for row in details.values())
        record = dict(checked=now.isoformat(timespec='seconds'), status='通过' if ok else '告警',
                      requested=sorted(attempted), details=details)
        if args.check:
            print(json.dumps(record, ensure_ascii=False))
            return 0 if ok else 1
        publish(record)
        if ok:
            return 0
        time.sleep(30)
    return 1


if __name__ == '__main__':
    sys.exit(main())
