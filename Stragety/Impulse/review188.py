# 仅限离线模拟。查看临时账本示例及帮助 python Stragety/Impulse/review188.py --help，见V188.md。
# 用法 python Stragety/Impulse/review188.py 账本路径 YYYY-MM-DD [--evidence 补充材料.json]
# 仅复核V187最后一次参考价冲突的成交记录和余额。只读，不恢复委托，不写库，无实盘入口。
import argparse
import json
from pathlib import Path
from halt_review_core import inspect


def unique(pairs):
    result = {}
    for name,value in pairs:
        if name in result:
            raise ValueError("duplicate evidence field "+name)
        result[name] = value
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description="Read-only audit of a V187 halted simulated journal.")
    parser.add_argument("database",type=Path)
    parser.add_argument("day")
    parser.add_argument("--evidence",type=Path)
    options = parser.parse_args()
    extra = None
    if options.evidence:
        extra = json.loads(options.evidence.read_bytes(),object_pairs_hook=unique)
        if type(extra) is not dict:
            raise ValueError("missing evidence fields")
    result = inspect(options.database,options.day,extra)
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=2))
    if result["status"]!="matched":
        raise SystemExit(2)
