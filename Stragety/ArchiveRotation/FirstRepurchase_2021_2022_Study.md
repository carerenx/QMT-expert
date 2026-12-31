# 首次实际回购的固定20日事件检验

本轮检验上市公司披露已经完成首次回购后，是否存在持续购买需求带来的收益增量。固定信号的已核验子集没有通过正收益门槛，尚无达到净年化100%、分钟回撤低于30%的策略。

## 数据与可用时点

只使用2020–2022行情：2020用于2021起事件的预热，实际事件公告限定2021–2022。分别查询沪深逐月公告，不先按回测盈利股票选择发行人。48个交易所/月范围、69页、1403条原始查询记录均已归档；筛出604份主板标题原件。

原文执行验证要求明确实际交易日、正的已回购数量、正的已支付金额、发行人及公告日期桶一致。初版316份通过；核对实际现金表述后，315份保持一致、1份因同时出现总额与误操作子金额转为待核对，新增100份，最终415份通过。原316版本和完整差异均保留。

仅标题带“首次”的请求范围、未解析原文及其他标题的更正链仍不完整；实际日内发布时间未验证。来源完整性检查不等于全市场所有首次回购历史已证明完整，也不将回购计划当作实际买入，不推定回购股份均被注销。

## 冻结的信号和事件账户

每发行人、公告年只取首个观察组，未解析或歧义首组不会被同年后续有利版本替代。已知新披露在入场前可用时阻止旧信号。等待公告日之后一个完整交易日，再于下一交易日09:33尝试买入，20个交易日后09:32尝试卖出。

市场条件固定为非ST、60完整收盘、价至少5元、20日成交额中位数至少1000万元。每事件独立预算100000/12元，执行实际双分钟容量、整手、T+1、交易费用和10基点滑点。未买入资金保留，未卖出存量按终点有效价格估值。多个事件不竞争同一10万元账户，结果不能直接年化。

## 补齐现金权益后的结果

327个入选事件中318成熟、9个尚未成熟。补齐已知现金权益后，成熟信号标签318个全部有限：245完整退出、37部分退出、9未退出后估值、27确认未买入留现金。

| 指标 | 结果 |
|---|---:|
| 有限事件日期 | 199 |
| 20日事件日等权均值 | −0.3495% |
| 2021年事件日等权均值 | −0.2016% |
| 2022年事件日等权均值 | −0.4960% |

初版排除了9个未解权益事件，309个有限标签、197个日期的均值为−0.3417%。补齐后样本及日期权重变化，不能把总体均值略降解释为现金分红降低单个事件的财富。原309个有限标签逐值不变，9个原未解标签补为有限，327个选择决定及入出时点不变。

这里采用公告名义分红和既有现金权益账本，登记日持股决定权益，付款可用日与应收分开，无中途再投资。九笔实际现金与参考价扣减额分开核验；威孚高科明确取A股日期、人民币实际现金与A股参考公式，排除B股日期和港币金额。实际券商到账、分币分配及红利税未验证，结果仍非最终税后绩效。

市场对照仍有29706个持有期参考事件标签未解，有限覆盖93.3459%，低于预先95%要求。有限子集的配对增量约−0.3824个百分点，固定20日块、2000次重采样95%区间约[−1.6910%,+0.6926%]；这些结果不足以支持稳健正增量或完整相对绩效结论。信号本身两个年度的均值均未通过预设正收益条件，不进入后续年份或有限资金组合验证，不调整持有期挽救结果。

## 复现与证据

已执行命令如下，重跑须换用未存在的输出文件：

```powershell
output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.diagnose_first_repurchase --root output/analysis/archive_rotation --cash-events output/analysis/archive_rotation/repurchase_rights_candidates_reviewed.json --cash-notices output/analysis/archive_rotation/repurchase_rights_notices_2020_2022 --output output/analysis/archive_rotation/first_repurchase_cash_rights_train.json
```

证据位于 `output/analysis/archive_rotation/`：

- `first_repurchase_2021_2022/`：604份原件、原响应及采集源码快照。
- `first_repurchase_inspection_cashlabels.json`、`first_repurchase_inspection_delta.json`：415份条款验证及初版差异。
- `repurchase_rights_required_documents.json`、`repurchase_rights_candidates_reviewed.json`：9个所需权益事件的原文线索、17个已核验现金候选。
- `first_repurchase_cash_rights_train.json`：保持信号、费用和20日持有不变的完整重算。
- `first_repurchase_cash_rights_audit.json`：327个决定、309旧有限标签、9个新有限标签及独立逐现金资产核对。
- `first_repurchase_cash_rights_audit_v2.json`：增加事件日期均值重建的复核。
- `first_repurchase_screen_sources/`、`repurchase_before_rights_review/`、`first_repurchase_cash_rights_sources/`：旧运行及会计修复源码快照，旧产出未回写。

237项目录测试通过。检查覆盖A/B条款隔离、完整现金方案、应收权益、有限账户一致性、未知调整和活跃分钟缺口保留、股票权益拒绝。研究轨迹及范围限制见 `StrategicResearchDirectionsAndEffectivenessRecords.md`。
