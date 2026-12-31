# -*- coding: utf-8 -*-
# 检查 python Stragety/Impulse/capture300.py。单次等候 python Stragety/Impulse/capture300.py wait
# 停止 python Stragety/Impulse/capture300.py stop。只观察2027年1月4日，无交易入口。见V300.md。
# 09:35预排，10:02验十点。宽基十日跌超4%优先，三日涨超2.5%次之。各列原序取五。
# 个股3至90元开区间，绝对涨跌<9.3%且有量。10:10/11试算空仓5万元，跌半涨全。16时留档。
from pathlib import Path
import sys

from public_session_core import DayStudy, ROOT, main

SESSION = DayStudy(
    day="2027-01-04",
    asof="2026-12-31",
    entry=Path(__file__),
    out=ROOT/"v300",
    prior=ROOT/"v298",
    plan_hash="03177cc6936718eba5792b0d401153d5c18fcd36a264ef2d19b0bb75af641266",
    queue_hash="7f8e9ff011a535befb9c014be0822850b987affa20fbaa367ec7477bfcefee33",
    branches=Path(__file__).with_name("V299_branches.csv"),
    clock_hash="c1246d3ebb689b5286d6b6a3e2d965a791ec91dd084ddf566bbd6751bc9958de",
)


if __name__ == "__main__":
    main(SESSION, sys.argv[1:])
