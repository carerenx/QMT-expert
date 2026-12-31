"""Inventory partial ETF sessions, read-only; does not certify them or download.

python -m Stragety.RedisQMT.CrossAssetRotation.research.halt_inventory
"""
import json
import sys

from .year_data import ROOT,OUT
from .. import ETFTactical_v2_MacroRepair as policy
from ..core.halts import regular_labels
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize


def main():
    manifest=json.loads((OUT/'manifest.json').read_text())
    months={}
    for day in manifest['sessions']:
        months.setdefault(day[:6],[]).append(day)
    folder=OUT/'raw_months'
    folder.mkdir(exist_ok=True)
    sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
    from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
    assert load_client_config()['redis_config']['transport']=='pipe'
    _,data=configure()
    gaps=[]
    for month,days in months.items():
        for start in range(0,len(policy.CODES),3):
            codes=policy.CODES[start:start+3]
            raw=data.get_market_data_ex(['open','high','low','close','volume','amount'],list(codes),period='1m',
                start_time=days[0]+'093000',end_time=days[-1]+'150000',count=-1,
                dividend_type='none',fill_data=False,use_formula=False,heal=False,subscribe=False)
            for code in codes:
                frame=raw.get(code)
                if frame is None:
                    raise ValueError('Read returned no code: '+code+':'+month)
                frame=normalize(frame,days[-1]+'150000',daily=False)
                frame.to_pickle(folder/f'{code}_{month}.pkl')
                for day in days:
                    current=frame.loc[frame.index.astype(str).str.startswith(day)]
                    actual=set(current.index.astype(str))
                    missing=[label for label in regular_labels(code,day) if label not in actual]
                    if missing:
                        gaps.append(dict(code=code,date=day,rows=len(current),missing=missing))
        (OUT/'unresolved_gaps.json').write_text(json.dumps(gaps,indent=2),encoding='utf-8')
        print('INVENTORY',month,'unresolved',len(gaps),flush=True)
    print('UNRESOLVED',[(row['code'],row['date'],len(row['missing'])) for row in gaps],flush=True)


if __name__=='__main__':
    main()
