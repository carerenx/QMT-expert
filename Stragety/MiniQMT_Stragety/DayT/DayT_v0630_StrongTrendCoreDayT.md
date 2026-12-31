# v0630 强趋势保留一手底仓

沿用 v0629 的正 T、反 T 和跨日买回。用上一已完成交易日截至的同口径日线判定强趋势：收盘高于 MA60，且 MA20 至少高于 MA60 的 10%。盘中保持该判断。强趋势时，新增反 T 卖出至少留一手底仓；一手股票为 100 股。能卖多少取券商可卖量与总持股减一手的较小值，实际委托前再按最新持仓检查。弱势日可按 v0629 执行。跨日买回仍使用原卖出记录，同一进程内保留。自动选股建仓关闭。

## 复盘和结果

原 v0629 的 100 股压力回放于 2026-03-24 以 219.02 元卖成零股。此后 6 月 25 日盘中最高 600.00 元，较卖出价上涨 173.95%，11 月 17 日才以 216.59 元买回。卖出当日的已知调整口径 MA20 为 228.74 元、MA60 为 167.07 元，昨日收盘高于 MA60，因此 v0630 保留了这 100 股。盘中最高价格只用于复盘。

统一使用 2025-11-25 至 2026-11-24 的 242 个 QMT 一分钟交易日。模拟现金为 2,141.58 元，分别用 100 股与 200 股已交收持仓。回放保留限价、下一分钟开盘撮合、费用、成交容量及 T+1，压力情景增加一个最小价位不利滑点。

| 底仓和撮合 | v0629 净收益 / 最大回撤 | v0630 净收益 / 最大回撤 | v0629 / v0630 空仓收盘天数 |
|---|---:|---:|---:|
| 100 股，常规 | +262.68% / 31.11% | +247.59% / 48.12% | 92 / 64 |
| 100 股，一档不利滑点 | +153.06% / 21.00% | +240.63% / 49.20% | 160 / 65 |
| 200 股，常规 | +236.50% / 45.87% | +236.50% / 45.87% | 0 / 0 |
| 200 股，一档不利滑点 | +165.64% / 49.31% | +165.64% / 49.31% | 0 / 0 |

两组 100 股回放在 6 月 25 日盘中峰值当日的收盘持仓从 0 股变为 100 股。保护减少了完全离场的交易日，但增加了 100 股账户回撤，常规撮合收益下降。样本内试验另将强势反 T 开仓最小回落从 0.20% 提高到至少 0.35 倍 ATR。100 股结果相同，200 股净收益从 +236.50% 与 +165.64% 变为 +163.61% 与 +164.56%，最终版本沿用 0.20%。

## 复现

```powershell
$strategy = 'Stragety/MiniQMT_Stragety/DayT/DayT_v0630_StrongTrendCoreDayT.py'
python run_bigqmt.py --bridge pipe --strategy $strategy --check
python run_bigqmt.py --bridge pipe --strategy $strategy --mode signal
python run_bigqmt.py --bridge pipe --strategy $strategy --mode live

$data = 'analysis/dayt_v0628_qmt_1m_20261125'
$out = 'output/analysis/dayt_601869_v0630_20261126'
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/core_one_lot_base" --t-only-symbol 601869.SH --initial-shares 100 --initial-cash 2141.58
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/core_one_lot_stress" --t-only-symbol 601869.SH --initial-shares 100 --initial-cash 2141.58 --slip-ticks 1
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/core_base" --t-only-symbol 601869.SH --initial-shares 200 --initial-cash 2141.58
python -m backtest.replay_v0628_qmt --data $data --strategy $strategy --output "$out/core_stress" --t-only-symbol 601869.SH --initial-shares 200 --initial-cash 2141.58 --slip-ticks 1
python "$out/verify.py"
```

113 项相关测试和本地入口检查通过，实盘未启动。回放结果、独立账本和 ATR 试验源码快照保存在 `output/analysis/dayt_601869_v0630_20261126/`。本试验使用同一个历史窗口，暂无样本外证据。
