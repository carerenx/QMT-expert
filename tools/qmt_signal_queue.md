# QMT 本机信号队列

在 Windows 仓库根目录执行。只监听本机 SQLite 队列，无网络端口。常驻程序没有自动提交功能，也不生成买卖建议。仅在用户会话和进程存活时运行，不负责重启自启。关闭聊天后助手不会持续看盘。

## 检查和停止

```powershell
python -m tools.qmt_signal_queue status
python -m tools.qmt_signal_queue ping
python -m tools.qmt_signal_queue stop
```

ping 只发非交易消息，约一秒后再查 status 应看到 ACK。stop 停止接收，不撤销券商已有委托，也不能中断已经发出的请求。重新启动使用 `python -m tools.qmt_signal_queue serve`，保持该终端打开。重复启动由文件锁拒绝。

## 本机信号格式

`python -m tools.qmt_signal_queue send ID BUY或SELL 证券代码 数量 限价`。ID 为 1 至 16 位字母数字、短横线或下划线，每笔唯一。代码带 .SH、.SZ 或 .BJ，仅支持整百股或整百份。价格至多三位小数。信号 60 秒内有效，READY 仅代表已收件。不得把数据库放在多人可写目录。程序不识别相同内容配不同 ID 的重复意图。

## 经本人确认的真实委托

仅当你决定下单时，在交互式终端执行 `python -m tools.qmt_signal_queue submit ID`。核对账户尾号、证券、交易权限、方向、数量和价格。按提示输入完整内容才会进入真实提交，直接回车放弃。程序用普通账户限价接口，未自动核验板块权限和每种证券的申报细则，需本人核实。拒绝旧证券资料、过期报价、挂单和冻结资金。买入时按 25% 单标的上限和 35% 采样最大回撤预检，费用暂留成交额千分之三与 5 元中的较大者再加 1 元。卖出受实际可用数量限制。

依赖本机 Pipe 配置与 2026-12-31 盘前基准，采样仅在调用预检时发生，未校正出入金，不保证最大损失。与其他下单程序并行可能导致检查后的账户发生变化。SUBMITTED 只代表拿到委托编号，成交和撤单以券商记录为准。遇到 SENDING 残留或 UNKNOWN 时阻止后续提交，先按券商流水对账，不可换 ID 重发。没有自动清除未知状态的功能。

本机数据在 `output/pipe_watch/`。离线测试用 `python -m pytest -q tests/test_qmt_signal_queue.py`。首次验证只发送 PING，委托用模拟对象，无实盘成交验证。
