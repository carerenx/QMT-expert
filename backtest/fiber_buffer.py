"""Offline cash sensitivity and fixed-trade attribution. See DayT_v0666_LotBuffer.md."""
import sys
from functools import partial
import numpy as np
import pandas as pd
from backtest.fiber_carry import cost, high, OUT as PRIOR
from backtest.fiber_reserve import OUT as RESERVE
from Stragety.MiniQMT_Stragety.DayT.DayT_v0666_LotBuffer import available

OUT = cost.ROOT/'buffer'


def attribute(group, base):
    legs = pd.read_csv(RESERVE/(group+'_rounds.csv')).query('steps==3').copy()
    direct = 100*(legs.sale-legs.exit_price)-legs.sell_fee-legs.buy_fee-legs.lost_div
    np.testing.assert_allclose(direct,legs.net,atol=1e-8)
    mark = legs.reason.str.endswith('mark')
    legs['filled'] = direct.where(~mark,0.)
    legs['marked'] = direct.where(mark,0.)
    key = ['code','slip']
    accounts = pd.read_csv(RESERVE/(group+'.csv')).query('steps==3').set_index(key)
    parts = legs.groupby(key)[['filled','marked']].sum()
    data = accounts[['end','rounds']].join(parts).fillna(0.)
    assert data.rounds.sum()==len(legs)
    data['direct'] = data.filled+data.marked
    data['fixed_end_without_t'] = data.end-data.direct
    data['path_difference'] = data.fixed_end_without_t-base.end
    data['contribution'] = data.direct/base.initial
    data.to_csv(OUT/(group+'_attribution.csv'))
    print(group,data.groupby('slip')[['filled','marked','path_difference']].sum().round(2),
          data.groupby('slip').contribution.mean(),flush=True)


def study(group,samples,rates):
    base = pd.read_csv(PRIOR/(group+'.csv')).query('horizon==-1').set_index(['code','slip'])
    attribute(group,base)
    design = pd.MultiIndex.from_product([[2121.58,2141.58,2161.58],[0.]+rates],
                                        names=['cash','rate']).to_frame(index=False)
    params = pd.concat([cost.PARAMS]*len(design),ignore_index=True)
    budget = partial(available,fraction=design.rate.to_numpy())
    rows = []
    for code,b in samples:
        for slip in ([0] if group=='develop' else [0,1]):
            result = cost.run(b,params,slip=slip,cash_start=design.cash.to_numpy(),
                              strict_volume=True,budget=budget)
            result.rename(columns={'dd':'close_dd'},inplace=True)
            rows.append(pd.concat([design,result],axis=1).assign(code=code,slip=slip))
    frame = pd.concat(rows,ignore_index=True)
    normal = frame[frame.cash==2141.58]
    check = normal[normal.rate==0].set_index(['code','slip'])
    np.testing.assert_allclose(check.net.sort_index(),base.net.sort_index(),rtol=0,atol=1e-9)
    frame.to_csv(OUT/(group+'.csv'),index=False)
    ends = frame.groupby(['slip','rate','code']).end
    spread = (ends.max()-ends.min()).groupby(['slip','rate']).mean()
    summary = normal.groupby(['slip','rate'])[['net','close_dd']].mean()
    print(group,summary.assign(spread=spread),flush=True)
    if group=='develop':
        (OUT/'selected.txt').write_text(str(summary.loc[0].loc[rates].net.idxmax()))


def verify(group,samples):
    table = pd.read_csv(OUT/(group+'.csv')).query('cash==2141.58 and rate>0')
    check = table.set_index(['code','slip'])
    budget = partial(available,fraction=float((OUT/'selected.txt').read_text()))
    for code,b in samples:
        for slip in [0,1]:
            result,trades,curve = cost.run(b,cost.PARAMS,slip=slip,strict_volume=True,
                                           trace=True,budget=budget)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            assert abs(curve[-1]-check.at[(code,slip),'end'])<1e-5
            check.at[(code,slip),'minute_dd'] = result.dd.iat[0]
    assert check.minute_dd.notna().all()
    check.to_csv(OUT/(group+'_verified.csv'))
    print(group,check.groupby('slip').minute_dd.mean(),flush=True)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='develop':
        study('develop',cost.old_samples(),[.01,.03,.05])
    elif sys.argv[1]=='validate':
        locked = [float((OUT/'selected.txt').read_text())]
        study('fiber',[('601869.SH',cost.load(add_new=True))],locked)
        study('high',high.high_samples(),locked)
        study('validate',cost.new_samples(),locked)
    elif sys.argv[1]=='verify':
        verify('fiber',[('601869.SH',cost.load(add_new=True))])
        verify('high',high.high_samples())
        verify('validate',cost.new_samples())
