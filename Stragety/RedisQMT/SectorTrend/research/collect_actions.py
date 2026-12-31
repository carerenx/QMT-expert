"""Reconcile native QMT factors against downloaded issuer SSE notices. Read-only.

python -m Stragety.RedisQMT.SectorTrend.research.collect_actions
"""
import hashlib
import json
import sys

from .. import SectorTrend_v1_WeeklyLeadership as policy
from .prepare_data import DATA,ROOT


def main():
    folder=DATA/'corporate_sources'
    facts=[('510300.SH','20250617','20250618','20250627',.088,1.,'510300_20250611_ZAU4.pdf'),
           ('510300.SH','20260116','20260119','20260127',.123,1.,'510300_20260112_VTCZ.pdf'),
           ('510500.SH','20250115','20250116','20250121',.091,1.,'510500_20250109_GIJW.pdf'),
           ('510500.SH','20260115','20260116','20260121',.062,1.,'510500_20260109_5K7U.pdf'),
           ('510500.SH','20260714','20260715','20260720',.149,1.,'510500_20260708_0561.pdf'),
           ('512480.SH','20260702','20260703','20260703',0.,2.,'512480_20260629_CA4B.pdf')]
    sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
    if load_client_config()['redis_config']['transport']!='pipe':
        raise ValueError('Only local Pipe authorized')
    _,data=configure(timeout_seconds=30)
    observed={}
    sources={}
    for code in policy.CODES:
        factors=data.get_divid_factors(code)
        sources[code]=json.loads(factors.to_json(orient='index'))
        for date,row in factors.iterrows():
            date=str(date)[:8]
            if '20250116'<=date<='20261116':
                if any(float(row[name])!=0 for name in ('allotNum','allotPrice','gugai')):
                    raise ValueError('Unsupported corporate action')
                observed[code,date]=(float(row.interest),1+float(row.stockBonus)+float(row.stockGift))
    expected={(code,ex):(cash,ratio) for code,record,ex,pay,cash,ratio,file in facts}
    if observed!=expected:
        raise ValueError('Unreconciled action factors: '+str(observed))
    events=[]
    for code,record,ex,pay,cash,ratio,file in facts:
        publish=file.split('_')[1]
        url='https://www.sse.com.cn/disclosure/fund/announcement/c/new/'+publish[:4]+'-'+publish[4:6]+'-'+publish[6:8]+'/'+file
        path=folder/file
        if not path.exists():
            from Stragety.RedisQMT.CrossAssetRotation.research.official_halts import fetch
            path.write_bytes(fetch(url))
        raw=path.read_bytes()
        events.append(dict(code=code,record_date=record,ex_date=ex,pay_date=pay,cash_per_share=cash,ratio=ratio,
            url=url,sha256=hashlib.sha256(raw).hexdigest(),announcement_date=publish))
    output=dict(source='Local native QMT all-history factors reconciled to official issuer SSE notices',
        acquisition_date='20261117',start='20250116',end='20261116',codes=list(policy.CODES),events=events,
        limitation='No native event for other codes in this range; empty histories are not an independent issuer-wide absence proof')
    (folder/'qmt_factors_records.json').write_text(json.dumps(sources,indent=2),encoding='utf-8')
    (DATA/'corporate_actions.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    print('RECONCILED',len(events),'events',flush=True)


if __name__=='__main__':
    main()
