# Dot 独立量化策略研究档案

更新：2027-01-01（北京时间）。本目录只归档研究结论、可复现脚本、预登记和关键验证证据，不修改交易策略，也不表示任何未经验证的候选已经可以交付或实盘部署。

## 后续研究归档规则（用户决定）

- 每次得到有价值的新结果（包含能够排除错误方向的负结论），完成核验后更新本目录，在项目当前使用的研究分支上单独提交并 push 到 Git；当前为 `codex/impulse-research`，不另建远程研究分支。
- 标注结果为「已验证：保留或拒绝」「探索性：待独立验证」；记录时间、假设、样本、模型成本和容量、对照、限制及下一步。不能将历史收益代理、发现样本上的挑选或尚未通过压力验证的规则写成实盘选股建议。
- 归档报告、原始脚本、参数、关键逐轮/汇总与独立核验，原始分钟行情、大体积成交细节留本地；禁止上传任何账户凭据或真实账户资料。使用明确标注的独立文件夹，避免将其他正在运行任务的修改加入提交。
- 用户已选择离线历史严格验证达标即可交付，无需等待实盘观察。没有通过门槛则继续研究，不等同于自动授权实际下单。

## 一、当前最有价值的结论

| 研究方向 | 已核验的主要结果 | 当前决定 |
|---|---|---|
| 七类市场状态及空仓 | 原策略不持仓且可确认空仓日900/1353。上行空窗全仓四类长股票ETF方向的简单补仓未可靠盈利；分散状态排序收益难跨池复制。 | 保留空仓选择权，不强迫每天持仓 |
| 五种非脉冲状态重设计 | 趋势回调、下降抗跌、高波动超跌、低波动突破、离散相对加速及风格轮动、错配/共识控制未通过0.6%摩擦与外部池门槛。 | 不推广至主策略 |
| 相关股票择时 | 先验60日市场残差相关分组，平均相关0.507 vs 随机0.144；但滚动预测误差及择时收益均未稳定超越自身特征和随机对照。 | 相关不等于可交易领先关系 |
| 低换手10–20日趋势 | 原池某些曲线为正；E/F/C/D不复制，等暴露/随机排程检验未普遍通过，大盘趋势筛选不能仅凭降低回撤推广。 | 暂停重复优化均线参数 |
| 972股动态池 | 四种长期强度/流动性动态池未通过；价格代理曾显示外部急涨 +0.958% vs 原池 −0.063%，容量却显著降低。 | 作为候选，不当作实盘收益 |
| 急涨扩池严格执行 | 36个共同急涨事件、2880条隔离回放，持满3日第4日卖，原105每轮+0.598%，外部867+0.167%；半容量+0.587%/+0.037%。24个同目标V306轮次复核一致。 | 保留原105，拒绝直接扩池 |
| 急涨收益衰减与退出 | 49情景、6174条严格/半容量回放。原105持1/2/3日−0.270%/+0.166%/+0.598%。大盘走弱、个股相对走弱、双失效均未通过。入场首日相对弱势16轮后续继续持仓相较次日退出+1.689pp，仅探索发现。13个辅助跳涨均在急跌持仓窗口，独立急涨−1.050%。 | 保留3日及急跌优先 |
| 急涨开仓过滤 | 8种事前固定过滤与滚动岭回归均未过门槛。探索：缩量10轮+3.087%，放量26轮−0.359%；三日涨幅大于过去20个急涨事件中位数，保留15/36，按全部机会+1.013% vs +0.598%，半容量+1.008% vs +0.587%，等数量随机第99.6百分位，但前段不稳定、外部剔除极值未过。 | 冻结两个探索机制，新增独立时间段验证，不交付 |

注意：样本主要为同一历史资料（2020-01-02至2026-08-06，主回放自2021年开始）；972只历史分钟验收股票本身有覆盖及生存偏差。跨池不等于独立时间，独立事件每轮重置5万元不等于持续资金账户。价格代理、孤立回放、连续净值必须区分。上述零改动现行交易代码。

## 二、详细报告和关键证据入口

本批次日期目录 [20270101](20270101/) 下每个研究文件夹有完整中文 `report.md`、原样保留的 Python 脚本（如有）、预登记、验证结果、核心汇总和关键逐轮数据。按顺序阅读：

1. [市场状态](20270101/dot_regime_20270101/report.md)
2. [状态策略重新设计](20270101/dot_regime_redesign_20270101/report.md)
3. [相关股票择时](20270101/dot_peer_timing_20270101/report.md)
4. [低频趋势](20270101/dot_lowfreq_trend_20270101/report.md)
5. [动态选池](20270101/dot_dynamic_pool_20270101/report.md)
6. [急涨扩池严格分钟回放](20270101/dot_jump_execution_20270101/report.md)
7. [急涨收益衰减和退出](20270101/dot_jump_decay_20270101/report.md)
8. [急涨开仓质量及相对脉冲强度](20270101/dot_jump_entry_20270101/report.md)

[证据清单与SHA-256](20270101/manifest.csv) 包含本批次本地全部202个直接子级研究文件的原始路径、大小、哈希及是否归档；另有7份原先位于 Stragety/Impulse 的专项文档副本。仅精选证据上传，原始分钟档案、模拟委托/成交和较大中间文件未上传。没有实盘账户记录。

## 三、复现及兼容性

代码按产生结果时的版本逐字节归档；相对仓库原来的运行目录是 `output/impulse/<研究目录名>/`，部分脚本使用原 Windows 绝对项目目录 `C:\01MyProject\QMT-expert`。这些脚本不是独立数据包，也不是实盘程序。需要在同样的离线研究环境中配备 NumPy、pandas、已验收的 PyArrow、历史分钟与权息档案，以及当时审查过的交易模型；基线来自本分支的提交 `0c8a4e0a4ce1f843378de916f071713e3e31fe76`。不同机器应先适配根路径，不能拿不同的行情/交易模型替换后宣称复现。

使用 Git 归档复查现有结果时，阅读对应 report、preregister、result/verification 和 summary。要重新运行，优先在原研究目录或新的隔离工作副本中将已归档文件恢复为同名文件，先确认输入是否缺失；不要覆盖仍在运行的历史结果。若缺少未上传的明细/中间特征，应从原本地资料恢复或依照预登记与脚本按顺序再生成。原始 parquet、权息及真实数据凭证不在此 Git 归档内。每个研究都注明所需上游研究及样本限制。

后续建议：先冻结「ETF三日涨幅高于此前20次原始急涨事件中位数」和「早盘ETF量比<1」两条探索规则，使用2026-08-06之后新验收的独立分钟资料，比较同事件同模型、压力、剔除极值和等数量随机对照。只有跨时间、跨股票池、完整持续账户和独立账本/重启验证通过，才修改策略。

## Subsequent research

- [New-period data coverage and concentration audit](20270101/dot_jump_new_sample_20270101/report.md)
- [Remote evidence transfer status](UPLOAD_STATUS.md)

- [Earlier independent time-window 2015-2019: frozen jump rule rejection](20270101/dot_jump_backward_20270101/report.md)

- [Market state, breadth transitions and cross-sectional style reversal](20270101/dot_regime_style_20270101/report.md)

- [Industry attribution and diversified sector baskets](20270101/dot_regime_industry_20270101/report.md)

- [Market-state transitions, maturity and state-driven exits](20270101/dot_regime_transition_20270101/report.md)

- [Systemic versus structural market regimes and common-factor falsification](20270101/dot_regime_commonality_20270101/report.md)

- [Walk-forward state-conditioned strategy return, risk and probability response](20270101/dot_strategy_response_20270101/report.md)

- [Industry-local shock and prospective repair confirmation: rejection](20270102/dot_industry_shock_20270102/report.md)

- [Opening liquidity shock and breadth repair: state and clock stability](20270102/dot_open_liquidity_20270102/report.md)

- [Index participation and cross-sectional breadth divergence: fixed catchup and continuation](20270102/dot_participation_20270102/report.md)

- [Acute-dip shock clustering and existing conditional refill: strict paired evidence](20270102/dot_pulse_cluster_20270102/report.md)

- [Acute-dip held-position recovery divergence and early exit rejection](20270102/dot_pulse_exit_divergence_20270102/report.md)

- [Seven ETF minute archives, split-date validation and cross-index pulse mechanics](20270102/dot_etf_expansion_20270102/report.md)

- [Volatility-normalized multi-ETF local pulse and strict minute execution](20270102/dot_etf_risk_scale_20270102/report.md)

- [Late-2026 independent ETF daily proxy: 89 new dates](20270102/dot_etf_new_time_20270102/report.md)

- [Genuine daily ETF market regime and risk budget allocation](20270102/dot_etf_daily_regime_20270102/report.md)

- [True cross-asset ETF regimes: equity, Treasury bonds and gold, round-lot account](20270102/dot_cross_asset_20270102/report.md)

- [Cross-asset equal risk contribution and target-volatility allocation](20270102/dot_cross_asset_risk_20270102/report.md)

- [Pulse cash availability and Treasury overlay collision bounds](20270102/dot_cash_overlay_20270102/report.md)

- [Pre-pulse threshold proximity, failure and continuation states](20270102/dot_pre_pulse_20270102/report.md)

- [Actual pulse source decomposition: cumulative, overnight, intraday](20270102/dot_pulse_origin_20270102/report.md)

- [Pulse capital risk-budget and matched-exposure comparison](20270102/dot_pulse_risk_budget_20270102/report.md)

- [4,422-security independent research universe, late-2026 daily market breadth shock](20270102/dot_wide_daily_20270102/report.md)

- [Market-wide price-limit pressure, hit versus non-hit stocks](20270102/dot_limit_pressure_20270102/report.md)

- [Price-limit pressure first release and duration: reopening mechanism](20270102/dot_limit_release_20270102/report.md)

- [Daily overnight/intraday discovery and gap-up fade reversal](20270102/dot_daily_price_discovery_20270102/report.md)

- [Gap-up fade reversal: independent breadth and two minute execution-clock tests](20270102/dot_gap_fade_minute_20270102/report.md)

- [Wide-universe daily factor and market regime interaction](20270102/dot_wide_factor_state_20270102/report.md)

- [Financial quality and market regime: announcement-date screening](20270102/dot_fundamental_20270102/report.md)

- [Post-announcement operating improvement and market state](20270102/dot_earnings_event_20270102/report.md)

- [Industry leadership and 12/40-session regime portfolios](20270102/dot_industry_leadership_20270102/report.md)

- [Industry-relative salience and cross-sectional reversal](20270102/dot_industry_salience_20270102/report.md)

- [Slow low-volatility strategy: continuous cash-funded daily proxy](20270102/dot_slow_lowvol_20270102/report.md)

- [Walk-forward market-state policy selection with strict gate](20270102/dot_walkforward_policy_20270102/report.md)

- [Slow low-volatility real-minute shares, capacity and cash ledger](20270102/dot_slow_lowvol_minute_20270102/report.md)

- [Isolated execution-window capacity experiment: 10 versus 60 minutes](20270102/dot_slow_lowvol_window_20270102/report.md)

- [New December actual opening-price audit and bear rebound diagnostic](20270102/dot_new_december_20270102/report.md)

- [Systematic beta, idiosyncratic volatility and total volatility](20270102/dot_risk_decomposition_20270102/report.md)

- [Bear pre-pulse salience: historical falsification outside rebound episode](20270102/dot_bear_salience_prepulse_20270102/report.md)

- [Systematic vs idiosyncratic risk in broad-index pulse daily analogue](20270102/dot_pulse_risk_split_20270102/report.md)

- [Original 19 acute-dip events: strict minute systemic-risk candidate replay](20270102/dot_pulse_systemic_minute_20270102/report.md)

- [Cross-asset macro linkage: equity/bond stress and gold defense](20270102/dot_macro_linkage_20270102/report.md)

- [12-hour research session: progress and evidence index](20270102/SESSION_12H_PROGRESS.md)

- [Cross-index ETF dispersion rotation in pulse cash opportunities](20270102/dot_etf_rotation_state_20270102/report.md)

- [Trading amount anomaly, price pressure and market activity state](20270102/dot_activity_price_regime_20270102/report.md)

- [Extreme positive return tail (MAX) and lottery preference controls](20270102/dot_lottery_tail_20270102/report.md)

- [Official TDX full daily archive and rights audit through 2026-12-31](20270102/dot_tdx_daily_20270102/report.md)

- [Frozen rule test on new official December prices](20270102/dot_official_new_december_20270102/report.md)

- [Actual share turnover, size matched and market state research](20270102/dot_share_turnover_size_20270102/report.md)

- [Actual minute trading and capacity of size-matched low turnover](20270102/dot_real_turnover_minute_20270102/report.md)

- [True financial valuation by historical share capital: high valuation underperforms, low valuation not independently robust](20270102/dot_true_value_size_20270102/report.md)

- [Official SSE margin leverage and price market state: timing rules did not beat matched benchmark consistently](20270102/dot_exchange_margin_20270102/report.md)

- [Original 41-minute pulse events matched to real leverage: no robust production gate](20270102/dot_native_pulse_credit_20270102/report.md)

- [Actual jump event stock participation mechanism and original rank](20270102/dot_jump_stock_participation_20270102/report.md)

- [Official 84-month stock margin crowding and market state study](20270102/dot_stock_margin_monthly_20270102/report.md)

- [Official 31-quarter financial data with actual report announcement dates; verified 114164 stock-quarter records](20270102/dot_tdx_fundamental_20270102/report.md)

- [Announcement-timed quarterly improvement, valuation and market regimes; value candidate needs execution](20270102/dot_quarterly_fundamental_states_20270102/report.md)

- [Announcement-timed shareholder-density and concentration changes; avoid interpreting concentration as guaranteed accumulation](20270102/dot_shareholder_structure_20270102/report.md)

- [Actual 672-account quarterly valuation execution; 40-day nonbear value candidate](20270102/dot_quarterly_value_minute_20270102/report.md)

- [Common-pool valuation ablation: 40-day quarterly timeliness not the source of edge](20270102/dot_quarterly_value_ablation_20270102/report.md)

- [Small-capital actual value execution stress and pooled NAV / outlier sensitivity](20270102/dot_quarterly_value_small_stress_20270102/report.md)

