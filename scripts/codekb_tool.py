#!/usr/bin/env python3
"""Deterministic CLI engine for the code-kb deep reverse-engineering skill.

Subcommands:
  status            Check CodeKB freshness (NO_STORE | CURRENT | STALE | INVALID)
  inventory         Estimate imports and build a file inventory & scan batches
  stage-init        Create pre-scan CAS snapshot and staging directories
  mint-fingerprint  Compute deterministic SHA-256 source fingerprint over paths
  validate          Validate all 10 staged artifacts, Mermaid, components & scope YAML
  publish           Publish a validated 10-artifact stage with a local CAS check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import config  # noqa: E402


def sanitize_repo_id(raw: str) -> str:
    if not re.fullmatch(r"[\w-][\w. -]{0,119}", raw) or raw.endswith((".", " ")):
        raise ValueError("Use a simple, unique --repo-id, not a filesystem path")
    return raw


def run_git(repo_dir: Path, args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(repo_dir), *args],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return proc.returncode, proc.stdout.rstrip("\n")
    except Exception as exc:  # pragma: no cover
        return 1, str(exc)


def git_metadata(repo_dir: Path) -> dict[str, str]:
    rc_head, head = run_git(repo_dir, ["rev-parse", "HEAD"])
    rc_branch, branch = run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"])
    return {
        "head_commit": head if rc_head == 0 and head else "unknown",
        "branch": branch if rc_branch == 0 and branch else "unknown",
        "remote_url": "omitted",  # origin URLs may embed credentials
    }


def is_skipped_relpath(rel_posix: str, *, tracked: bool = False) -> bool:
    skip_set = config.ALWAYS_SKIP_DIR_NAMES if tracked else config.SKIP_DIR_NAMES
    parts = rel_posix.split("/")
    for part in parts[:-1]:
        if part in skip_set:
            return True
    fname = parts[-1]
    if (fname in skip_set or fname.startswith((".DS_Store", ".env", "id_rsa", "id_ed25519"))
            or fname.lower() in {".npmrc", ".netrc", ".pypirc", "credentials", "credentials.json", "secrets.json"}
            or fname.lower().endswith((".pem", ".key", ".pfx", ".p12", ".jks"))):
        return True
    return False


def collect_repo_files(repo_dir: Path) -> list[str]:
    """Return sorted repo-relative POSIX file paths respecting gitignore & skip list."""
    rc_c, out_c = run_git(repo_dir, ["ls-files", "-z", "--cached"])
    rc_o, out_o = run_git(repo_dir, ["ls-files", "-z", "--others", "--exclude-standard"])
    rel_paths: list[str] = []
    if rc_c == 0 and rc_o == 0:
        for raw, is_tracked in (
            *((r, True) for r in out_c.split("\0") if r),
            *((r, False) for r in out_o.split("\0") if r),
        ):
            norm = raw.replace(os.sep, "/")
            if is_skipped_relpath(norm, tracked=is_tracked):
                continue
            full = repo_dir / norm
            if full.resolve() == full and full.is_file() and not full.is_symlink():
                rel_paths.append(norm)
    else:
        raise ValueError("Cannot enumerate Git files safely; check the working tree and Git installation")
    return sorted(set(rel_paths))


def filter_by_scope_paths(all_files: list[str], scope_paths: list[str]) -> list[str]:
    if not scope_paths:
        raise ValueError("Specify a nonempty scope")
    matched = set()
    for raw in scope_paths:
        p = raw.strip().replace("\\", "/")
        if not p or re.search(r'^[~/]|[:*?\[\]\x00-\x1f]', p) or '..' in p.split('/'):
            raise ValueError("Invalid repo-relative scope")
        cleaned = Path(p).as_posix()
        if cleaned == '.' and scope_paths != ['./']:
            raise ValueError("Use ./ alone for a full scan")
        hits = [f for f in all_files if cleaned == '.' or f == cleaned or f.startswith(cleaned + '/')]
        if not hits:
            raise ValueError("No eligible files for scope: " + p)
        matched.update(hits)
    return sorted(matched)


def compute_fingerprint(repo_dir: Path, scope_paths: list[str]) -> tuple[str, int]:
    all_files = collect_repo_files(repo_dir)
    scoped = filter_by_scope_paths(all_files, scope_paths)
    hasher = hashlib.sha256()
    count = 0
    for rel in scoped:
        full = repo_dir / rel
        if full.resolve() != full or not full.is_file():
            raise ValueError("Source changed during scan")
        content_hash = hashlib.sha256()
        with full.open('rb') as source:
            for chunk in iter(lambda: source.read(131072), b''):
                content_hash.update(chunk)
        file_hash = content_hash.hexdigest()
        hasher.update(f"{rel}\t{file_hash}\n".encode("utf-8"))
        count += 1
    return f"sha256:{hasher.hexdigest()}", count


# ---------------------------------------------------------------------------
# Minimal parser for `## Scope of Analysis` fenced YAML block
# ---------------------------------------------------------------------------

def parse_scope_block(timestamp_md_text: str) -> tuple[dict[str, Any] | None, str | None]:
    m = re.search(
        r"(?:^|\n)## Scope of Analysis\s+```yaml\s*\n(.*?)\n```\s*\Z",
        timestamp_md_text,
        flags=re.DOTALL,
    )
    if not m:
        return None, "Missing `## Scope of Analysis` fenced ```yaml block"
    raw_yaml = m.group(1)
    data: dict[str, Any] = {
        "analyzed": {"paths": [], "components": []},
        "shallow": {"paths": []},
    }
    section: str | None = None
    subkey: str | None = None

    for raw_line in raw_yaml.splitlines():
        line = raw_line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0 and ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            v = v.strip()
            if k in ("analyzed", "shallow"):
                section = k
                subkey = None
            else:
                section = None
                subkey = None
                if v.isdigit():
                    data[k] = int(v)
                else:
                    data[k] = v.strip("'\"")
        elif indent == 2 and section in ("analyzed", "shallow") and ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            v = v.strip()
            subkey = k
            if v == "[]":
                data[section][subkey] = []
        elif indent >= 4 and stripped.startswith("- ") and section and subkey:
            item = stripped[2:].strip().strip("'\"")
            data[section].setdefault(subkey, []).append(item)

    for req in ("scope_version", "kind", "fingerprint"):
        if req not in data:
            return None, f"Scope of Analysis missing key `{req}`"
    deep = data['analyzed']['paths']
    if (data['scope_version'] != 1 or data['kind'] not in ('full', 'partial') or not deep
            or (data['kind'] == 'full') != (deep == ['./']) or not data['analyzed']['components']
            or not re.fullmatch(r'sha256:[a-f0-9]{64}', str(data['fingerprint']))):
        return None, 'Invalid scope version, kind, paths, components or fingerprint'
    return data, None


def extract_recorded_commit(timestamp_md_text: str) -> str:
    m = re.search(r"^- Commit: *`?([0-9a-fA-F]{40,64}|unknown)`? *$", timestamp_md_text, re.M)
    return m.group(1) if m else "unknown"


# ---------------------------------------------------------------------------
# Language, category, and import extraction for `inventory`
# ---------------------------------------------------------------------------

LANG_BY_EXT = {
    ".go": "go",
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".groovy": "groovy",
    ".gradle": "groovy",
    ".java": "java",
    ".kt": "kotlin",
    ".rs": "rust",
    ".c": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".h": "c_header",
    ".hpp": "cpp_header",
    ".sh": "shell",
    ".bash": "shell",
    ".sql": "sql",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".ini": "ini",
    ".xml": "xml",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
}


def classify_file(rel: str) -> str:
    lower = rel.lower()
    name = Path(rel).name.lower()
    ext = Path(rel).suffix.lower()

    if ext in config.SKIP_FILE_SUFFIXES:
        return "binary_or_asset"
    if (
        name in (".gitlab-ci.yml", "jenkinsfile")
        or lower.startswith(".github/workflows/")
        or lower.startswith("pipeline/")
        and ext == ".groovy"
    ):
        return "ci_pipeline"
    if (
        "/test/" in f"/{lower}"
        or "/tests/" in f"/{lower}"
        or name.startswith("test_")
        or name.endswith(("_test.go", "_test.py", ".test.ts", ".test.tsx", ".test.js", ".test.mjs", ".spec.ts", ".spec.js"))
    ):
        return "test"
    if ext in (".md", ".rst", ".txt") or lower.startswith("docs/"):
        return "doc"
    if ext in (".yaml", ".yml", ".json", ".toml", ".ini", ".xml", ".cfg", ".conf") or name in (
        "dockerfile",
        "makefile",
        "go.mod",
        "requirements.txt",
    ):
        return "config"
    if ext in (".sh", ".bash", ".ps1", ".bat"):
        return "script"
    if ext in LANG_BY_EXT:
        return "code"
    return "other"


def extract_imports(lang: str, content: str) -> list[str]:
    imports: list[str] = []
    if lang == "go":
        for block in re.findall(r"import\s*\((.*?)\)", content, flags=re.DOTALL):
            for m in re.finditer(r'"([^"]+)"', block):
                imports.append(m.group(1))
        for m in re.finditer(r'^\s*import\s+(?:[A-Za-z0-9_.]+\s+)?"([^"]+)"', content, flags=re.MULTILINE):
            imports.append(m.group(1))
    elif lang == "python":
        for m in re.finditer(r"^\s*(?:from\s+([A-Za-z0-9_.]+)\s+import|import\s+([A-Za-z0-9_.]+))", content, flags=re.MULTILINE):
            target = m.group(1) or m.group(2)
            if target:
                imports.append(target)
    elif lang in ("typescript", "javascript"):
        for m in re.finditer(r"""(?:from\s+['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\))""", content):
            target = m.group(1) or m.group(2)
            if target:
                imports.append(target)
    elif lang in ("java", "kotlin", "groovy"):
        for m in re.finditer(r"^\s*import\s+(?:static\s+)?([A-Za-z0-9_.*]+)", content, flags=re.MULTILINE):
            imports.append(m.group(1))
    return sorted(set(imports))


def cmd_inventory(args: argparse.Namespace) -> int:
    repo_dir = Path(args.repo_dir).resolve()
    if not repo_dir.is_dir():
        print(json.dumps({"ok": False, "error": f"Not a directory: {repo_dir}"}))
        return 1

    meta = git_metadata(repo_dir)
    rel_files = collect_repo_files(repo_dir)

    go_module = None
    gomod_path = repo_dir / "go.mod"
    if 'go.mod' in rel_files:
        m = re.search(r"^\s*module\s+(\S+)", gomod_path.read_text(encoding="utf-8", errors="ignore"), re.MULTILINE)
        if m:
            go_module = m.group(1)

    files_info: list[dict[str, Any]] = []
    lang_counts: dict[str, int] = {}
    cat_counts: dict[str, int] = {}
    package_Rollup: dict[str, dict[str, Any]] = {}
    internal_import_hits: dict[str, int] = {}

    for rel in rel_files:
        full = repo_dir / rel
        ext = Path(rel).suffix.lower()
        name_lower = Path(rel).name.lower()
        lang = LANG_BY_EXT.get(ext, "groovy" if name_lower == "jenkinsfile" else "other")
        category = classify_file(rel)
        cat_counts[category] = cat_counts.get(category, 0) + 1

        line_count = 0
        imports: list[str] = []
        if category != "binary_or_asset":
            try:
                text = full.read_text(encoding="utf-8", errors="ignore")
                line_count = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
                if category in ("code", "ci_pipeline", "test", "script"):
                    lang_counts[lang] = lang_counts.get(lang, 0) + line_count
                    imports = extract_imports(lang, text)
            except Exception:
                line_count = 0

        internal_imports: list[str] = []
        for imp in imports:
            is_internal = False
            if go_module and imp.startswith(go_module):
                sub = imp[len(go_module):].lstrip("/") or "."
                internal_imports.append(sub)
                is_internal = True
            elif imp.startswith((".", "@/", "~/")):
                internal_imports.append(imp)
                is_internal = True
            else:
                top_seg = imp.split(".")[0].split("/")[0]
                if top_seg and (repo_dir / top_seg).exists():
                    internal_imports.append(imp)
                    is_internal = True
            if is_internal:
                key = internal_imports[-1]
                internal_import_hits[key] = internal_import_hits.get(key, 0) + 1

        pkg_dir = str(Path(rel).parent).replace("\\", "/")
        pkg_entry = package_Rollup.setdefault(
            pkg_dir,
            {"dir": pkg_dir, "file_count": 0, "code_lines": 0, "test_lines": 0, "files": [], "internal_deps": set()},
        )
        pkg_entry["file_count"] += 1
        if category in ("code", "ci_pipeline", "script"):
            pkg_entry["code_lines"] += line_count
        elif category == "test":
            pkg_entry["test_lines"] += line_count
        pkg_entry["files"].append(rel)
        pkg_entry["internal_deps"].update(internal_imports)

        files_info.append(
            {
                "path": rel,
                "category": category,
                "language": lang,
                "lines": line_count,
                "imports": imports,
                "internal_imports": internal_imports,
            }
        )

    # Build balanced scan batches (~2200 LOC per batch) for deep subagent reading
    packages_sorted = sorted(package_Rollup.values(), key=lambda x: x["dir"])
    for p in packages_sorted:
        p["internal_deps"] = sorted(p["internal_deps"])

    batches: list[dict[str, Any]] = []
    cur_batch: list[str] = []
    cur_dirs: list[str] = []
    cur_lines = 0
    target_batch_lines = 2200

    for p in packages_sorted:
        readable_files = [
            f["path"]
            for f in files_info
            if str(Path(f["path"]).parent).replace("\\", "/") == p["dir"] and f["category"] != "binary_or_asset"
        ]
        if not readable_files:
            continue
        pkg_lines = sum(f["lines"] for f in files_info if f["path"] in readable_files)
        if cur_batch and cur_lines + pkg_lines > target_batch_lines:
            batches.append({"batch_index": len(batches) + 1, "dirs": cur_dirs, "total_lines": cur_lines, "files": cur_batch})
            cur_batch, cur_dirs, cur_lines = [], [], 0
        cur_batch.extend(readable_files)
        cur_dirs.append(p["dir"])
        cur_lines += pkg_lines
    if cur_batch:
        batches.append({"batch_index": len(batches) + 1, "dirs": cur_dirs, "total_lines": cur_lines, "files": cur_batch})

    code_files = [f for f in files_info if f["category"] in ("code", "ci_pipeline", "script")]
    hotspots = sorted(code_files, key=lambda x: x["lines"], reverse=True)[:15]
    fan_in_hotspots = [
        {"target": k, "imported_by_files": v}
        for k, v in sorted(internal_import_hits.items(), key=lambda item: item[1], reverse=True)[:15]
    ]

    manifests_found = [
        f["path"]
        for f in files_info
        if Path(f["path"]).name.lower()
        in (
            "go.mod",
            "package.json",
            "pyproject.toml",
            "requirements.txt",
            "setup.py",
            "pom.xml",
            "build.gradle",
            "build.gradle.kts",
            "makefile",
            "dockerfile",
            ".gitlab-ci.yml",
            "jenkinsfile",
        )
    ]

    result = {
        "ok": True,
        "repo_dir": str(repo_dir),
        "repo_name": repo_dir.name,
        "git": meta,
        "go_module": go_module,
        "summary": {
            "total_files": len(files_info),
            "total_lines": sum(f["lines"] for f in files_info),
            "by_category": cat_counts,
            "lines_by_language": dict(sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)),
            "package_count": len(packages_sorted),
            "batch_count": len(batches),
        },
        "manifests_and_ci": manifests_found,
        "largest_code_hotspots": [{"path": h["path"], "lines": h["lines"], "language": h["language"]} for h in hotspots],
        "fan_in_coupling_hotspots": fan_in_hotspots,
        "packages": packages_sorted,
        "scan_batches": batches,
        "files": files_info,
    }

    if args.out:
        output = Path(args.out).expanduser()
        out_path = output.resolve()
        if output.is_symlink() or repo_dir in out_path.parents:
            raise ValueError('Inventory must be outside the target and not a symlink')
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open('x', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(
            json.dumps(
                {
                    "ok": True,
                    "out": str(out_path),
                    "summary": result["summary"],
                    "manifests_and_ci": manifests_found,
                    "top_hotspots": result["largest_code_hotspots"][:5],
                    "top_fan_in": fan_in_hotspots[:5],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# Status, Stage-Init, Validate, Publish
# ---------------------------------------------------------------------------

def resolve_kb_dir(kb_root_arg: str | None, repo_dir: Path, repo_id_arg: str | None) -> tuple[Path, str, Path]:
    kb_root = Path(kb_root_arg).expanduser().resolve() if kb_root_arg else config.resolve_default_kb_root()
    repo_id = sanitize_repo_id(repo_id_arg or repo_dir.name)
    if kb_root == repo_dir or repo_dir in kb_root.parents or kb_root / repo_id in (repo_dir, *repo_dir.parents):
        raise ValueError('Choose a separate --kb-root outside the target repository')
    if any((kb_root / p).is_symlink() for p in (repo_id, '.staging', '.locks')):
        raise ValueError('Unsafe store path')
    return kb_root, repo_id, kb_root / repo_id


def checkout_id(repo_dir: Path) -> str:
    rc, path = run_git(repo_dir, ['rev-parse', '--git-common-dir'])
    if rc:
        raise ValueError('Cannot identify Git checkout')
    return hashlib.sha256(os.fsencode((repo_dir / path).resolve())).hexdigest()


def managed_generation(store: Path, repo_dir: Path) -> int:
    if not store.exists():
        return 0
    expected = set(config.REQUIRED_ARTIFACTS) | {'.store-meta.json'}
    if (not store.is_dir() or store.is_symlink() or {p.name for p in store.iterdir()} != expected
            or any(p.is_symlink() or not p.is_file() for p in store.iterdir())):
        raise ValueError('Unmanaged or incomplete destination; choose another --repo-id')
    meta = json.loads((store / '.store-meta.json').read_text(encoding='utf-8'))
    if (meta['repo_id'] != store.name or meta['checkout_id'] != checkout_id(repo_dir)
            or not isinstance(meta['store_generation'], int) or meta['store_generation'] < 1):
        raise ValueError('Different checkout or invalid metadata; choose another --repo-id')
    for name in config.REQUIRED_ARTIFACTS:
        if hashlib.sha256((store / name).read_bytes()).hexdigest() != meta['artifacts'][name]:
            raise ValueError(f'Edited or corrupted knowledge base: {name}')
    return meta['store_generation']


def cmd_status(args: argparse.Namespace) -> int:
    repo_dir = Path(args.repo_dir).resolve()
    kb_root, repo_id, kb_dir = resolve_kb_dir(args.kb_root, repo_dir, args.repo_id)
    meta = git_metadata(repo_dir)
    ts_file = kb_dir / "reverse-engineering-timestamp.md"

    if not kb_dir.exists():
        print(
            json.dumps(
                {
                    "verdict": "NO_STORE",
                    "repo_id": repo_id,
                    "kb_dir": str(kb_dir),
                    "store_generation": 0,
                    "git": meta,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    try:
        store_gen = managed_generation(kb_dir, repo_dir)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({'verdict': 'INVALID', 'reason': str(exc), 'repo_id': repo_id}))
        return 0

    ts_text = ts_file.read_text(encoding="utf-8", errors="ignore")
    scope, err = parse_scope_block(ts_text)
    if err or scope is None:
        print(
            json.dumps(
                {
                    "verdict": "INVALID",
                    "reason": err,
                    "repo_id": repo_id,
                    "kb_dir": str(kb_dir),
                    "store_generation": store_gen,
                    "git": meta,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    recorded_commit = extract_recorded_commit(ts_text)
    analyzed_paths = scope.get("analyzed", {}).get("paths", ["./"])
    try:
        live_fp, file_count = compute_fingerprint(repo_dir, analyzed_paths)
    except ValueError as exc:
        print(json.dumps({'verdict': 'STALE', 'reason': str(exc)}))
        return 0

    changed_files: list[str] = []
    if recorded_commit != "unknown" and meta["head_commit"] != "unknown" and recorded_commit != meta["head_commit"]:
        rc, diff_out = run_git(repo_dir, ["diff", "--no-ext-diff", "--name-only", "-z", recorded_commit, meta["head_commit"], "--"])
        if rc == 0 and diff_out:
            changed_files = [path for path in diff_out.split('\0') if path]

    verdict = "CURRENT" if live_fp == scope.get("fingerprint") else "STALE"
    print(
        json.dumps(
            {
                "verdict": verdict,
                "repo_id": repo_id,
                "kb_dir": str(kb_dir),
                "store_generation": store_gen,
                "kind": scope.get("kind"),
                "analyzed_paths": analyzed_paths,
                "analyzed_components": scope.get("analyzed", {}).get("components", []),
                "recorded_commit": recorded_commit,
                "head_commit": meta["head_commit"],
                "recorded_fingerprint": scope.get("fingerprint"),
                "live_fingerprint": live_fp,
                "scoped_file_count": file_count,
                "changed_files_since_recorded_commit": changed_files,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_mint_fingerprint(args: argparse.Namespace) -> int:
    repo_dir = Path(args.repo_dir).resolve()
    paths = [p.strip() for p in args.paths.split(",")]
    fp, count = compute_fingerprint(repo_dir, paths)
    if args.json:
        print(json.dumps({"fingerprint": fp, "file_count": count, "paths": paths}, ensure_ascii=False))
    else:
        print(fp)
    return 0


def cmd_stage_init(args: argparse.Namespace) -> int:
    repo_dir = Path(args.repo_dir).resolve()
    if not repo_dir.is_dir():
        print(json.dumps({"ok": False, "error": f"Repo dir does not exist: {repo_dir}"}))
        return 1

    kb_root, repo_id, kb_dir = resolve_kb_dir(args.kb_root, repo_dir, args.repo_id)
    paths = [p.strip() for p in args.paths.split(",")]
    meta = git_metadata(repo_dir)
    source_fp, file_count = compute_fingerprint(repo_dir, paths)

    store_gen = managed_generation(kb_dir, repo_dir)
    staging = kb_root / '.staging'
    staging.mkdir(parents=True, exist_ok=True)
    run_root = Path(tempfile.mkdtemp(prefix=f'{repo_id}-', dir=staging))
    stage_dir = run_root / "stage"
    handoff_dir = run_root / "handoff"
    stage_dir.mkdir(parents=True, exist_ok=True)
    handoff_dir.mkdir(parents=True, exist_ok=True)

    snapshot = {
        "repo_id": repo_id,
        "repo_dir": str(repo_dir),
        "kb_root": str(kb_root),
        "kb_dir": str(kb_dir),
        "run_root": str(run_root),
        "stage_dir": str(stage_dir),
        "handoff_file": str(handoff_dir / f"developer-scan-{repo_id}.md"),
        "inventory_file": str(handoff_dir / f"inventory-{repo_id}.json"),
        "intent": args.intent or "baseline-reverse-engineering",
        "paths": paths,
        "expect_store_generation": store_gen,
        "expect_source_fingerprint": source_fp,
        "scoped_file_count": file_count,
        "git": meta,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    snap_path = run_root / "snapshot.json"
    snap_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    snapshot["snapshot_file"] = str(snap_path)
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    return 0


def extract_component_headings(component_md_text: str) -> list[str]:
    comps: list[str] = []
    in_components = False
    for line in component_md_text.splitlines():
        if line.startswith('## '):
            in_components = line.strip() == '## Components'
            continue
        if in_components:
            m = re.match(r"^###\s+(.+?)\s*$", line)
            if m:
                comps.append(m.group(1).strip())
    return comps


def validate_stage(stage_dir: Path, repo_dir: Path) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not stage_dir.is_dir():
        return False, [f"Stage directory does not exist: {stage_dir}"], []

    if any(p.is_symlink() or not p.is_file() for p in stage_dir.iterdir()):
        return False, ['Only regular files are permitted in staging'], []
    present = sorted(p.name for p in stage_dir.iterdir())
    expected = sorted(config.REQUIRED_ARTIFACTS)
    missing = [f for f in expected if f not in present]
    extra = [f for f in present if f not in expected]
    if missing:
        errors.append(f"Missing required artifact files: {missing}")
    if extra:
        errors.append(f"Unexpected extra files in stage directory (must contain only the 10 artifacts): {extra}")

    for fname in config.REQUIRED_ARTIFACTS:
        fpath = stage_dir / fname
        if not fpath.is_file():
            continue
        raw_bytes = fpath.read_bytes()
        min_bytes = config.MIN_ARTIFACT_BYTES.get(fname, config.MIN_ARTIFACT_BYTES["_default"])
        if len(raw_bytes) < min_bytes:
            errors.append(
                f"{fname}: content too thin ({len(raw_bytes)} bytes < minimum {min_bytes} bytes); deep reverse-engineering data required"
            )
        text = raw_bytes.decode("utf-8", errors="replace")
        for req_h in config.REQUIRED_HEADINGS.get(fname, []):
            if req_h not in text.splitlines():
                errors.append(f"{fname}: missing required section heading `{req_h}`")

    arch_path = stage_dir / "architecture.md"
    if arch_path.is_file():
        arch_text = arch_path.read_text(encoding="utf-8", errors="replace")
        mermaid_blocks = re.findall(r"```mermaid\s*\n(.*?)\n```", arch_text, flags=re.DOTALL)
        if len(mermaid_blocks) < 2:
            errors.append("architecture.md: must contain at least 2 ```mermaid diagrams (Component Relationships + Interaction Diagrams)")
        has_flow = any("flowchart" in b or "graph " in b for b in mermaid_blocks)
        has_seq = any("sequenceDiagram" in b for b in mermaid_blocks)
        if mermaid_blocks and not has_flow:
            errors.append("architecture.md: missing flowchart")
        if mermaid_blocks and not has_seq:
            errors.append("architecture.md: missing sequenceDiagram")

    ts_path = stage_dir / "reverse-engineering-timestamp.md"
    comp_path = stage_dir / "component-inventory.md"
    if ts_path.is_file():
        ts_text = ts_path.read_text(encoding="utf-8", errors="replace")
        scope, err = parse_scope_block(ts_text)
        if err or scope is None:
            errors.append(f"reverse-engineering-timestamp.md: {err}")
        else:
            kind = scope.get("kind")
            analyzed_paths = scope.get("analyzed", {}).get("paths", [])
            if kind == "full" and "./" not in analyzed_paths:
                errors.append("Scope of Analysis: `kind: full` requires `./` in `analyzed.paths`")
            if kind == "partial" and "./" in analyzed_paths:
                errors.append("Scope of Analysis: `kind: partial` must NOT include `./` in `analyzed.paths`")
            for p in analyzed_paths:
                if any(ch in p for ch in ("*", "?", "[")):
                    errors.append(f"Scope of Analysis: glob characters not allowed in analyzed.paths entry `{p}`")
            try:
                live_fp, _ = compute_fingerprint(repo_dir, analyzed_paths)
            except ValueError as exc:
                return False, errors + [str(exc)], warnings
            if scope.get("fingerprint") != live_fp:
                errors.append(
                    f"Scope of Analysis: fingerprint mismatch (recorded `{scope.get('fingerprint')}` != live `{live_fp}`)"
                )
            if comp_path.is_file():
                inv_comps = extract_component_headings(comp_path.read_text(encoding="utf-8", errors="replace"))
                scope_comps = scope.get("analyzed", {}).get("components", [])
                if not inv_comps:
                    errors.append("component-inventory.md: must list components as `### <Component Name>` under `## Components`")
                if sorted(inv_comps) != sorted(scope_comps) or len(inv_comps) != len(set(inv_comps)):
                    errors.append('Scope components must match all unique ### headings under ## Components')

    return len(errors) == 0, errors, warnings


def cmd_validate(args: argparse.Namespace) -> int:
    stage_dir = Path(args.stage_dir).resolve()
    repo_dir = Path(args.repo_dir).resolve()
    valid, errors, warnings = validate_stage(stage_dir, repo_dir)
    print(
        json.dumps(
            {"status": "VALID" if valid else "INVALID", "valid": valid, "errors": errors, "warnings": warnings},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if valid else 2


def cmd_publish(args: argparse.Namespace) -> int:
    snap_path = Path(args.snapshot).resolve()
    if not snap_path.is_file():
        print(json.dumps({"ok": False, "code": "SNAPSHOT_NOT_FOUND", "error": str(snap_path)}))
        return 1

    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    repo_dir = Path(snap['repo_dir']).resolve(strict=True)
    run = snap_path.parent
    kb_root, repo_id, kb_dir = resolve_kb_dir(str(run.parent.parent), repo_dir, snap['repo_id'])
    stage_dir = run / 'stage'
    if (snap_path.name != 'snapshot.json' or run.parent != kb_root / '.staging'
            or not run.name.startswith(repo_id + '-') or stage_dir.is_symlink()
            or any(snap[k] != str(v) for k, v in {'run_root': run, 'stage_dir': stage_dir,
                   'kb_root': kb_root, 'kb_dir': kb_dir, 'repo_dir': repo_dir}.items())):
        raise ValueError('Snapshot path mismatch; use the original stage-init output')

    locks_root = kb_root / ".locks"
    locks_root.mkdir(parents=True, exist_ok=True)
    lock_dir = locks_root / f"{repo_id}.lock"
    try:
        lock_dir.mkdir(exist_ok=False)
    except FileExistsError:
        print(json.dumps({"ok": False, "code": "LOCK_BUSY", "error": f"Lock held at {lock_dir}"}))
        return 3

    try:
        # CAS Check 1: store_generation unchanged
        cur_gen = managed_generation(kb_dir, repo_dir)
        if cur_gen != int(snap["expect_store_generation"]):
            print(
                json.dumps(
                    {
                        "ok": False,
                        "code": "CODEKB_STORE_CHANGED",
                        "expected_generation": snap["expect_store_generation"],
                        "actual_generation": cur_gen,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 4

        # CAS Check 2: source_fingerprint unchanged
        live_fp, _ = compute_fingerprint(repo_dir, snap["paths"])
        if live_fp != snap["expect_source_fingerprint"] or git_metadata(repo_dir) != snap['git']:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "code": "CODEKB_SOURCE_CHANGED",
                        "expected_fingerprint": snap["expect_source_fingerprint"],
                        "actual_fingerprint": live_fp,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 5

        valid, errors, warnings = validate_stage(stage_dir, repo_dir)
        if not valid:
            print(json.dumps({'ok': False, 'code': 'VALIDATION_FAILED', 'errors': errors}, ensure_ascii=False))
            return 2
        new_gen = cur_gen + 1
        publish_tmp = Path(tempfile.mkdtemp(prefix='.pub-', dir=kb_root))
        for name in config.REQUIRED_ARTIFACTS:
            shutil.copyfile(stage_dir / name, publish_tmp / name, follow_symlinks=False)
        valid, errors, warnings = validate_stage(publish_tmp, repo_dir)
        if not valid:
            raise ValueError('Staged documents changed; validate again')
        stamp = (publish_tmp / 'reverse-engineering-timestamp.md').read_text(encoding='utf-8')
        scope, err = parse_scope_block(stamp)
        if err or sorted(scope['analyzed']['paths']) != sorted(snap['paths']):
            raise ValueError('CODEKB_SCOPE_MISMATCH: use the same paths throughout the scan')
        if extract_recorded_commit(stamp) != snap['git']['head_commit']:
            raise ValueError('Run Record Commit must match the snapshot')
        store_meta = {
            'checkout_id': checkout_id(repo_dir),
            'artifacts': {n: hashlib.sha256((publish_tmp / n).read_bytes()).hexdigest() for n in config.REQUIRED_ARTIFACTS},
            "repo_id": repo_id,
            "store_generation": new_gen,
            "published_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "head_commit": snap["git"]["head_commit"],
            "branch": snap["git"]["branch"],
            "remote_url": "omitted",
            "source_fingerprint": live_fp,
            "intent": snap.get("intent"),
        }
        (publish_tmp / ".store-meta.json").write_text(json.dumps(store_meta, ensure_ascii=False, indent=2), encoding="utf-8")

        if compute_fingerprint(repo_dir, snap['paths'])[0] != live_fp or git_metadata(repo_dir) != snap['git']:
            raise ValueError('CODEKB_SOURCE_CHANGED')
        if managed_generation(kb_dir, repo_dir) != cur_gen:
            raise ValueError('CODEKB_STORE_CHANGED')
        backup_dir = kb_root / f".bak-{repo_id}-{uuid.uuid4().hex}"
        had_existing = kb_dir.exists()
        if had_existing:
            kb_dir.rename(backup_dir)
        try:
            publish_tmp.rename(kb_dir)
        except Exception as swap_exc:
            if had_existing and backup_dir.exists() and not kb_dir.exists():
                backup_dir.rename(kb_dir)
            raise swap_exc

        # Retain the previous version and handoff; never delete paths from JSON.
        print(
            json.dumps(
                {
                    "ok": True,
                    "repo_id": repo_id,
                    "kb_dir": str(kb_dir),
                    "store_generation": new_gen,
                    "previous_version": str(backup_dir) if had_existing else None,
                    "head_commit": snap["git"]["head_commit"],
                    "source_fingerprint": live_fp,
                    "artifacts": config.REQUIRED_ARTIFACTS,
                    "warnings": warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    finally:
        lock_dir.rmdir()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="code-kb deterministic repository reverse-engineering toolkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_status = sub.add_parser("status", help="Check freshness of a repo CodeKB store")
    s_status.add_argument("--repo-dir", required=True)
    s_status.add_argument("--kb-root", default=None)
    s_status.add_argument("--repo-id", default=None)
    s_status.set_defaults(func=cmd_status)

    s_inv = sub.add_parser("inventory", help="Scan repo files, imports, hotspots, and batches")
    s_inv.add_argument("--repo-dir", required=True)
    s_inv.add_argument("--out", default=None)
    s_inv.set_defaults(func=cmd_inventory)

    s_init = sub.add_parser("stage-init", help="Create pre-scan CAS snapshot & staging dirs")
    s_init.add_argument("--repo-dir", required=True)
    s_init.add_argument("--kb-root", default=None)
    s_init.add_argument("--repo-id", default=None)
    s_init.add_argument("--paths", default="./")
    s_init.add_argument("--intent", default="baseline-reverse-engineering")
    s_init.set_defaults(func=cmd_stage_init)

    s_mint = sub.add_parser("mint-fingerprint", help="Mint SHA-256 fingerprint over source paths")
    s_mint.add_argument("--repo-dir", required=True)
    s_mint.add_argument("--paths", default="./")
    s_mint.add_argument("--json", action="store_true")
    s_mint.set_defaults(func=cmd_mint_fingerprint)

    s_val = sub.add_parser("validate", help="Validate staged 10-artifact candidate")
    s_val.add_argument("--stage-dir", required=True)
    s_val.add_argument("--repo-dir", required=True)
    s_val.set_defaults(func=cmd_validate)

    s_pub = sub.add_parser("publish", help="Publish validated local documents with a CAS guard")
    s_pub.add_argument("--snapshot", required=True)
    s_pub.set_defaults(func=cmd_publish)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if hasattr(args, 'repo_dir'):
            repo = Path(args.repo_dir).expanduser().resolve(strict=True)
            rc, root = run_git(repo, ['rev-parse', '--show-toplevel'])
            if rc or Path(root).resolve() != repo:
                raise ValueError('Pass the root of a local Git worktree')
            args.repo_dir = str(repo)
        return args.func(args)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
