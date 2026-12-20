# Forex 的 AI 与安全审计

审计日期为 2026-12-20（UTC）。基线为 `main` 的 `a2d134032eeeabc5f5fc74fe1aa18d3e05329029`，即 v0.2.0。检查范围包括受版本控制的 Django 代码、采集与组批逻辑、测试入口、CI 和发布配置，以及 GitHub 公开元数据。本次做静态评审与上游公告核对。实际依赖全量扫描、浏览器回归、并发与迁移行为由实施 PR 验证。

配套文档见 [实施路线](ai-security-upgrade.zh-CN.md) 和 [Luna 交接提示词](luna-ai-security-prompts.zh-CN.md)。

## 产品定位与信任边界

Forex 适合定位为可在本地运行的行情数据工程项目。贡献者可用合成数据看图并复现导入行为，操作者可显式刷新市场数据。下一步要让用户判断图表里的数据来自哪一轮、截至何时、是否完整，以及刷新失败后系统保留了什么。

~~~mermaid
flowchart LR
    P[行情提供方] --> C[采集器与每轮 CSV]
    C --> V[校验与事务发布]
    V --> D[(本地 SQLite)]
    A[已登录且获授权的 Django 管理员] --> D
    D --> Q[只读图表查询]
    Q --> B[浏览器与本地 ECharts]
    S[贡献者代码与依赖] --> CI[只读权限 CI]
    CI --> R[标签发布与源码包]
~~~

