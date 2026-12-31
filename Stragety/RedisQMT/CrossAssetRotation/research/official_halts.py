"""Read official SSE ETF halt PDFs; never infer halts from missing quotes."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request,urlopen

from pypdf import PdfReader

from .year_data import OUT


def fetch(url):
    return urlopen(Request(url,headers={'Referer':'https://www.sse.com.cn/','User-Agent':'Mozilla/5.0'}),timeout=30).read()


def parse_notice(raw,code,url):
    text=re.sub(r'\s+','',''.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(raw)).pages))
    pattern=r'本基金将于(\d{4})年(\d{1,2})月(\d{1,2})日(.*?)(?:。|特此)'
    matches=list(re.finditer(pattern,text))
    result=[]
    for match in matches:
        date=match[1]+match[2].zfill(2)+match[3].zfill(2)
        clause=match[4]
        if re.search(r'开市起至当日10[:：]30停牌',clause):
            start,end='093000','103000'
        elif '下午开市起停牌至当日收市' in clause:
            start,end='130000','150000'
        else:
            continue
        result.append(dict(code=code,date=date,start=start,end=end,url=url,
            sha256=hashlib.sha256(raw).hexdigest()))
    return result


def main():
    folder=OUT/'official_halt_sources'
    folder.mkdir(parents=True,exist_ok=True)
    notices=[]
    for code in ('513100','513500','518880'):
        params={'isPagination':'true','sqlId':'COMMON_PL_JJXX_JJGG_NEW_L','type':'inParams',
            'pageHelp.pageSize':100,'pageHelp.pageNo':1,'SECURITY_CODE':code,'TITLE':'停',
            'START_DATE':'2025-11-17','END_DATE':'2026-11-16','DATE_DESC':1}
        page=1
        records=[]
        while True:
            params['pageHelp.pageNo']=page
            raw=fetch('https://query.sse.com.cn/commonQuery.do?'+urlencode(params))
            (folder/f'{code}_stop_page{page}.json').write_bytes(raw)
            data=json.loads(raw)
            records.extend(data['result'])
            if len(records)>=int(data['pageHelp']['total']):
                break
            if not data['result']:
                raise ValueError('Incomplete SSE pagination')
            page+=1
        for item in records:
            notices.append((code+'.SH','https://www.sse.com.cn'+item['URL']))
    def process(item):
        code,url=item
        path=folder/Path(url).name
        raw=path.read_bytes() if path.exists() else fetch(url)
        path.write_bytes(raw)
        return code,url,parse_notice(raw,code,url)
    evidence=[]
    unparsed=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for code,url,rows in pool.map(process,notices):
            if not rows:
                unparsed.append(dict(code=code,url=url))
            evidence.extend(row for row in rows if '20251117'<=row['date']<='20261116')
    result=dict(source='Official SSE announcement query and issuer PDFs',records=evidence,unparsed=unparsed)
    path=Path(__file__).resolve().parents[1]/'core/official_halts_20251117_20261116.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('OFFICIAL_HALTS',len(evidence),'UNPARSED',len(unparsed),flush=True)


if __name__=='__main__':
    main()