- [Extra 2020 and late 2026 official daily tests: mixed value performance and useful bear cash](20270102/dot_quarterly_value_extra_time_20270102/report.md)

- [Actual 504-account market-state dynamic exit failure across timing clocks](20270102/dot_quarterly_value_state_exit_20270102/report.md)

- [Genuine 15-minute source audit through December; daily matches, exact one-minute endpoint mismatches](20270102/dot_sina_15m_source_20270102/report.md)

- [Staggered value sleeves with ring-fenced cash: 504 actual trading accounts](20270102/dot_quarterly_value_staggered_20270102/report.md)

- [Real 15-minute late-period diagnostic for fixed value candidate: absolute loss, bear cash useful](20270102/dot_sina_15m_value_20270102/report.md)

- [Offline V193 exact 50k daily reconstruction and actual 30k/20k capital replays](20270102/dot_pulse_capital_replay_20270102/report.md)

- [Actual two 10k staggered sleeves: round-lot capacity cost](20270102/dot_value_20k_sleeve_20270102/report.md)

- [Official forecast and flash actual announcement date audit: 32924 forecasts and 7882 flashes](20270102/dot_forecast_disclosure_20270102/report.md)

- [Forecast event study: bear turnaround positive reaction candidate and late-period failure](20270102/dot_forecast_event_state_20270102/report.md)

- [Ring-fenced pulse and value portfolio: return-drawdown tradeoff, preserve pulse core](20270102/dot_pulse_value_portfolio_20270102/report.md)

- [Frozen bear-turnaround extra 2020 test: one date, 12-day failure](20270102/dot_forecast_2020_extra_20270102/report.md)

- [1596 actual dip minute paths: financial quality improves some drawdown at return cost, no gate](20270102/dot_pulse_financial_resilience_20270102/report.md)

- [Actual latest daily ST, trading and preclose metadata: 122567 OHLC exact cross-source](20270102/dot_baostock_status_20270102/report.md)

- [LFS-verified 160 additional actual minute tapes: matched bear event return decays and concentration persists](20270102/dot_forecast_turnaround_minute_20270102/report.md)

- [Market-wide valuation and fundamental breadth: extra structural filter not robustly useful](20270102/dot_market_valuation_breadth_20270102/report.md)

- [Frozen new-price rules rerun with verified actual ST and reference, no production promotion](20270102/dot_verified_status_retest_20270102/report.md)

- [Real 5-minute source endpoint limitations and genuine historical industry/index snapshots](20270102/dot_baostock_new_channels_20270102/report.md)

Study 86: Historical industry and index quarterly snapshots: 87 point-in-time-scheduled files, one 499-member CSI500 exception. [Report and aggregate evidence](20270102/dot_dynamic_industry_index_20270102/report.md).

Study 87: 149 bear turnaround events continuous 3/5w cash accounts: only 2–2.6% annualized, no production promotion. [Report and aggregate evidence](20270102/dot_forecast_turnaround_cash_20270102/report.md).

Study 88: Dynamic historical CSI300/500 breadth rotation: continuous net-turnover accounts reject simple momentum and bear cash gate. [Report and aggregate evidence](20270102/dot_dynamic_index_rotation_20270102/report.md).

Study 89: Same-pool dynamic industry value rank versus static classifications: 40-day candidate survives, no robust upgrade. [Report and aggregate evidence](20270102/dot_dynamic_industry_value_20270102/report.md).

Study 90: Persistent bear-to-nonbear transition: promising recent high-volatility path disappears after episode clustering and early-window checks. [Report and aggregate evidence](20270102/dot_regime_duration_transition_20270102/report.md).

Study 91: Actual reported earnings outside previously disclosed forecast range: 9074 events, clustered exact-industry matching rejects robust surprise strategy. [Report and aggregate evidence](20270102/dot_actual_forecast_surprise_20270102/report.md).

Study 92: 84 real monthly valuation and turnover snapshots, exact raw prices; corrected cash flow field definition. [Report and aggregate evidence](20270102/dot_baostock_monthly_valuation_20270102/report.md).

Study 93: Same-pool monthly actual turnover and differing cash-flow valuation comparison: high turnover adverse, low turnover proxy improvement small. [Report and aggregate evidence](20270102/dot_monthly_verified_value_turn_20270102/report.md).

Study 94: Extra 2020 frozen state-duration test: lone persistent-bear exit underperforms ETF at 12 and 20 days. [Report and aggregate evidence](20270102/dot_regime_duration_2020_extra_20270102/report.md).

Study 95: Same-definition actual PB+NCF valuation versus financial reconstruction: small paired improvement, recent concentration remains. [Report and aggregate evidence](20270102/dot_monthly_same_definition_value_20270102/report.md).

Study 96: Real 1697-day overnight reverse-repo rate study: positive conditional cash yield, severe one-session delay risks. [Report and aggregate evidence](20270102/dot_repo_cash_overlay_20270102/report.md).

Study 97: Fee-aware safe multi-calendar-day repo guard: modest added yield, no historical one-session-delay gaps across tested capital conditions. [Report and aggregate evidence](20270102/dot_repo_cash_fee_guard_20270102/report.md).

Study 98: True repo post-15:00 5/15-minute quotes: 36/109 dates per instrument, matched daily OHL and intraday endpoints, daily close VWAP differs. [Report and aggregate evidence](20270102/dot_repo_minute_source_20270102/report.md).

Study 99: Actual post-close repo 5/15m sequential limit simulation, independent late guard sample remains positive, limited overlap with core account. [Report and aggregate evidence](20270102/dot_repo_minute_execution_20270102/report.md).

Study 100: Native cash journal rejects unverified interest and deferred principal; isolated receipt fixtures preserve exact ledger only after maturity. [Report and aggregate evidence](20270102/dot_repo_cash_reconciliation_20270102/report.md).

Study 101: Real overnight funding pressure and term slope: no robust native pulse gate or ETF timing strategy. [Report and aggregate evidence](20270102/dot_funding_stress_pulse_20270102/report.md).

Study 102: 1330 actual dip minute replays reject replacing original total volatility with downside or upside semivariance. [Report and aggregate evidence](20270102/dot_pulse_semivariance_20270102/report.md).

Study 103: Market-state upside/downside semivariance: low-upside-vol 40-day candidate has weak recent outlier-adjusted incremental edge. [Report and aggregate evidence](20270102/dot_semivariance_market_states_20270102/report.md).

Study 104: New actual late-December one-minute source: eight ETF/stock days OHLC match, no new 10:00 pulse, 238 equity bars not native 241. [Report and aggregate evidence](20270102/dot_sina_1m_probe_20270102/report.md).

Study 105: Frozen monthly same-definition value and implied turnover extra 2020 and late-2026 actual close/exit prices: no robust value upgrade. [Report and aggregate evidence](20270102/dot_monthly_value_extra_time_20270102/report.md).

Study 106: Dynamic sector dispersion states: high-dispersion leadership fails to outperform laggards robustly across clocks. [Report and aggregate evidence](20270102/dot_sector_dispersion_regime_20270102/report.md).

Study 107: Native pulse with lagged sector dispersion gate: reject acute-dip skips; jump tiny unstable improvement. [Report and aggregate evidence](20270102/dot_native_pulse_sector_dispersion_20270102/report.md).

Study 108: Small-capital dip seat affordability: first-day fills improve sharply but return falls; no forced cheap-stock substitution. [Report and aggregate evidence](20270102/dot_pulse_affordable_seats_20270102/report.md).

Study 109: Small-capital three/four original high-rank seats: four seats may reduce drawdown, no robust return improvement. [Report and aggregate evidence](20270102/dot_pulse_variable_seats_20270102/report.md).

Study 110: Observed core capital paths: positive historical concentration after deleting best months, but negative rolling years and broad bootstrap uncertainty. [Report and aggregate evidence](20270102/dot_pulse_capital_robustness_20270102/report.md).

Study 111: 139 real one-minute late exit sources and strict whole-day quality guard: initially unresolved corporate actions and incomplete bars. [Report and aggregate evidence](20270102/dot_monthly_late_exit_minute_20270102/report.md).

Study 112: True exit minute window and six issuer dividend notices resolve missing evidence; all normal cost seats settled but three arms negative. [Report and aggregate evidence](20270102/dot_monthly_late_exit_verified_dividends_20270102/report.md).

Study 113: Major universe expansion: 5457 actual monthly observed A-shares, 1053 added; 401310 monthly raw OHLC exact with full historical archive. [Report and aggregate evidence](20270102/dot_all_monthly_universe_20270102/report.md).

Study 114: Expanded historical universe same-source comparison: 1053 added securities do not rescue valuation and low-turnover mechanisms. [Report and aggregate evidence](20270102/dot_full_universe_regime_20270102/report.md).

Study 115: Same selections reproduce exactly; adjustment-disagreement flagged sensitivity confirms no robust expanded-universe upgrade. [Report and aggregate evidence](20270102/dot_full_universe_quality_sensitivity_20270102/report.md).

Study 116: Expanded actual-announcement quarterly financial source: 140472 records, 988 new securities; free cash flow feature evidence. [Report and aggregate evidence](20270102/dot_full_universe_financial_20270102/report.md).

Study 117: Full historical FCF/operating cash value and persistent profitability: no robust nonbear or bear promotion. [Report and aggregate evidence](20270102/dot_full_universe_fcf_regime_20270102/report.md).

Study 118: 41 prior-event full-market actual ST and trading snapshots, 205460 exact prices; broad dip gate promising only as risk-efficiency candidate. [Report and aggregate evidence](20270102/dot_pulse_actual_breadth_source_20270102/report.md).

Study 119: Matched-risk exact date enumeration supports broad dip risk efficiency: native 98.94th percentile, external 92.8th; not independent time validation. [Report and aggregate evidence](20270102/dot_actual_breadth_exposure_calibration_20270102/report.md).

Study 120: Expanded forecast and flash records: 45112 observations, 8325 new-code records with actual dates. [Report and aggregate evidence](20270102/dot_full_universe_forecast_20270102/report.md).

Study 121: 2660 real minute cash-account resets: broad dip based sizing reduces drawdown, early trim weak, full continuous validation required. [Report and aggregate evidence](20270102/dot_actual_breadth_minute_budget_20270102/report.md).

Study 122: 2020 extra 16 genuine ETF raw triggers and prior-market snapshots: all four dips broad, cannot discriminate narrow-dip gate. [Report and aggregate evidence](20270102/dot_pulse_breadth_2020_extra_20270102/report.md).

Study 123: Independent 1053-added-code universe bear turnaround confirmation falsifies prior event: paired 12-day alpha negative. [Report and aggregate evidence](20270102/dot_full_universe_turnaround_event_20270102/report.md).

Study 124: Extra 2020 actual 1m replays: all four dips pass breadth threshold; 12 jump cases fail incremental breadth gate. [Report and aggregate evidence](20270102/dot_actual_breadth_2020_minute_budget_20270102/report.md).

Study 125: Complete V193 23 dip start breadth mapping: four previously omitted dates all narrow, no missing real prior-day quote data. [Report and aggregate evidence](20270102/dot_v193_breadth_extra_20270102/report.md).

Study 126: Exact continuous native account: broad versus narrow acute-down-market cash budget. [Report and aggregate evidence](20270102/dot_v193_breadth_continuous_20270102/report.md).

Study 127: 52-week low and high breadth structural regime, out-of-universe tests. [Report and aggregate evidence](20270102/dot_market_structure_52week_20270102/report.md).

Study 128: All 37 native jump prior-market snapshots; 60/120-day trend gate rejected by external true minute tests. [Report and aggregate evidence](20270102/dot_native_jump_breadth_source_20270102/report.md).

Study 129: Actual IPO dates for all 5457 historical securities; 1698 exact first trading dates. [Report and aggregate evidence](20270102/dot_historical_listing_age_20270102/report.md).

Study 130: Listing-age market regime matched by actual historic industry, cap, liquidity and volatility: no robust trade. [Report and aggregate evidence](20270102/dot_listing_age_regime_20270102/report.md).

Study 131: Real prior-close audit of all 33 major and 84 stratified minor adjustment disputes; 108 verified reference patches. [Report and aggregate evidence](20270102/dot_adjustment_reference_audit_20270102/report.md).

Study 132: Native breadth 15/25 percent neighboring thresholds and higher execution stress: five-percentage-point threshold sensitivity. [Report and aggregate evidence](20270102/dot_v193_breadth_continuous_sensitivity_20270102/report.md).

Study 133: All 898 cross-source adjustment disputes resolved from exact raw prices; 874 reference corrections isolated. [Report and aggregate evidence](20270102/dot_adjustment_reference_full_20270102/report.md).

Study 134: Actual quarterly balance-sheet and working-capital source: 116770 valid rows and 344010 stock-month features. [Report and aggregate evidence](20270102/dot_working_capital_source_20270102/report.md).

Study 135: One-cent reference rounding improves some disputes but fails independent actual monthly validation. [Report and aggregate evidence](20270102/dot_reference_tick_rounding_20270102/report.md).

Study 136: New historical securities actual quote quality: 238 frozen checks, 31 reference patches and true no-limit days. [Report and aggregate evidence](20270102/dot_new_universe_reference_anomalies_20270102/report.md).

Study 137: Corporate cash deterioration regime and financial-buffer stock selection using corrected prices; one concentrated episode. [Report and aggregate evidence](20270102/dot_corporate_liquidity_regime_20270102/report.md).

Study 138: Corporate cash-pressure clustering and fixed year-over-year transition falsify independent state strategy. [Report and aggregate evidence](20270102/dot_corporate_liquidity_transition_20270102/report.md).

Study 139: Smooth non-tuned breadth budget across 20/30/50k native accounts: reject promotion. [Report and aggregate evidence](20270102/dot_v193_breadth_smooth_20270102/report.md).

Study 140: All 22992 frozen value, FCF and listing-age cases replayed on actual 905 reference repairs; negative findings persist. [Report and aggregate evidence](20270102/dot_reference_retest_frozen_20270102/report.md).

Study 141: Actual one-minute ETF holiday liquidity state and regular-weekend controls: no robust tradable return. [Report and aggregate evidence](20270102/dot_holiday_market_state_20270102/report.md).