| 边界 | 资产与控制 | 威胁前提与剩余风险 |
| --- | --- | --- |
| Provider → 组批 → SQLite | 每轮独立目录，固定品种，校验必需列、UTC 时间和有限数值。通过后事务替换，历史批次另有覆盖回退保护。见 [采集器](../scheduledTask/DataCollector.py#L31) 和 [导入器](../scheduledTask/importers.py#L121) | 上游故障可送回语法正确但过短或陈旧的数据。近期快照缺少覆盖与提交顺序校验，不能通过文件完整性推断市场数据完整性 |
| 浏览器 → Django | 图表使用 ORM 与表单校验。管理站点与图表路由分开。现有模型在管理站点注册。见 [路由](../forex/urls.py#L5)、[图表查询](../visualData/views.py#L64) 和 [模型注册](../scheduledTask/admin.py#L1) | 外部请求者只能访问实际暴露给它的 HTTP 接口。若服务被暴露，匿名读查询可触发数据库与序列化工作，图表范围校验不能替代访问控制和资源预算。获授权的工作人员写入也可能绕开导入器的去重逻辑 |
| 启动进程 → 配置、文件与秘密 | 本地设置默认可加载仓库 `.env`，环境变量优先。关闭 DEBUG 后校验 key 与 hosts、要求 HTTPS。测试设置选择专用 SQLite。见 [设置](../forex/settings.py#L11)、[测试设置](../forex/test_settings.py#L6) | 有本机配置写权限的操作者或程序可改变运行模式。实际代理、监听地址与权限取决于部署，源码不能证明公网隔离。当前测试进程内的网络替换不能约束原生网络库或子进程 |
| GitHub PR → CI → 标签与资产 | PR 工作流使用只读内容权限，Action 固定 SHA。标签重跑矩阵，校验主分支祖先与版本再发布，发布作业拥有内容写权限。见 [CI](../.github/workflows/ci.yml#L3) 和 [发布流程](../.github/workflows/release.yml#L14) | 控制高权限维护账号或被信任的发布依赖会扩大影响。压缩包 SHA-256 可校验传输后的内容，构建身份仍需要独立证明。公开 PR 文本与日志对维护代理是非可信输入 |
| 后续可选 AI → 已批准的事实 | 规划只允许枚举、运行引用及聚合摘要，调用可选，输出经过校验 | 模型会误读上下文或产生不受证据支持的结论。进程隔离、数据白名单和无工具权限是关键控制，提示词与 JSON Schema 不能独立证明事实正确 |

## 审计发现与优先级

| ID | 证据与判断 | 处理顺序 |
| --- | --- | --- |
| S1 | [依赖约束](../constraints.txt#L9) 固定 Django 5.2.18。上游 5.2.19 和 5.2.20 已发布安全修复。确认版本落后，具体公告的可达性须按使用功能判断，例如本项目模型未用 GIS RasterField。12 月审计时 5.2.20 是上游列出的最新 5.2 LTS 补丁。见 [Django 5.2.19](https://docs.djangoproject.com/en/5.2/releases/5.2.19/)、[5.2.20](https://docs.djangoproject.com/en/5.2/releases/5.2.20/) 和 [支持版本](https://www.djangoproject.com/download/) | **P0**，首个 PR 升级同分支补丁并验证 |
| S2 | [第三方组件说明](../THIRD_PARTY_NOTICES.md#L5) 记录仓库内 ECharts 5.6.0，处于 GHSA-fgmj-fm8m-jvvx 的影响版本范围。当前 [图表构造](../visualData/views.py#L43) 使用 `Line`，输入为日期和数值 OHLC，尚未发现该公告涉及的 `Lines` 路径可达。Python 扫描不会凭这个 vendored JS 文件识别它。见 [GHSA](https://github.com/advisories/GHSA-fgmj-fm8m-jvvx) 和 [Apache ECharts 6.1.0](https://github.com/apache/echarts/releases/tag/6.1.0) | **P1**，登记组件，单独升级并做浏览器回归 |
| S3 | GitHub 公开 API 返回 `main.protected=false`，有效规则返回空数组，最新发布 `immutable=false`。私密报告、秘密扫描及账号设置未从公开接口核实。发布作业中构建与上传共用写权限，上传使用 `dist/*`。构建脚本基于 Git 跟踪树和少量路径规则，无通用秘密扫描。见 [main 元数据](https://api.github.com/repos/frankwyf/forex/branches/main)、[有效规则](https://api.github.com/repos/frankwyf/forex/rules/branches/main)、[发布元数据](https://api.github.com/repos/frankwyf/forex/releases/latest) 和 [归档器](../scripts/build_release.py#L19) | **P1**，压缩权限、固化发布清单、验证来源，再由维护者启用规则 |
| S4 | PR CI 做的是依赖安装与 `pip check`，仓库有 Dependabot 更新配置。当前已跟踪工作流缺少全量依赖公告检查、制品 SBOM 和工作流静态检查。版本约束未验证发行包哈希。见 [CI](../.github/workflows/ci.yml#L35)、[Dependabot](../.github/dependabot.yml) 和 [pip 安全安装文档](https://pip.pypa.io/en/stable/topics/secure-installs/) | **P1**，先生成实际清单和扫描基线，按风险选择门禁 |
| D1 | 历史和近期任务的失败路径返回 0，日志提供部分上下文，表里只有市场时间与 OHLC。训练 CSV 另走固定目录，逐品种捕获异常，外层仍可能写成功日志。历史、近期的批次事务已有测试。见 [任务](../scheduledTask/views.py#L19)、[训练采集](../scheduledTask/DataCollector.py#L131)、[模型](../scheduledTask/models.py#L4) 和 [既有回归](../scheduledTask/tests.py#L390) | **P1**，先给近期快照加可追溯运行记录；训练路径独立梳理 |
| D2 | 近期导入在完成文件和内容校验后直接事务替换，缺少每品种窗口质量与新旧批次顺序策略。近期图按库内最后时间取范围，陈旧快照也可正常显示。近期任务目前以 UTC 日期作请求端点并采用工作日 Cron，不能从调度频率推断每类资产的实时新鲜度。见 [导入器](../scheduledTask/importers.py#L208)、[图表](../visualData/views.py#L83) 和 [采集窗口](../scheduledTask/DataCollector.py#L80) | **P1**，依赖 D1 的证据，先观察再判定并验证并发 |
| H1 | 历史图可省略上下界并将匹配结果完整装入内存。默认 DEBUG 为本地开发模式，部署拓扑未核实。现有测试验证器组合了隔离 SQLite 和 Python 网络/行情入口 mock。见 [图表](../visualData/views.py#L43)、[配置](../forex/settings.py#L30) 和 [测试执行器](../forex/test_runner.py#L9) | **P2**（本地），如准备公网暴露则前移为发布前要求 |

S1/S2 的版本信息来自上游。S3 是查询时点的公开状态。D1/D2/H1 是源码能支持的机制判断，未执行针对生产环境的验证。原始数据、真实配置、账号令牌和私有安全设置未纳入审计。

## 开源项目调研与选型

选择依据是能否在现有 Django/SQLite 项目独立验证、可否保留离线演示、引入的权限与维护成本。表中的采用建议是针对 Forex 的判断。

| 调研对象 | 核实到的做法 | Forex 的采用决定 |
| --- | --- | --- |
| [Django](https://github.com/django/django) | 安全修复通过维护中的发行分支交付，并公布受影响版本 | 直接升级 5.2 LTS 安全补丁，保留既有 Python/OS CI，按补丁 PR 发布 |
| [OpenLineage](https://github.com/OpenLineage/OpenLineage) 与 [Great Expectations](https://github.com/fivetran/great_expectations) | 前者标准化 run、job、dataset 及扩展元数据，后者将数据预期当成可验证契约 | 借用运行 ID、输入输出范围、可解释规则与验证结果。用 Django 实现当前需要的子集，未来确有跨系统消费者再考虑标准事件输出 |
| [PyPA pip-audit](https://github.com/pypa/pip-audit) 与 [dependency-review-action](https://github.com/actions/dependency-review-action) | 一个检查已解析 Python 环境/依赖，一个评审 PR 的依赖变化及许可证 | 首选前者产出基线和周期审计。确认依赖图覆盖后再把后者作为增量门禁。ECharts 通过独立组件清单覆盖 |
| [zizmor](https://github.com/zizmorcore/zizmor) 与 [OpenSSF Scorecard](https://github.com/ossf/scorecard) | 前者检查 GitHub Actions 的权限、凭据和工作流写法。后者评估仓库治理指标 | 优先试一个 zizmor 检查。按 Scorecard 逐项解释治理差距，整体评分不作为发布标准 |
| [actions/attest](https://github.com/actions/attest) 与 [GitHub 发布校验](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/verify-release-integrity) | 可对工作流输出生成制品证明，GitHub 的不可变 Release 可验证上传资产 | 对实际分发的归档和清单做验证。先比较原生不可变发布与独立工作流证明是否覆盖使用场景，按需启用并实测 |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) 与 [Promptfoo](https://github.com/promptfoo/promptfoo/blob/main/site/docs/configuration/expected-outputs/index.md) | 结构化输出与评测案例可随代码一起维护。确定性断言可以验证结构及关键字段 | 借用结构化响应和固定样本的思路。先用现有 Python 测试，不增加运行时 Agent SDK 或 Node 依赖。模型替换或多模型评测形成真实需求后再评估工具 |
| [yfinance](https://github.com/ranaroussi/yfinance/blob/main/README.md) 与 [Apache ECharts](https://github.com/apache/echarts/releases) | yfinance 将库的许可证与实际数据使用权分开说明，ECharts 发布单独的浏览器制品 | 源码、合成数据与市场数据分开治理。市场数据对外分发或交给模型前另核对授权和数据流，跟踪浏览器制品、版本与许可证 |

截至审计日，值得吸收的 AI 趋势是把输入约束、结构化输出、离线评测和权限控制纳入交付。OWASP 2026 将提示注入和过度授权分开描述，因此即便未来引入模型，模型的结果也不能触达写库、采集、Shell 或发布权限。供应链方向则把版本公告、依赖清单、发布来源和下载验证串起来。两类改进共用同一原则：让用户能追溯结论与制品的来源。见 [OWASP Prompt Injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/)、[OWASP Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/) 和 [GitHub 制品证明](https://docs.github.com/en/actions/concepts/security/artifact-attestations)。
