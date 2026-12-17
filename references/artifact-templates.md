# Code-KB 完整十件套产物模板与交接契约

本文件定义两阶段逆向流水线（`Developer Scan` → `Architect Synthesis`）的精确输出结构。`codekb_tool.py validate` 会逐个文件检查必填二级/三级标题、字节充实度、Mermaid 图表、组件名精确一致性与 `Scope of Analysis` 指纹。

---

## 目录索引

1. [阶段一交接件：`developer-scan-<repo>.md`](#阶段一交接件developer-scan-repomd)
2. [产物 1：`business-overview.md`](#产物-1business-overviewmd)
3. [产物 2：`architecture.md`](#产物-2architecturemd)
4. [产物 3：`code-structure.md`](#产物-3code-structuremd)
5. [产物 4：`api-documentation.md`](#产物-4api-documentationmd)
6. [产物 5：`component-inventory.md`](#产物-5component-inventorymd)
7. [产物 6：`technology-stack.md`](#产物-6technology-stackmd)
8. [产物 7：`dependencies.md`](#产物-7dependenciesmd)
9. [产物 8：`code-quality-assessment.md`](#产物-8code-quality-assessmentmd)
10. [产物 9：`ai-loop-splitting-and-redlines.md`](#产物-9ai-loop-splitting-and-redlinesmd)
11. [产物 10：`reverse-engineering-timestamp.md`](#产物-10reverse-engineering-timestampmd)

---

## 阶段一交接件：`developer-scan-<repo>.md`

由研发扫描代理读取 `inventory-<repo>.json` 并逐包深读源码后写入 `handoff_file`（不进入最终发布的 `stage/` 目录）：

```markdown
## Developer Code Scan Results

### Scan Coverage
- **Analyzed deeply**:
  - `./`（全仓深读时填 `./`；局部聚焦扫描时逐行列出深度阅读过的目录/文件，目录带末尾 `/`）
- **Skimmed only**:
  - （仅浏览目录名而未逐行阅读的路径；全仓深读为空时写 `None`）
- **Left out**:
  - （构建产物、缓存、二进制归档等按规则未打开的目录）

### Packages & Modules Found
- `<包或目录路径>` — `<类型: entry / domain / adapter / cli / worker / config / test>` — `<语言>` — `<核心职责 + 关键文件:行号>`

### Build & Execution System
- **Build / Package Tool**: `<go / gradle / maven / poetry / uv / npm / custom script>`
- **Manifest & CI Files**: `<逐个列出文件路径与关键脚本命令>`
- **Verified Test / Check Commands**: `<从源码、Makefile、CI 配置核实的精确命令>`

### APIs, CLI Commands & Contracts Discovered
- `<CLI 子命令 / HTTP 路由 / RPC / 流水线入口>` — `<源码路径:行号>` — `<入参、返回值、退出码或产物文件契约>`

### Data Models, Schemas & Config Contracts
- `<结构体 / 表 / JSON Schema / 环境变量>` — `<源码路径:行号>` — `<关键字段、默认值与不变量>`

### Frameworks, Libraries & External Integrations
- `<库名或外部系统>` — `<精确版本或协议>` — `<在本仓哪个模块被调用及鉴权/超时机制>`

### User Interface
- **UI library**: `<库名与版本；纯后端/CLI 写 None>`
- **Shared components / patterns / tokens**: `<若存在 UI 则详列文件坐标>`

### Test Coverage & Quality Signals
- **Test Directories & Pairing**: `<测试文件分布、Mock/Fixture 方式、未覆盖裸奔模块>`
- **Linting & Gates**: `<静态检查配置、CI 阶段阻断条件>`
- **Technical Debt & Fragile Hotspots**: `<超大文件、硬编码、隐式全局状态、静默吞错点 + 文件:行号>`

## Handoff Summary
- **Critical Architecture Facts**: `<架构合成必须原样保留的核心调用链与不变量，附文件:行号>`
- **Parallel Split Hazards**: `<多子代理并行改码时最容易撞冲突的共享入口或注册表文件>`
```

---

## 产物 1：`business-overview.md`

```markdown
# Business Overview · <仓库名>

## 1. 业务定位与核心职责
- 解决什么具体业务问题、面向哪类调用方（研发人员终端、Jenkins/GitLab CI 流水线、平台后端服务等）。
- 核心输入是什么、经过什么处理、交付什么可观测产物或副作用。

## 2. 核心功能矩阵
| 功能域 / 场景 | 触发入口（命令或接口） | 核心行为与判定规则 | 产出物 / 状态码 | 关键源码坐标 |
|---|---|---|---|---|

## 3. 上下游生态与跨仓边界
- 上游谁调用本仓库（携带什么参数/环境变量/凭证）。
- 本仓库调用哪些下游服务、网关、数据库或外部二进制工具。
- 明确「本仓库管什么」与「本仓库不管什么（由哪个兄弟仓库负责）」。
```

---

## 产物 2：`architecture.md`

**硬校验要求**：必须包含至少 **2 张 `mermaid` 图**（一张组件拓扑 `flowchart`，一张核心业务事务 `sequenceDiagram`），且每张图下方紧跟纯文本流向说明兜底。

````markdown
# Architecture · <仓库名>

## Architecture Analysis

### System Overview
<端到端系统架构总述，指出主入口、控制流主干与核心抽象层>

### Architectural Style
<明确架构形态（如分层 CLI + 多引擎插件架构 / 流水线阶段编排 / 微服务分层等），并给出具体源码目录与接口证据>

### Component Relationships
```mermaid
flowchart TD
    ...
```
> 文本流向兜底：<用紧凑文字完整表述上图的节点调用方向与职责边界>

### Data Flow
<从输入解析 → 配置合并 → 核心处理/外部调用 → 结果归一化 → 输出落盘/回写的完整数据形态变化，注明各阶段关键数据结构名称与所在文件>

### Key Design Decisions
<列出从源码提炼出的关键工程取舍（例如并发控制、超时重试、降级回退、跨平台兼容、安全脱敏），每条附源码文件:行号证据>

## Interaction Diagrams

### 核心事务时序 1：<主流程名称>
```mermaid
sequenceDiagram
    ...
```
> 文本时序兜底：<按 1..N 顺序列出参与者之间的调用、参数与异常分支>

（如有多条截然不同的主干业务流，补充核心事务时序 2）
````

---

## 产物 3：`code-structure.md`

```markdown
# Code Structure · <仓库名>

## 1. 目录与包组织全景
<带职责批注的仓库目录树，精确到每个业务包/子目录>

## 2. 文件分类清册
按「入口层 / 领域与编排层 / 适配器与引擎层 / 配置与契约层 / CI 与脚本层 / 测试与夹具层」分表列出全部关键文件、行数规模与职责摘要（不遗漏任何业务模块）。

## 3. 核心设计模式与标准扩展路径
- 仓库内复用的核心代码模式（如注册表模式、接口适配器、错误包装、日志与退出码约定）。
- **手把手扩展配方（供编码 Agent 直接照抄）**：例如「如何新增一个子命令 / 新增一个扫描引擎 / 新增一条故障判定规则」，按顺序列出需要新建和修改的精确文件与注册点。
```

---

## 产物 4：`api-documentation.md`

```markdown
# API & Contract Documentation · <仓库名>

## 1. 对外入口契约（CLI / HTTP / RPC / Pipeline）
逐一列出所有公开命令、HTTP 路由或流水线入口：
- 完整参数/标志位列表（类型、必选/可选、默认值、互斥约束）
- 标准输出 / JSON 制品完整字段 Schema（含字段类型与示例）
- 退出码（Exit Codes）或 HTTP 状态码精确语义表（附源码定义行号）

## 2. 核心内部接口与数据结构
列出跨模块交互的核心 Interface / Trait / Class / Struct / Pydantic Model 原型签名、字段含义与不变量约束（附 `文件路径:行号`）。

## 3. 配置项与环境变量契约
| 配置键 / 环境变量 | 来源（文件 / CLI / 环境） | 默认值 | 敏感级别 | 作用与读取位置（`文件:行号`） |
|---|---|---|---|---|
```

---

## 产物 5：`component-inventory.md`

**硬校验要求**：所有业务组件必须在 `## Components` 下以 `### <组件精确名称>` 作为三级标题逐个展开；`reverse-engineering-timestamp.md` 中的 `analyzed.components` 列表必须与这里的 `### <组件精确名称>` **逐字完全一致**！若仓库包含前端页面/UI，在文件末尾追加 `## User Interface`（该节不计入 `analyzed.components`）。

```markdown
# Component Inventory · <仓库名>

## Components

### <组件名称 1>
- **路径范围**：`<目录或文件列表>`
- **核心职责**：<一句话定性 + 详细行为边界>
- **公开符号与关键入口**：`<主要函数/方法/类型名及行号>`
- **上游调用方（Fan-in）**：`<哪些内部组件或入口调用它>`
- **下游依赖项（Fan-out）**：`<它调用哪些内部组件或外部系统>`
- **状态与并发特征**：<无状态纯函数 / 读写本地文件锁 / 外部网络 I/O / 子进程管理>

### <组件名称 2>
...
```

---

## 产物 6：`technology-stack.md`

```markdown
# Technology Stack · <仓库名>

## 1. 语言与运行时基线
- 主语言与精确版本下限（如 Go `1.22+`、Python `3.10+`、Node `22+`）、目标操作系统/架构矩阵（`linux-amd64`、`darwin-arm64`、`windows-amd64` 等）。

## 2. 核心框架与第三方库版本表
| 依赖包名 | 版本号 | 所属清单文件 | 在本仓中的具体用途与调用位置 |
|---|---|---|---|

## 3. 构建、打包与运行环境要求
- 编译参数（如 `CGO_ENABLED`、ldflags 版本注入、打包脚本）。
- 运行期外部二进制、SDK 或挂载目录依赖（如 JDK、Android SDK、服务可达性）。
```

---

## 产物 7：`dependencies.md`

```markdown
# Dependencies · <仓库名>

## 1. 内部模块依赖拓扑（Import DAG）
- 给出包与包之间的依赖方向表或 Mermaid 图（标明底层基础包、中间服务包、顶层入口包，指出是否存在循环依赖或高扇入核心包）。

## 2. 外部库依赖明细
- 按用途分组（CLI/Web 框架、序列化/配置、网络与鉴权、测试与断言工具），说明替换成本与版本锁死约束。

## 3. 跨仓库与外部基础设施依赖
| 外部系统 / 兄弟仓库 | 交互方式（HTTP / SSH / CLI / 共享文件） | 鉴权机制 | 超时与重试策略 | 故障时的降级表现 |
|---|---|---|---|---|
```

---

## 产物 8：`code-quality-assessment.md`

```markdown
# Code Quality Assessment · <仓库名>

## 1. 单元测试与覆盖现状
- 现有测试文件清单、测试框架用法、Fixture/Mock 组织方式。
- **模块级覆盖度盘点**：明确列出「已有扎实单测覆盖的模块」与「当前零测试或仅测皮毛的高风险裸奔模块」。

## 2. 静态检查与 CI/CD 门禁剖析
- `.gitlab-ci.yml` / `Jenkinsfile` / `Makefile` 各阶段拆解（触发条件、使用的 Runner/镜像、执行的检查项、产出的 Artifacts）。

## 3. 复杂度热点与技术债清单
结合代码行数、分支复杂度与耦合度，逐条列出真实技术债（附 `文件:行号`）：
- 超大文件或职责混杂模块
- 静默忽略错误、硬编码路径/地址、缺少超时保护的子进程或网络请求
- 平台差异处理脆弱点
```

---

## 产物 9：`ai-loop-splitting-and-redlines.md`

本文件直接喂给 AI Loop 的拆单规划器（`spec-planner`）、并行编码子代理（`implementer`）与独立盲审员（`blind-reviewer`）：

```markdown
# AI Loop Splitting & Redlines Playbook · <仓库名>

## 1. 已核实的构建与测试命令手册
- **单包/单文件极速 TDD 命令**（供 `implementer` 在 worktree 高频运行）：`<精确命令>`
- **全量回归与静态检查命令**：`<精确命令>`。注明工作目录和出处；未执行的写“从配置核实，未实跑”。
- **CI 执行机环境注意事项**：<说明哪些测试可离线运行，哪些依赖特定服务或挂载>

## 2. 子任务并行切分安全接缝与串行瓶颈
- **天然可并行区域（Disjoint Parallel Zones）**：列出彼此无文件交集、可安全分配给多个 `git worktree` 子代理同时开发的目录集合（例如各独立扫描引擎子目录、独立规则分析器）。
- **高冲突串行瓶颈文件（Shared Bottlenecks — 严禁两张并行子单同时修改！）**：明确列出共享入口注册表、全局配置结构体、CLI 根命令挂载文件、公共错误码定义文件（拆单时若多个切片需触碰这些文件，必须先拆一张前置契约铺路单，或显式添加 `Blocked by`）。

## 3. 禁改红线与历史暗坑（Gotchas）
- **严禁 AI 擅自修改的红线路径/行为**：（如 `.gitlab-ci.yml`、发布密钥配置、向后兼容的外部 JSON 字段名、历史遗留特定拼写接口等）。
- **已核实的踩坑记录**：逐条写清现象、根因源码位置与正确写法，防止编码子代理与盲审员重踩覆辙。
```

---

## 产物 10：`reverse-engineering-timestamp.md`

**硬校验要求**：文件末尾的 `yaml` 代码块由 `codekb_tool.py validate` 严格解析校验；`fingerprint` 必须通过运行 `python3 <skill_dir>/scripts/codekb_tool.py mint-fingerprint --repo-dir <repo_dir> --paths <逗号分隔路径>` 实测生成并原样填入！

````markdown
# Reverse Engineering Timestamp

## Run Record

- Date: 2026-12-16T08:00:00Z
- Repo ID: <repo_id>
- Remote: omitted
- Branch: <branch name>
- Commit: <40位完整 HEAD commit SHA>
- Pipeline: developer-scanner + architect-synthesizer

## Scope of Analysis

```yaml
scope_version: 1
kind: full
intent: baseline-reverse-engineering
fingerprint: sha256:<由 mint-fingerprint 生成的精确哈希>
analyzed:
  paths:
    - ./
  components:
    - <与 component-inventory.md 中 ### 标题逐字一致的组件名 1>
    - <与 component-inventory.md 中 ### 标题逐字一致的组件名 2>
shallow:
  paths: []
```
````

### `Scope of Analysis` 填写铁律
1. 只有真正对全仓代码完成深度逆向时，才允许填 `kind: full` 且 `analyzed.paths` 包含 `./`。
2. 局部聚焦扫描必须填 `kind: partial`，此时 `analyzed.paths` 列出实际深读的子目录（末尾带 `/`）或文件，**严禁包含 `./`**。
3. `analyzed.components` 的每一项必须与 `component-inventory.md` 里 `## Components` 下的 `### <名称>` 完全一致（多字、少字、大小写不同都会被 `validate` 拦截报错）。
