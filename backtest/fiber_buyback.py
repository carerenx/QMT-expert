"""Offline research. See DayT_v0660_Buyback.md."""
import sys
import pandas as pd

from backtest import fiber_cost as cost
from backtest import fiber_regime as recent
from Stragety.MiniQMT_Stragety.DayT import DayT_v0660_Buyback as model

OUT = cost.ROOT/'buyback'


def sample():
    pool = pd.read_csv(recent.source.OUT/'pool.csv')
    used = {'601869.SH'}
    for folder in recent.OLD+[recent.OUT]:
        used.update(pd.read_csv(folder/'sample.csv').code)
    return pool[~pool.code.isin(used)].nlargest(32,'price')


def high_samples():
    dates = pd.Index(pd.read_csv(OUT/'dates.csv',header=None,dtype=str)[0])
    assert dates.is_unique and dates.is_monotonic_increasing and dates[-1]==recent.source.END
    assert (dates>='20250101').sum()==473
    assert sample().code.tolist()==pd.read_csv(OUT/'sample.csv').code.tolist()
    excluded = []
    for code in sample().code:
        name, raw, factors, minute = pd.read_pickle(OUT/(code+'.pkl'))
        try:
            bars = recent.source.prepare(code,raw,factors,minute,dates,recent.staged.CUT)[0]
        except (ValueError,FileNotFoundError) as e:
            excluded.append(dict(code=code,name=name,reason=str(e)))
            continue
        yield code,bars
    pd.DataFrame(excluded).to_csv(OUT/'excluded.csv',index=False,encoding='utf-8-sig')


def matched():
    from Stragety.MiniQMT_Stragety.core.intraday_cost import session
    orders = pd.read_csv(OUT/'validate_orders.csv',dtype={'day':str,'time':str})
    orders = orders.query("slip==0 and code!='601869.SH'")
    rows = []
    for code,b in cost.new_samples():
        for day, trades in orders[orders.code==code].groupby('day'):
            first = trades.iloc[0]
            if first.qty>0:
                continue
            i = list(b['days']).index(day)
            # The original entry already passed the cash reserve. Compare exits only.
            base = session(b,i,1e9,0,200,.04,200)
            assert base[0][2]==first.price and cost.history.TIMES[base[0][0]]==first.time
            pnl = sum(q*(b['mark'][i,-1]-p)-fee for _,q,p,fee in base)
            rows.append(dict(code=code,day=day,closed=len(base)==2,base=pnl,
                             actual=trades.mark_pnl.sum(),delta=trades.mark_pnl.sum()-pnl))
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT/'matched.csv',index=False)
    print(frame.groupby('closed').delta.agg(['count','sum']))
    print(frame.groupby(frame.delta.round(4).apply(lambda x: (x>0)-(x<0))).delta.agg(['count','sum']))


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode=='collect':
        recent.guard.collect(OUT,sample)
    elif mode=='matched':
        matched()
    elif mode=='fiber':
        cost.fiber_check(OUT,model)
    elif mode in ('develop','validate','high'):
        cost.study(mode=='develop',OUT,model,high_samples() if mode=='high' else None)
