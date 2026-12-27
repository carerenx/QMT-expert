# 仅离线检查 python Stragety/Impulse/check_loss229.py。无实盘。V229.md 列明V228旧版与本版分别所需的缓存。
# 逐条核对截止分钟被取消的其他卖出意图。用正常路径的净成交款解释两版停机快照差异。
import pandas as pd
from main_data import ROOT

KEYS = ["pool","rule","day","key","trade_id"]


def load(version):
    data = pd.read_csv(ROOT/version/"branches.csv",keep_default_na=False,float_precision="round_trip")
    frame = data.set_index(KEYS).sort_index()
    assert frame.index.is_unique
    return frame


def check():
    old = load("v228")
    new = load("v229")
    same = "side mode kind issued first cut gap earlier missing_cost".split()
    pd.testing.assert_frame_equal(old[same],new[same],check_exact=True)
    assert len(old)==18554 and not old.halt.any() and new.halt.all() and new.after.eq(0).all()
    delta = old.assign(change=old.cash_move-new.cash_move,removed=old.pending-new.pending).reset_index()
    sells = {}
    for pool,rule in delta[["pool","rule"]].drop_duplicates().values:
        frame = pd.read_csv(ROOT/"v193"/pool/rule/"orders.csv",dtype={"code":str},float_precision="round_trip")
        for leg in frame.itertuples():
            if leg.side==-1:
                assert leg.qty<=0 and leg.fee>=0
                group = (pool,rule,leg.date,leg.minute)
                sells.setdefault(group,[]).append((leg.code,-(leg.qty*leg.price+leg.fee)))
    for row in delta.itertuples():
        group = (row.pool,row.rule,row.day,row.cut)
        victim = row.key.split("/")[1]
        amounts = [value for code,value in sells.get(group,[]) if code!=victim]
        assert row.after>=row.removed==len(amounts) and abs(row.change-sum(amounts))<1e-6,group
    print(delta.groupby(["removed",delta.change.abs()>1e-6]).size())
    print("removed at cut",delta.removed.sum(),"after cut",delta.after.sum()-delta.removed.sum())
    print("late branches, messages",(new.receipts>0).sum(),new.receipts.sum())
    print(delta.loc[delta.change.idxmax(),["pool","rule","day","cut","key","removed","change"]])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()
