# 53. 极端上涨尾部(MAX)与市场彩票偏好状态
- 公开研究 [Loss from the chasing of MAX stocks: Evidence from China](https://www.sciencedirect.com/science/article/pii/S1062940821000966) 及 [MAX is not the max under the interference of daily price limits](https://www.sciencedirect.com/science/article/pii/S1059056021000149) 发现极端上涨与追逐倾向；本实验仅构建自己可解释的长多头诊断，不复刻原论文。
- 4422实际日线五独立组，前20日（排除当前）最大日涨幅MAX、MAX/滞后20日波动、已知规则的接近涨停收盘次数代理。低/高MAX或归一MAX各10股；同波动十分位每位各最低/最高MAX一只（尽量同风险分层，而非仅比较低波），另同波动分层按涨停次数、MAX排序低/高各一只，低波及全池对照。近涨停规则非认证，不声称精确封板或RMAX公式。
- 市场彩票偏好代理：其他四组当时合格股中前20日有过近涨停收盘的比例，高于前120日80分位为活跃。绝无未来观察。状态大方向仍为ETF20日和独立广度。高偏好非熊买同风险低MAX，否则现金；固定非熊低MAX及非熊低波、同状态ETF对照。
- 20/40交易日两固定时钟0/10,0/20；次日开盘，保守价格限制/延迟，60bp股票20bpETF；早期、近期、新价格日期，去3最大相对收益，组别、风险匹配。若不稳不调样本，实际分钟后续验证。没有生产/实盘操作。
