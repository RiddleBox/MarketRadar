---
name: market-transmission-bottleneck
description: 从新闻与原始披露提炼点时可核验的产业链多跳、瓶颈、商业暴露和断链假设，输出研究候选而非交易指令。
---
# 执行
输入：决策时间、可得公开证据、冻结产业图谱/历史案例版本、市场/行业上下文；若缺价格预期证据不得宣称领先。
1. 将公开新闻拆为事实，区分发生、首发、版本、被本系统观测与就绪时间，标记原始来源谱系。保留证据、反证、未知及相互矛盾记录。
2. 建有向关系：终端需求→订单→合格产能需求；上游供应约束→下游产量/成本；库存、替代、扩产/良率、客户议价、长单定价为抵消路径。区分物理需要、订单证据、公司真实业务暴露和财务增量；一个产业类别并不代表同类公司受益。
3. 每条边至少一个已冻结出处与可见时点、机制、正负方向、传导时滞区间、置信理由、证伪条件；区分事实和假说。一跳缺证则链仅待证。一个原始信源的转载不是独立证据；共享需求/订单不可双计。
4. 反事实：移除需求/增加合格供给/允许替代后，瓶颈是否仍存在？宣布扩产不等于投产，投产不等于达到良率或订单，销量增长不保证单价/利润。
5. 分离披露、订单、生产、收入、首次公告/市场价格反应的时间轴。把过去已明确公告和生效分离；已发生的市场反应不是待捕捉收益。市场定价未知时只留研究候选。
6. 冻结点时图和候选。保留直接新闻基准、传导假说和反例，不能把事后成功故事充当盲测。候选移交 paper-simulation-attribution，不产生真钱指令。
输出 EvidenceLedger、PointInTimeIndustryGraph、BottleneckCard、CounterfactualRegister、OpportunitySnapshot、RejectionLog。独立复核每跳证据、反证、价格预期、未知与重复归因。若关键证据缺失/断链即停止晋级，不反复改叙事。
校准：AI 算力需求→CoWoS/HBM（[NVIDIA 2023-05](https://investor.nvidia.com/news/press-release-details/2023/NVIDIA-Announces-Financial-Results-for-First-Quarter-Fiscal-2024/default.aspx)、[台积电 2023-07](https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2023-07/7ec677062ca442e429b632ccd6d4f31ad53b1ce7/TSMC%202Q23%20Transcript.pdf#page=7)、[Micron 2024-02](https://investors.micron.com/news/press-release/2024/Micron-Commences-Volume-Production-of-Industry-Leading-HBM3E-Solution-to-Accelerate-the-Growth-of-AI-02-26-2024/default.aspx)）。反例：光伏需求增长但硅料扩产消解稀缺性（[SEC披露](https://www.sec.gov/Archives/edgar/data/1477641/000110465923026430/tm238058d1_ex99-1.htm)、[IEA 2023展望](https://www.iea.org/reports/renewable-energy-market-update-june-2023/is-there-enough-global-wind-and-solar-pv-manufacturing-to-meet-net-zero-targets-in-2030)、[SEC 2024回报](https://www.sec.gov/Archives/edgar/data/1477641/000110465924028452/tm247477d1_ex99-1.htm)）。已知历史只用于校准，不表明证券收益或当时价格尚未反映。
