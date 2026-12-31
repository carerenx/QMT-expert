"""python -m tools.qmt_multisource  |  --xtdata-port PORT selects a separately authorized local XtData instance for comparison.
Public data and read-only QMT snapshots. Never connects to a trading session.
"""
import argparse
from datetime import datetime, timedelta
from functools import partial
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from integrations import free_market as free

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/market_sources'
CODES = free.CODES


def pipe_snapshot():
    sys.path.insert(0,str(ROOT / 'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure, load_client_config
    cfg = load_client_config()
    free.require(cfg['redis_config']['transport']=='pipe','只允许本地 Pipe')
    trader, market = configure(account_id=cfg['account_id'],timeout_seconds=4)
    call = trader.client.call
    ping = call('ping')
    free.require(ping['pong'] and str(ping['account_id'])==str(cfg['account_id']),'Pipe 账户不符')
    result = {}
    for code,tick in market.get_full_tick(list(CODES), market_fallback=False).items():
        if code not in CODES:
            continue
        detail = market.get_instrument_detail(code)
        result[code] = dict(stamp=tick['timetag'].replace(' ','').replace(':',''),
            price=tick['lastPrice'], previous=tick['lastClose'], day=str(detail['TradingDay']),
            ref=detail['PreClose'], low=detail['DownStopPrice'], high=detail['UpStopPrice'])
    return result


def pipe_minutes():
    from bigqmt_signal_trader.xtquant_compat import xtdata
    today = free.now().strftime('%Y%m%d')
    frames = xtdata.get_market_data_ex(['close','volume'],list(CODES),'1m',today+'093000',
            today+'150000',use_formula=False,backfill_pre_close=False,subscribe=False,heal=False,fill_data=False)
    return {code:{str(t)[8:12]:float(v) for t,v in f.close.items()
                  if str(t).startswith(today) and 0<float(v)<float('inf')} for code,f in frames.items() if code in CODES}


def native_quotes(port):
    # Use a clean interpreter so the Pipe xtquant shim cannot shadow the SDK.
    free.require(1024 <= port <= 65535 and port!=58600,'需指定已授权的本机 XtData 端口')
    program = """import json,sys
from xtquant import xtdata
xtdata.enable_hello=False
xtdata.connect(ip='127.0.0.1',port=int(sys.argv[1]))
try:
    ticks=xtdata.get_full_tick(['601869.SH','562590.SH'])
    print(json.dumps({c:[t['time'],t['lastPrice'],t['lastClose']] for c,t in ticks.items()}))
finally:
    xtdata.disconnect()
"""
    result = subprocess.run([sys.executable,'-P','-c',program,str(port)],capture_output=True,timeout=10,check=True)
    return json.loads(result.stdout.splitlines()[-1])


def fresh(stamp, now, limit):
    try:
        t = datetime.strptime(stamp,'%Y%m%d%H%M%S').replace(tzinfo=free.CN)
        return t.date()==now.date() and -5 <= (now-t).total_seconds() <= limit
    except (TypeError,ValueError):
        return False


def reconcile(code, feeds, now):
    def get(key):
        return feeds.get(key,{}).get('data') or {}
    day = now.strftime('%Y%m%d')
    q = get('pipe').get(code,{})
    t = get('tencent').get(code,{})
    daily = get('day_'+code)
    history = [k for k in daily if k<day]
    prev = daily[max(history)]['close'] if history else None
    valid = {}
    notes = []
    for name, quote in [('QMT',q),('腾讯',t)]:
        if not fresh(quote.get('stamp'),now,60) or not 0<quote.get('price',0)<float('inf'):
            notes.append(name+'报价缺失或超时')
        elif not prev or day not in daily or abs(quote['previous']-prev)>1e-6:
            notes.append(name+'前收未确认')
        elif name=='QMT' and (q['day']!=day or abs(q['ref']-prev)>1e-6 or not 0<q['low']<=q['price']<=q['high']):
            notes.append('QMT 合约异常')
        else:
            valid[name]=quote
    selected = next(iter(valid),None)
    if len(valid)==2 and abs(q['price']/t['price']-1)>.005:
        notes.append('报价相差超过 0.5%，暂停选取')
        selected = None
    bars = get('minutes_'+code)
    local = get('pipe_1m').get(code,{})
    # The last timestamp may be a still-forming, end-labelled bar.
    cutoff = (now-timedelta(minutes=1)).strftime('%H%M')
    common = sorted(k for k in local.keys() & bars.keys() if k<=cutoff)
    conflicts = [k for k in common if abs(local[k]-bars[k]['price'])>1e-6]
    if conflicts:
        notes.append('分时冲突 '+','.join(conflicts[:4]))
    last = max((k for k in bars if k<=cutoff),default='')
    expected = {s for h in range(9,16) for m in range(60)
                if ('0930'<=(s:=f'{h:02}{m:02}')<='1130' or '1300'<=s<='1500') and s<=last}
    missing = sorted(expected-bars.keys())
    if missing or not fresh(day+last+'00',now,180):
        notes.append('腾讯分时不完整或过期')
    latest = max((k for k in local if k<=now.strftime('%H%M')),default='')
    if not fresh(day+latest+'00',now,150):
        notes.append('QMT 分钟线缺失或滞后')
    # Eastmoney includes the opening auction in 09:31. Only compare closes.
    em = get('kline_'+code)
    required = {s for s in expected if s not in ('0930','1300')}
    verified = (selected and len(required)>=5 and required.issubset(common) and not conflicts
                and fresh(day+last+'00',now,180) and fresh(day+latest+'00',now,150))
    bad = sorted(s for s in required if s not in em or s not in bars
                 or abs(em[s]['close']-bars[s]['price'])>1e-6)
    backup = (selected and len(required)>=5 and not bad and fresh(day+last+'00',now,180))
    if bad:
        notes.append('东财与腾讯缺失或不符 '+','.join(bad[:4]))
    return dict(source=selected, quote=valid.get(selected), previous=prev,
                pipe_last=latest, tencent_last=last, matched=len(common)-len(conflicts),
                conflicts=conflicts, missing=missing, intraday_verified=bool(verified),
                external_matches=len(required)-len(bad), external_mismatches=bad,
                close_source='QMT' if verified else '东财（腾讯核对收盘）' if backup else None,
                completed_through=last if backup or verified else None, notes=notes)


def minute_closes(snapshot, code):
    audit = snapshot['comparison'][code]
    end = audit['completed_through']
    if not end:
        return {}
    feeds = snapshot['feeds']
    if audit['close_source']=='QMT':
        rows = feeds['pipe_1m']['data'][code]
    else:
        rows = {k:v['close'] for k,v in feeds['kline_'+code]['data'].items()}
    return {k:v for k,v in rows.items() if k<=end and ('0931'<=k<='1130' or '1301'<=k<='1500')}


def collect(port=None, refresh=False):
    path = OUT/'snapshot.json'
    cache = json.loads(path.read_text(encoding='utf8'))['feeds'] if path.exists() and not refresh else {}
    feeds = {}

    def read(key, source, fn, ttl=0):
        old = cache.get(key)
        if ttl and old and old.get('data'):
            stamp = datetime.fromisoformat(old['fetched'])
            if stamp.date()==free.now().date() and 0<=(free.now()-stamp).total_seconds()<ttl:
                feeds[key]=old
                return
        try:
            data = fn()
            free.require(bool(data),'未返回数据')
            json.dumps(data,allow_nan=False)
            entry = dict(data=data)
        except Exception as e:
            entry = dict(error=str(e)[:140] if type(e) is ValueError else type(e).__name__)
        feeds[key] = dict(source=source,fetched=free.now().isoformat(timespec='seconds'),**entry)

    read('financial_601869.SH',free.SINA,free.financials,21600)
    read('notice_601869.SH',free.CNINFO,free.notices,1800)
    read('notice_562590.SH',free.FUND,free.fund_notices,1800)
    read('news_601869.SH',free.NEWS,free.news,900)
    read('boards_601869.SH',free.BOARD,free.boards,1800)
    for index in free.INDEXES:
        read('weights_'+index,free.WEIGHT+index+'closeweight.xls',partial(free.weights,index),21600)
    for code in CODES:
        read('flow_'+code,free.FLOW,partial(free.flow,code),1800)
        read('kline_'+code,free.KLINE,partial(free.candles,code))
        read('day_'+code,'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get',partial(free.daily,code))
        read('minutes_'+code,'https://ifzq.gtimg.cn/appstock/app/minute/query',partial(free.minutes,code))
    if port:
        read('native','XtData / local',partial(native_quotes,port))
    read('pipe','QMT Pipe / get_full_tick',pipe_snapshot)
    read('pipe_1m','QMT Pipe / get_market_data_ex',pipe_minutes)
    read('tencent',free.TENCENT,free.quotes)
    stamp = free.now()
    snapshot = dict(checked=stamp.isoformat(timespec='seconds'),feeds=feeds,
                    comparison={code:reconcile(code,feeds,stamp) for code in CODES})
    snapshot['minute_closes'] = {code:minute_closes(snapshot,code) for code in CODES}
    return snapshot


def dashboard(s):
    feeds = s['feeds']

    def data(key):
        return feeds[key].get('data') or {}

    def panel(title, body):
        return '<section><h2>'+title+'</h2>'+body+'</section>'

    def links(key):
        return ''.join(f'<p><small>{escape(x["date"])}</small> <a href="{escape(x["url"])}" rel="noopener noreferrer" target="_blank">{escape(x["title"])}</a></p>'
                       for x in list(data(key))[:5]) or '来源不可用'

    intro = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="refresh" content="45"><title>QMT · 多源数据核验</title>
    <style>body{max-width:1140px;margin:38px auto;background:#0a1620;color:#e6f0f6;font:16px/1.65 system-ui;padding:0 22px}
    h1{font-size:28px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}
    section,details{padding:18px 22px;background:#132735;border:1px solid #244052;border-radius:14px}
    h2{font-size:18px;margin:0 0 10px}b{font-size:26px;color:#77e2c5}small{color:#a4bfd3}
    a{color:#a9d9ff;text-decoration:none}a:hover{text-decoration:underline}em{color:#ffcc82;font-style:normal}
    details{margin:14px 0;overflow-wrap:anywhere}p{margin:7px 0}</style>
    <h1>QMT · 多源数据核验</h1>"""
    page = [intro, f'<p>上海时间 {s["checked"]}　·　只读快照　<em id="age"></em></p>',
            '<iframe title="ChatGPT 盘中分析" src="review.html" style="width:100%;border:none;height:180px"></iframe>' if (OUT/'review.html').exists() else '',
            '<p>报价优先采用 QMT。两路价格偏差超过 0.5% 时不选取。分时仅核对价格，不拼接或补造 K 线。</p><main>']
    for code, label in zip(CODES,['长飞光纤','半导体设备 ETF']):
        audit = s['comparison'][code]
        quote = audit['quote']
        price = '报价未通过' if not quote else f'{quote["price"]:.3f}　{(quote["price"]/audit["previous"]-1)*100:+.2f}%'
        lines = [f'<b>{price}</b>　{audit["source"] or "—"}']
        for provider in ['pipe','tencent']:
            q = data(provider).get(code)
            if q:
                lines.append(f'<p>{provider}　{q["price"]:.3f}　<small>{escape(q["stamp"])}</small></p>')
        lines.append(f'<p>分时末点　QMT {audit["pipe_last"] or "—"} / 腾讯 {audit["tencent_last"] or "—"}　匹配 {audit["matched"]} 条</p>')
        lines.append('<em>'+escape(' · '.join(audit['notes']) or '重叠价格核验通过')+'</em>')
        lines.append(f'<p>分钟收盘来源　{audit["close_source"] or "未通过"}　·　外部匹配 {audit["external_matches"]} 条</p>')
        flow = data('flow_'+code)
        if flow:
            lines.append(f'<p>东财主力净流入　{max(flow)}　{flow[max(flow)]/10000:,.1f} 万元</p>')
        page.append(panel(label+'　'+code,''.join(lines)))
    fin = data('financial_601869.SH')
    body = ''
    for period, metrics in fin.items():
        entries = [f'<p>{escape(name)}　{amount/1e8:,.2f} 亿元</p>' for item in metrics.values()
                   for name,amount in item['values_cny'].items()]
        body += f'<details {"open" if period==max(fin) else ""}><summary>{escape(period)}　披露 {escape(max(item["published"] for item in metrics.values()))}</summary>'+''.join(entries)+'</details>'
    page.append(panel('长飞光纤 · 新浪财报（合并口径）',body or '数据不可用'))
    summary = ''
    for code,label in zip(free.INDEXES,['沪深 300','中证 500','上证 50']):
        source = data('weights_'+code)
        if source:
            w = source['weights_pct']
            summary += f'<p>{label}　{source["date"]}　{len(w)} 只　合计 {sum(w.values()):.2f}%</p>'
    summary += '<p><small>权重按文件日期展示，不代表实时权重。</small></p><h2>长飞光纤 · 东财板块</h2>'
    summary += ' · '.join(escape(r['name']) for r in data('boards_601869.SH'))
    page.append(panel('中证指数 · 成分权重',summary))
    page.append(panel('长飞光纤 · 巨潮公告',links('notice_601869.SH')))
    page.append(panel('半导体设备 ETF · 基金公告',links('notice_562590.SH')))
    page.append(panel('长飞光纤 · 新浪相关资讯',links('news_601869.SH')))
    page.append('</main><details><summary>数据源、获取时间及异常</summary>')
    for key,entry in feeds.items():
        page.append(f'<p>{escape(key)}　{entry["fetched"]}　{escape(entry["source"])} <em>{escape(entry.get("error",""))}</em></p>')
    page.append(f"""</details><a href="snapshot.json">查看全部来源数据及核验记录</a>
    <script>if(Date.now()-Date.parse('{s["checked"]}')>60000)
    document.getElementById('age').textContent='快照已超过 60 秒，请核对采样时间';</script></html>""")
    return ''.join(page)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--xtdata-port',type=int)
    parser.add_argument('--refresh',action='store_true')
    parser.add_argument('--scheduled',action='store_true')
    args = parser.parse_args()
    t = free.now()
    if args.scheduled and not (t.weekday()<5 and '20261228'<=t.strftime('%Y%m%d')<='20261231'
            and ('0930'<=t.strftime('%H%M')<='1130' or '1300'<=t.strftime('%H%M')<='1500')):
        return
    OUT.mkdir(parents=True,exist_ok=True)
    snapshot = collect(args.xtdata_port,args.refresh)
    body = json.dumps(snapshot, ensure_ascii=False, allow_nan=False, indent=2)
    for name, contents in [('snapshot.json',body),('index.html',dashboard(snapshot))]:
        staged = OUT/(name+'.tmp')
        staged.write_text(contents,encoding='utf8')
        staged.replace(OUT/name)
    errors = {k:v['error'] for k,v in snapshot['feeds'].items() if 'error' in v}
    with (OUT/'checks.jsonl').open('a',encoding='utf8') as log:
        record = dict(checked=snapshot['checked'],comparison=snapshot['comparison'],errors=errors)
        print(json.dumps(record,ensure_ascii=False),file=log)
    if sys.stdout:
        print(snapshot['checked'], 'sources:',len(snapshot['feeds']), 'errors:',errors)
        print(OUT/'index.html')


if __name__=='__main__':
    run()
