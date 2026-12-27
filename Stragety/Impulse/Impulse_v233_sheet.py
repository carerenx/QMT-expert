# 只读核查 python Stragety/Impulse/Impulse_v233_sheet.py。无采集、下单或实盘入口，见V233.md。
# 固定12月28日观察，原105以T−11两榜前三分之一为起点，T−1按波动前十在表外的只数增加名额后重排。
# 10点仍按V200全池双路两档递补。遇未采、无新触发均不计覆盖；原信号、冻结文件及账户不变。
from hashlib import sha256
import json
import subprocess
import sys
from order_guard import guard
from single_sheet_core import HERE,encode,evaluate,load,sheet

CHECK = "d43b56872cf0c6b2c27804a8dc87c80e62a864b870519d837f6d751f47f5cb51"


def frozen():
    prior,names,planned = load()
    rows = sheet(prior,names)
    saved = (HERE/"V233_queue.csv").read_bytes().replace(b"\r\n",b"\n")
    guard(sha256(saved).hexdigest()==CHECK and saved==encode(rows),"review sheet changed")
    return rows,planned


def run():
    guard(__debug__ and len(sys.argv)==1,"offline review requires assertions and no arguments")
    rows,planned = frozen()
    result = subprocess.run([sys.executable,str(HERE/"Impulse_v200_queue.py")],capture_output=True,
                            timeout=480,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    guard(result.returncode==0,"upstream review failed")
    report = json.loads(result.stdout)
    guard((rows,planned)==frozen(),"changed sheet during review")
    return dict(sheet=CHECK,**evaluate(rows,planned,report))


if __name__=="__main__":
    print(json.dumps(run(),ensure_ascii=False,indent=2,allow_nan=False))