Study 142: Official SSE option volume and open interest for all 76 prior-event dates: descriptive risk-state, no robust gate. [Report and aggregate evidence](20270102/dot_sse_option_pulse_state_20270102/report.md).

Study 143: Official CFFEX futures and options actual 76 prior dates; reconstructed 30-day basis, settlement and traded-close ATM IV. [Report and aggregate evidence](20270102/dot_cffex_market_features_20270102/report.md).

Study 144: Real CFFEX implied-vs-realized volatility and 30-day basis pulse gates: no robust promotion. [Report and aggregate evidence](20270102/dot_cffex_pulse_state_20270102/report.md).

Study 145: Real CFFEX 25-delta tail skew and 30/60-day volatility term structure; settlement/traded consistency. [Report and aggregate evidence](20270102/dot_cffex_skew_term_20270102/report.md).

Study 146: Real option skew and 30/60-day inversion pulse gating rejected across native and independent-minute pools. [Report and aggregate evidence](20270102/dot_cffex_skew_pulse_20270102/report.md).

Study 147: New public genuine late-2026 241-minute source: 53 ETF days with exact daily OHLC and cross-source trigger agreement. [Report and aggregate evidence](20270102/dot_ths_minute_probe_20270102/report.md).

Study 148: 112 late genuine minute files covering original 105 and 7 ETFs; all 5427 stock-days exact daily OHLC, complete from Nov16. [Report and aggregate evidence](20270102/dot_ths_native_late_minute_20270102/report.md).

Study 149: First genuinely new V312 frozen complete dip November 19: five-wan +4.936%, joint +3.890%; three-wan correctly remains unfilled. [Report and aggregate evidence](20270102/dot_ths_v312_late_round_20270102/report.md).

Study 150: Exact single-round zero-lot budget rescue: original five ranks, 19 historical and one new dip, 240 paths; conditional mechanism not ready for production.. [Report and aggregate evidence](20270102/dot_zero_lot_rescue_reset_20270102/report.md).

Study 151: 359 actual weekly cross-market reference snapshots; 1.713m exact traded OHLC and 2304 additional reference corrections.. [Report and aggregate evidence](20270102/dot_weekly_actual_market_20270102/report.md).

Study 152: Actual 1697-day four-index spot source verified against local market history.. [Report and aggregate evidence](20270102/dot_cffex_spot_index_source_20270102/report.md).

Study 153: Actual weekly market-state repair/deterioration, 30,840 forward paths; promising repair effect fails independent clocks.. [Report and aggregate evidence](20270102/dot_weekly_state_transition_20270102/report.md).

Study 154: Seven original/disjoint stock pools; 1,064 minute paths, zero-lot rescue fails independent historical replication.. [Report and aggregate evidence](20270102/dot_zero_lot_rescue_external_20270102/report.md).

Study 155: Predetermined walk-forward state strategy selector; low conviction, no reliable independent-clock improvement.. [Report and aggregate evidence](20270102/dot_weekly_state_adaptive_20270102/report.md).

Study 156: Full actual SSE daily option activity 2020–2026: 1697 dates and verified 6171 product rows.. [Report and aggregate evidence](20270102/dot_sse_option_daily_20270102/report.md).

Study 157: Annual out-of-time option activity plus price forecasts: no robust incremental pulse prediction on 2020–Aug 2026 history.. [Report and aggregate evidence](20270102/dot_option_risk_forecast_20270102/report.md).

Study 158: Actual 42 pulse starting budgets: five-lot feasibility is capital- and state-dependent, not a guaranteed fill.. [Report and aggregate evidence](20270102/dot_native_capital_feasibility_20270102/report.md).

Study 159: 53 newly verified 2026 late minute dates give limited option-risk forecast benefit for dips, not enough new events.. [Report and aggregate evidence](20270102/dot_option_risk_late_validation_20270102/report.md).

Study 160: 1353-day original continuous accounts: zero-lot rescue only changes 2k small-capital paths; no robust general promotion.. [Report and aggregate evidence](20270102/dot_zero_lot_rescue_continuous_20270102/report.md).

Study 161: All 1697 official CFFEX daily contract files captured and hash-verified.. [Report and aggregate evidence](20270102/dot_cffex_daily_market_20270102/report.md).

Study 162: Full historical futures basis and option IV: 916,986 contract rows; verified coverage, 14 missing OHLC records flagged.. [Report and aggregate evidence](20270102/dot_cffex_full_feature_20270102/report.md).

Study 163: Full real IO 30/60-day term and 25-delta skew coverage and settlement-vs-close checks.. [Report and aggregate evidence](20270102/dot_cffex_full_skew_20270102/report.md).

Study 164: True 30-day realized risk forecasting: same-date annual OOT, HAR price better QLIKE than actual option features.. [Report and aggregate evidence](20270102/dot_derivatives_realized_risk_forecast_20270102/report.md).

Study 165: Derivative-informed weekly market states: tail losses improve with half exposure but no robust return increment.. [Report and aggregate evidence](20270102/dot_derivatives_weekly_state_policy_20270102/report.md).

Study 166: Previously frozen local ETF jump on 44 new actual common minute dates; one noncash candidate, not independent cash-overlay support.. [Report and aggregate evidence](20270102/dot_ths_etf_local_late_validation_20270102/report.md).

Study 167: 14 actual-traded records with unverifiable OHLC on two dates; conservative quarantine leaves all 927 risk-forecast observations unchanged.. [Report and aggregate evidence](20270102/dot_cffex_conflict_audit_20270102/report.md).

Study 168: Actual CSI300 underlying risk calibration: price HAR outperforms trailing risk and no robust whole-history IV increment.. [Report and aggregate evidence](20270102/dot_index_volatility_calibration_20270102/report.md).

Study 169: 3/12-trading-day calibrated price HAR improves held-horizon risk forecasts over trailing20 in common actual index dates.. [Report and aggregate evidence](20270102/dot_horizon_native_risk_forecast_20270102/report.md).

Study 170: Liquidity-disruption market state with 15,466 matched high/low illiquidity pairs, no robust strategy response.. [Report and aggregate evidence](20270102/dot_amihud_liquidity_state_20270102/report.md).

Study 171: Official Shenzhen aggregate margin 1697 dates queried, 1696 actual published, one unpublished day retained missing.. [Report and aggregate evidence](20270102/dot_szse_margin_source_20270102/report.md).

Study 172: Actual Shanghai/Shenzhen relative financing rotation: continuous equity allocation underperforms equal benchmark.. [Report and aggregate evidence](20270102/dot_cross_exchange_credit_rotation_20270102/report.md).

Study 173: Independent actual 192 bond/gold ETF trading-day minute grids; all daily OHLC and trading totals match.. [Report and aggregate evidence](20270102/dot_ths_cross_asset_minute_20270102/report.md).

Study 174: Forward-only four latent market states with actual seven ETF listing coverage; descriptive risk value, no profitable equity timing.. [Report and aggregate evidence](20270102/dot_filtered_market_regime_hmm_20270102/report.md).

Study 175: Previous-close latent states against 385 actual-minute native/external pulse paths; conditional risk effects lack independent robustness.. [Report and aggregate evidence](20270102/dot_hmm_native_pulse_state_20270102/report.md).

Study 176: Actual bond ETF cash overlay before verified native 2026 dip: 24 paths, two cash collisions, pressure and minimum lot invalidate safe-overlay benefit.. [Report and aggregate evidence](20270102/dot_ths_cash_overlay_compatibility_20270102/report.md).

Study 177: Exact 8 continuous native accounts show statistically better risk forecasts do not improve trading budget; retain native timing.. [Report and aggregate evidence](20270102/dot_native_horizon_risk_budget_20270102/report.md).

Study 178: New 2026-11-19 972-stock actual open-state ranking: all seven disjoint historical pools proven stable before future bar download.. [Report and aggregate evidence](20270102/dot_ths_external_late_rank_20270102/report.md).

Study 179: Seven independently frozen stock groups in new real 2026-11-19 dip; 210 exact paths all settled and 1654 fills audited.. [Report and aggregate evidence](20270102/dot_ths_external_late_replay_20270102/report.md).

Study 180: Historical seven-stock-pool diversified high-volatility basket: 1,064 true minute paths, return and risk gains not robust.. [Report and aggregate evidence](20270102/dot_dip_diversified_basket_20270102/report.md).

Study 181: 61 actual pre-entry daily reference snapshots for the independent diversified basket, 27 newly fetched.. [Report and aggregate evidence](20270102/dot_external_late_60day_reference_20270102/report.md).

Study 182: Independent actual seven-group diversification validation: correlation falls, five-capital returns decline in every changed group.. [Report and aggregate evidence](20270102/dot_dip_diverse_late_20270102/report.md).

Study 183: Exact original closed-clock continuous mode isolation: neither dip-only nor jump-only outperforms both modes.. [Report and aggregate evidence](20270102/dot_native_mode_isolation_20270102/report.md).

Study 184: Removing one mode's original clock lock: dip-only gains no new dip entries; jump-only adds opportunities but weakens return/risk.. [Report and aggregate evidence](20270102/dot_native_mode_unlock_20270102/report.md).

Study 185: Prior-only quantile/volatility adaptive thresholds: exact original continuous quantile variants sharply lower returns; volatility initially blocked by issuer listing guard.. [Report and aggregate evidence](20270102/dot_native_adaptive_trigger_20270102/report.md).

Study 186: Issuer-confirmed 000625 2021-07-01 new share availability resolves actual alternate threshold replay; volatility trigger still fails.. [Report and aggregate evidence](20270102/dot_adaptive_trigger_listing_verified_20270102/report.md).

Study 187: Actual new native cash + genuine post-close repo quotes: safety-and-fee gate no historical collision but very small benefit.. [Report and aggregate evidence](20270102/dot_repo_actual_late_cash_validation_20270102/report.md).

Study 188: Independent original cash ledger confirms existing 20% ordinary dividend netting and conservative archived payment delay.. [Report and aggregate evidence](20270102/dot_native_dividend_tax_audit_20270102/report.md).

Study 189: Independent 40 continuous true-minute equity reconstructions; 25,776 fills, actual peak-to-trough risk differs from end-of-day.. [Report and aggregate evidence](20270102/dot_native_actual_minute_risk_20270102/report.md).

Study 190: Issuer-verified bonus-share tax correction: exact six continuous accounts; final equity lower 6/12/18 yuan, all original fills unchanged.. [Report and aggregate evidence](20270102/dot_native_stock_bonus_tax_20270102/report.md).

Study 191: New broad-dip breadth independently verified at 11%; 56 exact reduced-risk paths show full native budget retains value.. [Report and aggregate evidence](20270102/dot_late_breadth_native_validation_20270102/report.md).

Study 192: Actual 10:00 cross-stock breadth differentiates repair versus continuing shock; no stable incremental budget gate.. [Report and aggregate evidence](20270102/dot_intraday_breadth_transition_pulse_20270102/report.md).

Study 193: Documented normal public quote protocol gap probe fails both ordinary handshakes; no invented historical minute rows.. [Report and aggregate evidence](20270102/dot_tdx_public_minute_probe_20270102/report.md).

Study 194: Exact FIFO original market-mode profit attribution, including exit-day holdings and dividends; dip dominates but jump contributes in actual continuous path.. [Report and aggregate evidence](20270102/dot_native_mode_profit_attribution_20270102/report.md).

Study 195: Interim historical acceptance decision matrix and comparable risk frontier; original strategy remains baseline after six hours of independent evidence.. [Report and aggregate evidence](20270102/dot_interim_acceptance_matrix_20270102/report.md).

Study 196: Same-date market state arm learnability diagnostics: hindsight opportunity exists, limited independent training dates prevent robust deployment.. [Report and aggregate evidence](20270102/dot_market_state_policy_oracle_20270102/report.md).

Study 197: 原始席位整手可买性保持的剩余风险预算. [Report and aggregate evidence](20270102/dot_native_affordability_preserving_risk_20270102/report.md).

Study 198: 一手保留剩余预算9账户真实分钟风险复核. [Report and aggregate evidence](20270102/dot_lot_residual_actual_minute_risk_20270102/report.md).

Study 199: 剩余预算60个原生同钟事件的真正配对鲁棒性. [Report and aggregate evidence](20270102/dot_lot_residual_paired_episode_20270102/report.md).

Study 200: 公开发行人证据确认原参考价的配股、特别分红与差异化除息遗漏. [Report and aggregate evidence](20270102/dot_native_reference_issuer_exceptions_20270102/report.md).

Study 201: 急跌真实分钟选股：拆分隔夜与日内波动是否优于总波动. [Report and aggregate evidence](20270102/dot_pulse_intraday_overnight_rank_20270102/report.md).

Study 202: 两件发行人上市日及股息保守税费修正、同1596路径重放. [Report and aggregate evidence](20270102/dot_pulse_intraday_overnight_verified_actions_20270102/report.md).

Study 203: 原急跌急涨阈值±0.1百分点的8个真实连续账户稳健性. [Report and aggregate evidence](20270102/dot_native_fixed_threshold_neighborhood_20270102/report.md).

Study 204: 急涨边缘2.5–2.6%真实38日期7股池配对风险诊断. [Report and aggregate evidence](20270102/dot_jump_threshold_external_margin_20270102/report.md).

Study 205: 急涨2.6%候选延伸2万/3万实际资金验证. [Report and aggregate evidence](20270102/dot_native_jump_threshold_multicap_20270102/report.md).

Study 206: 急涨阈值15账户实际241分钟独立风险与账本复核. [Report and aggregate evidence](20270102/dot_jump_threshold_actual_minute_risk_20270102/report.md).

Study 207: 佛燃能源实际转增上市核验与急涨边缘分档. [Report and aggregate evidence](20270102/dot_jump_threshold_verified_margin_20270102/report.md).

Study 208: 真实53个独立旧档之后10am急涨阈值时钟核验. [Report and aggregate evidence](20270102/dot_late_exact_jump_threshold_clock_20270102/report.md).

Study 209: 原一分钟缺口的真实15分钟宽基边缘事件定位. [Report and aggregate evidence](20270102/dot_jump_threshold_late_15m_proxy_20270102/report.md).

