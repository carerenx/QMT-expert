"""Offline v0628 paired replays. See DayT_v0680_LastLot.md and DayT_v0681_Overnight.md."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys

import numpy as np
import pandas as pd

from backtest.fiber_cycle import ROOT, CODE, CASH, KEYS, strategy, load, run

OUT = ROOT/'lastlot'


def prepare(b, start):
    source = ROOT/'baseline'
    window = OUT/str(b['days'][start])
    window.mkdir(parents=True,exist_ok=True)
    days = b['days'][start:]
    assert days[-1]=='20261215' and b['div'][start]==0
    name = CODE+'_1m_full.csv'
    data = pd.read_csv(source/name,dtype={'time':str})
    data = data[data.time.str[:8].isin(days)]
    assert np.array_equal(data.time.str[:8],np.repeat(days,240))
    for field in ['close','open','volume']:
        assert np.allclose(data[field],b[field][start:].ravel())
    data.to_csv(window/name,index=False)
    for name in ['candidate_daily_raw.pkl','daily_front.pkl','candidate_factors.pkl']:
        frame = pd.read_pickle(source/name)[CODE]
        assert frame.index.min()>='20200101'
        pd.to_pickle({CODE:frame},window/name)
    (window/'candidate_details.json').write_bytes((source/'candidate_details.json').read_bytes())
    coverage = json.loads((source/'daily_coverage.json').read_text())
    coverage['valid_by_day'] = dict.fromkeys(days,1)
    (window/'daily_coverage.json').write_text(json.dumps(coverage))
    return window


def replay(job):
    window,slip,mode,strict = job
    dest = (window/'strict' if strict else window)/mode/str(slip)
    dest.mkdir(parents=True,exist_ok=True)
    cmd = [sys.executable,'-m','backtest.replay_v0628_qmt','--data',str(window),
           '--output',str(dest),'--t-only-symbol',CODE,'--initial-shares','200',
           '--initial-cash',str(CASH),'--slip-ticks',str(slip)]
    if mode!='base':
        cmd.append('--protect-last-lot')
    if mode in ('restore','dip','gate'):
        cmd.extend(['--overnight',mode])
    if strict:
        cmd.append('--strict-volume')
    with (dest/'stdout.txt').open('w') as log:
        subprocess.run(cmd,stdout=log,check=True)
    print(window.name,slip,mode,'done',flush=True)


def attribution(fills, close, dividend):
    """Excess vs holding 200 shares, marking each fill to the day's close."""
    day = fills.time.astype(str).str[:10].str.replace('-','')
    assert day.isin(close.index).all()
    quantity = fills.shares.astype(float)
    delta = quantity.groupby(day).sum().reindex(close.index,fill_value=0.)
    prior = delta.cumsum().shift(fill_value=0.)
    carry = prior*(close.diff().fillna(0.)+dividend)
    trading = quantity*(day.map(close)-fills.price.astype(float))
    return dict(to_close=trading.sum(),carry=carry.sum(),flat_days=int((delta.cumsum()==-200).sum()))


def fill_stamps(times):
    return (pd.to_datetime(times)+pd.Timedelta(minutes=1)).dt.strftime('%Y%m%d%H%M%S')


def main():
    b = load(add_new=True)
    starts = [0,len(b['days'])-242]
    assert b['days'][starts].tolist()==['20200403','20251216']
    command = sys.argv[1] if len(sys.argv)>1 else ''
    if command not in ('','report','overnight','overnight_report','strict','strict_report','gate','gate_report'):
        raise SystemExit('python -m backtest.fiber_lastlot [report|overnight|strict|gate|overnight_report|strict_report|gate_report]')
    name = command.removesuffix('_report') if command not in ('','report') else 'summary'
    strict = name in ('strict','gate')
    windows = [OUT/str(b['days'][start]) for start in starts]
    modes = {'summary':['base','core'], 'overnight':['restore','dip'],
             'strict':['base','core','restore','dip'], 'gate':['gate']}[name]
    jobs = [(w,s,p,strict) for w in windows for s in [0,1] for p in modes]
    if not command.endswith('report'):
        for start in starts:
            prepare(b,start)
        with ThreadPoolExecutor(max_workers=8 if strict else 4) as workers:
            list(workers.map(replay,jobs))
    rows = []
    versions = set()
    for window,slip,mode,_ in jobs:
        protect = mode!='base'
        dest = (window/'strict' if strict else window)/mode/str(slip)
        r = json.loads((dest/'result.json').read_text(encoding='utf8'))
        assert r.get('strict_volume',False)==strict
        if mode in ('restore','dip','gate'):
            assert r['overnight']==mode
        versions.add(r['strategy_sha256'])
        assert r['start']==window.name and r['end']=='20261215' and r['protect_last_lot']==protect
        assert r['initial_shares']==200 and r['initial_cash']==CASH and r['slip_ticks']==slip
        fills = pd.read_csv(dest/'fills.csv') if r['fills'] else pd.DataFrame(columns=['position','time','shares','price'])
        assert len(fills)==r['fills']
        assert (fills.position==200+fills.shares.cumsum()).all()
        if protect:
            assert fills.position.ge(100).all()
        start = list(b['days']).index(window.name)
        assert abs(r['initial_equity']-CASH-200*b['open'][start,0])<.01
        params = pd.DataFrame([strategy.PARAMETERS],columns=KEYS)
        cycle,_,curve = run(b,params,start=start,slip=slip,strict_volume=True,trace=True)
        assert abs(cycle.hold.iat[0]-r['hold_return'])<1e-8
        assert abs(cycle.end.iat[0]-curve[-1])<1e-5
        close = pd.Series(b['mark'][start:,-1],index=b['days'][start:])
        pnl = attribution(fills,close,b['div'][start:])
        assert abs(pnl['to_close']+pnl['carry']-r['fees']-r['incremental_vs_hold'])<.01
        volume = pd.read_csv(window/(CODE+'_1m_full.csv'),dtype={'time':str}).set_index('time').volume
        stamps = fill_stamps(fills.time)
        used = fills.shares.abs().groupby(stamps).sum()
        assert used.index.isin(volume.index).all()
        # Source is in lots. One percent of a 100-share lot is one share.
        thin = int((used>volume.loc[used.index]).sum())
        assert not strict or thin==0
        empty = fills.loc[fills.position==0,'time']
        rows.append(dict(start=window.name,slip=slip,protect=protect,mode=mode,days=r.get('recovery_days',0),initial=r['initial_equity'],
            end=r['final_equity'],net=r['return'],dd=r['max_drawdown'],fills=r['fills'],
            fees=r['fees'],thin=thin,flat=empty.iloc[0] if len(empty) else '',hold=r['hold_return'],
            hold_dd=r['hold_max_drawdown'],cycle=cycle.net.iat[0],cycle_dd=cycle.dd.iat[0],**pnl))
    assert len(versions)==1
    result = pd.DataFrame(rows)
    result.to_csv(OUT/(name+'.csv'),index=False)
    print(result.round(5).to_string(index=False))


if __name__=='__main__':
    main()
