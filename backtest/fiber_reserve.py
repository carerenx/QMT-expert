"""Offline reserve sensitivity. See DayT_v0665_Reserve.md."""
import sys
from functools import partial
import pandas as pd
from backtest.fiber_carry import Carry, OUT as PRIOR, cost, high
from Stragety.MiniQMT_Stragety.DayT.DayT_v0665_Reserve import admits

OUT = cost.ROOT/'reserve'


def study(group, samples, choices):
    prior = pd.read_csv(PRIOR/(group+'.csv'))
    base = prior[prior.horizon==1].set_index(['code','slip'])
    rows = []
    legs = []
    for code,b in samples:
        for slip in ([0] if group=='develop' else [0,1]):
            for steps in [1]+choices:
                gate = partial(admits,steps=steps) if steps>1 else None
                state = Carry(b,1,gate)
                result,trades,curve = cost.run(b,cost.PARAMS,slip=slip,strict_volume=True,
                                               trace=True,carry=state)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.end.iat[0]-curve[-1])<1e-5
                if steps==1:
                    assert abs(result.net.iat[0]-base.at[(code,slip),'net'])<1e-9
                if state.pending:
                    state.finish(b,len(b['days'])-1,239,b['mark'][-1,-1],0.,'end_mark')
                key = dict(code=code,slip=slip,steps=steps)
                short = {b['days'][i] for i in state.shortfalls}
                legs.extend(dict(**key,short=r['sold'] in short,**r) for r in state.rounds)
                rows.append(dict(**key,blocked=state.blocked,short=len(short),
                                 rounds=len(state.rounds),late=sum(r['days']>1 for r in state.rounds),
                                 marks=sum(r['reason'].endswith('mark') for r in state.rounds),
                                 **result.iloc[0].to_dict()))
    frame = pd.DataFrame(rows)
    assert len(frame)==len(base)*(1+len(choices))
    frame.to_csv(OUT/(group+'.csv'),index=False)
    pd.DataFrame(legs).to_csv(OUT/(group+'_rounds.csv'),index=False)
    summary = frame.groupby(['slip','steps']).agg(dict(net='mean',dd='mean',blocked='sum',
                                                 short='sum',rounds='sum',late='sum',marks='sum'))
    print(group,summary,flush=True)
    if group=='develop':
        (OUT/'selected.txt').write_text(str(summary.loc[0].loc[choices].net.idxmax()))


def sensitivity(steps):
    b = cost.load(add_new=True)
    rows = []
    for cash in [2121.58,2141.58,2161.58]:
        for slip in [0,1]:
            for rule in [0,steps]:
                overlay = Carry(b,1,partial(admits,steps=rule)) if rule else None
                result,trades,_ = cost.run(b,cost.PARAMS,slip=slip,strict_volume=True,
                                            cash_start=cash,trace=True,carry=overlay)
                if cash==2141.58 and rule:
                    trades.to_csv(OUT/f'fiber_slip{slip}.csv',index=False)
                rows.append(dict(cash=cash,slip=slip,steps=rule,**result.iloc[0].to_dict()))
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT/'sensitivity.csv',index=False)
    print(frame.pivot(index=['cash','slip'],columns='steps',values='net'))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='develop':
        study('develop',cost.old_samples(),[2,3])
    elif sys.argv[1]=='validate':
        steps = [int((OUT/'selected.txt').read_text())]
        study('fiber',[('601869.SH',cost.load(add_new=True))],steps)
        study('high',high.high_samples(),steps)
        study('validate',cost.new_samples(),steps)
    elif sys.argv[1]=='sensitivity':
        sensitivity(int((OUT/'selected.txt').read_text()))
