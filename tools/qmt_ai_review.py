"""Read the latest verified market snapshot, or record a timestamp-bound ChatGPT review."""
import json
import sys
from html import escape
from datetime import datetime, timedelta
from pathlib import Path

from integrations.free_market import CODES, now

OUT = Path(__file__).resolve().parents[1] / 'output/market_sources'


def context(snapshot, clock):
    checked = datetime.fromisoformat(snapshot['checked'])
    if not 0 <= (clock - checked).total_seconds() < 300:
        raise ValueError('快照过期或时钟异常')
    hhmm = clock.strftime('%H%M')
    if not ('0930' <= hhmm < '1130' or '1300' <= hhmm < '1500'):
        raise ValueError('非盘中时段')
    end = checked.replace(hour=11 if hhmm < '1200' else 15, minute=30 if hhmm < '1200' else 0, second=0)
    result = {'checked': snapshot['checked'], 'expires': min(end, checked + timedelta(minutes=5)).isoformat()}
    for code in CODES:
        audit = snapshot['comparison'][code]
        rows = snapshot['minute_closes'][code]
        quote = audit['quote']
        if not quote or not audit['close_source'] or len(rows) < 6:
            result[code] = {'unavailable': True, 'notes': audit['notes']}
            continue
        stamps = sorted(rows)
        if stamps[-1] != audit['completed_through']:
            raise ValueError('分钟末点不一致')
        item = dict(price=quote['price'], previous=audit['previous'], stamp=quote['stamp'],
                    source=audit['source'], closes=audit['close_source'], through=stamps[-1],
                    notes=audit['notes'], recent=[rows[k] for k in stamps[-16:]])
        for prefix in ('news_', 'notice_', 'flow_', 'financial_', 'boards_'):
            data = snapshot['feeds'].get(prefix + code, {}).get('data')
            if isinstance(data, list):
                item[prefix[:-1]] = [{k:v for k,v in r.items() if k in ('date','name','title')} for r in data[:3]]
            elif data:
                item[prefix[:-1]] = {max(data):data[max(data)]}
        result[code] = item
    return result


def render(record):
    html = f"""<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="15">
    <style>body{{background:#132735;color:#e6f0f6;font:16px/1.6 system-ui;margin:12px}}b{{color:#77e2c5}}</style>
    <b>ChatGPT 盘中分析</b> · 快照 {escape(record['checked'])} · 截止 {escape(record['expires'])}
    <strong id="status">历史记录</strong><p>{escape(record['review'])}</p>
    <script>if(Date.now() < Date.parse('{escape(record["expires"])}'))
    document.getElementById('status').textContent='有效期内';</script>"""
    temp = OUT/'review.tmp'
    temp.write_text(html, encoding='utf8')
    temp.replace(OUT/'review.html')


def main():
    data = context(json.loads((OUT/'snapshot.json').read_text(encoding='utf8')), now())
    if len(sys.argv) == 1:
        print(json.dumps(data, ensure_ascii=False))
        return
    if len(sys.argv) != 3 or sys.argv[1] != data['checked'] or not 1 <= len(sys.argv[2]) <= 500:
        raise ValueError('快照已更新或摘要无效，请重新读取')
    record = dict(checked=data['checked'], expires=data['expires'], review=sys.argv[2])
    with (OUT/'reviews.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(record, ensure_ascii=False), file=f)
    render(record)


if __name__ == '__main__':
    main()
