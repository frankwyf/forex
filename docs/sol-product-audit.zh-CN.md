# Sol 产品与技术审计 · Forex v0.3.1

审计基线为主分支提交 `5debdf1`。本次交付为审计、路线和交接文档。参见 [下一阶段路线](next-stage-roadmap.zh-CN.md) 与 [Luna 执行提示词](luna-next-stage-prompts.zh-CN.md)。

## 结论

Forex 已具备可靠的本地行情研究原型和可维护的开源发布流程。产品体验仍集中在筛选与看图。最有价值的下一步，是让用户选中品种和时间范围后，直接查明数据更新到哪儿、哪个采集环节出了问题、图上变化如何计算，并沿证据跳回同一视图。

仓库已有 `CollectionRun`、`CollectionResult` 和 `RecentSnapshot`。先把记录转成可信、可引用的结构化证据，浏览器、命令行与可选的 AI 客户端才有一致的答案来源。

## 核验结果

| 项目 | 本轮核验 |
| --- | --- |
| 发布与治理 | 正式版 v0.3.1 发布两个源码包、组件清单、校验和及 manifest。标签、远程 main 和本地基线同指 `5debdf1`。主分支与标签规则均为 Active，私密漏洞报告已启用 |
| 本地验证 | Python 3.12.9。依赖检查、Django 检查、迁移差异检查及 78 项测试均成功，失败和跳过均为 0 |
| 图表体验 | Chrome 在新建合成 SQLite 上渲染历史与近期图，四条 OHLC 序列、提示、缩放和模拟请求错误均通过 |
| 数据可靠性 | 事务替换、历史覆盖保护、近期运行状态、迟到拒绝与 SQLite 锁失败均有测试 |
| 数据评估 | 有公开日级参考汇率的 780 次正常滚动对比与故障注入证据。实际两分钟行情、盘中误报率、黄金和 BTC 尚未覆盖 |
| AI 评估 | 合成首项排序实验中 Qwen 命中 15/20，依据同组场景编写的确定性规则命中 20/20。应用只展示固定顺序的简短文字，优先级实验规则也尚未进入产品。人工效率及未见任务泛化尚未测量 |

远程证据见 [v0.3.1 Release](https://github.com/frankwyf/forex/releases/tag/v0.3.1)、[发布工作流](https://github.com/frankwyf/forex/actions/runs/50637381693)、[主分支 CI](https://github.com/frankwyf/forex/actions/runs/50637219219) 和 [安全工作流](https://github.com/frankwyf/forex/actions/runs/50637219218)。实验细节见 [原评估报告](quality-ai-evaluation.zh-CN.md) 和 [逐场景证据](evidence/local-explanation-results.json)。

## 审计发现

| 优先级 | 发现与证据 | 用户影响 |
| --- | --- | --- |
| P0 | **新鲜度使用全局最大值。** [近期视图](../visualData/views.py#L34) 用全部品种的最大市场时间判定 3 天阈值。隔离库中 EUR/USD 最新记录距今 7 天，Bitcoin 刚更新。页面选中 EUR/USD 时状态仍为 `stale=False` | 用户可能把全局新鲜度误读为当前品种的新鲜度 |
| P0 | **图表和证据可能跨快照。** [近期页面](../visualData/templates/recent_data.html#L121) 随页面渲染批次状态，再独立请求图表。图表响应缺少快照标识，前端也缺少响应顺序保护。此项是代码路径发现 | 采集提交或快速切换品种时，图表与说明可能指向不同数据 |
| P1 | **盘中缺口可归为 `observed`。** [现行规则](../scheduledTask/quality.py#L10) 比较市场末端、80% 行数阈值和 UTC 日期集合。在同一 UTC 日内的 20 根两分钟柱中删去连续 4 根，返回 `observed` | 这一状态只表示已执行的规则未命中。界面需要说清观测范围 |
| P1 | **长区间输出缺少点数界限。** [图表构造](../visualData/views.py#L66) 加载全部匹配行。连续两分钟合成数据请求 30 天，返回 21,601 点、2,769,482 bytes。本机预热后 5 次请求中位数 835 ms | 图表和未来事实查询都需要输出预算。此基线使用合成负载 |
| P1 | **运行证据难以用于诊断。** [近期模板](../visualData/templates/recent_data.html#L26) 提供全局时间、告警码和运行 ID。所选品种、实际观测区间与失败原因还需人工核对。普通 `seed_demo` 只生成价格行 | 首次演示缺少“失败后仍能看见旧数据”的完整体验 |
| P1 | **数据库异常时终态可能落库失败。** [采集服务](../scheduledTask/collection.py#L71) 在数据库持续锁定时只留下日志，运行可能仍显示 `running` | 详情需区分尝试、已发布快照和待确认终态 |
| P2 | **文档落后于发布。** 根 README 与本地化指南仍突出 v0.2.0。[架构说明](architecture.md) 仍把已有的部分运行元数据和迟到保护列在未来工作 | 新访客难以发现 0.3.x 的改进与边界 |

本轮重跑的是本地用例和离线冒烟，远程检查核对已发布基线的历史结果。人工效率、真实两分钟行情覆盖率与生产负载依然需要独立证据。

## 外部项目对照

| 参考 | 可借鉴的设计 | 在 Forex 中的落点 |
| --- | --- | --- |
| Evidence | 在同一工作流呈现可复现查询与叙述 | 解读带可点击的品种、时间范围和字段，复用 Django 与 ECharts。[Evidence 源码](https://github.com/evidence-dev/evidence) |
| Metabase | 明确指标与业务用语，为 AI 提供受控上下文 | 为时效、收盘价变化和覆盖率定义固定语义，页面与客户端共享。[Metabot 上下文配置](https://www.metabase.com/docs/latest/ai/configure-metabot-context) |
| OpenLineage | 区分 Job、Run 与 Dataset | 用现有模型区分采集尝试、已发布快照及观测范围。出现真实集成需求时再评估标准导出。[OpenLineage 规范](https://github.com/OpenLineage/OpenLineage/blob/main/spec/OpenLineage.md) |
| Promptfoo | 可重放的数据集与确定性断言 | 复用 Python 离线测试，验证事实引用、拒答和回退。保留独立评估集。[断言说明](https://github.com/promptfoo/promptfoo/blob/main/site/docs/configuration/expected-outputs/index.md) |
| MCP | 以结构化入参与出参复用受限操作 | 先稳定产品契约，存在客户端需求时再评估本地适配。权限由服务端执行。[MCP Tools 规范](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) |

## 验证与存储

- `pwd -P`、`diskutil info /Volumes/KIOXIA_SSD` 和 `df -h / /Volumes/KIOXIA_SSD .` 核实 USB 外置 APFS SSD 与工作路径。
- `.venv/bin/python -m pip check`、`.venv/bin/python scripts/verify.py` 和 `.venv/bin/python scripts/browser_smoke.py --chrome '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --interactions` 均退出 0。
- 仓库约 201 MiB，内含虚拟环境约 196 MiB。共享开发存储约 16 GiB，其中 pip 缓存约 106 MiB、既有模型副本约 15 GiB。审计用隔离库与日志约 1.2 MiB，未构建制品。
- 测试执行路径在 SSD，未发现本轮向内置盘写入大型开发资产。macOS 与现有应用可能产生少量缓存。共享临时目录中本次合成审计库和日志可安全清理。既有模型副本保留。