Study 210: 2020较早真实时间急涨2.5与2.6候选对照，新增反例. [Report and aggregate evidence](20270102/dot_jump_threshold_2020_time_extension_20270102/report.md).

Study 211: 海鸥住工差异化除权与股份真实上市日补证，2020全部路径结清. [Report and aggregate evidence](20270102/dot_jump_threshold_2020_verified_entitlement_20270102/report.md).

Study 212: 10个真实急涨边缘日期的严格先前已结清证据门控. [Report and aggregate evidence](20270102/dot_jump_margin_prequential_guard_20270102/report.md).

Study 213: 仅前序证据成熟后从2025-09-01启用2.6%的3原生账户. [Report and aggregate evidence](20270102/dot_native_prequential_jump_activation_20270102/report.md).

Study 214: V328历史验收六必要条件与独立分钟数据交叉核对. [Report and aggregate evidence](20270102/dot_v328_historical_acceptance_handoff_20270102/report.md).

Study 215: 2020–2026全1697交易日真实公开点时交易状态日源完整采集. [Report and aggregate evidence](20270102/dot_full_daily_actual_market_source_20270102/report.md).

Study 216: 真实全市场日频数据独立TDX价格与状态质量审计. [Report and aggregate evidence](20270102/dot_full_daily_actual_market_20270102/report.md).

Study 217: 完整实际日源安全日期序列化及数值零变更证明. [Report and aggregate evidence](20270102/dot_actual_daily_safe_serialization_20270102/report.md).

Study 218: 新公开5分钟ETF源补齐2026年末7基金真实历史. [Report and aggregate evidence](20270102/dot_baostock_5m_etf_full_20270102/report.md).

Study 219: 新真实5分钟ETF独立核验及2026年末4个开轮时钟. [Report and aggregate evidence](20270102/dot_baostock_5m_etf_full_audit_20270102/report.md).

Study 220: 全真实日频点时市场六状态和5个选股因子的初步验证. [Report and aggregate evidence](20270102/dot_actual_daily_state_strategy_20270102/report.md).

Study 221: 真实点时日频先前60日β残差动量/反转机制. [Report and aggregate evidence](20270102/dot_daily_residual_rotation_state_20270102/report.md).

Study 222: 各市场状态个股择时公式：波动收缩突破、回踩修复、震荡反弹. [Report and aggregate evidence](20270102/dot_daily_state_stock_setup_20270102/report.md).

Study 223: 全真实市场宽度驱动大盘/中盘ETF动态轮换80账户. [Report and aggregate evidence](20270102/dot_daily_breadth_etf_size_rotation_20270102/report.md).

Study 224: 真实全市场宽度与旧参考估算的误差分解和状态稳定性. [Report and aggregate evidence](20270102/dot_actual_breadth_measurement_stability_20270102/report.md).

Study 225: 完整真实ST与停牌状态核查原生选股/成交/持股. [Report and aggregate evidence](20270102/dot_actual_st_native_signal_audit_20270102/report.md).

Study 226: 105原生股池1437日真实参考价完整复核及4账户重放. [Report and aggregate evidence](20270102/dot_native_actual_reference_repair_20270102/report.md).

Study 227: 真实市场宽度与上午确认解释10个边缘急涨日. [Report and aggregate evidence](20270102/dot_jump_margin_market_confirmation_20270102/report.md).

Study 228: 50日期七股池以真实非ST及实际前收修正后完整分钟再验证. [Report and aggregate evidence](20270102/dot_jump_threshold_point_in_time_st_ref_20270102/report.md).

Study 229: 整合实际参考价和发行人现金红股税后的2.6候选六账户. [Report and aggregate evidence](20270102/dot_native_jump_threshold_actual_reference_tax_20270102/report.md).

Study 230: 真实5分钟悲观成交下大中盘ETF状态轮换160账户反证. [Report and aggregate evidence](20270102/dot_etf_size_rotation_true_5m_execution_20270102/report.md).

Study 231: 真实5分钟低换手20/40日及连续状态确认ETF轮换. [Report and aggregate evidence](20270102/dot_etf_state_persistent_low_turnover_20270102/report.md).

Study 232: 原105股2026年8月7日至年末99日真实5分钟源完整采集. [Report and aggregate evidence](20270102/dot_baostock_5m_native_stock_gap_20270102/report.md).

Study 233: 99日原105+ETF真实5分钟质量及新4开轮原股池排名. [Report and aggregate evidence](20270102/dot_baostock_5m_native_stock_gap_audit_20270102/report.md).

Study 234: 2026年末真实5分钟四轮宽基脉冲16完整保守模拟. [Report and aggregate evidence](20270102/dot_native_late_true_5m_rounds_20270102/report.md).

Study 235: 41原历史真实一分钟事件在同5分钟执行器上的粒度校准. [Report and aggregate evidence](20270102/dot_native_old_true_5m_calibration_20270102/report.md).

Study 236: 两真正新窄宽度急跌5分钟风险预算及同风险对照. [Report and aggregate evidence](20270102/dot_native_late_5m_breadth_budget_20270102/report.md).

Study 237: 原19急跌真实5分钟同执行器宽度预算历史校准. [Report and aggregate evidence](20270102/dot_native_old_5m_breadth_budget_20270102/report.md).

Study 238: Actual historical valuation and quality state strategies fail robustness. [Report and aggregate evidence](20270102/dot_actual_daily_value_quality_state_20270102/report.md).

Study 239: Expanding out-of-time market-state forecasts. [Report and aggregate evidence](20270102/dot_actual_daily_state_transition_forecast_20270102/report.md).

Study 240: Mature-label rolling frequencies versus complicated tail models. [Report and aggregate evidence](20270102/dot_actual_state_transition_prior_calibration_20270102/report.md).

Study 241: True cross-stock correlation state and matched policy. [Report and aggregate evidence](20270102/dot_actual_market_synchronization_state_20270102/report.md).

Study 242: Independent cross-pool actual five-minute source and frozen targets. [Report and aggregate evidence](20270102/dot_late_5m_external_narrow_source_20270102/report.md).

Study 243: Actual cross-pool five-minute source audit and corporate events. [Report and aggregate evidence](20270102/dot_late_5m_external_narrow_audit_20270102/report.md).

Study 244: External cross-pool confirmation of narrow-acute downside budget. [Report and aggregate evidence](20270102/dot_late_5m_external_breadth_budget_20270102/report.md).

Study 245: Large official reference differences predominantly first observed listing session. [Report and aggregate evidence](20270102/dot_actual_daily_reference_large_conflict_audit_20270102/report.md).

Study 246: Actual daily close-location and liquidity absorption state strategy. [Report and aggregate evidence](20270102/dot_actual_liquidity_absorption_state_20270102/report.md).

Study 247: Nonduplicated cross-resolution and external narrow-dip evidence ledger. [Report and aggregate evidence](20270102/dot_breadth_budget_multisource_evidence_20270102/report.md).

Study 248: Listing-age and continuity sensitivity of real market breadth. [Report and aggregate evidence](20270102/dot_actual_listing_age_breadth_stability_20270102/report.md).

Study 249: Past-only uncertainty-aware market-state strategy ensembles. [Report and aggregate evidence](20270102/dot_actual_daily_state_uncertainty_ensemble_20270102/report.md).

Study 250: Prior-close partial profit taking, trailing protection and calendar exit. [Report and aggregate evidence](20270102/dot_true_5m_dip_partial_exit_20270102/report.md).

Study 251: Exact continuous native budget with rolling matured tail frequencies. [Report and aggregate evidence](20270102/dot_native_mature_tail_risk_budget_20270102/report.md).

Study 252: Historical index constituent snapshot source and completeness. [Report and aggregate evidence](20270102/dot_actual_index_constituent_source_20270102/report.md).

Study 253: Independent exchange check of 2026 historical constituent changes. [Report and aggregate evidence](20270102/dot_actual_constituent_official_crosscheck_20270102/report.md).

Study 254: Historical constituent breadth versus latest-membership hindsight. [Report and aggregate evidence](20270102/dot_actual_index_constituent_audit_20270102/report.md).

Study 255: ETF allocation by observed internal historical index breadth. [Report and aggregate evidence](20270102/dot_actual_constituent_breadth_etf_state_20270102/report.md).

Study 256: Dynamic observed index stock pool versus native fixed105. [Report and aggregate evidence](20270102/dot_actual_constituent_pulse_stock_selection_20270102/report.md).

Study 257: Index membership upgrades and downgrades with matched controls. [Report and aggregate evidence](20270102/dot_actual_constituent_membership_transition_state_20270102/report.md).

Study 258: New public actual five-minute individual-stock coverage back to 2020. [Report and aggregate evidence](20270102/dot_baostock_historical_stock_5m_probe_20270102/report.md).

Study 259: Official stale-membership counterexample and strict pre-outcome freshness gate. [Report and aggregate evidence](20270102/dot_actual_constituent_freshness_gate_20270102/report.md).

Study 260: Strict fresh historical index-state ETF integer execution and settlement audit. [Report and aggregate evidence](20270102/dot_actual_constituent_etf_true_5m_20270102/report.md).

Study 261: 2020 original stock pool actual aggregated five-minute comparison. [Report and aggregate evidence](20270102/dot_2020_original_true_5m_pulse_calibration_20270102/report.md).

Study 262: Actual full-market dynamic industry breadth and conditional stock selection. [Report and aggregate evidence](20270102/dot_actual_dynamic_industry_breadth_state_20270102/report.md).

Study 263: Transparent historical liquidity and estimated-cap size cohorts. [Report and aggregate evidence](20270102/dot_actual_size_cohort_breadth_20270102/report.md).

Study 264: Transparent size cohort pulse stock selection daily proxy. [Report and aggregate evidence](20270102/dot_actual_size_cohort_pulse_selection_20270102/report.md).

Study 265: Size-participation divergence and recovery ETF daily screen. [Report and aggregate evidence](20270102/dot_actual_size_cohort_divergence_etf_20270102/report.md).

Study 266: True five-minute size cohort ETF selection and integer ledger. [Report and aggregate evidence](20270102/dot_actual_size_cohort_etf_true_5m_20270102/report.md).

Study 267: Independent broad-dip counterexample to size-cohort risk-budget substitution. [Report and aggregate evidence](20270102/dot_size_cohort_breadth_paired_evidence_20270102/report.md).

Study 268: Actual historical afternoon decision and execution quote source. [Report and aggregate evidence](20270102/dot_actual_afternoon_state_native_source_20270102/report.md).

Study 269: New afternoon repair breakout fade and persistent downside state test. [Report and aggregate evidence](20270102/dot_actual_afternoon_intraday_market_state_20270102/report.md).

Study 270: Actual historical round-lot minimum capital diagnostic versus narrow size budget. [Report and aggregate evidence](20270102/dot_pulse_capital_minimum_viability_20270102/report.md).

Study 271: Frozen dynamic historical pulse targets before future five-minute fixtures. [Report and aggregate evidence](20270102/dot_historical_constituent_target_freeze_20270102/report.md).

Study 272: Issuer-confirmed cash corporate actions across frozen dynamic stock targets. [Report and aggregate evidence](20270102/dot_historical_constituent_action_audit_20270102/report.md).

Study 273: Past-only percentile calibrated afternoon states. [Report and aggregate evidence](20270102/dot_actual_afternoon_adaptive_state_20270102/report.md).

Study 274: Exact native continuous comparison of full-market and size cohort risk states. [Report and aggregate evidence](20270102/dot_native_size_cohort_breadth_budget_20270102/report.md).

Study 275: 最低三席可交易性门槛的独立真实分钟检验. [Report and aggregate evidence](20270102/dot_narrow_budget_minimum_seat_gate_20270102/report.md).

Study 276: 原策略逐笔同金额同时间宽基市场收益归因. [Report and aggregate evidence](20270102/dot_native_matched_market_attribution_20270102/report.md).

Study 277: 事前60/120日市场风格暴露与原持仓残差归因. [Report and aggregate evidence](20270102/dot_native_pulse_lagged_factor_attribution_20270102/report.md).

Study 278: 同原脉冲市场时钟真实整手ETF控制组. [Report and aggregate evidence](20270102/dot_native_pulse_integer_etf_control_20270102/report.md).

Study 279: 三宽基ETF基金管理人正式净值与市场溢折价口径核查. [Report and aggregate evidence](20270102/dot_etf_nav_share_source_20270102/report.md).

Study 280: 官方ETF净值溢折价拥挤状态的独立跨时钟研究. [Report and aggregate evidence](20270102/dot_etf_premium_market_state_20270102/report.md).

Study 281: 历史动态指数股池完整真实五分钟原始源下载. [Report and aggregate evidence](20270102/dot_historical_constituent_true_5m_source_20270102/report.md).

