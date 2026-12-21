"""Offline comparison. See DayT_v0664_Carry.md."""
import sys
import pandas as pd
from backtest import fiber_cost as cost
from backtest import fiber_buyback as high
from Stragety.MiniQMT_Stragety.DayT.DayT_v0664_Carry import Carry

OUT = cost.ROOT/'carry'


def study(group,samples,horizons):
    rows = []
    legs = []
    for code,b in samples:
        for slip in ([0] if group=='develop' else [0,1]):
            for h in [-1,0]+horizons:
                overlay = Carry(b,h) if h>=0 else None
                result,trades,curve = cost.run(b,cost.PARAMS,slip=slip,strict_volume=True,
                                              trace=True,carry=overlay)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.end.iat[0]-curve[-1])<1e-5
                key = dict(code=code,slip=slip,horizon=h)
                rows.append(dict(**key,initial=curve[0],**result.iloc[0].to_dict()))
                if overlay:
                    if overlay.pending:
                        overlay.finish(b,len(b['days'])-1,239,b['mark'][-1,-1],0.,'end_mark')
                    legs.extend(dict(**key,**r) for r in overlay.rounds)
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT/(group+'.csv'),index=False)
    pd.DataFrame(legs).to_csv(OUT/(group+'_rounds.csv'),index=False)
    summary = frame.groupby(['slip','horizon'])[['net','dd','fills','fees']].mean()
    print(group,summary.round(6),flush=True)
    if group=='develop':
        choice = summary.loc[0].loc[horizons].net.idxmax()
        (OUT/'selected.txt').write_text(str(choice))


def attribution():
    choice = int((OUT/'selected.txt').read_text())
    samples = {'develop':cost.old_samples(), 'validate':cost.new_samples(),
               'high':high.high_samples(), 'fiber':[('601869.SH',cost.load(add_new=True))]}
    records = []
    for group, stocks in samples.items():
        data = pd.read_csv(OUT/(group+'_rounds.csv'),dtype={'sold':str,'end':str})
        data = data[(data.slip==0)&(data.horizon==choice)]
        for code,b in stocks:
            dates = pd.Index(b['days'])
            for r in data[data.code==code].itertuples():
                start = dates.get_loc(r.sold)
                end = dates.get_loc(r.end)
                assert end-start==r.days
                gap = 100*(b['mark'][start:end,-1]-b['open'][start+1:end+1,0]).sum()-r.lost_div
                status = 'mark' if r.reason.endswith('mark') else 'filled'
                records.append(dict(group=group,code=code,sold=r.sold,end=r.end,days=r.days,
                                    status=status,reason=r.reason,net=r.net,gap=gap,intraday=r.net-gap))
    frame = pd.DataFrame(records)
    frame.to_csv(OUT/'attribution.csv',index=False)
    print(frame.groupby(['group','status'])[['net','gap','intraday']].sum().round(2))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1]=='develop':
        study('develop',cost.old_samples(),[1,3,5])
    elif sys.argv[1]=='attribution':
        attribution()
    elif sys.argv[1]=='validate':
        frozen = [int((OUT/'selected.txt').read_text())]
        study('fiber',[('601869.SH',cost.load(add_new=True))],frozen)
        study('high',high.high_samples(),frozen)
        study('validate',cost.new_samples(),frozen)
