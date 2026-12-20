# 离线核对：python Stragety/Impulse/verify93.py。只读示例（核对后）：python Stragety/Impulse/Impulse_v93_observer.py output/impulse/v93/example.json
# 无实盘入口。V81固定规则：10点510300相对9日前基准跌超4%选高波动五股持12日，优先于短期涨超2.5%选滞后动量五股持3日。
# 前20日成交额中位数≥1亿元，价3至90元，距除权参考价涨跌幅绝对值<9.3%。到期再评估。见 V93.md。
import argparse
import json
from pathlib import Path
from observation_core import VERSION,observe


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    data = json.loads(parser.parse_args().input.read_bytes())
    print(json.dumps(observe(**data),ensure_ascii=False,allow_nan=False))