Study 282: 多候选相关性与家族多重检验：原脉冲同日严格证据. [Report and aggregate evidence](20270102/dot_pulse_multi_hypothesis_acceptance_20270102/report.md).
Study 283: 历史指数和透明规模双状态共识与原脉冲优先级. [Report and aggregate evidence](20270102/dot_market_state_consensus_priority_20270102/report.md).
Study 284: 独立防御资金袖与原脉冲互不争用：同总本金历史回放. [Report and aggregate evidence](20270102/dot_segregated_defensive_reserve_20270102/report.md).
Study 285: 市场状态策略验收证据强度与独立样本规划. [Report and aggregate evidence](20270102/dot_pulse_evidence_power_planning_20270102/report.md).
Study 286: 官方基金净值历史锚定的急涨/急跌状态判别. [Report and aggregate evidence](20270102/dot_nav_anchored_pulse_state_20270102/report.md).
Study 287: 官方基金历史市场规模批量导出及份额量化精度校准. [Report and aggregate evidence](20270102/dot_sse_etf_size_history_alt_20270102/report.md).
Study 288: 深市官方创业板ETF全历史份额与风险预测. [Report and aggregate evidence](20270102/dot_growth_etf_creation_risk_state_20270102/report.md).
Study 289: 三宽基清算份额承接、扩张、赎回状态与原策略验证. [Report and aggregate evidence](20270102/dot_cross_index_etf_creation_state_20270102/report.md).
Study 290: 剔除价格与溢价反应后的意外ETF创设流量. [Report and aggregate evidence](20270102/dot_etf_creation_surprise_state_20270102/report.md).
Study 291: 同指数不同基金管理人精确交易所份额确认反例. [Report and aggregate evidence](20270102/dot_exact_etf_issuer_share_confirmation_20270102/report.md).
Study 292: 七股池跨时间留一池的真正事前成熟选择机制. [Report and aggregate evidence](20270102/dot_pulse_pool_transfer_prequential_20270102/report.md).
Study 293: ETF折溢价与份额申赎时序：54个独立事件216条匹配路径，份额可解释但未来价格不可预测. [Report and aggregate evidence](20270102/dot_etf_premium_creation_leadlag_20270102/report.md).
Study 294: 沪深300跨交易所发行人申赎因子：共同变化与分歧的样本外方向、风险检验. [Report and aggregate evidence](20270102/dot_hs300_cross_exchange_share_dispersion_20270102/report.md).
Study 295: 五万元分离金债储备：1353实际原股票日度标记及91.7万时序对严格分钟风险界. [Report and aggregate evidence](20270102/dot_defensive_reserve_daily_risk_bounds_20270102/report.md).
Study 296: 五万元固定资金分层与原生双账户控制：防御资产不能无限加重. [Report and aggregate evidence](20270102/dot_capital_partition_defense_state_20270102/report.md).
Study 297: 防御储备跨61次真实5分钟脉冲状态的转移检验，黄金长期收益并非脉冲期保护. [Report and aggregate evidence](20270102/dot_defensive_reserve_true_5m_event_transfer_20270102/report.md).
Study 298: 按真实急涨急跌空仓状态切换独立防御资金：事前状态可知且交易成本否定频繁切换. [Report and aggregate evidence](20270102/dot_native_state_specific_reserve_carry_20270102/report.md).
Study 299: 深交所三宽基ETF清算份额2020–2026官方完整5091记录，390原响应压缩存证. [Report and aggregate evidence](20270102/dot_szse_etf_share_history_20270102/report.md).
Study 300: 冻结三宽基份额状态的完整跨交易所互证：168410日频路径、61真实脉冲日期. [Report and aggregate evidence](20270102/dot_cross_index_etf_creation_confirmation_20270102/report.md).
Study 301: 申赎创设急涨门控转移至60个原实际一分钟连续事件：正收益机会损失反证. [Report and aggregate evidence](20270102/dot_creation_gate_actual_native_episode_transfer_20270102/report.md).
Study 302: 冻结动态指数股票池首轮整手可买性：小本金中证500普遍改善但新急跌反例. [Report and aggregate evidence](20270102/dot_dynamic_constituent_lot_feasibility_20270102/report.md).
Study 303: 融资杠杆与ETF创设两种需求来源共识：扩张收缩承接分配状态再遭实证反证. [Report and aggregate evidence](20270102/dot_credit_creation_consensus_20270102/report.md).
Study 304: 303份研究目录完整性、144份压缩证据及云端待传包独立SHA审计. [Report and aggregate evidence](20270102/dot_research_archive_integrity_20270102/report.md).
Study 305: 六行业ETF新增10179真实日线及逐项发行人权息核验，发现军工供应商虚假1:4拆分. [Report and aggregate evidence](20270102/dot_sector_etf_actual_daily_source_20270102/report.md).
Study 306: 六行业ETF独立局部冲击修复与领涨分化状态：113568实际日价代理路径未通过. [Report and aggregate evidence](20270102/dot_sector_etf_local_shock_state_20270102/report.md).
Study 307: 六行业低换手连续整手账户960路径：收益与风险未超越现金或静态. [Report and aggregate evidence](20270102/dot_sector_etf_continuous_allocation_20270102/report.md).
Study 308: 六行业与沪深300晚段真实5/15分钟分别40/117共同交易日通过严格源审计. [Report and aggregate evidence](20270102/dot_sector_etf_late_intraday_source_20270102/report.md).
Study 309: 冻结行业ETF状态的晚段真实5/15分整手压力成交：15456路径全结算但收益反证. [Report and aggregate evidence](20270102/dot_sector_etf_late_execution_transfer_20270102/report.md).
Study 310: 供应商虚假份额拆分污染市场状态、排序与模拟资产净值的因果反例. [Report and aggregate evidence](20270102/dot_sector_false_action_state_sensitivity_20270102/report.md).
Study 311: 真实六行业ETF系统性急跌预算反证：同全市场宽度不同，11/19错误减仓. [Report and aggregate evidence](20270102/dot_sector_systemic_dip_budget_20270102/report.md).
Study 312: 独立金债储备四ETF晚段真实5分41日完整、15分121共同日通过审计. [Report and aggregate evidence](20270102/dot_reserve_etf_late_intraday_source_20270102/report.md).
Study 313: 真实金债5/15分钟与晚四原脉冲轮次合并：风险边界改善但机会成本确认. [Report and aggregate evidence](20270102/dot_reserve_actual_late_pulse_risk_20270102/report.md).
Study 314: 电脑离线时用公开固定源恢复44日期动态股池440席实际参考价与16发行人事件. [Report and aggregate evidence](20270102/dot_dynamic_constituent_daily_reference_independent_20270102/report.md).
Study 315: 动态股池258只历史供应商交易状态独立交叉核验，严格不混同实际点时认证. [Report and aggregate evidence](20270102/dot_dynamic_constituent_vendor_status_crosscheck_20270102/report.md).
Study 316: 动态股池44真实宽基10点信号与第3日追加确认独立一分钟源全部一致. [Report and aggregate evidence](20270102/dot_dynamic_constituent_independent_etf_clock_20270102/report.md).
Study 317: 第三日恢复确认追加的事前宽度/行业修复机制：已有原确认的后续收益价值及单日反例. [Report and aggregate evidence](20270102/dot_pulse_refill_repair_confirmation_20270102/report.md).
Study 318: 新动态股池原始分钟极值来源偏差：2020年244股票日范围向内收缩. [Report and aggregate evidence](20270102/dot_actual_minute_intraday_extrema_crosscheck_20270102/report.md).
Study 319: 1010真实报价席位精确分金额整手门槛：临界少1分浮点模型误判736次. [Report and aggregate evidence](20270102/dot_lot_capital_exact_fen_boundary_20270102/report.md).
Study 320: 红股税纠正后的分离金债储备条件风险与滚动/区块回放稳定性，不锁定黄金历史赢家. [Report and aggregate evidence](20270102/dot_reserve_tax_adjusted_paired_stability_20270102/report.md).
Study 321: 独立真实一分钟动态历史股池阶段性127股源：522实际5分结算，严格9日期不证稳健替代. [Report and aggregate evidence](20270102/dot_dynamic_constituent_execution_interim_20270102/report.md).
Study 322: 四晚段动态股池独立真实分时源与光迅除权补证：11/19真5分完整组未验证. [Report and aggregate evidence](20270102/dot_dynamic_constituent_late_sina_20270102/report.md).
Study 323: 晚段动态历史股池严格可用15分组真实区间整手反证，不能冒充11/19五分. [Report and aggregate evidence](20270102/dot_dynamic_constituent_late_15m_execution_20270102/report.md).
Study 324: 1694实际10点宽基时钟分价格刻度精度：4个原事件仅一刻度差，最佳急跌不可随意滤掉. [Report and aggregate evidence](20270102/dot_pulse_clock_tick_robustness_20270102/report.md).
Study 325: 原空仓时钟状态机历史验证60/60精确复现，1660启动窗口不等于独立开轮. [Report and aggregate evidence](20270102/dot_historical_clock_uncertainty_coverage_20270102/report.md).
Study 326: 离线待上传归档：6份分包逐项校验、恢复和幂等验证. [Report and aggregate evidence](20270102/dot_pending_git_transfer_integrity_20270102/report.md).

Study 327: 本地历史动态股池五分钟数据完整性与真实日线审计. [Report and aggregate evidence](20270102/dot_historical_constituent_true_5m_audit_20270102/report.md).

Study 328: 本地历史动态真实五分钟历史成交：1640路径全结算，严格时效双池29日. [Report and aggregate evidence](20270102/dot_historical_constituent_true_5m_execution_20270102/report.md).

Study 329: 本地动态股池严格高低及异常报价分层：状态选池优势消失. [Report and aggregate evidence](20270102/dot_historical_constituent_true_5m_strict_evaluation_20270102/report.md).

Study 330: 独立公开真实一分钟全281股：440冻结席位、137万条实际历史窗与高低缺失审计. [Report and aggregate evidence](20270102/dot_dynamic_constituent_independent_hf_20270102/report.md).
Study 331: 独立真实分钟聚合动态股池完整成交与原/ETF同日对照（供应商状态阶段）. [Report and aggregate evidence](20270102/dot_dynamic_constituent_independent_execution_20270102/report.md).
Study 332: 冻结第三日确认与替代追加在动态池真实5分钟迁移. [Report and aggregate evidence](20270102/dot_dynamic_constituent_refill_transfer_20270102/report.md).
Study 333: 冻结排名偏权与反向偏权只在原整手可买席位中重新分配. [Report and aggregate evidence](20270102/dot_dynamic_constituent_rank_budget_transfer_20270102/report.md).
Study 334: 恢复Windows后独立真实分钟及本地真5分钟成交账对照，严格源36路径338单精确一致. [Report and aggregate evidence](20270102/dot_dynamic_constituent_cross_source_execution_20270102/report.md).
Study 335: Windows恢复真实历史日ST状态：5703股日全匹配，846路径全结算，198新增. [Report and aggregate evidence](20270102/dot_dynamic_constituent_historical_status_transfer_20270102/report.md).
Study 336: 严格来源互补合并：48新鲜日期中34有至少一组；24双池同日动态策略仍败原基线. [Report and aggregate evidence](20270102/dot_dynamic_constituent_strict_source_union_20270102/report.md).
Study 337: 恢复真实历史ST后第三日追加候选600路径复验，仍无升级. [Report and aggregate evidence](20270102/dot_dynamic_constituent_refill_actual_status_20270102/report.md).
Study 338: 恢复真实历史ST后排名资金倾斜564路径，等权原机制稳定性更优. [Report and aggregate evidence](20270102/dot_dynamic_constituent_rank_actual_status_20270102/report.md).
Study 339: 新增真实THS一分钟晚段34股源，11月19日10股180日OHLC全精确但10点报价差异. [Report and aggregate evidence](20270102/dot_dynamic_constituent_late_ths_20270102/report.md).
Study 340: 真实10点报价不完全相同时，完整冻结排名资格原样复现：11月19日14/14排名及两组. [Report and aggregate evidence](20270102/dot_dynamic_constituent_late_eligibility_consensus_20270102/report.md).
Study 341: 11月19日独立实际一分钟选股资格一致回放，5万动态不及原，3万中证500可一席. [Report and aggregate evidence](20270102/dot_dynamic_constituent_late_eligibility_execution_20270102/report.md).
Study 342: 低资本零初始可买席状态备用池机制：48日期仅2触发正收益，广义倾斜失败. [Report and aggregate evidence](20270102/dot_dynamic_constituent_affordability_fallback_20270102/report.md).

Study 343: 小资金2万元零初始整手备用动态池：五事件真实成交，早段增益与后段反例. [Report and aggregate evidence](20270102/dot_dynamic_constituent_2w_affordability_fallback_20270102/report.md).

Study 344: 同零席事件的ETF与现金备用对照，真实整数180路径，去最佳事件收益不稳. [Report and aggregate evidence](20270102/dot_zero_seat_etf_fallback_20270102/report.md).

Study 345: 纯零原席ETF备用规则覆盖61个真实事件：2万6触发、3万2、5万0，去极值不通过. [Report and aggregate evidence](20270102/dot_zero_seat_etf_all_events_20270102/report.md).

Study 346: 零整手席状态预测精确金额与报价噪声审计：61真实重置日期无零席错判. [Report and aggregate evidence](20270102/dot_zero_seat_quote_robustness_20270102/report.md).

Study 347: 延迟至第四日且原无成交无恢复的ETF备用候选：两个时间，原确认组保留. [Report and aggregate evidence](20270102/dot_zero_seat_deferred_etf_fallback_20270102/report.md).

Study 348: 原105股的历史来源审计：108预设名单按全历史资料过滤，三排除股13日期可能改变选股. [Report and aggregate evidence](20270102/dot_original_pool_historical_provenance_20270102/report.md).

Study 349: 三排除股票真实历史复入敏感性：44基线精确，10可结算日期5万平均收益下降. [Report and aggregate evidence](20270102/dot_original_pool_three_exclusions_counterfactual_20270102/report.md).

Study 350: 补全000977发行人实际分红，三排除股11事件88路径全结算，原股池后验敏感性明确. [Report and aggregate evidence](20270102/dot_original_pool_exclusion_issuer_completion_20270102/report.md).

Study 351: 五个2020潜在排除股独立真实BaoStock五分钟补件：两入选、两价格拒绝、一停牌. [Report and aggregate evidence](20270102/dot_original_pool_exclusion_2020_source_20270102/report.md).

Study 352: 两2020源补齐排除股实际复入：16完整路径，5万联合均相对原下降. [Report and aggregate evidence](20270102/dot_original_pool_exclusion_2020_counterfactual_20270102/report.md).

Study 353: 三排除股补全后61真实历史轮完整敏感性，急跌方向保持但固定池历史收益有偏差. [Report and aggregate evidence](20270102/dot_original_pool_exclusion_full_reset_sensitivity_20270102/report.md).

Study 354: 十二小时阶段归档完整性核验：353报告、219压缩证据、3911路径均可复核. [Report and aggregate evidence](20270102/dot_12h_archive_final_integrity_20270102/report.md).

Study 355: 原108复入敏感性后市场状态绝对收益日历区块复核：急跌仍正但区间不稳，急涨近年弱. [Report and aggregate evidence](20270102/dot_pulse_state_post_provenance_stability_20270102/report.md).

Study 356: 12小时量化策略研究最终总报告：356份档案、历史交付验收清单与六份独立原始证据. [Report and aggregate evidence](20270102/dot_12h_final_acceptance_20270102/report.md).

