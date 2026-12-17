# 安装与使用

[返回首页](../README.md) · [English](USAGE_EN.md) · [模板](../references/artifact-templates.md)

## 安装

需要 Git、Python 3.9+ 和能读取本地源码、写入仓外目录的编码助手。脚本只依赖 Python 标准库。以下两种方式选一种，不要重复安装。

**使用 Skills CLI**（需要 Node.js 和 npm）：

```bash
npx skills add SAIL-Fang/code-kb --skill code-kb
```

**使用 Git**：以读取 `~/.agents/skills/` 的宿主为例。如果宿主使用其他目录，请相应替换。若同名目录已存在，先确认它是否是你维护的副本，不要覆盖。

```bash
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/SAIL-Fang/code-kb.git "$HOME/.agents/skills/code-kb"
python3 "$HOME/.agents/skills/code-kb/scripts/codekb_tool.py" --help
```

在目标 Git 仓根目录打开助手。若未发现技能，重开会话或检查宿主的技能发现路径。也可以让助手直接读取已下载的 [SKILL.md](../SKILL.md)。

## 三个常用请求

**第一次接手项目**

> 使用 code-kb 深读当前仓库，追踪一条正常请求和一条失败路径。把接口、数据模型、外部依赖、测试方法和并行修改风险整理到十份文档中。只读分析，不执行项目程序。校验通过后发布到本地。

**修改功能前**

> 先检查 code-kb 的版本和分析范围。我要修改导出格式，请列出已有扩展点、调用方、兼容约束和最小测试命令。证据不足时回源复核，先不要改代码。

**多个仓库共同交付**

> 分别为本地的 orders 和 payments 仓库生成十份文档，再把两端的调用方向、超时与失败处理写进根目录的 _system-map.md。两端不一致的地方列为待确认项。

## 脚本如何与 Agent 配合

下面是可选的手工操作路径，使用 Bash。进入**要分析的 Git 仓库根目录**，保持同一个终端。这里假设使用了上面的 Git 安装方式；按需更换 `TOOL` 与 `KB`。输出根目录必须在目标仓之外。

```bash
TOOL="$HOME/.agents/skills/code-kb/scripts/codekb_tool.py"
REPO="$(git rev-parse --show-toplevel)"
KB="$HOME/.codekb"
ID="$(basename "$REPO")"
SCOPE='./'
python3 "$TOOL" status --repo-dir "$REPO" --kb-root "$KB" --repo-id "$ID"
```

| 结果 | 下一步 |
|---|---|
| `NO_STORE` | 首次分析，创建草稿。 |
| `CURRENT` | 查看 `kind` 和 `analyzed_paths`。已覆盖就复用；未覆盖要补扫。 |
| `STALE` | 比较已提交与工作树变化，决定定向更新或全量重扫。 |
| `INVALID` | 停下检查。可能是同名仓、人工编辑、旧格式或缺失文件。先保留原件，改用独立 ID，避免覆盖。 |

**仅在需要建库或更新时继续。** `stage-init` 返回这轮的目录和快照；以下命令提取对应路径，不需要 `jq`。`inventory` 只生成阅读清单和估算的依赖关系。

```bash
PLAN="$(python3 "$TOOL" stage-init --repo-dir "$REPO" --kb-root "$KB" --repo-id "$ID" --paths "$SCOPE")"
field() { printf '%s' "$PLAN" | python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
printf '%s\n' "$PLAN"
SNAP="$(field snapshot_file)"
STAGE="$(field stage_dir)"
INV="$(field inventory_file)"
HANDOFF="$(field handoff_file)"
python3 "$TOOL" inventory --repo-dir "$REPO" --out "$INV"
printf '清单：%s\n交接记录：%s\n十份草稿：%s\n快照：%s\n' "$INV" "$HANDOFF" "$STAGE" "$SNAP"
python3 "$TOOL" mint-fingerprint --repo-dir "$REPO" --paths "$SCOPE"
```

**这里需要 Agent 读源码。** 把上面的路径、`PLAN` 和指纹交给助手，让它从 [Step 3](../SKILL.md) 开始，按[模板](../references/artifact-templates.md)在交接目录写阅读记录，在 `STAGE` 下写十份文档。不要在 `STAGE` 放笔记或额外文件。指纹应与 `expect_source_fingerprint` 一致，Commit 用 `git.head_commit`。如只想预览，在校验后停下。

```bash
python3 "$TOOL" validate --stage-dir "$STAGE" --repo-dir "$REPO" &&
python3 "$TOOL" publish --snapshot "$SNAP" &&
python3 "$TOOL" status --repo-dir "$REPO" --kb-root "$KB" --repo-id "$ID"
```

`publish` **不向 GitHub 或任何服务上传内容**。成功后打开 `$KB/$ID/`，里面有十份 Markdown 和一个隐藏的 `.store-meta.json`，后者用于核对来源和文件完整性。不要手改发布目录，下一次在新草稿中更新。

## 定向更新与故障处理

- 变动集中时先读旧十份文档，再深读改动及调用链。30% 是给 Agent 的经验阈值，不是脚本自动执行的策略。变更范围不确定、历史不可用或发生大重构时，全量重扫更稳妥。
- `--paths` 限定指纹范围，不是访问隔离；`inventory` 仍盘点全仓。若只核实 `src/export/` 和 `tests/export/`，使用 `SCOPE='src/export/,tests/export/'`，并在 Scope 中逐项写入相同路径及 `kind: partial`。不要把旧文档中的其他模块冒充为本轮深读。详见[更新规则](../references/scan-and-synthesis-rules.md)。
- `CODEKB_SOURCE_CHANGED`：扫描后来源变化。`CODEKB_STORE_CHANGED`：另一轮已先发布。两者都要重新取快照，复核变化并重新合并。`LOCK_BUSY` 时先检查是否有发布任务在运行。
- 更新保留 `.staging/` 下的草稿与交接记录，上一版路径在 `previous_version`。使用本地文件系统，避免在切换目录的瞬间读取；进程异常中断时先检查旧版备份和锁，不要盲目重试或删除。分享前审阅全部输出。
