"""Read-only local Pipe acquisition. No account/order API, no Redis fallback.

python -m Stragety.RedisQMT.SectorTrend.research.prepare_data --daily-only
python -m Stragety.RedisQMT.SectorTrend.research.prepare_data
"""
import argparse
import hashlib
import json
import sys

import pandas as pd

from .. import SectorTrend_v1_WeeklyLeadership as policy
from Stragety.RedisQMT.CrossAssetRotation.research import year_data
from Stragety.RedisQMT.ReboundReversal.core.runtime import request
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize

ROOT=year_data.ROOT
PREFLIGHT=ROOT/'output/analysis/sector_year_preflight_20261117'
DATA=ROOT/'output/analysis/sector_year_20251117_20261116'


def main(daily_only=False):
    PREFLIGHT.mkdir(parents=True,exist_ok=True)
    calendar=(year_data.PREFLIGHT/'calendar.json').read_bytes()
    (PREFLIGHT/'calendar.json').write_bytes(calendar)
    benchmark=pd.read_pickle(year_data.PREFLIGHT/'000905.SH_daily.pkl')
    benchmark.to_pickle(PREFLIGHT/'000905.SH_daily.pkl')
    expected=list(normalize(benchmark,'20261116').index)
    expected=[day for day in expected if day>='20251117']
    prior=[day for day in normalize(benchmark,'20261116').index if day<expected[0]][-200:]
    required=prior+expected
    if len(expected)!=242 or len(prior)!=200:
        raise ValueError('Reference calendar invalid')
    manifest=dict(source='Local QMT named Pipe, acquired 2026-11-17',codes=list(policy.CODES),
        start=expected[0],end=expected[-1],warmup_start=prior[0],calendar_sha256=hashlib.sha256(calendar).hexdigest(),
        complete=False,daily_verified=[])
    progress=PREFLIGHT/'manifest.json'
    sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
    if load_client_config()['redis_config']['transport']!='pipe':
        raise ValueError('Only local Pipe authorized')
    trader,data=configure(timeout_seconds=30)
    print('PING',trader.client.call('ping'),flush=True)
    for code in policy.CODES:
        path=PREFLIGHT/f'{code}_daily.pkl'
        if path.exists():
            frame=normalize(pd.read_pickle(path),expected[-1])
        else:
            raw=request(data,[code],'1d',expected[-1],-1,prior[0])
            source=raw.get(code)
            if source is None or len(source)<len(required):
                accepted=trader.client.call('download_history_data2',dict(stock_list=[code],period='1d',
                    start_time=prior[0],end_time=expected[-1]),timeout_seconds=60)
                if not accepted:
                    raise ValueError('Daily acquisition rejected: '+code)
                raw=request(data,[code],'1d',expected[-1],-1,prior[0])
                source=raw.get(code)
            frame=normalize(source,expected[-1])
        frame=frame.loc[prior[0]:expected[-1]]
        if list(frame.index)!=required or not frame.volume.gt(0).all():
            raise ValueError('Daily calendar/positive-volume gap: '+code)
        frame.to_pickle(path)
        manifest['daily_verified'].append(dict(code=code,rows=len(frame),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        progress.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
        print('DAILY',code,len(frame),flush=True)
    manifest['complete']=True
    progress.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    if not daily_only:
        year_data.main(codes=policy.CODES,preflight=PREFLIGHT,out=DATA)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--daily-only',action='store_true')
    main(parser.parse_args().daily_only)