Study 357: Executable causal ETF regime strategy v1; fails historical acceptance. [Python, report and evidence](20270102/dot_v2_regime_etf_strategy_20270102/report.md).


Study 358: Executable slow fractional risk-budget regime strategy; not better than simple allocation controls. [Python, report and evidence](20270102/dot_v2_fractional_regime_strategy_20270102/report.md).


Study 359: Executable normalized ETF shock/repair strategy; earlier uptrend vs downtrend difference promising but insufficient independent proof. [Python, report and evidence](20270102/dot_v2_standardized_shock_repair_20270102/report.md).


Study 360: Executable range-state mean reversal fails on both broad ETFs; settled event mean lower/upper bounds negative. [Python, report and evidence](20270102/dot_v2_range_reversion_strategy_20270102/report.md).


Study 361: Cross-instrument shock repair replication; four correlated ETF returns favor prior-uptrend state, but 32 independent dates still lack statistically reliable edge. [Python, report and evidence](20270102/dot_v2_shock_cross_instrument_20270102/report.md).


Study 362: Executable compression-breakout strategy has weak, small-sample evidence; no reliable advantage of compression gate. [Python, report and evidence](20270102/dot_v2_compression_breakout_strategy_20270102/report.md).


Study 363: Independent 2015-2019 daily proxy stress contradicts the prior-uptrend repair gate, despite exact cross-provider OHLC and calibrated 2020+ proxy. [Python, report and evidence](20270102/dot_v2_older_independent_source_20270102/report.md).


Study 364: Executable full-market breadth-thrust strategy; breadth measurement stable under cohort omission, but rebound chase fails historical validation. [Python, report and evidence](20270102/dot_v2_market_breadth_thrust_strategy_20270102/report.md).


Study 365: Rebound price-path attribution and matched execution drag; stricter path coverage censors the worst repair dates. [Python, report and evidence](20270102/dot_v2_rebound_price_path_attribution_20270102/report.md).


Study 366: Executable 09:35 opening-gap repair; causal intraday signals fail both fund controls under pressure. [Python, report and evidence](20270102/dot_v2_intraday_gap_repair_strategy_20270102/report.md).


Study 367: Reusable point-in-time pulse stock-selection Python kernel exactly reproduces 61 frozen dates and 610 seats; no performance promotion. [Python, report and evidence](20270102/dot_v2_pit_impulse_selection_kernel_20270102/report.md).


Study 368: Standalone point-in-time dynamic pulse execution Python kernel reproduces 1640 paths/16319 fills with causal confirmation and T+1 regression tests. [Python, report and evidence](20270102/dot_v2_pit_impulse_execution_kernel_20270102/report.md).


Study 369: Executable point-in-time inverse-vol/ bounded ERC stock weights; mixed capital effects, no robust alpha. [Python, report and evidence](20270102/dot_v2_dynamic_stock_risk_weights_20270102/report.md).


Study 370: Executable cross-asset flight/squeeze state equity strategy; weak exploratory flight effect, not accepted. [Python, report and evidence](20270102/dot_v2_cross_asset_flight_state_strategy_20270102/report.md).


Study 371: Disjoint 2017-2019 cross-asset flight state confirms direction but not robust net edge; older days only calibrated daily proxy. [Python, report and evidence](20270102/dot_v2_cross_asset_older_independent_20270102/report.md).


Study 372: Prior-close flight-state gate fails transfer from broad ETF to point-in-time stock pulse, despite original fixed-pool apparent benefit. [Python, report and evidence](20270102/dot_v2_cross_asset_pulse_transfer_20270102/report.md).


Study 373: PIT strong-stock quiet-pullback architecture fails daily-opening proxy screening across fixed offsets; targets frozen and missing exits disclosed. [Python, report and evidence](20270102/dot_v2_pit_quiet_pullback_stock_20270102/report.md).


Study 374: Executable liquidity/capitulation and quiet-selloff state; small exploratory signal, no reliable acceptance evidence. [Python, report and evidence](20270102/dot_v2_liquidity_capitulation_strategy_20270102/report.md).


Study 375: Point-in-time lower-turnover industry-diversified dispersion rotation; apparent gains mainly cash exposure, matched controls fail. [Python, report and evidence](20270102/dot_v2_pit_dispersion_rotation_20270102/report.md).


Study 376: Executable relative index-futures basis ETF rotation; contemporaneous coverage guard and same-active controls, no robust return. [Python, report and evidence](20270102/dot_v2_relative_basis_rotation_20270102/report.md).


Study 377: Ring-fenced cross-asset flight ETF sleeve plus pulse; modest return/drawdown improvement vs equal-cash baseline, confidence interval crosses zero. [Python, report and evidence](20270102/dot_v2_ringfenced_flight_sleeve_20270102/report.md).


Study 378: Python reproducibility catalog, static syntax preflight of 34 files and actual exact selection smoke run. [Catalog, report and evidence](20270102/dot_v2_python_catalog_and_preflight_20270102/report.md).


Study 379: Independent whole-day actual minute source complement recovers 27 regular/17 strict fresh stock groups and 176 paths; expanded dynamic dip evidence worsens. [Python, report and evidence](20270102/dot_v2_hybrid_minute_source_coverage_20270102/report.md).


Study 380: Third daily-source adjudication of 34 remaining conflicts confirms official and HF daily OHLC, identifies 29 missing-status cases to resolve. [Python, report and evidence](20270102/dot_v2_hybrid_remaining_daily_adjudication_20270102/report.md).


Study 381: Hash-verified missing raw official trade/ST/reference evidence; fresh regular actual minute coverage 91/96 and new 16 paths, dynamic dip still materially poorer. [Python, report and evidence](20270102/dot_v2_recovered_official_status_20270102/report.md).


Study 382: PIT beta-residual resilience alternative to high-vol dip ranking; promising daily proxy, requires frozen actual-minute validation. [Python, report and evidence](20270102/dot_v2_pit_residual_dip_screen_20270102/report.md).

