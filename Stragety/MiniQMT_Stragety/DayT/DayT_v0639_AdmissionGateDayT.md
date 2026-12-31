# v0639 成本准入一次判定（消除无效重试循环）

沿用 v0628 的全部交易逻辑、费用模型、执行保护与选股规则。本版本只改一件事：**成本准入的判定时机与判定次数**。

## 修复的问题

v0628 在下单前一刻才做成本准入（`net_space_check`），失败即 `SKIP`，状态机回退到 IDLE 并 `trade_count_short -= 1`。后果是 2026-11-27 实盘 562590 上出现：

```
[10:19:25][REV-T ARMED #1/5] Y0.668 >= confirmation Y0.656
[10:19:25][NET-ADMISSION] SELL q=7500 space below stress cost hurdle
...
[10:26:43] 共 50 次 ARM、50 次 NET-ADMISSION 拒绝、0 次成交
```

三个结构性问题：

1. **判定输入冻结，结论是价格的确定函数**。除价格外的全部输入（ATR 6.99%、mult 0.20、tighten 0.60、7500 股、基金免税率）当天不变。7500 股下盈亏平衡价为 0.954，现价 0.666，差 43%。50 次重试是同一个假命题被求值 50 次，不是 50 次尝试。
2. **`MAX_DAILY_TRADES` 对失败尝试完全失效**。`+1/-1` 相抵使计数器只统计成交，不统计尝试；唯一节流阀对失败 ARM 不起作用。
3. **每次重 ARM 重置峰值追踪**（`peak_price = price`）。即便某次放行，也是在无意义的局部峰卖出。

日志证据：`REV-T ARMED #1/5` 出现 50 次，`#2/5` 一次也没有。

## 修复方式

### 1. 准入前移到 ARM

`_handle_idle` 在进入 SPIKING/BT_DIPPING 之前先算 `_net_admission(planned, price, side)`。不过则**根本不 ARM**，不消耗每日次数、不重置峰值、不改变状态机。

### 2. 粘性否决（veto），只在输入实质变化时解除

否决记录 `key = (trade_date, side, shares, atr_pct, trend, buyback_mult, instrument_kind)`——**价格不在 key 内**，否则每次报价跳动都会重开闸门，退回原缺陷。价格重新进入的判据是记录的 `clear_price`：只有现价达到该价位才重判。

解除条件只有：价格到达 `clear_price`、数量变化、`daily_signal` 刷新（新 ATR/趋势）、交易日变更。

### 3. 否决时给出可执行的补救值

`[NET-ADMISSION-VETO]` 只输出一次，并带上真实可行的两个方向：

```
[NET-ADMISSION-VETO] SELL q=7500 space=30.00 costs=19.98 required=39.97
  (needs 0.799% vs 0.399% modelled round trip);
  min-size=none or price>=Y0.954;
  silent until price, size, signal or date changes
```

- `min-size`：通过准入门槛所需的**最小整手股数**，受账户可卖/现金上限约束（`minimum_admitted_shares`）。上限内无解时输出 `none`，不会给一个做不到的数字。
- `price`：该规模下通过门槛的**最近整 tick 价格**（`first_admitted_price`）。价格网格取整会让可行性非单调，因此按 tick 逐格扫描而不是外推盈亏平衡点。

两个求解器都在 `core/dayt_net_risk.py`，纯函数、无券商调用。可行性关于规模单调（毛空间线性增长、成本线性增长但受最低佣金托底），因此是按首个通过整手的精确二分，不是启发式。

### 4. 提交端保留准入

`_submit_order` 仍然调用 `_net_admission`。ARM 时通过不意味着提交时通过——价格和信号可能在峰值追踪期间变化——因此提交端是最后一道校验，而非重复计算。相同输入已否决时静默返回，不重复刷日志。

## 实测效果（562590.SH，2026-11-27 参数）

| | v0628 | v0639 |
|---|---|---|
| 50 次 tick 的日志行数 | 50 条 ARM + 50 条拒绝 | **1 条否决** |
| 每日次数消耗 | 0（+1/-1 相抵） | 0 |
| 峰值追踪 | 每次重置 | 从未启动 |
| 输出信息 | 仅"空间不足" | 最小可行规模 + 可行价格 |

否决在 0.953 仍阻断、0.954 放行，与报告的 `clear_price` 一致。

## 未改动

门槛数值（`cost_multiple=1.5`、`minimum_net_fraction=0.002`、`BUYBACK_TIGHTEN_MULT=0.60`）一律未动。本次只修"何时判定、判定几次、失败后怎么办"，不放松任何经济约束。562590 在 12500 股、0.666 元下仍然不可交易——这是正确的结论，现在只是被正确地说了一次。

## 复现

```powershell
$strategy = 'Stragety/MiniQMT_Stragety/DayT/DayT_v0639_AdmissionGateDayT.py'
python run_bigqmt.py --bridge pipe --strategy $strategy --check
python run_bigqmt.py --bridge pipe --strategy $strategy --mode signal
python -m pytest tests/test_dayt_net_risk.py -q
```

不要与其他实盘 DayT 进程并行启动。首次建仓沿用 `state/seed_v0624_<账号>.json` 的计划额度与进程锁。

## 已知限制

- 否决是进程内状态，不跨重启持久化。重启后首个 tick 会重新判一次并重新输出一行否决。
- `first_admitted_price` 最多扫描 4000 个 tick（基金 4.00 元、股票 40.00 元的价格区间）；超出范围输出 `or price>=...` 之外不保证可达。
- 本次未重启运行中的实盘，未提交任何委托。实盘效果需要下一个交易日验证。
