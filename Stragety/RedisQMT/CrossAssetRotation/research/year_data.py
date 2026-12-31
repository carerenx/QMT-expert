"""Acquire and verify 2025-11-17--2026-11-16 ETF minutes, no trade calls.

python -m Stragety.RedisQMT.CrossAssetRotation.research.year_data
At most one supplementation per month/code group; no fallback data source.
"""
import hashlib
import json
from pathlib import Path
import sys

import pandas as pd

from .. import ETFTactical_v2_MacroRepair as policy
from Stragety.RedisQMT.ReboundReversal.core.runtime import request
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize,TIMES
from ..core.halts import regular_labels,SOURCES,halted

ROOT=Path(__file__).resolve().parents[4]
PREFLIGHT=ROOT/'output/analysis/etf_year_preflight_20261117'
OUT=ROOT/'output/analysis/etf_year_20251117_20261116'


def main(codes=None,preflight=None,out=None):
    codes=policy.CODES if codes is None else codes
    preflight=PREFLIGHT if preflight is None else preflight
    out=OUT if out is None else out
    out.mkdir(parents=True,exist_ok=True)
    (out/'minutes').mkdir(exist_ok=True)
    calendar=json.loads((preflight/'calendar.json').read_text())
    dates=sorted({str(v) if len(str(v))==8 and str(v).isdigit()
        else pd.Timestamp(v,unit='ms',tz='UTC').tz_convert('Asia/Shanghai').strftime('%Y%m%d') for v in calendar})
    sessions=[d for d in dates if '20251117'<=d<='20261116']
    warm=[d for d in dates if d<sessions[0]][-200:]
    if len(warm)!=200:
        raise ValueError('Missing 200-session warmup')
    daily={}
    daily_hashes={}
    for code in tuple(codes)+('000905.SH',):
        path=preflight/f'{code}_daily.pkl'
        frame=normalize(pd.read_pickle(path),sessions[-1])
        expected=warm+sessions
        if list(frame.loc[warm[0]:].index)!=expected or not frame.loc[expected,'volume'].gt(0).all():
            raise ValueError('Daily/calendar or positive-volume gap: '+code)
        daily[code]=frame
        daily_hashes[code]=hashlib.sha256(path.read_bytes()).hexdigest()
    manifest=dict(source='Local Big QMT named Pipe, acquired 2026-11-17',start=sessions[0],end=sessions[-1],
        sessions=sessions,warmup_start=warm[0],warmup_count=200,codes=list(codes),
        daily_hashes=daily_hashes,complete=False,verified=[])
    progress=out/'manifest.json'
    previous=json.loads(progress.read_text()) if progress.exists() else {}
    verified={item['code']+'_'+item['date']:item for item in previous.get('verified',[])
              if item['rows']==len(regular_labels(item['code'],item['date']))}
    sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
    assert load_client_config()['redis_config']['transport']=='pipe'
    trader,data=configure(timeout_seconds=30)
    print('PING',trader.client.call('ping'),flush=True)
    months={}
    for day in sessions:
        months.setdefault(day[:6],[]).append(day)
    for month,days in months.items():
        pending_codes=[code for code in codes if not all(code+'_'+d in verified for d in days)]
        for offset in range(0,len(pending_codes),3):
            batch=pending_codes[offset:offset+3]
            first=days[0]+'093000'
            end=days[-1]+'150000'
            raw=request(data,batch,'1m',end,-1,first)
            missing=[]
            for code in batch:
                frame=raw.get(code)
                # Partial sessions need a halt/source diagnosis, not repeated
                # month downloads. Supplement only completely absent sessions.
                if frame is None or any(frame.loc[frame.index.astype(str).str.startswith(day)].empty for day in days):
                    missing.append(code)
            if missing:
                accepted=trader.client.call('download_history_data2',dict(stock_list=missing,period='1m',
                    start_time=days[0],end_time=days[-1]),timeout_seconds=60)
                if not accepted:
                    raise ValueError('Month supplementation rejected: '+month+str(missing))
                raw.update(request(data,missing,'1m',end,-1,first))
            for code in batch:
                source=raw.get(code)
                if source is None:
                    raise ValueError('Missing month: '+code)
                source=source.copy()
                source.index=source.index.astype(str).str[:14]
                mask=source.index.map(lambda stamp:halted(code,stamp))
                if not source.loc[mask,['volume','amount']].eq(0).all().all():
                    raise ValueError('Trade records conflict with official halt: '+code)
                full=normalize(source.loc[~mask],end,daily=False)
                for day in days:
                    frame=full.loc[full.index.str.startswith(day)]
                    regular=frame.loc[frame.index>day+'093000']
                    if list(regular.index)!=regular_labels(code,day):
                        raise ValueError('Incomplete month minute history: '+code+':'+day)
                    row=daily[code].loc[day]
                    close_difference=abs(float(frame.close.iloc[-1])-float(row.close))
                    # A suspended afternoon may have an official closing mark
                    # one ETF tick away from the last actual morning trade.
                    mark_only=halted(code,day+'150000') and close_difference<=.0010001
                    if (abs(float(frame.volume.sum())-float(row.volume))>1
                            or (close_difference>1e-5 and not mark_only)
                            or abs(float(frame.high.max())-float(row.high))>1e-5
                            or abs(float(frame.low.min())-float(row.low))>1e-5
                            or abs(float(frame.amount.sum())-float(row.amount))>max(1.,float(row.amount)*.001)):
                        raise ValueError('Minute/daily aggregate conflict: '+code+':'+day)
                    path=out/'minutes'/f'{code}_{day}.pkl'
                    regular.to_pickle(path)
                    verified[code+'_'+day]=dict(code=code,date=day,rows=len(regular),
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),auction_rows=len(frame)-len(regular),
                        halt_source=SOURCES.get((code,day)),closing_mark_only=bool(mark_only and close_difference>1e-5),
                        last_actual_close=float(frame.close.iloc[-1]),daily_close=float(row.close))
            manifest['verified']=list(verified.values())
            progress.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
            print('VERIFIED',month,'total',len(verified),'/',len(sessions)*len(codes),flush=True)
    manifest['verified']=list(verified.values())
    manifest['complete']=len(verified)==len(sessions)*len(codes)
    progress.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('COMPLETE',manifest['complete'],'code-days',len(verified),flush=True)


if __name__=='__main__':
    main()
