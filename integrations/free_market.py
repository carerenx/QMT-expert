"""Public market data only. No account identifiers, positions or trading calls."""
from datetime import datetime, timedelta
from io import BytesIO
import math
import random
import re
import time
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

CN = ZoneInfo('Asia/Shanghai')
CODES = ('601869.SH', '562590.SH')
INDEXES = {'000300': 300, '000905': 500, '000016': 50}
TENCENT = 'https://qt.gtimg.cn/q=sh601869,sh562590'
CNINFO = 'https://www.cninfo.com.cn/new/hisAnnouncement/query'
SINA = 'https://quotes.sina.cn/cn/api/openapi.php/CompanyFinanceService.getFinanceReport2022'
NEWS = 'https://vip.stock.finance.sina.com.cn/corp/go.php/vCB_AllNewsStock/symbol/sh601869.phtml'
FUND = 'https://api.fund.eastmoney.com/f10/JJGG'
BOARD = 'https://push2.eastmoney.com/api/qt/slist/get'
FLOW = 'https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get'
KLINE = 'https://push2his.eastmoney.com/api/qt/stock/kline/get'
WEIGHT = 'https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/closeweight/'
SESSION = requests.Session()
SESSION.mount('https://', HTTPAdapter(max_retries=Retry(
    total=1, backoff_factor=.6, status_forcelist=(429, 500, 502, 503, 504),
    allowed_methods=('GET',), respect_retry_after_header=False)))


def now():
    return datetime.now(CN)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fetch(url, params=None, referer=None, post=False):
    headers = {'User-Agent': 'Mozilla/5.0', 'Referer': referer or url.split('/', 3)[0]+'//'+url.split('/')[2]+'/'}
    if post:
        response = SESSION.post(url, data=params, headers=headers, timeout=(4, 8))
    else:
        if '.eastmoney.com/' in url:
            time.sleep(.8 + random.random()*.3)
        response = SESSION.get(url, params=params, headers=headers, timeout=(4, 8))
    response.raise_for_status()
    return response


def quotes():
    result = {}
    for line in fetch(TENCENT).content.decode('gb18030').splitlines():
        fields = line.split('~')
        code = fields[2] + '.SH'
        require(line.startswith('v_sh'+fields[2]+'=') and code in CODES and code not in result, '腾讯代码不符')
        result[code] = dict(price=float(fields[3]), previous=float(fields[4]), stamp=fields[30])
    return result


def daily(code):
    key = 'sh'+code[:6]
    url = 'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get'
    data = fetch(url, {'param': key+',day,,,10,'}).json()['data'][key]['day']
    rows = {}
    for row in data:
        date = row[0].replace('-', '')
        prices = list(map(float, row[1:5]))
        require('20200101' <= date <= now().strftime('%Y%m%d') and date not in rows, '日线日期异常')
        require(all(math.isfinite(x) and 0 < prices[3] <= x <= prices[2] for x in prices), '日线价格异常')
        rows[date] = dict(zip(('open', 'close', 'high', 'low'), prices), volume=float(row[5]))
    require(len(rows) >= 2 and list(rows)==sorted(rows), '日线不足或乱序')
    return rows


def minutes(code):
    key = 'sh'+code[:6]
    data = fetch('https://ifzq.gtimg.cn/appstock/app/minute/query', {'code': key}).json()['data'][key]['data']
    require(data['date'] == now().strftime('%Y%m%d'), '分时日期不符')
    points = {}
    volume = 0
    for row in data['data']:
        stamp, price, cumulative, amount = row.split()[:4]
        minute = datetime.strptime(stamp, '%H%M').strftime('%H%M')
        require(('0930' <= minute <= '1130' or '1300' <= minute <= '1500')
                and (not points or minute > next(reversed(points))), '分时时间异常')
        require(float(cumulative) >= volume and 0 < float(price) < math.inf, '分时价格或累计量异常')
        volume = float(cumulative)
        points[minute] = dict(price=float(price), cumulative_volume=volume, cumulative_amount=float(amount))
    require(points, '分时为空')
    return points


def candles(code):
    day = now().strftime('%Y%m%d')
    params = dict(secid='1.'+code[:6], klt=1, fqt=0, lmt=240, end=day,
                  fields1='f1,f2,f3,f4,f5,f6', fields2='f51,f52,f53,f54,f55,f56,f57')
    data = fetch(KLINE,params,'https://quote.eastmoney.com/').json()['data']
    require(data['code']==code[:6] and data['market']==1, '分钟线证券不符')
    rows = {}
    for line in data['klines']:
        stamp, *fields = line.split(',')
        t = datetime.strptime(stamp,'%Y-%m-%d %H:%M')
        if t.strftime('%Y%m%d') != day:
            continue
        key = t.strftime('%H%M')
        require(not rows or key>next(reversed(rows)), '分钟线顺序异常')
        op, close, high, low, lots, amount = map(float, fields)
        require(0<low<=min(op,close)<=max(op,close)<=high and lots>=0 and amount>=0, '分钟线数据异常')
        rows[key] = dict(open=op,close=close,high=high,low=low,volume_lots=lots,amount_cny=amount)
    return rows


