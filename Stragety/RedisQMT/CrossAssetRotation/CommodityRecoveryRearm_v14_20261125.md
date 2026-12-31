# v14 商品趋势恢复后的组合重启

固定 v7 的三只商品ETF、交易规则和10%组合制动，9万元空仓起步，QMT 一分钟 2025-11-17 至 2026-11-16 共242个交易日。唯一机制变化是制动后等待至少20个完整持币交易日，再用已完成日线检查同类趋势和领先标的突破。至少两只商品ETF高于MA20，且原规则的领先标的突破此前20个收盘高点才重启。每自然年最多一次，现金照实结转，以重启资金重新计算制动高水位。

| 场景 | v7期末 | v14期末 | v7净年化 | v14净年化 | v7／v14分钟最大回撤 |
|---|---:|---:|---:|---:|---:|
| 0.1%不利滑点 | 136,504.61元 | 126,178.87元 | 52.19% | 40.59% | 10.08%／16.88% |
| 0.3%不利滑点＋双费用 | 135,835.76元 | 125,337.45元 | 51.44% | 39.65% | 10.11%／17.05% |

两种成本条件均在4月1日13:52制动。7月24日，实际持币76个完整交易日后提前恢复，以7月23日完成日线为依据，三只均高于MA20，领先标的豆粕ETF符合突破。重启前的每笔成交与同成本v7一致，重启后各新增六笔成交子单，8月11日再触发制动。基准重启损失10,325.75元，压力重启损失10,498.30元。固定的恢复规则真实生效但未改善收益，年度未超过50%。

独立审计分别重建两组58,080个分钟权益点，复核重启日期、当时现金、持币天数、完成日线、突破条件、再制动和成交约束。使用原先已核验的QMT分钟清单和成交模型。开发年度已被多次分析，结果用于确认机制在这一年的实际影响。

```powershell
python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --recovery-rearm --capital 90000
python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --recovery-rearm --capital 90000 --slip .003 --double-fees
python -m Stragety.RedisQMT.CrossAssetRotation.research.audit_year --result rearm240_year_causal_capital90000
python -m Stragety.RedisQMT.CrossAssetRotation.research.audit_year --result rearm240_year_causal_capital90000_stress_doublefees
```

输出根目录为 `output/analysis/etf_tactical_year_20261117/`，各组包括逐笔成交、原信号与复盘源码快照、重启事件及独立审计。
