# 离线确认检查 python Stragety/Impulse/Impulse_v176_anchors.py。无实盘入口，见V176.md。
# 10点510300十日跌超4%优先选20日高波动五股持12日，三日涨超2.5%选滞后动量五股持3日，到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。急跌先半预算，四套首日状态相同，
# 两起点至第三日收盘的调整涨幅都转正才通过第四日追加确认。仅核验历史样本，不模拟申报。
import pandas as pd
from dual_anchor_core import check_pair,SOURCES
from main_data import ROOT
from observation_core import VERSION
from omission_core import load

OUT = ROOT/"v176"


def evidence(m,dates,day,delta):
    i = dates.index(day)
    stamp = day+"T10:00:00+08:00"
    prior_amount = m.amount.to_numpy()[i-20:i]
    prior = dict(dates=dates[i-20:i],codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                 turnover=prior_amount,upper=prior_amount)
    # Evaluation starts when the prior commitment has expired.
    state = dict(date=dates[i-1],version=VERSION,codes=m.codes,mode="cash",targets=[],remaining=0)
    data = dict(sessions=dates[i-20:i+1],codes=m.codes,prior=prior,state=state)
    quotes = {}
    closes = {}
    for key in SOURCES:
        px = m.bars[i,30,:,3].astype(float,copy=True)
        if key=="five" and delta:
            px[0] = round(px[0]+delta*.001,3)
        quotes[key] = dict(complete=True,codes=m.codes,time=stamp,bar_times=[stamp]*len(m.codes),
                           close=px,volume=m.bars[i,30,:,4],reference=m.reference[i])
        closes[key] = [dict(day=dates[j],code="510300",minute=240,close=float(m.close[j,0]),
                            reference=float(m.reference[j,0])) for j in range(i,i+3)]
    return dict(data=data,quotes=quotes,closes=closes,calendar=dates,through=dates[i+2])


def main():
    inputs = load("original",OUT)
    m = inputs.market
    dates = m.days.strftime("%Y-%m-%d").tolist()
    earlier = pd.read_csv(ROOT/"v157/original_decisions.csv",index_col="day")
    reference = pd.read_csv(ROOT/"v175/distances.csv").set_index(["day","delta"])
    rows = []
    for day,mode,i,n,hold in inputs.experiment[2]:
        if mode!="dip":
            continue
        for delta in (0,-1,1):
            args = evidence(m,dates,day,delta)
            conflict = bool(delta and reference.loc[(day,delta),"change"])
            try:
                result = check_pair(**args)
            except ValueError as error:
                assert conflict and str(error)=="signal conflict"
                rows.append(dict(day=day,delta=delta,status=str(error)))
                continue
            assert not conflict and result["confirmed"]==earlier.loc[day,"confirmed"]
            assert result["asof"]==earlier.loc[day,"asof"]
            assert result["targets"].split()==inputs.ranking[day][:5]
            rows.append(dict(**result,delta=delta,status="agree"))
    df = pd.DataFrame(rows)
    assert len(df)==69 and df[df.delta==0].confirmed.sum()==11
    df.to_csv(OUT/"checks.csv",index=False)
    print(df.groupby(["delta","status"]).size().to_string())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
