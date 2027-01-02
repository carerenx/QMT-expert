# Study 357: executable broad ETF state strategy v1 (research only)

**Disposition: rejected, not a production strategy.** Second 12-hour period, first independently runnable Python implementation. It does not call a broker or use the hindsight-screened 105-stock pool.

## Fixed mechanism
At the prior session close, use 60-session total-return trend, 20-session volatility compared with the prior 252-session rolling median, 3-ETF breadth, and 5-session repair. Broad-up: select strongest 60-session trend among 510050/510300/510500; volatile-up or repair: 510300; weak, stress or range: cash. Every fifth session rebalance using the prior close only, with actual 09:40–10:10 5-minute intervals. Buy high, sell low, 100-share lots, volume participation 1% (pressure 0.5%), commission 0.03% min CNY5, impact 5/15bp. Sell old then buy on a subsequent bar; no same-day sale of new positions. Cash dividends and splits accounted for. Strict full-day checks are a retrospective source quarantine, not a predictive variable.

## Reproduction
python strategy.py --self-test --research-root PATH/output/impulse --out PATH/output/study357

Uses existing verified ETF minute parquet files, independently compared daily JSON, actual 5-minute late-2026 files, and corporate actions from prior studies. Prefix invariance and future mutation tests passed; synthetic T+1, cash, and quantity tests passed. 1,697 source days per fund, 1,424 simulated sessions following causal warm-up; strict source quality 1689/1687/1654, independently matched overlap closes 100%. 36 accounts and 51,264 account-days; full daily paths and execution orders retained in local study output. Summary, signals, trades, source audit and block-bootstrap paired diagnostics included. No model fitting; 99 late-2026 sessions already observed in the prior round, not a pristine holdout.

## Result
5w pressure: all-period annual -8.54%, daily-mark drawdown -46.93%, net -39.62%; trend-only -7.13% annual, passive300 -4.27%, passive500 +0.83%. 2024–Aug 2026 state +3.83% annual but passive300 +14.56%; late 99 days -6.53% total (trend-only cash 0%). 2w/3w pressure all-period annual -8.57%/-8.59%. Normal 5w annual -6.47%. Paired 5w pressure full-period state vs trend-only log alpha -0.0866, 3-month block interval [-0.5411, 0.4204]; state vs same-state 300 +0.0343, interval [-0.2148,0.3078]. Against passive300, the late interval crosses zero. Reject: target switching does not pay for risk and execution. Do not optimize this clock on the already inspected data.

## Next hypothesis
Replace binary position switches with a fixed, slowly adjusted risk budget; test risk-managed exposure against static equal-capital controls and a distinct crash-repair mechanism, with cross-asset diversity where real execution data is available. Preserve negative results and check trade accounting separately. No live deployment.
