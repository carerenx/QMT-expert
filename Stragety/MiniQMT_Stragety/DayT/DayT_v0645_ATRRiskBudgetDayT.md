# DayT v0645 新底仓 ATR 风险预算

v0645 沿用 v0644 的选股、现金预算和底仓阶梯退出。新底仓委托股数取原现金上限与 ATR 上限中较小者，向下取到 100 股。ATR14 使用已完成的日线。单股风险额上限为建仓期基准现金的 1%，组合上限为 3%。基准现金沿用建仓管理器保存的数值，首笔意图前为扣除预留后的现金。

组合占用按 `Σ(当前持仓股数 × 各标的每股 ATR14)` 计算，包含手工持仓。持仓减少会释放风险额度。缺少可验证的持仓日线时暂停新增底仓。该额度只约束新仓准入，已有持仓因波动扩大而超额时不会强制卖出。ATR 金额也不能约束跳空和跌停时的实际损失。

## 复盘大师分钟档案诊断

2026-12-01 读取本地 2025 年分钟档案。比较区间为 2025-11-25 至 2025-12-31，共 27 个交易日。使用冻结 QMT 首日候选范围，保留 33 只通过分钟完整性和非复权收盘价核验的股票。002718.SZ、002812.SZ 因分钟缺口或重复检查未通过被排除。日线、证券名称和公司行为从同一份冻结 QMT 参考输入读取。候选池受当前证券资料和首日候选名单约束，结果用于诊断。档案与 QMT 个别分钟开盘价有差异，两套分钟数据各自成组比较。

各组起始空仓，现金 10 万元。共用原回放撮合，包括下一可成交分钟价格、限价、T+1、整手和模拟费用。本轮使用相同的零额外滑点设置。平均持仓暴露为分钟净值中持仓市值的平均占比。

| 组别 | 区间净收益 | 分钟最大回撤 | 平均持仓暴露 | 买入成交 | 卖出成交 |
|---|---:|---:|---:|---:|---:|
| v0644 现金总额 50%、单股 20% | +1.28% | 6.21% | 49.10% | 4 | 0 |
| v0645 ATR 风险预算 | −3.19% | 5.12% | 37.79% | 6 | 0 |
| 固定金额总额 40%、单股 10% | +1.74% | 5.72% | 39.84% | 5 | 0 |
| 固定金额总额 50%、单股 10% | +1.83% | 6.10% | 50.20% | 6 | 0 |

v0645 较原版减少 1.09 个百分点回撤，净收益下降 4.47 个百分点。与暴露最接近的固定金额对照相比，回撤少 0.60 个百分点，净收益低 4.93 个百分点。该段没有阶梯卖出，差异来自入场规模、成交标的与时点。27 日不作年化外推。

## 冻结 QMT 分钟数据诊断

2025-11-25 至 2026-11-24 共 242 个交易日。使用现有冻结的 QMT Pipe 文件，无外部连接。起始空仓、10 万元现金，各组连续记账。候选池使用当前证券资料，有幸存者偏差。买卖标记以成交股数的正负分类，原回放的直接阶梯委托可能继承买入标签。回放持仓成本为空，阶梯使用首次观察价格作为备选成本锚。

| 组别 | 区间净收益 | 分钟最大回撤 | 平均持仓暴露 | 买入成交 | 卖出成交 |
|---|---:|---:|---:|---:|---:|
| v0644 | −13.69% | 31.20% | 51.39% | 5 | 0 |
| v0645 | −9.10% | 22.33% | 47.74% | 13 | 2 |
| 固定金额总额 50%、单股 10% | −17.14% | 33.39% | 50.01% | 6 | 0 |

相对 v0644，v0645 的收益改善 4.59 个百分点，最大回撤降低 8.87 个百分点，期末仍录得亏损。v0645 同期也领先固定金额对照，两者平均暴露相差 2.28 个百分点，入场时点和股票不同。较低的 40% / 10% 固定金额对照因 2026-03-24 的候选分钟文件缺失而中止。复盘大师档案止于 2025，无法覆盖该缺口。

## 复现

```powershell
$o = 'output/analysis/atr_seed_20261201'
$d = 'Stragety/MiniQMT_Stragety/DayT'
$archive = 'D:/BaiduNetdiskDownload/1463.A数据/A股_分时数据_复盘大师/1分钟_沪深_按年汇总'
$ref = 'analysis/dayt_v0628_qmt_1m_20261125'
python -m backtest.prepare_dayt_archive_overlap --archive $archive --reference $ref --output "$o/archive_data"
python -m backtest.replay_v0628_qmt --data "$o/archive_data" --strategy "$d/DayT_v0644_LadderExitDayT.py" --output "$o/archive_baseline"
python -m backtest.replay_v0628_qmt --data "$o/archive_data" --strategy "$d/DayT_v0645_ATRRiskBudgetDayT.py" --output "$o/archive_risk"
python -m backtest.replay_v0628_qmt --data "$o/archive_data" --strategy "$d/DayT_v0644_LadderExitDayT.py" --seed-cash-fractions 0.40 0.10 --output "$o/archive_fixed40"
python -m backtest.replay_v0628_qmt --data "$o/archive_data" --strategy "$d/DayT_v0644_LadderExitDayT.py" --seed-cash-fractions 0.50 0.10 --output "$o/archive_fixed50"
python -m backtest.replay_v0628_qmt --data $ref --strategy "$d/DayT_v0644_LadderExitDayT.py" --output "$o/v0644_LadderExit"
python -m backtest.replay_v0628_qmt --data $ref --strategy "$d/DayT_v0645_ATRRiskBudgetDayT.py" --output "$o/v0645_ATRRiskBudget"
python -m backtest.replay_v0628_qmt --data $ref --strategy "$d/DayT_v0644_LadderExitDayT.py" --seed-cash-fractions 0.50 0.10 --output "$o/fixed50"
python -m pytest -q tests/test_dayt_atr_seed_budget.py tests/test_dayt_seed_position.py tests/test_ma5_ma20_seed_selection.py tests/test_v0628_qmt_replay.py
```
