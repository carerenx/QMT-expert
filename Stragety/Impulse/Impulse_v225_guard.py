# 离线核验 python Stragety/Impulse/Impulse_v225_guard.py。先运行V224当前版。无实盘入口，见V225.md。
# 独立检查 python Stragety/Impulse/Impulse_v225_guard.py --review 账本路径 YYYY-MM-DD [--evidence 补充材料.json]
# 双源模拟拒单或申报后第12根仍未决则停机。普通撤单仍按原等待期。核对后不解锁，见V229.md。
import argparse
import json
from pathlib import Path
from order_guard import guard
from rejection_review_core import review


def unique(pairs):
    result = dict(pairs)
    guard(len(result)==len(pairs),"duplicate evidence field")
    return result


def compare():
    import pandas as pd
    from main_data import ROOT

    keys = ["pool","rule","day","side"]
    opts = dict(dtype={"codes":str,"repeated":str},keep_default_na=False)
    source = Path(__file__).with_name("V224_reference.csv")
    prior = pd.read_csv(source,**opts).set_index(keys).sort_index()
    current = pd.read_csv(ROOT/"v224_current/branches.csv",**opts)
    guard(len(prior)==1354 and prior.index.is_unique and len(current)==2*len(prior),"wrong branch count")
    def subset(name):
        return current.loc[current.terminal==name].drop(columns="terminal").set_index(keys).sort_index()
    a = subset("canceled")
    b = subset("rejected")
    pd.testing.assert_frame_equal(prior,a,check_exact=True)
    same = ["first","codes","count","mode"]
    pd.testing.assert_frame_equal(prior[same],b[same],check_exact=True)
    guard(b.halt.eq(True).all() and b["last"].eq(b["first"]+1).all(),"late or missing halt")
    guard(b[["repeat","other","most","first_gap","distinct"]].eq(0).all().all()
          and b.retry.eq(False).all() and b.repeated.eq("").all(),"unexpected new requests")
    return dict(read_only=True,orders_allowed=False,cancellations_verified=len(a),rejections_stopped=len(b),
                rejected_first_batch=int(b["count"].sum()),new_requests=int(b["repeat"].sum()+b.other.sum()),
                previous_repeated=int(prior["repeat"].sum()),previous_other=int(prior.other.sum()))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description="Offline verification only. No resume or submission.")
    parser.add_argument("--review",nargs=2,metavar=("DATABASE","DAY"))
    parser.add_argument("--evidence",type=Path)
    args = parser.parse_args()
    if args.review is None:
        guard(args.evidence is None,"need a stopped journal")
        result = compare()
    else:
        extra = None
        if args.evidence is not None:
            extra = json.loads(args.evidence.read_bytes(),object_pairs_hook=unique)
            guard(type(extra) is dict,"missing evidence")
        result = review(*args.review,extra)
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False))
    if args.review and result["status"]!="matched":
        raise SystemExit(2)
