"""Offline add execution study. See DayT_v0668_AddMinute.md."""
import sys
import pandas as pd
from backtest.fiber_carry import cost, high, OUT as PRIOR
from Stragety.MiniQMT_Stragety.DayT.DayT_v0668_AddMinute import signal

OUT = cost.ROOT/'minute_add'


def replay(b, slip, rule):
    offsets = {}

    def choose(b,i):
        minute = signal(b,i,'weighted' if rule=='cap' else rule)
        offsets[b['days'][i]] = minute
        return minute

    result,trades,curve = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,slip=slip,
                                   add_minute=choose if rule!='base' else None,cap_add=rule=='cap')
    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
    assert abs(curve[-1]-result.end.iat[0])<1e-5
    adds = {r.day:r for r in trades.itertuples() if r.shares>r.quantity>0}
    return result.iloc[0].to_dict(),adds,offsets


def study(group,samples,rules):
    base = pd.read_csv(PRIOR/(group+'.csv')).query('horizon==-1').set_index(['code','slip'])
    rows = []
    legs = []
    for code,b in samples:
        for slip in ([0] if group=='develop' else [0,1]):
            if rules==['cap']:
                result,adds,offsets = replay(b,slip,'cap')
                rows.append(dict(code=code,slip=slip,rule='cap',**result))
                for day,minute in offsets.items():
                    trade = adds.get(day)
                    legs.append(dict(code=code,slip=slip,day=day,minute=minute,
                                     qty=trade.quantity if trade else 0,price=trade.price if trade else None))
                continue
            for rule in ['base']+rules:
                result,adds,offsets = replay(b,slip,rule)
                key = dict(code=code,slip=slip,rule=rule)
                rows.append(dict(**key,**result))
                if rule=='base':
                    assert abs(result['net']-base.at[(code,slip),'net'])<1e-9
                    original = adds
                    continue
                for day in sorted(original.keys()|offsets.keys()):
                    old = original.get(day)
                    new = adds.get(day)
                    legs.append(dict(**key,day=day,minute=offsets.get(day),
                                     old_qty=old.quantity if old else 0,new_qty=new.quantity if new else 0,
                                     old_price=old.price if old else None,new_price=new.price if new else None,
                                     saving_bp=1e4*(1-new.price/old.price) if old and new else None))
    data = pd.DataFrame(rows)
    if rules==['cap']:
        assert len(data)==len(base)
        data.to_csv(OUT/(group+'_cap.csv'),index=False)
        pd.DataFrame(legs).to_csv(OUT/(group+'_cap_legs.csv'),index=False)
        print(group,data.groupby('slip')[['net','dd']].mean(),flush=True)
        return
    assert len(data)==len(base)*(1+len(rules))
    data.to_csv(OUT/(group+'.csv'),index=False)
    pd.DataFrame(legs).to_csv(OUT/(group+'_legs.csv'),index=False)
    summary = data.groupby(['slip','rule'])[['net','dd']].mean()
    print(group,summary,flush=True)
    if group=='develop':
        (OUT/'selected.txt').write_text(summary.loc[0].loc[rules].net.idxmax())


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='develop':
        study('develop',cost.old_samples(),['dip','weighted','bounce'])
    elif sys.argv[1] in ('validate','cap'):
        locked = ['cap'] if sys.argv[1]=='cap' else [(OUT/'selected.txt').read_text()]
        if locked==['cap']:
            study('develop',cost.old_samples(),locked)
        study('fiber',[('601869.SH',cost.load(add_new=True))],locked)
        study('high',high.high_samples(),locked)
        study('validate',cost.new_samples(),locked)
