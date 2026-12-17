# Code-KB Quick Start (English)

Code-KB is an agent skill that turns an existing Git repository into 10 source-cited Markdown documents. The documents are designed for the next coding agent: it can find the architecture, interfaces, data contracts, tests, integration failure boundaries, and parallel-change hazards before touching code.

## Install

Requires Git, Python 3.9+, and an agent that can read a local repository and write outside it. The CLI uses only the Python standard library.

```bash
npx skills add SAIL-Fang/code-kb --skill code-kb
```

Or clone it into the skills directory recognized by your host. For example, on a system that uses `~/.agents/skills/`:

```bash
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/SAIL-Fang/code-kb.git ~/.agents/skills/code-kb
python3 ~/.agents/skills/code-kb/scripts/codekb_tool.py --help
```

## The ten documents

`business-overview.md`, `architecture.md`, `code-structure.md`, `api-documentation.md`, `component-inventory.md`, `technology-stack.md`, `dependencies.md`, `code-quality-assessment.md`, `ai-loop-splitting-and-redlines.md`, and `reverse-engineering-timestamp.md`.

Every important claim should point to a repository-relative `path:line` citation. The tenth document records the exact commit and analysis scope so a later run can reuse or refresh the right material.

## Try it on a repository

Open the target checkout in your coding assistant and ask:

> Use code-kb to document this repository. Trace a successful operation and a failure path, cite the source files and lines, and identify changes that would conflict if assigned to two agents. Keep the source read-only. Write the body in English, retaining the required template headings. Validate all ten documents before publishing locally.

The workflow and templates are primarily in Chinese. The following Bash commands check freshness and create a working area for a first scan. They do not generate the prose. Run them from the target Git checkout after installing as above.

```bash
TOOL=~/.agents/skills/code-kb/scripts/codekb_tool.py
REPO="$(git rev-parse --show-toplevel)"
KB=$HOME/.codekb

python3 "$TOOL" status --repo-dir "$REPO" --kb-root "$KB"
```

`CURRENT` means the recorded scope is unchanged, not necessarily that it covers the task. For `STALE`, inspect the change set and choose a focused refresh or a full rescan. For `INVALID`, preserve the old output and investigate or choose a fresh ID. For `NO_STORE`, start the first scan:

```bash
PLAN="$(python3 "$TOOL" stage-init --repo-dir "$REPO" --kb-root "$KB" --paths ./)"
field() { printf '%s' "$PLAN" | python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
STAGE="$(field stage_dir)"
SNAP="$(field snapshot_file)"
python3 "$TOOL" inventory --repo-dir "$REPO" --out "$(field inventory_file)"
python3 "$TOOL" mint-fingerprint --repo-dir "$REPO" --paths ./
printf '%s\n' "$PLAN"
```

Give the agent the plan and fingerprint. It writes the scan notes to `handoff_file` and the ten documents to `stage_dir` according to the [templates](../references/artifact-templates.md). Once those files are ready, use the same terminal:

```bash
python3 "$TOOL" validate --stage-dir "$STAGE" --repo-dir "$REPO" &&
python3 "$TOOL" publish --snapshot "$SNAP"
```

## How it works with an agent

The deterministic CLI does not invent architecture. It inventories source files, derives a lightweight import view, creates an isolated staging area, computes a SHA-256 source fingerprint, validates the documents, and publishes them locally with a compare-and-swap guard. The agent supplies the actual reading and synthesis. Unverified facts stay marked as unknown; commands that were not executed stay marked as unexecuted.

## Method reference

The approach adapts ideas from the [Reverse Engineering stage](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/aidlc-common/stages/inception/reverse-engineering.md) and its [artifact templates](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/knowledge/aidlc-developer-agent/re-artifacts.md) in AWS Labs AI-DLC Workflows v2.12.0. This repository is an independent implementation: it does not require the AWS engine, Bedrock, or a hosted service. See [NOTICE.md](../NOTICE.md) for attribution and upstream licensing.

## Boundaries

The Python helper does not upload source code or run the target application. Your agent's model and data controls still apply. The CLI checks structure, component alignment and source freshness, not the accuracy of line citations or business claims. Treat outputs, staging directories and backups as sensitive. A successful local publish keeps the previous version, if any, in `previous_version`.
