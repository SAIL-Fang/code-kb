#!/usr/bin/env python3
"""Self-contained configuration for code-kb skill.

All defaults and path conventions live here so the skill runs out-of-the-box
when copied across Mac, Linux VPS, or other agents with zero env setup.
"""

from pathlib import Path

# Keep generated material out of the source checkout by default.
DEFAULT_KB_ROOT = Path.home() / ".codekb"

# Canonical 10 deep reverse-engineering artifacts required for every repository.
REQUIRED_ARTIFACTS = [
    "business-overview.md",
    "architecture.md",
    "code-structure.md",
    "api-documentation.md",
    "component-inventory.md",
    "technology-stack.md",
    "dependencies.md",
    "code-quality-assessment.md",
    "ai-loop-splitting-and-redlines.md",
    "reverse-engineering-timestamp.md",
]

# Mandatory section markers verified by `codekb_tool.py validate` to prevent
# shallow placeholder stubs.
REQUIRED_HEADINGS = {
    "business-overview.md": [
        "## 1. 业务定位与核心职责",
        "## 2. 核心功能矩阵",
        "## 3. 上下游生态与跨仓边界",
    ],
    "architecture.md": [
        "## Architecture Analysis",
        "### Architectural Style",
        "### Component Relationships",
        "### Data Flow",
        "## Interaction Diagrams",
    ],
    "code-structure.md": [
        "## 1. 目录与包组织全景",
        "## 2. 文件分类清册",
        "## 3. 核心设计模式与标准扩展路径",
    ],
    "api-documentation.md": [
        "## 1. 对外入口契约（CLI / HTTP / RPC / Pipeline）",
        "## 2. 核心内部接口与数据结构",
        "## 3. 配置项与环境变量契约",
    ],
    "component-inventory.md": [
        "## Components",
    ],
    "technology-stack.md": [
        "## 1. 语言与运行时基线",
        "## 2. 核心框架与第三方库版本表",
        "## 3. 构建、打包与运行环境要求",
    ],
    "dependencies.md": [
        "## 1. 内部模块依赖拓扑（Import DAG）",
        "## 2. 外部库依赖明细",
        "## 3. 跨仓库与外部基础设施依赖",
    ],
    "code-quality-assessment.md": [
        "## 1. 单元测试与覆盖现状",
        "## 2. 静态检查与 CI/CD 门禁剖析",
        "## 3. 复杂度热点与技术债清单",
    ],
    "ai-loop-splitting-and-redlines.md": [
        "## 1. 已核实的构建与测试命令手册",
        "## 2. 子任务并行切分安全接缝与串行瓶颈",
        "## 3. 禁改红线与历史暗坑（Gotchas）",
    ],
    "reverse-engineering-timestamp.md": [
        "# Reverse Engineering Timestamp",
        "## Run Record",
        "## Scope of Analysis",
    ],
}

# Minimum substantive byte size per artifact (guards against 3-line stubs).
MIN_ARTIFACT_BYTES = {
    "reverse-engineering-timestamp.md": 220,
    "_default": 900,
}

# Harness, VCS, dependency, and cache directories skipped even if tracked in Git.
ALWAYS_SKIP_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "vendor",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".venv",
    "venv",
    ".tox",
    ".idea",
    ".vscode",
    ".claude",
    ".kiro",
    ".codex",
    ".cursor",
    ".opencode",
    ".aidlc",
    "aidlc",
    ".ua",
    ".understand-anything",
    ".scratch",
    ".codekb",
    ".aws",
    ".ssh",
    ".gnupg",
}

# Build-output directory names skipped ONLY when untracked or outside Git,
# so hand-written tracked packages like `internal/build/` or `bin/` are preserved.
UNTRACKED_SKIP_DIR_NAMES = {
    "dist",
    "build",
    "out",
    "target",
    "bin",
    "obj",
}

SKIP_DIR_NAMES = ALWAYS_SKIP_DIR_NAMES | UNTRACKED_SKIP_DIR_NAMES

SKIP_FILE_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".so",
    ".dylib",
    ".dll",
    ".exe",
    ".o",
    ".a",
    ".class",
    ".jar",
    ".war",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".bz2",
    ".xz",
    ".7z",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".sqlite",
    ".db",
    ".lock",
}


def resolve_default_kb_root() -> Path:
    return DEFAULT_KB_ROOT.resolve()
