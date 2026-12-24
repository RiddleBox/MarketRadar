# MarketRadar FDA-DS v2 | 前瞻采集差分与登记

本轮完成技术实现和准入登记，**不是前瞻预测、策略效果或收益证据**。未启动 Work、真实第二次采集、定时器或交易；未修改 Git。

- 12/24真实全量1608行建成1582个 presentation 身份。25个存在同身份多材料状态；conflict-quarantine.json 保留原始行序号、raw/material hash、源日期、完整冲突状态与原因。某一冲突行消失不等于身份消失或恢复。身份由归一化的药名、厂家、包装编号构成，不是证券或可替代性的证明。
- 差分只有完整、校验通过且非倒退的捕获可运行。初始化0增量候选；旧状态、复核和纯元数据/大小写空白变化不作新增材料。新身份/材料状态变化记录实际 first_seen 和源日期，旧日迟到标记LATE_DISCOVERY。当期未来日期挂起，合适窗口仅释放一次；被替代/消失/冲突取消；消失=未知，原状态回来不重算，真正状态回复变化可追加新转变但保留旧版本首次见时间。不可靠身份和冲突隔离。候选只是下一步查证入口。
- 固定11候选顺序，每个做厂家精确编号与独立医院/采购两类搜索。11家族各冻结1个有可查版本的一手来源产品身份/历史厂家信息，0个匹配具名独立下游目标。Topotecan 标签证明意大利 GSK Manufacturing 为 Sandoz 生产的角色，但无现时产量或医院运营证据；Fresenius 10/30的有货记录不能证12/18之后仍有货。enrichment-log.json 保存链接、日期、查询和排除理由；网页文本及版本已查看，一次直接SPL XML下载超时，未捏造原始字节哈希。
- registration.json：31家族完整留下协调者准入判定，20 NO_NEW_VERSION_SIGNAL / 11 TARGET_MISSING，0预测。两臂同一 common-enriched-packets 文件及 SHA256；不是两独立代理评审结果，不设置虚假的30日揭盲日期。
- 离线19个小样本夹具测试通过；使用同一真实1608行模拟“下周再次收到相同数据”，0事件0新增。**尚没有实际第二周快照**。

## 复验
配合此前 v1 包解压目录 market-radar-live-fda-20261224（不要重复原始快照）。从本目录执行：
```
python -m unittest -v test_diff
python verify_v2.py ../market-radar-live-fda-20261224
```
首次已生成 baseline-ledger.json 与 baseline-report.json。下一周实际取得完整数据后运行：
```
python fda_capture.py --start 2026-12-24 --end 2026-12-30 --out capture-20261231
python snapshot_diff.py advance --capture capture-20261231 --ledger-in baseline-ledger.json --ledger-out ledger-20261231.json --report-out intake-20261231.json
```
日期为已定窗口示例；保留每期原始快照、回执、台账和报告，不覆盖旧文件。未知、源滞后、身份改名等仍需人工处理。后续只有在两臂得到相同证据、具名目标、独立采购/实际交付或运营变化的对应证据及固定时间窗口时，才按v1 PREDICTION-TEMPLATES-zh.md正式登记预测。FDA状态仅中间证据。无医疗操作或交易指示。

