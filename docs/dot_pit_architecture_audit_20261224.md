# MarketRadar — Dot 独立架构及验证审计 v0.1
日期：2026-12-24（UTC+8）。此分支从原 master 建立，仅研究/离线回归，不启动真实交易、外部 API、调度或账户连接。保留原始项目的开发历史与目标。

## 原始愿景（用户确认）
新闻不是买卖指令。把公开信息解码成可核验事实，沿具体上游/下游、互补/替代和供需约束推理，定位可能有时滞的产业链瓶颈；识别企业真实订单/收入/利润暴露与市场是否已经定价，冻结候选，由独立交易流派研究入场、退出及不交易条件。最终验证信息筛选、交易规则及组合的独立增量，而非看起来合理的故事。先历史点时验证，再纸面模拟；不以任何现实收益作承诺。

## 实读范围与当前决策
独立代理实读 README、PROJECT_CONTEXT、可行性报告、M0/M1.5/M2/M3/M4/M7、产业图谱、信号适配与测试路径；根复核了旧4例脚本及主链关键代码。此为静态审计，不是运行全仓测试。原仓的 M1.5、IndustryGraph、SignalStore、OpportunityObject、M9 模拟盘和复盘结构值得保留；原图谱据代理逐文件读取为32节点、28边，已具上下游/替代/互补种类，不具备完整点时证据及市场验证。禁止把原 README 里声称的253+测试与4/4命中当成当前可运行或可靠盈利证据。

## 优先缺陷（路径为原 master）
| 优先级 | 已核来源 | 问题和影响 |
|---|---|---|
| P0 | run_daily_pipeline.py:323–334；m1_5_implicit_reasoner/inferencer.py:125–149；core/llm_client.py:309 | 隐性推理调用 chat_json（LLMClient 公开 chat_completion），调用不存在的 adapter.convert（实际 to_market_signal/batch）；异常被捕获当空结果。缺非空端到端 contract 验证。 |
| P0 | run_daily_pipeline.py:440–474；m3_judgment/judgment_engine.py:70–75 | 盘前 step_m3_judge 传 markets 参数，但当前 judge 不支持；即使修正，展示引用 opportunity_priority/market 与当前对象 priority_level/target_markets 不符。错误被捕获返回 []，可能被误读为没有机会。 |
| P0 | scripts/validate_inference_accuracy.py:16–182 | 硬编码4个已知正例、无负例；事实日期和可得日期混淆；关键词命中甚至可能把“不会降准”、“保持利率不变”、“利率上调”判对。见下方回归样本。 |
| P0 | m2_storage/signal_store.py:281–324、364–394、434–535；m3_judgment/judgment_engine.py:265–429 | event_time 与 collected/available_at 未统一约束；模式查询缺 as_of，相似案例调用未传 end_date；历史记录覆盖更新、先 LIMIT 再过滤，历史重放不可靠。 |
| P0 | m1_5_implicit_reasoner/inferencer.py:125–215；m1_5_implicit_reasoner/implicit_signal_adapter.py:94–109；m0_collector/dedup.py | 生成的链未经已有产业图谱进行边证据验证；适配器一律偏多且以推理时间替代原事件；URL/文本哈希无法区分同源转载与新闻修订。 |
| P0 | m3_reasoning_engine/signal_validator.py:204–222；m4_action/action_designer.py:403–411 | 所谓 Bayesian 更新未构建反事实似然；机会置信度不是已校准交易胜率，不能直接用于 Kelly 计算。 |
| P1 | m7_backtester/backtester.py:149–170；core/data_loader.py:131–164、334–346 | 当前日线开盘价入场、固定滑点无法证明盘中消息不取得此前价格；历史候选生成未按每一决策时点重放。勿据此评价月/分钟级策略或实际收益。 |
| P1 | m3_judgment/judgment_engine.py:854–871 | 正常 Step A/B 会序列化信号 ID，测试 ID 含真实日期与事件类别；旧4例直接调用的 _infer_future_events 并未传 ID，故不能将该实验的 ID 污染称为已证实泄漏。 |

## 真实反例与证据时间
- 2024-01 CPI 同比 −0.8% 被赋 2024-01-25 可得；[国家统计局](https://www.stats.gov.cn/sj/zxfb/202402/t20240208_1947623.html) 实际 02-08 发布，晚于 02-05 生效目标。
- 2024-Q2 货政报告被赋 2024-07-10 可得；[央行报告](https://www.pbc.gov.cn/zhengcehuobisi/125207/125227/125957/5347949/2025100917195573922/2025081217013923839.pdf#page=16) 正文日期 08-09，晚于 07-22 目标。
- [国新办 2024-01-24 发布会](https://www.safe.gov.cn/safe/2024/0124/23903.html) 已宣布 02-05 生效日和幅度；即便移除未来CPI，公告后的生效延迟不是预测领先。
- 旧案例把 2023-06-13 标成 MLF 降息；[央行原始 MLF 公告](https://www.chinamoney.com.cn/chinese/scggyhywgggksccz/20230615/2646291.html) 为 06-15。工具类型和方向错误不得以“利率”字样记作命中。
这些均为历史上已知的反例，适用于回归与评估器校准，不是封存样本。

## 分层迭代（不提前定技术栈）
1. 独立 research-only 点时证据模块及合成回归：事件、首次发布/可用、实际发现、修订、独立信源谱系、已公开公告 vs 生效、冻结状态、下一可交易时间。缺时点或证据时保留未知，不能擅用当前时间补值。
2. 修复可重现主链契约：fake LLM+store 产生非空候选，显式区别错误/无信号/无机会；本轮先不改生产调度，不把单纯换模型当改进。
3. 复用图谱，新增有向边的机制、来源、known_from、时滞区间、证据/反证、商业暴露、合格产能和替代；多跳中任何关键关系未知不得判确认，断链保留。新闻直接分类为对照。
4. 使用分时相同的 S0/T0、S1/T0、S0/T1、S1/T1 冻结纸面验证，补直接新闻对照。区分事件预测、商业结果、价格相对市场预期、成本后净表现。无交易是合法选择；不接真实资金。
5. 逐流派提炼来源/时间码/观察变量/条件/反例；不将公开人物收益直接作为可复制证据。按事件簇与时间留出，成交考虑实际可交易时点、停牌、价差、滑点、手续费与未知。

## 接下来交付与边界
点时回归模块待实际离线测试、独立复核后再提交本分支；研究草案不是已接现有日常 pipeline，也不代表市场收益。当前既不合并 master，也不启动任何真实 API、账户或实时交易。后续每个 commit 说明实读范围、测试方法、失败与已知未知。
