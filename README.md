# Code-KB · 给下一个 Agent 留一份能查证的代码地图

**把现有 Git 仓库整理成 10 份 Markdown，让接手的人和 Agent 知道从哪里读、哪些地方不能并行改、改完如何验证。**

[安装与使用](docs/USAGE.md) · [English quick start](docs/USAGE_EN.md) · [十份文档模板](references/artifact-templates.md) · [设计来源](NOTICE.md)

例如，两个 Agent 要分别给命令行工具增加 JSON 和 CSV 导出。两个编码器可以分开写，但它们可能都要修改同一个命令注册表，还需要约定输出失败时的退出码。Code-KB 要求把这些共享修改点、调用方、测试入口和源码行号写下来。拆单时先约定接口，再分配任务；评审时可以沿着同一条路径检查集成结果。

## 快速开始

已有 Git、Python 3.9+ 和支持 Agent Skills 的编码助手即可。选择一种安装方式。使用 Skills CLI 时：

```bash
npx skills add SAIL-Fang/code-kb --skill code-kb
```

也可以[直接克隆到技能目录](docs/USAGE.md#安装)。在目标仓库里打开助手，发出请求（不支持斜杠命令时直接点名技能）：

```text
/code-kb 只读分析当前仓库，生成完整十份文档。标出核心流程、异常分支、
共享修改点和最小回归命令。关键结论附文件和行号，未跑的测试明确标注。
```

**Agent 负责读源码、判断业务规则和写文档；Python 脚本负责盘点文件、计算 SHA-256、校验和本地发布。** 单独运行 `inventory` 只会得到清单。默认输出在 `~/.codekb/<仓库名>/`，无需 AWS 账号、向量数据库或额外的 Python 包。

```mermaid
flowchart LR
    A[检查源码指纹及范围] --> B{可复用？}
    B -->|是| C[按需求查阅已有文档]
    B -->|否| D[清点文件与分批阅读]
    D --> E[开发扫描记录]
    E --> F[架构归纳与十份文档]
    F --> G[检查结构、版本与指纹]
    G -->|通过| H[发布到本地目录]
    G -->|来源变动| A
```

## 十件套清单

| # | 文件 | 内容 |
|---|---|---|
| 1 | `business-overview.md` | 业务定位、功能矩阵、上下游边界 |
| 2 | `architecture.md` | 架构风格、组件拓扑 flowchart、核心事务 sequenceDiagram |
| 3 | `code-structure.md` | 目录全景、文件分类清册、手把手扩展配方 |
| 4 | `api-documentation.md` | CLI/HTTP/配置契约，精确到行号 |
| 5 | `component-inventory.md` | 组件职责、扇入扇出、并发特征 |
| 6 | `technology-stack.md` | 语言运行时、依赖版本、构建环境 |
| 7 | `dependencies.md` | 内部依赖 DAG、外部集成点与故障边界 |
| 8 | `code-quality-assessment.md` | 测试覆盖、CI 门禁、技术债 |
| 9 | `ai-loop-splitting-and-redlines.md` | 并行安全接缝、串行瓶颈、禁改红线、暗坑 |
| 10 | `reverse-engineering-timestamp.md` | 运行记录 + 机器可读 Scope 指纹块 |

接手项目先读 1、2、5；拆单先读 9，再查 3、4；评审优先看 4、7、8。每次先用第 10 份确认版本及覆盖范围。多仓分析可在各仓目录之外单独维护 `_system-map.md`，记录由谁调用谁、两端的契约与证据。

## 与 AI-DLC 的关系

参考了亚马逊云科技（AWS）的 [AI-DLC Workflows v2.12.0 · Reverse Engineering](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/aidlc-common/stages/inception/reverse-engineering.md) 和[九份产物模板](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/knowledge/aidlc-developer-agent/re-artifacts.md)。借用的核心做法是：按仓复用知识、区分深读与略读、先写草稿，再核对分析范围与源码指纹。

本项目把这一步做成独立技能，并在上游九份产物之外增加了表中第 9 份**并行开发与变更边界手册**。它不是 AWS 官方项目，不要求安装完整 AI-DLC 工作流，也不承诺与其内部存储格式兼容。上游 MIT-0 许可与版本见 [NOTICE](NOTICE.md)。

## 命令速查

| 命令 | 作用 |
|---|---|
| `status` | 检查知识库新鲜度：NO_STORE / CURRENT / STALE / INVALID |
| `inventory` | 文件分类、行数、import 依赖、扫描分批建议 |
| `stage-init` | 建 CAS 快照与临时工作台 |
| `mint-fingerprint` | 生成 scope 内源文件的 SHA-256 指纹 |
| `validate` | 校验 10 份文档结构、组件对齐、指纹一致 |
| `publish` | 加锁，核对来源与知识库代次，替换本地目录并保留上版 |

## 使用边界

- `CURRENT` 只说明已记录范围内的文件内容未变。只扫过一个模块，不能据此断言整个仓库都已核实。
- 自动校验覆盖文件、标题、最低字节数、图表类型、组件名与指纹。它不会逐条证明行号、业务结论或测试结果。导入关系来自启发式分析，动态调用需要回源确认。
- 工具不上传代码。助手是否把源码发送给模型由你的宿主和模型配置决定。知识库、扫描笔记和备份应按源码同等保密，分享前检查敏感信息。
- [执行流程](SKILL.md)和模板以中文为主。可要求助手用英文写正文，保留校验需要的标题。macOS 上可用 `python3 -B evals/test_tool.py -v` 离线验证工具；Windows 未实测。
