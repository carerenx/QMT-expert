"""本机信号队列。python -m tools.qmt_signal_queue serve 只收信号，status 查询，stop 停止。
实盘仅 python -m tools.qmt_signal_queue submit ID 在终端逐笔确认，详见 qmt_signal_queue.md。
只接受普通账户限价整手，信号 60 秒有效，单标的 25%，采样回撤 35% 停买。
"""
import argparse
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D
import os
import re
import sqlite3
import sys
import time

from tools.qmt_account_preflight import MAX_DRAWDOWN, buy_budget, check, observe
from tools.qmt_close_watch import ROOT, connect, snapshot

HOME = ROOT/'output'/'pipe_watch'
TTL = 60


def database(folder):
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder/'signals.sqlite3')
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS signals (
        id TEXT PRIMARY KEY, created REAL, side TEXT, code TEXT, qty INTEGER,
        price TEXT, state TEXT, receipt TEXT DEFAULT '')""")
    return db


def validate(key, side, code, qty, price):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,16}', key):
        raise ValueError('ID 需为 1 至 16 位字母、数字、下划线或短横线')
    if side not in ('BUY', 'SELL') or not re.fullmatch(r'[0-9]{6}\.(SH|SZ|BJ)', code):
        raise ValueError('方向或证券代码无效')
    if type(qty) is not int or qty <= 0 or qty % 100:
        raise ValueError('仅支持正整数百股或百份')
    if not re.fullmatch(r'[0-9]{1,6}(\.[0-9]{1,3})?', price) or D(price) <= 0:
        raise ValueError('限价无效')


def send(db, key, side, code, qty, price):
    validate(key, side, code, qty, price)
    with db:
        db.execute("INSERT INTO signals VALUES (?,?,?,?,?,?,'NEW','')",
                   (key, time.time(), side, code, qty, price))


def poll(db):
    now = time.time()
    with db:
        db.execute("""UPDATE signals SET state='EXPIRED' WHERE state IN ('NEW','READY')
                    AND (created<=? OR created>?)""", (now-TTL, now))
        db.execute("UPDATE signals SET state='ACK' WHERE state='NEW' AND side='PING'")
        db.execute("UPDATE signals SET state='READY' WHERE state='NEW' AND side IN ('BUY','SELL')")


def serve(db):
    import msvcrt
    stop = HOME/'signals.stop'
    with (HOME/'signals.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        stop.unlink(missing_ok=True)
        while not stop.exists():
            poll(db)
            (HOME/'signals.heartbeat').write_text(str(os.getpid()), encoding='ascii')
            time.sleep(1)


def preflight(row, client, md, permission_confirmed):
    ping = client.call('ping')
    if ping.get('allow_order_methods') is not True or ping.get('account_type') != 'STOCK':
        raise ValueError('普通账户或委托开关未通过')
    asset, positions, _, orders = snapshot(client)
    if str(asset['account_id']) != str(ping['account_id']) or orders or D(str(asset['frozen_cash'])) != 0:
        raise ValueError('账户不符、有挂单或冻结资金')
    code = row['code']
    price = D(row['price'])
    qty = row['qty']
    side = row['side']
    detail = md.get_instrument_detail(code) or {}
    tick = md.get_full_tick([code]).get(code) or {}
    now = datetime.now()
    if now.weekday() >= 5 or not ('0930' <= now.strftime('%H%M') < '1130'
                                 or '1300' <= now.strftime('%H%M') < '1457'):
        raise ValueError('非连续交易时段')
    if str(detail.get('TradingDay')) != now.strftime('%Y%m%d'):
        raise ValueError('证券资料交易日不符')
    age = (now-datetime.strptime(tick['timetag'], '%Y%m%d %H:%M:%S')).total_seconds()
    if not 0 <= age <= 10 or tick['volume'] <= 0 or not 0 < tick['bidPrice'][0] <= tick['askPrice'][0]:
        raise ValueError('报价过期或盘口无效')
    low = D(str(detail['DownStopPrice']))
    high = D(str(detail['UpStopPrice']))
    step = D(str(detail['PriceTick']))
    if not (0 < low <= price <= high and step > 0 and price % step == 0):
        raise ValueError('限价范围或最小变动单位不符')
    pos = next((p for p in positions if p['stock_code'] == code), {})
    nav = D(str(asset['total_asset']))
    peak, _, worst = observe(HOME, asset['account_id'], ping['server_time'], nav)
    held = max(D(str(pos.get('market_value', 0))), price * pos.get('volume', 0))
    budget = buy_budget(nav, D(str(asset['cash'])), held, peak, worst >= MAX_DRAWDOWN)
    fees = max(D('5'), price * qty * D('0.003')) + D('1')
    if not check(side, 'LIMIT', price, qty, pos.get('available', 0), budget, fees, permission_confirmed):
        raise ValueError('仓位、现金、回撤或可卖数量不满足')


def dispatch(db, row, place):
    with db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM signals WHERE state IN ('SENDING','UNKNOWN')").fetchone():
            raise ValueError('存在未核实的委托，禁止重发')
        now = time.time()
        changed = db.execute("""UPDATE signals SET state='SENDING' WHERE id=? AND state='READY'
            AND created=? AND side=? AND code=? AND qty=? AND price=? AND created>? AND created<=?""",
            (row['id'], row['created'], row['side'], row['code'], row['qty'], row['price'], now-TTL, now))
        if changed.rowcount != 1:
            raise ValueError('信号过期、已使用或内容变化')
    state = 'UNKNOWN'
    receipt = ''
    try:
        result = place()
        if result and int(result) > 0:
            state = 'SUBMITTED'
            receipt = str(getattr(result, 'order_sys_id', result))
    finally:
        with db:
            db.execute('UPDATE signals SET state=?,receipt=? WHERE id=?', (state, receipt, row['id']))
    return state, receipt


def listening():
    beat = HOME/'signals.heartbeat'
    return (beat.exists() and 0 <= time.time()-beat.stat().st_mtime < 4
            and not (HOME/'signals.stop').exists())


def submit(db, key):
    if not sys.stdin.isatty():
        raise ValueError('需要交互式终端确认')
    row = db.execute("SELECT * FROM signals WHERE id=? AND state='READY'", (key,)).fetchone()
    if not row or not 0 <= time.time()-row['created'] < TTL:
        raise ValueError('没有可用信号')
    validate(key, row['side'], row['code'], row['qty'], row['price'])
    client, md = connect()
    from bigqmt_signal_trader.xtquant_compat import xt_trader
    from xtquant.xtconstant import FIX_PRICE, STOCK_BUY, STOCK_SELL
    account = client.call('ping')['account_id']
    phrase = f"{key} {row['side']} {row['code']} {row['qty']} {row['price']}"
    print('真实限价委托，账户尾号', str(account)[-4:], phrase)
    confirmed = input('核实证券、权限与金额后完整输入上述 ID 至价格，回车放弃 > ') == phrase
    if not confirmed:
        return
    if xt_trader.client is not client:
        raise ValueError('交易客户端不匹配')
    preflight(row, client, md, confirmed)
    if not listening():
        raise ValueError('监听已停止或心跳过期')
    direction = STOCK_BUY if row['side'] == 'BUY' else STOCK_SELL
    print(dispatch(db, row, lambda: xt_trader.order_stock(
        account, row['code'], direction, row['qty'], FIX_PRICE, float(row['price']), 'local', key)))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('serve', 'status', 'stop', 'ping'):
        commands.add_parser(action)
    commands.add_parser('submit').add_argument('key')
    enqueue = commands.add_parser('send')
    enqueue.add_argument('key')
    enqueue.add_argument('side')
    enqueue.add_argument('code')
    enqueue.add_argument('qty', type=int)
    enqueue.add_argument('price')
    args = parser.parse_args()
    with closing(database(HOME)) as db:
        if args.action == 'serve':
            serve(db)
        elif args.action == 'stop':
            (HOME/'signals.stop').touch()
        elif args.action == 'ping':
            with db:
                db.execute("INSERT INTO signals VALUES (?,?,'PING','',0,'','NEW','')",
                           (f'ping-{time.time_ns()}', time.time()))
        elif args.action == 'send':
            send(db, args.key, args.side, args.code, args.qty, args.price)
        elif args.action == 'submit':
            submit(db, args.key)
        else:
            print('监听中' if listening() else '未检测到监听', '无自动下单')
            for row in db.execute('SELECT * FROM signals ORDER BY created DESC LIMIT 10'):
                print(dict(row))


if __name__ == '__main__':
    main()
