# Luna 下一阶段执行提示词

从 [审计](sol-product-audit.zh-CN.md) 与 [路线](next-stage-roadmap.zh-CN.md) 读取当前证据、依赖顺序及验收门槛。以下第一段可整段复制给 Luna。

## 首个任务 · FX-01

```text
你负责 Forex 的 FX-01，只实现近期图表的品种状态与快照一致性。仓库位于
/Volumes/KIOXIA_SSD/Personal_Project/GitHub_Projects/forex。
阅读 docs/sol-product-audit.zh-CN.md、docs/next-stage-roadmap.zh-CN.md。
v0.3.1 参考基线为 5debdf1，对照最新状态后保留已有改动。

开始前运行 pwd -P、diskutil info /Volumes/KIOXIA_SSD、df -h / /Volumes/KIOXIA_SSD .，
检查分支和 git status。外置盘未挂载则停止安装、构建和测试。复用仓库 .venv。
按 docs/macos-development.md 将 UV、pip、XDG、TMPDIR 及适用的模型与浏览器缓存
设置到外置盘，在实际子进程中核对物理路径。仅迁移隔离合成 SQLite。
避免读取真实数据库、密钥或 .env。测试不请求 Yahoo，不运行调度器。

先读 visualData/views.py、forms.py、urls.py、templates/recent_data.html、tests.py，
以及 scheduledTask/models.py、collection.py 和 test_collection.py。
记录旧图表接口的路由、错误语义和 JSON 形状。先写失败测试或离线复现。

最小复现 A
创建一个提交成功的运行及快照。EUR/USD 最新市场时间是固定时钟前 7 天，
BTC 最新市场时间是当前时刻。选择 EUR/USD 时，状态应显示该品种的观测年龄。
切换 BTC 后更新年龄和依据。无快照或无逐品种结果时，来源显示未知，
可独立呈现实际存储的市场时间。合成演示明确标记。

最小复现 B
模拟页面取得状态后、图表响应前发生下一次提交。图表、时间范围及运行证据
必须同属可校验的读取版本。模拟 A 请求在后发的 B 请求之后返回，
界面仍显示 B 的图表、说明与错误状态。浏览器用可控延迟，不依赖真实网络。

实现
优先复用 CollectionRun / CollectionResult / RecentSnapshot 和现有图表查询契约。
在同一次读事务取得图表和证据，或对独立请求作版本校验与一致性恢复。
为旧接口保留现有参数、响应和状态码。将最新采集尝试与已提交快照分开呈现，
遇到相同 started_at 的 UUID 只作稳定排序。质量状态仍按观察语义解释。
使用最小变更。FX-01 无数据库迁移、无生产采集改动、无新模型、无公网部署。

验证
运行 .venv/bin/python -m pip check、.venv/bin/python scripts/verify.py，
并复用 scripts/browser_smoke.py --interactions 测合成图及场景。
写明旧版复现、修复后结果、命令与退出码、通过/失败/跳过数、浏览器观察、
Git diff 范围、未验证项和 Storage Usage Report。
交付一个可审查的独立变更，完成 FX-01 后停止。远程提交、合并、标签和发布
只按本任务实际获得的授权执行。
```

## 后续任务 · 每项单独交接

### FX-02 可追溯解读

以验收后的 FX-01 为基础，交付三个建议问题与证据跳转。复用版本化事实服务，加入只读运行明细和可重复的合成失败场景。普通 seed 命令保持兼容，故障场景使用明确选项及独立空库。固定收盘变化率的时间和数学语义，检查不足两点、零分母、批次已推进、旧库以及缺证据场景。用浏览器验证键盘、窄屏、日期、切换与空态。同步根 README 和中英日入口，示例图片使用合成数据。

### FX-03 质量与点数预算

用 Sol 的 20 柱缺 4 柱和 21,601 点窗口作可复现基线。先保留旧图表行为，为新读入口实现时间桶 OHLC 与显式采样提示，测量点数、字节、查询计划和耗时。对真实已知频率与未知交易日历分别解释 UTC 日期缺失和盘中连续空档。测试 FX 周末、DST、假日、BTC 连续市场与窗口滚动。需要真实样本时记录来源、频率、允许用途与范围，使用 SSD 上的隔离副本。质量检查保持观察模式。

### FX-04 评估与发布

冻结独立合成任务和预期事实，记录运行时间、错误和引用一致性。对比升级前后的用户路径，实际存在参与者时再记录人工定位效率。完成完整 Django 检查、四个 CI 组合、安全检查、离线浏览器和发布演练。根据本轮授权运行 PR 或发布流程。汇报真实制品与完成状态。

### FX-05 可选模型与 MCP

先给出独立的采用决策。确有模型试验需求时，固定模型、语料范围、成本和延迟上限，在隔离的合成任务上比较已交付的确定性基线。模型产出受控意图、参数与显式拒答。验证边界输入、无证据、超时和回退。若有实际的客户端复用需求，评估本地只读 MCP 是否比现有 JSON 或 CLI 更易维护。该任务不阻塞 v0.4.0。