Study 383: Actual minute residual dip fails proxy-to-execution validation. [Python, report and evidence](20270102/383_residual_dip_actual_minute/report.md).
Study 384: All 25 matched residual dip dates recovered; dependency-scoped ETF gate proved exactly invariant, actual edge weak and not accepted. [Python, report and evidence](20270102/384_residual_dip_complete_coverage/report.md).
Study 385: Prior stock synchronization distinguishes recent small-cap shock responses but fails all-period robustness; causal actual ETF Python. [Python, report and evidence](20270102/dot_v2_market_synchrony_state_20270102/report.md).
Study 386: Four-state synchrony/trend low-turnover ETF rotation fails same-active controls across both clocks. [Python, report and evidence](20270102/dot_v2_synchrony_trend_rotation_20270102/report.md).
Study 387: Overnight/intraday accumulation versus distribution four-state strategy fails both execution clocks and same-active controls. [Python, report and evidence](20270102/dot_v2_overnight_intraday_pressure_state_20270102/report.md).
Study 388: Causal walk-forward learned market state and action underperform same-active simple controls. [Python, report and evidence](20270102/dot_v2_walkforward_cluster_regime_20270102/report.md).
Study 389: Real 2026 gold/bond ETF 5m source and exchange closing convention recover all 242 dates, preserving strict masks. [Python, report and evidence](20270102/dot_v2_defensive_etf_actual_source_20270102/report.md).
Study 390: Genuine 2026 equity/bond/gold state-defense sleeve actual replay, 640 accounts; fails both-clock same-active robustness. [Python, report and evidence](20270102/dot_v2_cross_asset_state_defense_actual_20270102/report.md).
Study 391: Actual 2026 continuous pulse idle bond sweep; apparent profit explained by liquidity-blocked stock signals, matched cash fails. [Python, report and evidence](20270102/dot_v2_pulse_idle_bond_sweep_20270102/report.md).
Study 392: Interleaved bond and stock fills eliminate missed-pulse bias; reconstructed actual bond carry below trading friction. [Python, report and evidence](20270102/dot_v2_pulse_interleaved_bond_sweep_20270102/report.md).
Study 393: Causal roundtrip-cost hurdle suppresses negative idle bond trades; no validated profit. [Python, report and evidence](20270102/dot_v2_pulse_bond_cost_hurdle_20270102/report.md).
Study 394: Fixed state-specific stock buy authorization expiry; 3420 actual paths, slight risk reduction but no robust returns. [Python, report and evidence](20270102/dot_v2_pulse_entry_deadline_20270102/report.md).
Study 395: Ranked lot-aware initial budget increases feasible actual seats but not robust returns. [Python, report and evidence](20270102/dot_v2_pulse_lot_coverage_budget_20270102/report.md).
Study 396: Pre-outcome frozen actual-quote affordable selection resolves 92/96 groups; forward validation pending. [Python, report and frozen evidence](20270102/dot_v2_pulse_affordable_rank_selection_20270102/report.md).
Study 397: All 92 affordability groups recovered; matched real-minute replay 492 paths, no robust general gain. [Code, report and evidence](20270102/dot_v2_pulse_affordable_actual_replay_20270102/report.md).
Study 398: Independent 279-day warmup restores all eight unknown early actual ETF events; unchanged synchrony rule remains unvalidated. [Code and report](20270102/dot_v2_market_synchrony_warmup_actual_replay_20270102/report.md).
Study 399: Actual planned exposure cap tests narrow 30k jump affordability effect; small positive direction, not robust. [Code and report](20270102/dot_v2_affordable_jump_exposure_control_20270102/report.md).
Study 400: PIT asymmetric up/down beta ranks fail matched daily proxy and exposure control; not promoted to minute replay. [Code and report](20270102/dot_v2_pulse_asymmetric_beta_rank_20270102/report.md).
Study 401: Causally isolated size-index pulses, 79 actual 10am events and 948 settled ETF paths, no robust direct ETF advantage. [Code and report](20270102/dot_v2_isolated_index_pulse_state_20270102/report.md).
Study 402: Freeze nine distinct fresh isolated-mid-cap jump dates and 2,937 PIT ranks for affordability validation; source acquisition pending. [Code and protocol](20270102/dot_v2_novel_mid_jump_affordable_20270102/report.md).
Study 403: Actual frozen-order fee and observed VWAP price-drag attribution, not a claim of executable improved fills. [Code and report](20270102/dot_v2_affordable_execution_cost_attribution_20270102/report.md).
Study 404: Causal staged order limits on 3,420 actual historical execution paths, no robust improvement. [Code and report](20270102/dot_v2_pulse_staged_execution_limit_20270102/report.md).
Study 405: Independent nine-date isolated-mid jump affordability falsifies in-sample benefit; 68 actual-bar settled paths, all four changed dates worsen. [Code, proof and report](20270102/dot_v2_novel_mid_jump_affordable_actual_replay_20270102/report.md).
Study 406: Causal 10am overnight-gap and opening-morning pulse state, 149 family events, 1,278 settled paths; no robust transferable gate. [Code and report](20270102/dot_v2_pulse_gap_morning_state_20270102/report.md).
Study 407: Executable price-path efficiency adaptive momentum/reversal ETF rotation, 72 accounts and 102,168 marked days; inferior to same-active mid-cap. [Code and report](20270102/dot_v2_path_efficiency_rotation_20270102/report.md).
Study 409: Full-market actual traded-value concentration state, 60 real historical ETF accounts, fails same-active controls. [Code and report](20270102/dot_v2_turnover_concentration_state_20270102/report.md).
Study 410: Prior-close concentration rule transfer to genuine stock and ETF pulse paths, 544 matched pairs, no robust improvement. [Code and report](20270102/dot_v2_pulse_turnover_concentration_transfer_20270102/report.md).
Study 411: 279 verified warmup days restore 1,536 early labels, 742 actual matched pulse pairs, no robust concentration rule. [Code and report](20270102/dot_v2_turnover_concentration_warmup_20270102/report.md).
Study 412: Prior-close synchrony-dependent pulse holding horizons; 4,560 actual historical stock paths, shortened dip loses recovery. [Code and report](20270102/dot_v2_sync_pulse_holding_horizon_20270102/report.md).
Study 413: Same frozen horizon rule on 79 independent actual ETF events, 3,792 settled paths, no robust transfer. [Code and report](20270102/dot_v2_sync_horizon_isolated_etf_20270102/report.md).
Study 414: Executable minimum-commission-aware order pacing, 3,420 settled historical paths; actual fee reduction negligible. [Code and report](20270102/dot_v2_pulse_fee_aware_order_batch_20270102/report.md).
Study 408: 487 pre-2020 actual stock snapshots fully verified; separate 2019 daily-open proxy only 5 known events, no validated strategy. [Code and report](20270102/dot_v2_market_synchrony_2019_proxy_20270102/report.md).
Study 415: Causal relative intraday/overnight dispersion stock-vs-ETF map fails; 592 genuine matched paths, direct ETF jump clue. [Code and report](20270102/dot_v2_intraday_dispersion_asset_choice_20270102/report.md).
Study 416: Independent nine-date mid-cap jump, direct ETF improves relative to original stock basket even matched cost, but negative absolute return; no promotion. [Code and report](20270102/dot_v2_novel_jump_etf_substitution_20270102/report.md).
Study 418: t+1 actual morning continuation gate for ETF jump; 1,824 settled paths, no robust gain under matched delay. [Code and report](20270102/dot_v2_jump_etf_next_morning_confirmation_20270102/report.md).
Study 417: 10 independent fresh HS300 isolated/synchronized jump events, actual 112 pairs. Isolated large not replicated, synchronized favorable sparse and not accepted. [Code and evidence](20270102/dot_v2_novel_large_jump_etf_validation_20270102/report.md).
Study 419: 19 disjoint novel jump dates, 30/50k direct ETF relative gain survives equal modeled fees, absolute ETF trim negative; no deployment. [Code and report](20270102/dot_v2_novel_jump_capital_transfer_20270102/report.md).
Study 421: Original HS300 2025-03-18 frozen signal volume and official daily conflict persists; fail closed. [Source audit](20270102/dot_v2_original_hs300_jump_signal_recovery_20270102/report.md).
Study 422: Separate dual-source adjudicated signal preserves five seats, regular replay only; never exact original. [Code and report](20270102/dot_v2_hs300_source_adjudicated_sensitivity_20270102/report.md).
Study 423: Continuous 41-event actual trigger ETF accounts and strictly prequential state gate; baseline small net, state gate fails. [Code and report](20270102/dot_v2_jump_etf_prequential_continuous_20270102/report.md).
Study 420: 2 remaining fresh recent-cross jumps, actual source complete and 24 pairs, sparse; full exact-fresh coverage 30/41. [Code and report](20270102/dot_v2_recent_cross_jump_coverage_20270102/report.md).
Study 424: Continuous 64 state-specific hybrid accounts and same-calendar ETF comparison; gains promising but sensitive to coverage and best-three events. [Code and report](20270102/dot_v2_continuous_state_hybrid_pulse_20270102/report.md).
Study 425: Pre-outcome 19 independent fresh dip events and 5,833 PIT ranks frozen; actual source recovery pending. [Protocol and Python](20270102/dot_v2_novel_dip_asset_validation_20270102/report.md).
Study 426: Full 79-event continuous ETF benchmark, 48 actual accounts; broader calendar rejects apparent pure-ETF restricted sample gain. [Code and report](20270102/dot_v2_full_state_etf_continuous_20270102/report.md).
Study 427: Full jump-catalog exact-fresh matched continuous account, 30 regular/18 strict, strong stock relative loss, ETF absolute trim negative. [Code and report](20270102/dot_v2_full_jump_exact_fresh_continuous_20270102/report.md).
Study 428: 19/19 independent novel dip portfolios, 95 seats and verified signal quotes frozen, holding evaluation pending. [Target freeze and Python](20270102/dot_v2_novel_dip_targets_frozen_20270102/report.md).
Study 429: Prior trend excluding shock window, 79 actual continuous ETF events, countertrend not robust versus same-active or best3. [Python and report](20270102/dot_v2_pre_shock_trend_pulse_20270102/report.md).
Study 430: Predeclared full 79-event hybrid transfer, novel-only common coverage controls; no outcome yet. [Protocol and Python](20270102/dot_v2_full_state_exact_fresh_hybrid_20270102/report.md).
Study 431: Two-ETF actual continuous sleeve diversification and cross-index allocation, 24 accounts, no robust improvement. [Python and report](20270102/dot_v2_pulse_two_etf_sleeves_20270102/report.md).
Study 432: Standardized daily stock tail imbalance causal pulse state, actual continuous ETF, no robust same-active edge. [Python and report](20270102/dot_v2_standardized_tail_pulse_state_20270102/report.md).
Study 433: Non-pulse standardized tail sign transition 83 actual dates, 48 continuous ETF accounts, both directions fail. [Python and report](20270102/dot_v2_tail_dominance_transition_20270102/report.md).
Study 434: Exact FIFO and prior beta attribution of 21 novel jumps; independent mid-cap stock-specific residual loss, price friction and fees distinguished. [Python and report](20270102/dot_v2_novel_jump_fifo_beta_attribution_20270102/report.md).
Study 435: All 19 independent novel dip dates actual 208 matched cost pairs. Both stock/ETF negative, original stock worse; challenges hybrid dip-stock action. [Python and report](20270102/dot_v2_novel_dip_actual_asset_comparison_20270102/report.md).
Study 436: Actual result of preregistered 430, full 79-event 57/30 exact-fresh and 40/20 novel continuous accounts; novel hybrid fails, ETF relative benchmark only. [Code and report](20270102/dot_v2_full_state_hybrid_independent_actual_20270102/report.md).
Study 437: Exact novel dip FIFO/Beta attribution, regular residual loss and strict fee/price drag distinguished. [Python and report](20270102/dot_v2_novel_dip_fifo_beta_attribution_20270102/report.md).
Study 438: 10am beta-residual ranking 37 event alternatives pre-outcome frozen, 74 actual regular/38 strict holding matrices. [Protocol, Python, source proof](20270102/dot_v2_signal_beta_residual_rank_frozen_20270102/report.md).
Study 439: Fixed 10:30 fully disjoint external sample limited to three fresh jumps; no outcomes opened. [Code and freeze](20270102/dot_v2_1030_disjoint_external_calendar_20270102/report.md).
Study 440: Actual 10am beta-residual selection 432 settled paths, 224 baseline and 60 unchanged exact; no robust absolute edge or ETF outperformance. [Python and report](20270102/dot_v2_signal_beta_residual_rank_actual_20270102/report.md).
Study 441: Isolated growth ETF 71 local /13 disjoint actual events, 24 continuous accounts, no robust edge. [Python and report](20270102/dot_v2_growth_local_disjoint_pulse_20270102/report.md).
Study 442: Serial dependence market-state non-pulse rotation, 72 actual continuous ETF accounts, inferior to passive same-active benchmarks. [Python and report](20270102/dot_v2_autocorrelation_style_rotation_20270102/report.md).
Study 443: Preregistered asymmetric upside/downside capture ETF market-state rotation, 72 actual accounts, no robust edge. [Python and report](20270102/dot_v2_asymmetric_capture_rotation_20270102/report.md).
Study 444: Relative asset drift-band allocation, 192 genuine historical continuous accounts, 20/50k lot infeasibility generates false state triggers. [Python and report](20270102/dot_v2_cross_asset_band_rebalance_20270102/report.md).
Study 445: Lot-feasible state correction, 288 genuine historical accounts; eliminates false churn but not robust net alpha. [Python and report](20270102/dot_v2_lot_feasible_drift_band_20270102/report.md).
Study 446: Independent US overnight shock plus China confirmation with 84 actual frozen events, no robust net alpha; explicit two unresolved source/receipt cases. [Python and report](20270102/dot_v2_global_overnight_shock_20270102/report.md).
Study 447: Six independent actual minute exit days and exact issuer cash receipt resolve 8 missing paths; all 976 reset and 72 continuous settled, no promotion. [Python and report](20270102/dot_v2_global_overnight_source_repair_20270102/report.md).
Study 448: Global implied-volatility curve causal non-pulse ETF rotation, 80 accounts, 31 independently verified late source recoveries, no net edge. [Python and report](20270102/dot_v2_global_vol_curve_regime_20270102/report.md).
Study 449: Exact 130680 daily rows and 4991 fills separate market P&L from fee and adverse execution drag; gross active advantage erased by costs, passive gross not robust. [Python and report](20270102/dot_v2_global_curve_pnl_attribution_20270102/report.md).
Study 450: Emerging-market vs global implied-risk regime, 80 genuine continuous accounts, positive absolute low but no same-active/passive edge. [Python and report](20270102/dot_v2_emerging_market_risk_regime_20270102/report.md).
Study 451: Matured expected benefit vs actual switching cost gate, 72 accounts, causal evidence suppresses nearly all switches; no robust passive advantage. [Python and report](20270102/dot_v2_prequential_state_switch_cost_20270102/report.md).
Study 452: Lagged US Treasury short/slope regime, 80 actual accounts, style mapping fails; fixed ETF cash gate offset-sensitive. [Python and report](20270102/dot_v2_us_yield_curve_state_20270102/report.md).
Study 453: All 20 non-selected timing phases of Treasury cash gate, 400 actual accounts; median relative improvement but rare CI and trim passes. [Python and report](20270102/dot_v2_yield_gate_all_phase_20270102/report.md).
Study 454: Pure Treasury cash gate across 510050/159915 and all 20 phases, 320 actual accounts; growth improves vs passive but no timing-specific robust edge. [Python and report](20270102/dot_v2_rates_gate_cross_instrument_20270102/report.md).
Study 455: Independent earlier 2015–19 Treasury gate daily-open proxy, 1200 accounts, exact 2019 overlap and 240 matched recent actual calibration; defensive lead but no robust acceptance. [Python and report](20270102/dot_v2_rates_gate_older_independent_20270102/report.md).
Study 456: 86 contemporaneous NBS PMI releases, 84 target months 2020–26; 151 page candidates, 510 adjacent fields exact, no historical future-table substitution. [Source and audit](20270102/dot_v2_nbs_pmi_vintage_20270102/report.md).
Study 457: Point-in-time monthly NBS demand/inventory regime, 104 actual accounts and 168 release-aware decisions, no robust mapping or timing edge. [Python and report](20270102/dot_v2_pmi_demand_inventory_state_20270102/report.md).
Study 459: First-release domestic broad manufacturing/nonmanufacturing contraction gate, 168 actual accounts, negative profit across all primary fixed ETF arms. [Python and report](20270102/dot_v2_pmi_broad_demand_gate_20270102/report.md).
Study 458: exact exposure/transition-matched controls and causal reserve sleeve, 2240 accounts; growth defensive lead survives exposure matching, still not accepted. [Python and report](20270102/dot_v2_rates_gate_matched_exposure_20270102/report.md).
Study 460: Treasury risk-off conditional bond/gold/cash, 1120 actual 2026 plus 560 proxy accounts; bond weak and gold strongly unstable; no substitution. [Python and report](20270102/dot_v2_rates_gate_defensive_asset_20270102/report.md).
Study 461: Within-year and local-trend matched placebo 2560 accounts materially weakens global timing advantage, no robust trim. [Python and report](20270102/dot_v2_rates_gate_within_year_placebo_20270102/report.md).
Study 462: Official 2025–26 Treasury crosscheck 498/498 exact, dated ALFRED 530/535 values exact, five published-vintage omissions require causal repair. [Source proof and Python](20270102/dot_v2_treasury_vintage_source_20270102/report.md).
Study 463: First-release domestic input-output price diffusion pressure gate, 144 actual accounts, fixed ETFs underperform passive. [Python and report](20270102/dot_v2_pmi_price_margin_state_20270102/report.md).
Study 464: complete dated ALFRED reconstruction 1629 vintages; eight state calendar rows corrected, two pure bear-flatten decision-day labels changed. [Source and Python](20270102/dot_v2_treasury_full_vintage_calendar_20270102/report.md).

Study 465: ALFRED strict dated vintage correction only, 160 actual accounts; 234280 unchanged rows exact, 16 affected accounts, robust acceptance unchanged. [Python and report](20270102/dot_v2_rates_gate_strict_vintage_replay_20270102/report.md).

Study 466: NBS 84 contemporaneous CPI/PPI months, 168 original direct tables plus 84 original interpretations, 336/336 headline values and dates exact. [Source and Python](20270102/dot_v2_nbs_cpi_ppi_vintage_20270102/report.md).

Study 467: NBS CPI/PPI inflation cycle, 168 actual accounts, contraction cash gate rejected; accidental inverse only exploratory needing independent proof. [Python and report](20270102/dot_v2_cpi_ppi_inflation_cycle_20270102/report.md).

Study 468: 381 official H10 weekly release vintages, 1890 unique dates, original-vs-current broad USD revisions extensive. [Source and Python](20270102/dot_v2_h10_currency_vintage_20270102/report.md).

Study 469: Older 61 original monthly PPI release vintages, 35 direct table matches, dedicated independent historical source. [Source and Python](20270102/dot_v2_nbs_ppi_older_vintage_20270102/report.md).

Study 470: Sample-discovered negative/falling PPI contrarian rule, independent 2015-19 proxy and actual 2020-26, 240 accounts; compelling recent contrast but timing/trim fail. [Python and report](20270102/dot_v2_ppi_contrarian_independent_20270102/report.md).

Study 471: H10 China-specific relative currency stress gate, 840 accounts/1416660 actual rows; all three ETF medians under passive. [Python and report](20270102/dot_v2_h10_specific_fx_state_20270102/report.md).

Study 472: PPI contrarian exact risk-day/switch/year and local-trend matched controls, 204 accounts; old independent matched effect negative. [Python and report](20270102/dot_v2_ppi_contrarian_matched_20270102/report.md).

Study 473: PPI state contiguous episode attribution, 12 groups; only 3 earlier/9 recent events, advantage primarily cash-off intervals. [Python and report](20270102/dot_v2_ppi_contrarian_episode_20270102/report.md).

Study 474: 84 monthly PBOC monetary original release values via contemporaneous government pages, conservative dated availability, M1 definition guard. [Source and Python](20270102/dot_v2_pboc_money_vintage_20270102/report.md).

Study 475: Monetary activity M1-M2 gap, 168 actual accounts, primary fails; simpler predeclared M2 stable/rising comparator exploratory. [Python and report](20270102/dot_v2_pboc_money_activity_gate_20270102/report.md).

Study 477: M2 stable/rising exact exposure and lag diagnostics, 240 actual accounts; later clock strong but earlier clock materially weaker. [Python and report](20270102/dot_v2_m2_stable_rising_matched_20270102/report.md).

Study 476: 84 complete contemporaneous PBOC TSF stock/loan/government/corporate original data months, 143 verified pages; explicit structural and publication audit. [Source and Python](20270102/dot_v2_pboc_credit_stock_vintage_20270102/report.md).

Study 478: 61 consecutive independent earlier PBOC M2 original-release months, 59 local parse plus two dated factual web verifications, no future-backfilled series. [Source and Python](20270102/dot_v2_pboc_money_older_vintage_20270102/report.md).

Study 479: 192 actual accounts fiscal-led real-economy lending slowdown gate, all primary CI and trimmed robustness fail. [Python and report](20270102/dot_v2_tsf_credit_composition_gate_20270102/report.md).

Study 480: 240 independent older M2 proxy and recent actual accounts; older all 6 primary full-period arms under passive, rejects universal gate. [Python and report](20270102/dot_v2_m2_stable_rising_older_independent_20270102/report.md).

Study 482: 3242 official daily Shibor fixing dates 2014-26, 25936 alias exact, all 2017+ rates recomputed within rounding tolerance using public panel quotes. [Source and Python](20270102/dot_v2_shibor_official_daily_20270102/report.md).

Study 481: 288 online adaptive conditional M2 accounts, strict matured-label rule defaults passive, recent underperforms. [Python and report](20270102/dot_v2_m2_adaptive_state_20270102/report.md).

Study 483: 1050 true daily funding stress accounts; confirmed inversion stress rare 27 days, no robust alpha. [Python and report](20270102/dot_v2_shibor_funding_stress_gate_20270102/report.md).

