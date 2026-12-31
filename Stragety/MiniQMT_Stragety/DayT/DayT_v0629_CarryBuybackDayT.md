# v0629 跨日反 T 买回

自动选股建仓关闭。策略只对账户底仓发起做 T，保留原 v0628 的触发、整手、报价时效、现金与限价检查。已经实际卖出但未补回的反 T 股数跨交易日保留。即使账户持仓降到零，也继续等待原卖出价计算的买回线。每个新交易日重新等待触线与反弹，盘尾不强买。买回数量不得超过已有反 T 成交账本中的剩余数量。买回后遵守券商可卖数量及既有 T+1 规则。

状态保存在同一运行进程内。关闭或重启进程后，无法自动恢复之前的待买回记录。正 T 买入后未卖回仍使用原版的跨日处理。启动时已空仓且本进程没有对应反 T 卖出记录时，无买回任务。

## QMT 一分钟回测

长飞光纤（601869.SH），2025-11-25 至 2026-11-24 共 242 个交易日。200 股已交收底仓加 2,141.58 元现金，期初权益 17,127.58 元。与原 v0628 和一直持有对照共用封存的 QMT Pipe 分钟线、手续费模型、T+1、成交容量及分红假设。按上一完成分钟的价格决策，在随后开盘事件尝试限价成交。分钟行情无法复原实盘排队和盘口。

| 方案 | 期末权益 | 实际净收益 | 分钟最大回撤 | 完成 T 周期 | 期末持股 |
|---|---:|---:|---:|---:|---:|
| 持有 | 43,898.38 元 | +156.30% | 66.11% | 0 | 200 股 |
| v0628 常规 | 80,765.50 元 | +371.55% | 21.85% | 8 | 0 股 |
| v0629 常规 | 57,634.27 元 | +236.50% | 45.87% | 26 | 100 股 |
| v0628 一档不利滑点 | 63,463.92 元 | +270.54% | 21.85% | 3 | 0 股 |
| v0629 一档不利滑点 | 45,497.81 元 | +165.64% | 49.31% | 6 | 200 股 |

v0629 常规、压力分别完成 9 次、3 次跨日配对，已配对做 T 扣费净利分别约 14,099.90 元、1,707.83 元。常规期末仍有 100 股待买回。两种成本下全账户收益均低于原 v0628 这次提前清仓后持现的路径。

另用 100 股起步加一档滑点核对清仓后的正常路径。这组在 2026-03-24 以 219.02 元卖出至零股，2026-11-17 以 216.59 元买回 100 股，相隔 159 个交易日。11 月 18 日再次清仓，次日完成买回。两次均由实际未配对卖出触发。

## 命令

```powershell
$strategy = 'Stragety/MiniQMT_Stragety/DayT/DayT_v0629_CarryBuybackDayT.py'
python run_bigqmt.py --bridge pipe --strategy $strategy --check
python run_bigqmt.py --bridge pipe --strategy $strategy --mode signal
python run_bigqmt.py --bridge pipe --strategy $strategy --mode live

$data = 'analysis/dayt_v0628_qmt_1m_20261125'
$out = 'output/analysis/dayt_601869_v0629_20261126'
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/base" --t-only-symbol 601869.SH --initial-shares 200 --initial-cash 2141.58
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/stress" --t-only-symbol 601869.SH --initial-shares 200 --initial-cash 2141.58 --slip-ticks 1
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/flat_probe" --t-only-symbol 601869.SH --initial-shares 100 --initial-cash 2141.58 --slip-ticks 1
python "$out/verify.py"
```

`--check` 为本地检查，`--mode signal` 只输出信号，`--mode live` 会提交真实委托并需人工确认。验证使用 58,080 根分钟线，与日线高低、收盘、量额核对。成交、资金、分红、期末股数、回撤和跨日配对另行复算。108 项相关测试通过，实盘未启动。
