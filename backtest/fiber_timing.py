"""Offline add timing study. See DayT_v0667_AddTiming.md."""
import sys
import numpy as np
import pandas as pd
from backtest.fiber_carry import cost, high, OUT as PRIOR
from Stragety.MiniQMT_Stragety.DayT.DayT_v0667_AddTiming import Timing

OUT = cost.ROOT/'timing'


def study(group,samples,rules):
    dev = group=='develop'
    cash = [2141.58] if dev else [2121.58,2141.58,2161.58]
    design = pd.MultiIndex.from_product([cash,['base']+rules],names=['cash','rule']).to_frame(index=False)
    params = pd.concat([cost.PARAMS]*len(design),ignore_index=True)
    rows = []
    for code,b in samples:
        for slip in ([0] if dev else [0,1]):
            policy = Timing(b['history'],design.rule)
            result = cost.run(b,params,slip=slip,cash_start=design.cash.to_numpy(),
                              strict_volume=True,timing=policy)
            result.rename(columns={'dd':'close_dd'},inplace=True)
            rows.append(pd.concat([design,result],axis=1).assign(code=code,slip=slip,reduced=policy.reduced))
    data = pd.concat(rows,ignore_index=True)
    normal = data.query('cash==2141.58')
    base = pd.read_csv(PRIOR/(group+'.csv')).query('horizon==-1').set_index(['code','slip'])
    check = normal.query("rule=='base'").set_index(['code','slip'])
    np.testing.assert_allclose(check.net.sort_index(),base.net.sort_index(),rtol=0,atol=1e-9)
    data.to_csv(OUT/(group+'.csv'),index=False)
    summary = normal.groupby(['slip','rule'])[['net','close_dd','reduced']].mean()
    print(group,summary,flush=True)
    if dev:
        (OUT/'selected.txt').write_text(summary.loc[0].loc[rules].net.idxmax())


def verify(group,samples,rule):
    data = pd.read_csv(OUT/(group+'.csv'))
    check = data[(data.cash==2141.58)&(data.rule==rule)].set_index(['code','slip'])
    for code,b in samples:
        for slip in [0,1]:
            policy = Timing(b['history'],[rule])
            result,trades,curve = cost.run(b,cost.PARAMS,slip=slip,strict_volume=True,
                                           trace=True,timing=policy)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            assert abs(curve[-1]-check.at[(code,slip),'end'])<1e-5
            check.at[(code,slip),'minute_dd'] = result.dd.iat[0]
            if group=='fiber' or code=='600460.SH':
                trades.to_csv(OUT/f'{code}_{slip}.csv',index=False)
    assert check.minute_dd.notna().all()
    check.to_csv(OUT/(group+'_verified.csv'))
    print(group,check.groupby('slip').minute_dd.mean(),flush=True)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='develop':
        study('develop',cost.old_samples(),['wait','trend','pause'])
    elif sys.argv[1]=='validate':
        selected = (OUT/'selected.txt').read_text()
        for name,source in [('fiber',lambda: [('601869.SH',cost.load(add_new=True))]),
                            ('high',high.high_samples),('validate',cost.new_samples)]:
            study(name,source(),[selected])
            verify(name,source(),selected)