Study 484: 3242 official FR days,2393 FDR after launch, exact Shibor calendar and 13 official alias year crosschecks. [Python and report](20270102/dot_v2_repo_official_daily_20270102/report.md).

Study 485: joint funding stress failed independent 2017-19 proxy and robustness in 2020-26 actual execution. [Python and report](20270102/dot_v2_repo_segmentation_independent_20270102/report.md).

Study 486: official USD/CNY parity and spot reference 2760 dates, 24 alias checks exact. [Source and report](20270102/dot_v2_usdcny_fix_spot_official_20270102/report.md).

Study 487: FX spot/fix premium and intraday weakness exit fails across old and recent, all 18 paired medians negative. [Python and report](20270102/dot_v2_usdcny_fix_spot_stress_20270102/report.md).

Study 488: calendar-adjusted segmented funding stress fails all 18 old/recent paired median comparisons; 360 raw baseline summary rows exact. [Python and report](20270102/dot_v2_repo_calendar_segmentation_20270102/report.md).

Study 489: verified official CCDC 3249 dates, 9747 curve rows, 888 exact overlapping rows; 17:30 publication clock. [Fetch Python and audit](20270102/dot_v2_chinabond_curve_official_20270102/report.md).

Study 490: domestic credit flight to quality cash gate fails all 18 old/recent relative comparisons. [Python and report](20270102/dot_v2_chinabond_credit_flight_20270102/report.md).

Study 491: exact accounting attribution of six macro cash gates, 576 pairs 746532 days; failed stress gates mostly miss returns even after fee addback. [Python and report](20270102/dot_v2_macro_gate_failure_attribution_20270102/report.md).

Study 492: credit widening full equity size rotation loses to equal static allocation, all20 recent phases; 328280 fixed proxy comparator rows exact. [Python and report](20270102/dot_v2_chinabond_credit_style_rotation_20270102/report.md).

Study 493: domestic bull flattening growth rotation failed all20 recent phases vs static equal. [Python and report](20270102/dot_v2_chinabond_duration_style_rotation_20270102/report.md).

Study 494: prior-membership matched valuation 78/84 months at80%, zero at90%; fixed-list coverage inadequate. [Python and audit](20270102/dot_v2_relative_index_valuation_source_20270102/report.md).

Study 495: full 5571-code source restores 83/84 months >=90%, median CSI300100% CSI50099.8%, 6758 additional member-months. [Python and audit](20270102/dot_v2_full_index_valuation_source_20270102/report.md).

Study 496: low-turnover relative valuation consensus beats equal overall but late period reverses and passive500 wins full sample. [Python and report](20270102/dot_v2_relative_valuation_consensus_rotation_20270102/report.md).

Study 497: relative profit/revenue growth source on prior historical membership; 66/72 months both80% coverage. [Python and audit](20270102/dot_v2_relative_earnings_breadth_source_20270102/report.md).

Study 498: primary earnings breadth fails; predeclared value-growth four-vote persistence shows provisional lead. [Python and report](20270102/dot_v2_relative_earnings_state_rotation_20270102/report.md).

Study 499: strict paired comparator audit; no exact matched alternatives, no CI/trim robustness vs static benchmark. [Python and report](20270102/dot_v2_value_growth_matched_controls_20270102/report.md).

Study 501: all36 official earlier TDX quarterly raw files verified, 2019 overlap4/4 hash exact. [Python and source audit](20270102/dot_v2_older_tdx_quarterly_finance_20270102/report.md).

Study 502: earlier TDX 95651 valid reports with strict prior announcement, 254708 known TTM pairs. [Python and proof](20270102/dot_v2_older_finance_announcement_panel_20270102/report.md).

Study 505: full recent historical earnings coverage, 1249196 exact prior fixed-source values and median97.3%/98.6%. [Python and audit](20270102/dot_v2_full_recent_earnings_breadth_source_20270102/report.md).

Study 506: complete historical earnings coverage weakens value-growth comparator (+5.61% vs9.14%), late effectively static300, no promotion. [Python and report](20270102/dot_v2_full_recent_value_growth_sensitivity_20270102/report.md).

Study 507: recent full-source candidate proxy closely calibrated, 47560 fixed proxy rows exact; not independent return evidence. [Python and report](20270102/dot_v2_full_recent_value_growth_proxy_calibration_20270102/report.md).

Study 500: 85 months255 source requests170 exact historical membership lists. [Python and audit](20270102/dot_v2_older_index_valuation_history_20270102/report.md).

Study 503: earlier relative valuation/growth source84 months, 78 valuation and73 growth valid. [Python and report](20270102/dot_v2_older_relative_value_growth_source_20270102/report.md).

Study 508: 145 official SSE month-end dates290 ETF shares observations,15 checks exact. [Python and source](20270102/dot_v2_sse_etf_monthly_share_flow_source_20270102/report.md).

Study 504: independent 2015–19 value-growth candidate fails equal/large/inverse all20 old comparisons; 59450 recent actual rows exact. [Python and report](20270102/dot_v2_value_growth_older_independent_20270102/report.md).

Study 509: ETF net-creation absorption style strategy fails independent old and recent static/lag comparisons. [Python and report](20270102/dot_v2_etf_share_creation_absorption_rotation_20270102/report.md).

Study 510: six historical same-index issuers,141/145 dates minimum2 each,290 prior primary shares exact,14 split/extreme exclusions. [Python and audit](20270102/dot_v2_multi_issuer_etf_creation_source_20270102/report.md).

Study 511: multi-issuer creation confirmation worsens single-issuer state, all old and recent equal benchmarks adverse. [Python and report](20270102/dot_v2_multi_issuer_etf_flow_consensus_rotation_20270102/report.md).

Study 512: multi-asset correlation risk budget initialization defect in eight old static controls; corrected in513. [Python and diagnostic](20270102/dot_v2_equity_common_risk_budget_20270102/report.md).

Study 513: exact initial-fill repair1441460 rows unchanged; adaptive risk switch does not beat static or unconditional comparators robustness. [Python and report](20270102/dot_v2_equity_common_risk_budget_init_repair_20270102/report.md).

Study 514: 167 official months, 166 valid, 59/59 modern crosschecks; one historical printed malformed row withheld. [Python and audit](20270102/dot_v2_sse_new_account_source_20270102/report.md).

Study 517: 167 official monthly turnover observations; original/modern overlap agrees within 0.0006 CNY100m. [Python and audit](20270102/dot_v2_sse_monthly_a_turnover_source_20270102/report.md).

Study 515: investor-account sentiment style rotation rejected all old/recent equal, large and inverse comparisons. [Python and report](20270102/dot_v2_account_opening_sentiment_style_rotation_20270102/report.md).

Study 516: 167 official IPO supply months, 18/18 legacy API vs original exact within rounding. [Python and audit](20270102/dot_v2_sse_ipo_monthly_supply_source_20270102/report.md).

Study 518: IPO supply/market turnover rotation fails recent equal and both static ETFs, old large/equal comparisons. [Python and report](20270102/dot_v2_ipo_supply_pressure_style_rotation_20270102/report.md).

Study 519: 167 official tradable capitalization months; original/API total+float exact overlap. [Python and audit](20270102/dot_v2_sse_monthly_float_cap_source_20270102/report.md).

Study 520: normalized turnover velocity improves old raw amount but loses to fixed/lag; recent fails equal and both static ETFs. [Python and report](20270102/dot_v2_float_turnover_velocity_rotation_20270102/report.md).

Study 521: causal online state conditional premium learns only matured labels; does not beat pooled learner/static/risk parity robustly. [Python and report](20270102/dot_v2_online_conditional_style_premium_20270102/report.md).

Study 522: exact option activity source, relative PCR rotation fails simple equal/static across disjoint pair/time transfer. [Python and report](20270102/dot_v2_relative_option_pressure_rotation_20270102/report.md).

Study 523: option trading intensity with price confirmation reduces cost but fails simple allocations across pair/time transfer. [Python and report](20270102/dot_v2_option_turnover_price_pressure_20270102/report.md).

Study 524: exact 8-study attribution; 680 equal-control sensitivity paths, paid fees rescue only96, no robust cross-period alpha. [Python and report](20270102/dot_v2_style_rotation_failure_attribution_20270102/report.md).

Study 525: Official HSAHP source 167 monthly closes, government year-end exact, chart overlap exact, vintage caveat. [Python and report](20270102/dot_v2_hsahp_source_20270102/report.md).

Study 526: HSAHP relative style one-vendor opening proxy preliminary rejection; 360 accounts511020 days7064 fills270 static summary checks exact, not minute. [Python and report](20270102/dot_v2_hsahp_style_proxy_20270102/report.md).

Study 527: Official Northbound quarterly activity 48 quarters and 12 public recent months, 6 quarter sums match government RMB0.05bn rounding; no signed flow. [Python and report](20270102/dot_v2_stock_connect_activity_source_20270102/report.md).

Study 528: Quarterly Northbound share style preliminary proxy,360 accounts349560 days3672 fills, recent adverse, no actual minute. [Python and report](20270102/dot_v2_stock_connect_activity_proxy_20270102/report.md).

Study 533: Downside volatility target preview1600 accounts2220000 days27176 fills zero ledger error,360 prior fixed summaries exact, recent fails full/standard controls. [Python and report](20270102/dot_v2_downside_vol_target_proxy_20270102/report.md).

Study 534: Exact actual HSAHP rotation fails: 50k recent -4.72% versus equal +17.76%, fixed500 +26.17%, fixed300 +10.12% [Python and proof](20270102/dot_v2_hsahp_style_actual_20270102/report.md).

Study 535: Actual verified risk forecast: 20 phases, 360 phase summaries, 16122 predictions including early/late overlapping subsets. Older close60 MSLE .14453 vs EWMA .11589 (-19.8%) and YZ .13060 [Python and proof](20270102/dot_v2_range_risk_forecast_20270102/report.md).

Study 529 HKMA3413 corroborated dates; six rate discrepancies excluded, balances3432 exact. [Python and report](20270102/dot_v2_hkma_liquidity_source_20270102/report.md).

Study 530 external funding drain rotation proxy rejected, 360 accounts523800 rows8360 fills. [Python and report](20270102/dot_v2_hkma_funding_pressure_proxy_20270102/report.md).

Study 531 HKMA2510 RMB facility snapshot dates 72 independent historic HTML fields exact. [Python and report](20270102/dot_v2_hkma_rmb_facility_source_20270102/report.md).

Study 532 offshore RMB ordinary repo stress proxy rejected in old/recent,360 accounts429480 rows9496 fills. [Python and report](20270102/dot_v2_hkma_rmb_facility_proxy_20270102/report.md).

Study 536 cloud forecast corroborates EWMA error reduction, YZ weak CI; true OHLC assessed separately by535. [Python and report](20270102/dot_v2_range_forecast_cloud_proxy_20270102/report.md).

Study 537 range/standard/EWMA risk target proxy1120 accounts1554000 rows29962 fills zero ledger, no robust incremental benefit. [Python and report](20270102/dot_v2_range_risk_target_proxy_20270102/report.md).

Study 538 matured-label calibration worsens loss all120 sensitivity paths despite lower bias. [Python and report](20270102/dot_v2_matured_risk_calibration_proxy_20270102/report.md).

Study 539: Repair-state EWMA floor rare and unsuccessful, 1440 accounts1998000 rows34468 fills. [Python and report](20270102/dot_v2_repair_state_risk_floor_proxy_20270102/report.md).

Study 541: Actual 5/15min realized risk forecast improves late but fails full robust incremental tests vs EWMA. [Python and evidence](20270102/dot_v2_realized_intraday_risk_forecast_20270102/report.md).

Study 542: Official IO/MO option IV plus close EWMA reduces risk forecast loss; HO and early regimes weaker; not trading alpha. [Python and evidence](20270102/dot_v2_option_implied_risk_forecast_20270102/report.md).

Study 543: Actual option-blended risk ETF target improves MO vs EWMA, but fails simpler passive/matched/close60/static alternatives. [Python and evidence](20270102/dot_v2_option_blend_risk_target_actual_20270102/report.md).

Study 540: Nearest risk-band boundary saves turnover compared to same trigger center but fails simpler risk/hold controls; scalar projection virtually identical. [Python and report](20270102/dot_v2_covariance_risk_band_proxy_20270102/report.md).

Study 544 actual option-risk parity size allocation, joint 1068/1079 strict,1040 accounts1111240 rows6090 fills; no strategy acceptance. [Python and evidence](20270102/dot_v2_option_risk_parity_size_actual_20270102/report.md).

Study 545 joint portfolio risk error improves 14.2/11.2/10.6% across three pairs, relative ratio weak; forecast only. [Python and evidence](20270102/dot_v2_joint_option_risk_forecast_20270102/report.md).

Study 546 actual joint option target 2160 accounts2161080 rows30803 fills zero ledger; rejects stronger comparators. [Python and evidence](20270102/dot_v2_joint_option_risk_target_actual_20270102/report.md).

Study 547 prior usable forecasts exact with 167 quarantine; three official indices1697 exact cent overlap, stronger price HAR weakens option evidence. [Python and evidence](20270102/dot_v2_option_forecast_har_quarantine_20270102/report.md).

Study 548: Actual matured annual HAR sizing, 18235 forecast overlaps exact, 2640 accounts2317480 rows17862 fills, fails stronger controls. [Python and evidence](20270102/dot_v2_har_risk_target_actual_20270102/report.md).

Study 549 official OI expiry state 892306 rows,156 events, raw risk compression only preliminary. [Python and evidence](20270102/dot_v2_expiry_oi_concentration_state_20270102/report.md).

Study 551 strict matched expiry OI risk compression limited to few supported HO/MO late pairs, directional no edge. [Python and evidence](20270102/dot_v2_expiry_oi_matched_risk_20270102/report.md).

Study 550: 15600 actual risk-target pairs15369400 matched days, fee addback fails robust stronger controls. [Python and evidence](20270102/dot_v2_forecast_target_actual_attribution_20270102/report.md).

Study 552: Actual expiry OI risk budget156 events4368 accounts9612 fills, all settled, no robust trade gain. [Python and evidence](20270102/dot_v2_expiry_oi_risk_budget_actual_20270102/report.md).