def financials():
    tables = {}
    for kind, names in [('fzb', ['资产总计','负债合计','所有者权益(或股东权益)合计']),
                        ('lrb', ['营业收入','归属于母公司所有者的净利润']),
                        ('llb', ['经营活动产生的现金流量净额'])]:
        data = fetch(SINA, dict(paperCode='sh601869',source=kind,type=0,page=1,num=4)).json()
        tables[kind] = {}
        for date, report in data['result']['data']['report_list'].items():
            fields = {x['item_title']:x['item_value'] for x in report['data']}
            publication = str(report['publish_date']).replace('-','')
            require('20200101' <= date <= publication <= now().strftime('%Y%m%d'), '财报日期异常')
            require(report['rCurrency']=='CNY' and '合并' in report['rType'], '财报口径异常')
            values = {name:float(fields[name]) for name in names}
            require(all(math.isfinite(x) for x in values.values()), '财务字段无效')
            if kind == 'fzb':
                require(values[names[0]]>0 and abs(values[names[0]]-sum(values[k] for k in names[1:]))<=1,
                        '资产负债表未配平')
            tables[kind][date] = dict(published=publication, values_cny=values)
        time.sleep(.35)
    periods = set.intersection(*(set(x) for x in tables.values()))
    require(periods and all(set(x)==periods for x in tables.values()), '三张财报期间不一致')
    return {date:{k:t[date] for k,t in tables.items()} for date in sorted(periods, reverse=True)}


def notices():
    stocks = fetch('https://www.cninfo.com.cn/new/data/szse_stock.json').json()['stockList']
    org = next(x['orgId'] for x in stocks if x['code']=='601869' and x['zwjc']=='长飞光纤')
    day = now().date()
    params = dict(pageNum=1,pageSize=10,column='sse',tabName='fulltext',stock='601869,'+org,
                  seDate=f'{day-timedelta(days=120)}~{day}',isHLtitle='false')
    rows = fetch(CNINFO,params,post=True).json()['announcements']
    result = []
    for x in rows or []:
        require(x['secCode']=='601869' and x['orgId']==org, '巨潮公告标的不匹配')
        date = datetime.fromtimestamp(x['announcementTime']/1000,CN).date()
        require(day-timedelta(days=120)<=date<=day, '公告日期超出范围')
        result.append(dict(date=str(date),title=x['announcementTitle'],
                           url='https://static.cninfo.com.cn/'+x['adjunctUrl']))
    return result


def fund_notices():
    referer = 'https://fundf10.eastmoney.com/jjgg_562590.html'
    rows = fetch(FUND,dict(fundcode='562590',pageIndex=1,pageSize=10,type=0),referer).json()['Data']
    result = []
    for x in rows:
        require(x['FUNDCODE']=='562590' and x['PUBLISHDATEDesc']<=str(now().date()), '基金公告代码或日期异常')
        result.append(dict(date=x['PUBLISHDATEDesc'],title=x['TITLE'],id=x['ID'],url=referer))
    return result


def news():
    page = BeautifulSoup(fetch(NEWS).content.decode('gb18030','replace'),'html.parser')
    require('601869' in page.title.get_text(), '新闻标的不符')
    rows = []
    for a in page.select('a[href*="/doc-"]'):
        url = a['href']
        match = re.search(r'\d{4}-\d\d-\d\d \d\d:\d\d',' '.join(str(a.previous_sibling).split()))
        if not match or not url.startswith('https://finance.sina.com.cn/'):
            continue
        stamp = datetime.fromisoformat(match[0]).replace(tzinfo=CN)
        if now()-timedelta(days=7) <= stamp <= now():
            rows.append(dict(date=match[0],title=a.get_text(strip=True),url=url))
    return rows[:10]


def boards():
    payload = fetch(BOARD,dict(fltt=2,invt=2,secid='1.601869',spt=3,pi=0,pz=200,po=1,
                               fields='f12,f14,f3,f128'),'https://quote.eastmoney.com/').json()['data']
    items = payload['diff']
    rows = list(items.values()) if isinstance(items,dict) else items
    require(len(rows)==payload['total'] and all(x['f12'].startswith('BK') and x['f14'] for x in rows),
            '板块数据不完整')
    return [dict(code=x['f12'],name=x['f14']) for x in rows]


def flow(code):
    payload = fetch(FLOW,dict(secid='1.'+code[:6],klt=101,lmt=5,fields1='f1,f2,f3,f7',
                    fields2=','.join('f'+str(i) for i in range(51,64))),'https://quote.eastmoney.com/').json()['data']
    require(payload['code']==code[:6] and payload['market']==1, '资金流标的不匹配')
    rows = {}
    for line in payload['klines']:
        date, total, small, medium, large, huge, *_ = line.split(',')
        require(str(now().date()-timedelta(days=30))<=date<=str(now().date()) and date not in rows, '资金流日期异常')
        require(abs(float(total)-float(large)-float(huge))<5, '资金流分项不符')
        rows[date] = float(total)
    return rows


def weights(code):
    frame = pd.read_excel(BytesIO(fetch(WEIGHT+code+'closeweight.xls').content))
    require(frame.shape==(INDEXES[code],10), '权重文件行列数不符')
    require(set(frame.iloc[:,1].astype(int))=={int(code)} and frame.iloc[:,0].nunique()==1, '权重标的或日期异常')
    date = datetime.strptime(str(frame.iloc[0,0]),'%Y%m%d').date()
    require(0<=(now().date()-date).days<=62,'权重日期过期')
    rows = {str(int(row[4])).zfill(6):float(row[9]) for row in frame.itertuples(index=False,name=None)}
    require(len(rows)==len(frame) and min(rows.values())>0 and abs(sum(rows.values())-100)<.5, '权重不完整')
    return dict(date=str(date),weights_pct=rows)
