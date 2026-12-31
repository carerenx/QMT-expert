"""Only officially verified intraday suspensions; no generic gap filling.

513100 on 2026-04-09: issuer notice published by SSE, halted until 10:30.
https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-04-09/513100_20260409_GVQZ.pdf
"""
from Stragety.RedisQMT.A144.core.dual_regime_runtime import TIMES
import json
from pathlib import Path

SOURCES={('513100.SH','20260409'):
    'https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-04-09/513100_20260409_GVQZ.pdf',
    ('513100.SH','20260526'):
    'https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-05-26/513100_20260526_UFZX.pdf',
    ('513100.SH','20260601'):
    'https://www.sse.com.cn/disclosure/fund/announcement/c/new/2026-06-01/513100_20260601_P5MK.pdf'}

_registry=Path(__file__).with_name('official_halts_20251117_20261116.json')
INTERVALS=[]
if _registry.exists():
    INTERVALS=json.loads(_registry.read_text(encoding='utf-8'))['records']
    SOURCES.update({(row['code'],row['date']):row['url'] for row in INTERVALS})


def halted(code,stamp):
    intervals=[row for row in INTERVALS if row['code']==code and row['date']==stamp[:8]]
    if intervals:
        return any(row['start']<=stamp[8:]<=row['end'] for row in intervals)
    return (code,stamp[:8]) in SOURCES and '093000'<=stamp[8:]<='103000'


def regular_labels(code,day):
    return [day+t for t in TIMES if not halted(code,day+t)]
