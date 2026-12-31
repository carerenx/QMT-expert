# 独立历史分钟区间来源核查

目的：对已固定的v6三商品池寻找不属于20251117—20261116开发区间的真实1分钟行情；不变更池，不用日线或其他ETF替换缺失标的。

| 来源 | 已核验事实 | 对当前验证的结论 |
| --- | --- | --- |
| 本机QMT Pipe | 20241118三ETF初读均空；一次补充接受后仍空，未生成收益 | 该日不可用，禁止重复补下载；不能据此声称整个旧年已有效或全部其他日期必然缺失 |
| [Hugging Face ETF公开集](https://huggingface.co/datasets/neigezhu/china-etf-1min-ohlcv) | 已下载实际coverage CSV，只有510050、510210、510300、510500、588000、159845、159915，不含三商品 | 不能用于不改池的v6验证；没有下载大文件或产生替代收益 |
| [free-stockdb](https://github.com/hello245m/free-stockdb/blob/main/docs/DATA_SOURCE.md) | 当前同步器不内置数据地址，实际sync_url配置为空，需另有镜像及manifest；原介绍的免费下载链接指向此引擎 | 引擎不是已核验历史数据，尚无可用三商品分钟覆盖证明；未安装或运行二进制 |
| [OxFengyuan历史股票集](https://huggingface.co/datasets/OxFengyuan/stock_dataset) | 页面明确要求登录并同意分享HF账户资料，metadata/data_notes.md及manifest.json实际返回401 | 未接受条款或提交账户资料；尚未证明三商品覆盖，不能用标题的历史范围替代有效分钟核验 |

核查日期2026-11-17。Hugging Face实际清单：`output/analysis/commodity_alternative_sources_20261117/hf_etf_coverage.csv`。QMT补充证据：`output/analysis/commodity_older_preflight_20261117/supplement_probe.json`。替代来源只能在逐代码逐会话完整性、实际OHLC/量额及独立日线对账通过后单列使用，不能标成QMT或用少量样本宣布全年有效。
