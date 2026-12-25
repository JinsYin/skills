#!/usr/bin/env python3
"""Deterministic inspection, planning, installation, and auto-update CLI for setup-rules.

Zero external dependencies (Python 3.9+ stdlib only). Never reads or modifies
protected file contents; inspects repository metadata and tool configs only.
"""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    import tomllib  # type: ignore[attr-defined]
except ImportError:  # Python < 3.11
    tomllib = None

SKILL_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = SKILL_DIR / "assets" / "catalog.json"
GUARD_ASSET_PATH = SKILL_DIR / "assets" / "hooks" / "sensitive-guard.py"

TOOL_DIRS = (".agents", ".agent", ".claude", ".codex", ".cursor")
WORKTREE_INCLUDE_COMMENT = (
    "# Copy installed skills to new worktrees; omit .claude/skills/ so Claude Code reads the main checkout's"
)
WORKTREE_INCLUDE_ENTRY = "/.agents/skills/"
LEGACY_CURSOR_WORKTREE_CMD = 'mkdir -p .agents && cp -R "$ROOT_WORKTREE_PATH/.agents/skills" .agents/'
CURSOR_WORKTREE_CMD = (
    'case "$(git symbolic-ref --short -q HEAD 2>/dev/null || basename "$PWD")" in '
    "proto|play) ;; "
    '*) [ -d "$ROOT_WORKTREE_PATH/.agents/skills" ] && mkdir -p .agents && cp -R "$ROOT_WORKTREE_PATH/.agents/skills" .agents/ ;; '
    "esac"
)
GLOB_META_CHARS = set("*?[{")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
TOML_HEADER_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
TOML_KV_RE = re.compile(r"^\s*(\"[^\"]+\"|'[^']+'|[A-Za-z0-9_-]+)\s*=\s*(.+?)\s*$")
LEGACY_AGENTS_STUB_LINE_RE = re.compile(r"^@(?:.*/)?CLAUDE(?:\.local)?\.md$")
AGENTS_RULES_DIRECTIVE_PREFIX = (
    "- MUST first obey your active agent's rules (read before acting if absent from context):"
)
AGENTS_RULES_DIRECTIVE_RE = re.compile(
    r"^\s*-\s+MUST\s+first\s+obey\s+your\s+active\s+agent's\s+rules\b"
)
CURSOR_CONVENTIONS_FRONTMATTER = (
    "---\n"
    "description: Project agent conventions and workflow rules\n"
    "alwaysApply: true\n"
    "---\n\n"
)
ANTIGRAVITY_CONVENTIONS_FRONTMATTER = (
    "---\n"
    "trigger: always_on\n"
    "description: Project agent conventions and workflow rules\n"
    "---\n\n"
)
LEGACY_ANTIGRAVITY_GEMINI_REL = ".agent/GEMINI.md"
LEGACY_SKILLSW_REL = "skillsw"
SENSITIVE_LIMITATIONS = [
    "Codex project hooks and `.codex/config.toml` require project trust in Codex and apply to new sessions.",
    "Antigravity desktop/IDE requires manually enabling project Strict Mode and project read denial (global `~/.gemini/antigravity-cli/settings.json` is left untouched).",
    "Opening a protected worktree directly as a standalone IDE workspace can still expose files to background IDE indexing.",
    "Shared `.git/objects` and non-sandboxed subprocesses remain outside hook boundaries; denial does not purge existing Git history.",
]


# ---------------------------------------------------------------------------
# Basic helpers
# ---------------------------------------------------------------------------


def load_catalog() -> Dict[str, Any]:
    with CATALOG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def run_git(root: Path, args: Sequence[str], check: bool = False) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        if check:
            raise RuntimeError(f"git {' '.join(args)} failed: {exc}") from exc
        return 1, "", str(exc)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.returncode, proc.stdout, proc.stderr


def resolve_project_root(root_arg: Optional[str]) -> Tuple[Path, bool]:
    if root_arg:
        p = Path(root_arg).expanduser().resolve()
        rc, _, _ = run_git(p, ["rev-parse", "--is-inside-work-tree"])
        return p, rc == 0
    cwd = Path.cwd().resolve()
    rc, out, _ = run_git(cwd, ["rev-parse", "--show-toplevel"])
    if rc == 0 and out.strip():
        return Path(out.strip()).resolve(), True
    return cwd, False


def resolve_home(home_arg: Optional[str]) -> Path:
    if home_arg:
        return Path(home_arg).expanduser().resolve()
    return Path.home().resolve()


def dedup_preserve(items: Sequence[str]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def is_executable(path: Path) -> bool:
    try:
        return bool(path.stat().st_mode & stat.S_IXUSR)
    except OSError:
        return False


def ensure_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def write_bytes(path: Path, data: bytes, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if executable:
        ensure_executable(path)


def format_json(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def load_json_file(path: Path) -> Tuple[Optional[Any], Optional[str]]:
    if not path.exists():
        return None, None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh), None
    except (OSError, ValueError) as exc:
        return None, f"Invalid JSON in {path}: {exc}"


# ---------------------------------------------------------------------------
# Normalization & policy validation (mirrors sensitive-guard.py)
# ---------------------------------------------------------------------------


def normalize_rel_path(raw: str, kind: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"Empty entry in sensitive `{kind}`")
    cleaned = raw.strip().replace("\\", "/")
    if cleaned.startswith("/") or cleaned.startswith("~") or re.match(r"^[A-Za-z]:/", cleaned):
        raise ValueError(f"Absolute path not allowed in sensitive `{kind}`: {raw}")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = cleaned.rstrip("/")
    parts = [p for p in cleaned.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"Invalid relative path in sensitive `{kind}`: {raw}")
    if any(ch in GLOB_META_CHARS for ch in cleaned):
        raise ValueError(f"Glob characters are not allowed in sensitive `{kind}`: {raw}")
    if kind == "filenames" and len(parts) != 1:
        raise ValueError(f"Bare filename required in sensitive `filenames`: {raw}")
    return "/".join(parts)


def normalize_branch(raw: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Empty branch entry in sensitive `branches`")
    branch = raw.strip()
    if branch.startswith("refs/heads/"):
        branch = branch[len("refs/heads/") :]
    if not branch or any(ch.isspace() for ch in branch):
        raise ValueError(f"Invalid branch name in sensitive `branches`: {raw}")
    return branch


def normalize_policy(raw_policy: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "version": 1,
        "filenames": dedup_preserve([normalize_rel_path(x, "filenames") for x in raw_policy.get("filenames", [])]),
        "files": dedup_preserve([normalize_rel_path(x, "files") for x in raw_policy.get("files", [])]),
        "dirs": dedup_preserve([normalize_rel_path(x, "dirs") for x in raw_policy.get("dirs", [])]),
        "branches": dedup_preserve([normalize_branch(x) for x in raw_policy.get("branches", [])]),
    }


# ---------------------------------------------------------------------------
# Agent convention rules H2 parsing, assembly & per-agent rendering
# ---------------------------------------------------------------------------


def base_agent_adapter_ids(catalog: Dict[str, Any]) -> List[str]:
    return [aid for aid, acfg in catalog["adapters"].items() if acfg.get("group") == "agent"]


def cursor_extra_adapter_ids(catalog: Dict[str, Any]) -> List[str]:
    return [aid for aid, acfg in catalog["adapters"].items() if acfg.get("group") == "cursor_extra"]


def _strip_leading_frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return text
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return text
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            return "".join(lines[idx + 1 :])
    return text


def is_legacy_agents_stub(text: str) -> bool:
    non_empty = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return bool(non_empty) and all(bool(LEGACY_AGENTS_STUB_LINE_RE.match(ln)) for ln in non_empty)


def render_agents_rules_directive(adapters: Sequence[str], catalog: Dict[str, Any]) -> str:
    selected = set(adapters)
    base_ids = base_agent_adapter_ids(catalog)
    active_ids = [aid for aid in base_ids if aid in selected] or base_ids
    pointers = [
        f"{catalog['adapters'][aid]['agent_name']} {catalog['adapters'][aid]['rules_pointer']}"
        for aid in active_ids
    ]
    return f"{AGENTS_RULES_DIRECTIVE_PREFIX} {', '.join(pointers)}."


def strip_agents_md_directive(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    out: List[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    just_removed = False

    for line in lines:
        m_fence = FENCE_RE.match(line)
        if m_fence:
            marker = m_fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False

        if not in_fence and AGENTS_RULES_DIRECTIVE_RE.match(line):
            just_removed = True
            continue

        if just_removed and not line.strip():
            if not out or not out[-1].strip():
                continue
        if line.strip():
            just_removed = False
        out.append(line)

    while out and not out[-1].strip():
        out.pop()
    if not out:
        return ""
    return "\n".join(out) + "\n"


def merge_agents_md_directive(
    existing_text: Optional[str],
    adapters: Sequence[str],
    catalog: Dict[str, Any],
) -> bytes:
    directive = render_agents_rules_directive(adapters, catalog)
    cleaned = strip_agents_md_directive(existing_text or "")
    if not cleaned.strip():
        return f"# Project Conventions\n\n{directive}\n".encode("utf-8")

    lines = cleaned.splitlines()
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                start_idx = idx + 1
                break

    h1_idx: Optional[int] = None
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        m_fence = FENCE_RE.match(line)
        if m_fence:
            marker = m_fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
        if not in_fence and line.startswith("# "):
            h1_idx = idx
            break

    if h1_idx is not None:
        before = lines[: h1_idx + 1]
        after = lines[h1_idx + 1 :]
        while after and not after[0].strip():
            after.pop(0)
        if not after:
            merged_lines = before + ["", directive]
        elif after[0].lstrip().startswith("- "):
            merged_lines = before + ["", directive] + after
        else:
            merged_lines = before + ["", directive, ""] + after
    else:
        before = lines[:start_idx]
        after = lines[start_idx:]
        while after and not after[0].strip():
            after.pop(0)
        sep_before = [""] if before else []
        if not after:
            merged_lines = before + sep_before + ["# Project Conventions", "", directive]
        elif after[0].lstrip().startswith("- "):
            merged_lines = before + sep_before + [directive] + after
        else:
            merged_lines = before + sep_before + [directive, ""] + after

    return ("\n".join(merged_lines) + "\n").encode("utf-8")


def is_legacy_skillsw_script(text: str) -> bool:
    """Return True when root `skillsw` matches historical setup-rules or skills-wrapper scripts."""
    if not text.lstrip("\ufeff \t\r\n").startswith("#!"):
        return False
    lower = text.lower()
    return (
        "skills cli 包装脚本（由 setup-rules 分发）" in lower
        or "project wrapper for skillsw" in lower
        or "jinsyin/skills-wrapper" in lower
        or "jinsyin/skillsw" in lower
        or ("skillsw_root" in lower and ("_skillsw_wrapper" in lower or "skillsw_version" in lower))
        or ("npx skills@latest" in lower and "skills-lock.json" in lower)
    )


def parse_conventions_text(text: str, catalog: Dict[str, Any]) -> Tuple[List[str], List[Tuple[str, str]]]:
    """Return (matched_convention_ids_in_catalog_order, [(h2_heading, section_text), ...])."""
    body_text = _strip_leading_frontmatter(text)
    heading_to_id: Dict[str, str] = {}
    for c in catalog["conventions"]:
        heading_to_id[c["heading"]] = c["id"]
        for lh in c.get("legacy_headings") or []:
            heading_to_id[lh] = c["id"]
    dropped_headings = set(catalog.get("legacy_dropped_headings") or [])
    lines = body_text.splitlines(keepends=True)

    sections: List[Tuple[str, List[str]]] = []
    cur_heading: Optional[str] = None
    cur_lines: List[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    skip_h1_block = False

    for line in lines:
        stripped = line.strip()
        m_fence = FENCE_RE.match(line)
        if m_fence:
            marker = m_fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
        if not in_fence and line.startswith("# "):
            if cur_heading is not None:
                sections.append((cur_heading, cur_lines))
                cur_heading = None
                cur_lines = []
            skip_h1_block = stripped == "# Antigravity Conventions"
            continue
        if skip_h1_block:
            continue
        if not in_fence and line.startswith("## "):
            if cur_heading is not None:
                sections.append((cur_heading, cur_lines))
            cur_heading = stripped
            cur_lines = [line]
        elif cur_heading is not None:
            cur_lines.append(line)

    if cur_heading is not None:
        sections.append((cur_heading, cur_lines))

    matched_set: Set[str] = set()
    custom_sections: List[Tuple[str, str]] = []
    for heading, sec_lines in sections:
        if heading in dropped_headings:
            continue
        conv_id = heading_to_id.get(heading)
        if conv_id:
            matched_set.add(conv_id)
        else:
            sec_body = "".join(sec_lines).strip("\n")
            custom_sections.append((heading, sec_body))

    ordered_matched = [c["id"] for c in catalog["conventions"] if c["id"] in matched_set]
    return ordered_matched, custom_sections


def parse_conventions_file(path: Path, catalog: Dict[str, Any]) -> Tuple[List[str], List[Tuple[str, str]]]:
    if not path.is_file():
        return [], []
    return parse_conventions_text(path.read_text(encoding="utf-8"), catalog)


def is_managed_conventions_text(text: str, catalog: Dict[str, Any]) -> bool:
    stripped = _strip_leading_frontmatter(text)
    if "# Agent Conventions" in stripped:
        return True
    matched, _ = parse_conventions_text(text, catalog)
    return bool(matched)


def assemble_conventions_markdown(
    conv_ids: Sequence[str],
    catalog: Dict[str, Any],
    custom_sections: Sequence[Tuple[str, str]] = (),
) -> str:
    selected = set(conv_ids) | {"core"}
    chunks: List[str] = []
    for conv in catalog["conventions"]:
        if conv["id"] in selected:
            raw = (SKILL_DIR / conv["source"]).read_text(encoding="utf-8")
            if chunks and not chunks[-1].endswith("\n"):
                chunks.append("\n")
            chunks.append(raw)
    result = "".join(chunks)
    if not result.endswith("\n"):
        result += "\n"
    for _, body in custom_sections:
        if body:
            result += "\n" + body + "\n"
    return result


def _stock_antigravity_conventions_body(catalog: Dict[str, Any]) -> str:
    ag_files = (catalog.get("adapters", {}).get("antigravity") or {}).get("files") or []
    for f in ag_files:
        src = SKILL_DIR / f["source"]
        if src.is_file():
            return _strip_leading_frontmatter(src.read_text(encoding="utf-8")).strip()
    return ""


def _extract_h1_block(text: str, target_h1: str) -> Optional[str]:
    body_text = _strip_leading_frontmatter(text)
    lines = body_text.splitlines(keepends=True)
    in_fence = False
    fence_char = ""
    fence_len = 0
    capturing = False
    captured: List[str] = []
    for line in lines:
        stripped = line.strip()
        m_fence = FENCE_RE.match(line)
        if m_fence:
            marker = m_fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
        if not in_fence and line.startswith("# "):
            if capturing:
                break
            if stripped == target_h1:
                capturing = True
                captured.append(line)
                continue
        elif capturing:
            captured.append(line)
    if not capturing:
        return None
    return "".join(captured).strip()


def render_agent_conventions(
    aid: str,
    conv_ids: Sequence[str],
    catalog: Dict[str, Any],
    custom_sections: Sequence[Tuple[str, str]] = (),
) -> bytes:
    base_md = assemble_conventions_markdown(conv_ids, catalog, custom_sections)
    acfg = catalog["adapters"][aid]
    fmt = acfg.get("conventions_format")
    if fmt == "markdown":
        return base_md.encode("utf-8")
    if fmt == "cursor_mdc":
        return (CURSOR_CONVENTIONS_FRONTMATTER + base_md).encode("utf-8")
    if fmt == "antigravity_md":
        return (ANTIGRAVITY_CONVENTIONS_FRONTMATTER + base_md).encode("utf-8")
    raise ValueError(f"Adapter `{aid}` does not render standalone file bytes (format={fmt})")


# ---------------------------------------------------------------------------
# Git worktrees & metadata inspection (never touches protected contents)
# ---------------------------------------------------------------------------


def list_all_worktrees(root: Path, is_git: bool) -> List[Dict[str, Optional[str]]]:
    if not is_git:
        return []
    rc, out, _ = run_git(root, ["worktree", "list", "--porcelain"])
    if rc != 0 or not out:
        return []
    records: List[Dict[str, Optional[str]]] = []
    wt_path: Optional[Path] = None
    wt_branch: Optional[str] = None
    for line in out.splitlines() + [""]:
        if not line.strip():
            if wt_path is not None:
                records.append({"abs_path": str(wt_path.resolve()), "branch": wt_branch})
            wt_path = None
            wt_branch = None
            continue
        if line.startswith("worktree "):
            wt_path = Path(line[len("worktree ") :].strip())
        elif line.startswith("branch refs/heads/"):
            wt_branch = line[len("branch refs/heads/") :].strip()
    return records


def list_worktrees(root: Path, is_git: bool) -> List[Dict[str, Optional[str]]]:
    all_wts = list_all_worktrees(root, is_git)
    if not all_wts:
        return []
    root_real = root.resolve()
    records: List[Dict[str, Optional[str]]] = []
    for rec in all_wts:
        abs_p = rec.get("abs_path")
        if not abs_p:
            continue
        wt_real = Path(abs_p)
        try:
            rel_p = wt_real.relative_to(root_real)
            rel = "." if str(rel_p) == "." else rel_p.as_posix()
        except ValueError:
            rel = None
        if rel and rel != ".":
            records.append({"rel_path": rel, "branch": rec.get("branch")})
    return records


def resolve_main_root(root: Path, is_git: bool) -> Path:
    all_wts = list_all_worktrees(root, is_git)
    if all_wts and all_wts[0].get("abs_path"):
        return Path(str(all_wts[0]["abs_path"])).resolve()
    if is_git:
        rc, out, _ = run_git(root, ["rev-parse", "--git-common-dir"])
        if rc == 0 and out.strip():
            cdir = Path(out.strip())
            if not cdir.is_absolute():
                cdir = (root / cdir).resolve()
            else:
                cdir = cdir.resolve()
            if cdir.name == ".git":
                return cdir.parent
    return root.resolve()


def current_git_branch(root: Path, is_git: bool) -> Optional[str]:
    if not is_git:
        return None
    rc, out, _ = run_git(root, ["symbolic-ref", "--short", "-q", "HEAD"])
    if rc == 0 and out.strip():
        return out.strip()
    return None


def repo_has_commits(root: Path, is_git: bool) -> bool:
    if not is_git:
        return False
    rc, _, _ = run_git(root, ["rev-parse", "--verify", "-q", "HEAD"])
    return rc == 0


def git_ref_exists(root: Path, ref: str) -> bool:
    rc, _, _ = run_git(root, ["show-ref", "--verify", "-q", ref])
    return rc == 0


def isolated_preset_targets(catalog: Dict[str, Any]) -> Tuple[Set[str], Set[str]]:
    branches: Set[str] = set()
    worktrees: Set[str] = set()
    for _, pcfg in (catalog.get("quick_presets") or {}).items():
        if pcfg.get("isolate_worktree_skills"):
            if pcfg.get("branch"):
                branches.add(str(pcfg["branch"]))
            if pcfg.get("worktree"):
                worktrees.add(str(pcfg["worktree"]).strip("/"))
    return branches, worktrees


def is_isolated_skills_workspace(
    root: Path,
    is_git: bool,
    conv_ids: Sequence[str],
    catalog: Dict[str, Any],
) -> bool:
    _ = conv_ids
    iso_branches, iso_worktrees = isolated_preset_targets(catalog)
    br = current_git_branch(root, is_git)
    if br and br in iso_branches:
        return True
    if is_git:
        main_root = resolve_main_root(root, is_git)
        root_res = root.resolve()
        if root_res != main_root:
            for wt_rel in iso_worktrees:
                if root_res == (main_root / wt_rel).resolve():
                    return True
    return False


def check_protected_git_exposure(root: Path, is_git: bool, policy: Dict[str, Any]) -> List[str]:
    """Warn if protected targets are tracked or appear in Git history (metadata only)."""
    if not is_git:
        return []
    warnings: List[str] = []
    rc, ls_out, _ = run_git(root, ["ls-files"])
    tracked = ls_out.splitlines() if rc == 0 else []

    for name in policy["filenames"]:
        matched = [p for p in tracked if os.path.basename(p) == name]
        if matched:
            warnings.append(f"Protected filename `{name}` is currently tracked in Git ({', '.join(matched[:3])}); denial does not remove Git history.")
            continue
        rc_h, hist, _ = run_git(root, ["log", "--all", "--format=%H", "-n", "1", "--", f":(glob)**/{name}", name])
        if rc_h == 0 and hist.strip():
            warnings.append(f"Protected filename `{name}` appears in Git history; denial does not remove history.")

    for rel in policy["files"]:
        if rel in tracked:
            warnings.append(f"Protected file `{rel}` is currently tracked in Git; denial does not remove Git history.")
            continue
        rc_h, hist, _ = run_git(root, ["log", "--all", "--format=%H", "-n", "1", "--", rel])
        if rc_h == 0 and hist.strip():
            warnings.append(f"Protected file `{rel}` appears in Git history; denial does not remove history.")

    for rel_dir in policy["dirs"]:
        prefix = rel_dir + "/"
        if any(p == rel_dir or p.startswith(prefix) for p in tracked):
            warnings.append(f"Protected directory `{rel_dir}` has tracked files in Git; denial does not remove Git history.")
            continue
        rc_h, hist, _ = run_git(root, ["log", "--all", "--format=%H", "-n", "1", "--", rel_dir])
        if rc_h == 0 and hist.strip():
            warnings.append(f"Protected directory `{rel_dir}` appears in Git history; denial does not remove history.")

    return warnings


# ---------------------------------------------------------------------------
# TOML parsing, posture check, and comment-preserving merge for .codex/config.toml
# ---------------------------------------------------------------------------


def _toml_key_parts(header: str) -> List[str]:
    parts: List[str] = []
    cur: List[str] = []
    quote: Optional[str] = None
    escaped = False
    for ch in header.strip():
        if escaped:
            cur.append(ch)
            escaped = False
            continue
        if quote:
            if ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
            else:
                cur.append(ch)
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch == ".":
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur).strip())
    return [p for p in parts if p]


def _toml_unquote_key(raw_key: str) -> str:
    k = raw_key.strip()
    if (k.startswith('"') and k.endswith('"')) or (k.startswith("'") and k.endswith("'")):
        if k.startswith('"'):
            return json.loads(k)
        return k[1:-1]
    return k


def _toml_format_key(part: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]+", part):
        return part
    return json.dumps(part)


def _scan_toml_line_multiline(raw_line: str, in_ml: Optional[str]) -> Optional[str]:
    """Advance multiline TOML string state (`'''` or `\"\"\"`) across one raw line."""
    i = 0
    n = len(raw_line)
    while i < n:
        if in_ml is not None:
            if in_ml == '"""' and raw_line[i] == "\\":
                i += 2
                continue
            q = in_ml[0]
            if raw_line.startswith(in_ml, i):
                run_len = 3
                while i + run_len < n and raw_line[i + run_len] == q and run_len < 5:
                    run_len += 1
                i += run_len
                in_ml = None
                continue
            i += 1
            continue

        ch = raw_line[i]
        if ch == "#":
            break
        if raw_line.startswith('"""', i):
            in_ml = '"""'
            i += 3
            continue
        if raw_line.startswith("'''", i):
            in_ml = "'''"
            i += 3
            continue
        if ch == '"':
            i += 1
            while i < n:
                if raw_line[i] == "\\":
                    i += 2
                    continue
                if raw_line[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if ch == "'":
            i += 1
            while i < n:
                if raw_line[i] == "'":
                    i += 1
                    break
                i += 1
            continue
        i += 1
    return in_ml


def _strip_toml_inline_comment(val_expr: str) -> str:
    in_quote: Optional[str] = None
    i = 0
    n = len(val_expr)
    while i < n:
        ch = val_expr[i]
        if in_quote == '"':
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
            continue
        if in_quote == "'":
            if ch == "'":
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            i += 1
            continue
        if ch == "#":
            return val_expr[:i].strip()
        i += 1
    return val_expr.strip()


def _format_toml_string_assignment(key: str, val: str) -> str:
    k_fmt = _toml_format_key(key)
    can_multiline_literal = (
        "'''" not in val
        and "\r" not in val
        and not val.endswith("'")
        and not any(ord(ch) < 32 and ch not in ("\n", "\t") for ch in val)
    )
    if can_multiline_literal:
        return f"{k_fmt} = '''\n{val}'''"
    return f"{k_fmt} = {json.dumps(val, ensure_ascii=False)}"


def _parse_toml_fallback(text: str) -> Dict[str, Any]:
    """Minimal TOML subset parser used only when Python < 3.11 lacks tomllib."""
    root: Dict[str, Any] = {}
    cur_tbl = root
    lines = text.splitlines(keepends=True)
    idx = 0
    while idx < len(lines):
        raw_line = lines[idx]
        line = raw_line.strip()
        if not line or line.startswith("#"):
            idx += 1
            continue
        m_hdr = TOML_HEADER_RE.match(raw_line)
        if m_hdr:
            parts = _toml_key_parts(m_hdr.group(1))
            if not parts:
                raise ValueError(f"Empty TOML table header: {raw_line}")
            cur_tbl = root
            for p in parts:
                nxt = cur_tbl.setdefault(p, {})
                if not isinstance(nxt, dict):
                    raise ValueError(f"TOML key conflict at {p}")
                cur_tbl = nxt
            idx += 1
            continue
        m_kv = TOML_KV_RE.match(raw_line)
        if not m_kv:
            raise ValueError(f"Unsupported or invalid TOML line: {raw_line}")
        k = _toml_unquote_key(m_kv.group(1))
        rhs = m_kv.group(2).lstrip()
        if rhs.startswith("'''") or rhs.startswith('"""'):
            delim = rhs[:3]
            eq_pos = raw_line.index("=")
            after_eq = raw_line[eq_pos + 1 :].lstrip()
            rest_first = after_eq[3:]
            ml_state = _scan_toml_line_multiline(rest_first, delim)
            if ml_state is None:
                close_pos = rest_first.find(delim)
                body = rest_first[:close_pos]
                idx += 1
            else:
                chunks = [rest_first]
                idx += 1
                while idx < len(lines) and ml_state is not None:
                    nxt_line = lines[idx]
                    ml_state = _scan_toml_line_multiline(nxt_line, ml_state)
                    if ml_state is None:
                        close_pos = nxt_line.find(delim)
                        chunks.append(nxt_line[:close_pos])
                    else:
                        chunks.append(nxt_line)
                    idx += 1
                if ml_state is not None:
                    raise ValueError(f"Unterminated multiline TOML string for key `{k}`")
                body = "".join(chunks)
            if body.startswith("\r\n"):
                body = body[2:]
            elif body.startswith("\n"):
                body = body[1:]
            cur_tbl[k] = body
            continue

        val_raw = _strip_toml_inline_comment(m_kv.group(2))
        if val_raw.startswith('"') and val_raw.endswith('"'):
            val: Any = json.loads(val_raw)
        elif val_raw.startswith("'") and val_raw.endswith("'"):
            val = val_raw[1:-1]
        elif val_raw in ("true", "false"):
            val = val_raw == "true"
        elif re.fullmatch(r"-?\d+", val_raw):
            val = int(val_raw)
        else:
            val = val_raw
        cur_tbl[k] = val
        idx += 1
    return root


def parse_toml(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        if tomllib is not None:
            return tomllib.loads(text), None
        return _parse_toml_fallback(text), None
    except Exception as exc:
        return None, str(exc)


def check_codex_posture(data: Dict[str, Any]) -> Optional[str]:
    if "managed" in data or "managed_config" in data:
        return "Incompatible Codex config: managed permission posture detected."
    default_perm = data.get("default_permissions")
    if isinstance(default_perm, str) and "danger-full-access" in default_perm:
        return "Incompatible Codex config: danger-full-access default_permissions detected."
    sandbox_mode = data.get("sandbox_mode")
    if isinstance(sandbox_mode, str):
        if "danger-full-access" in sandbox_mode:
            return "Incompatible Codex config: danger-full-access sandbox_mode detected."
        if not default_perm:
            return "Incompatible Codex config: legacy sandbox_mode posture detected without default_permissions."
    perms = data.get("permissions")
    if isinstance(perms, dict):
        profile = default_perm if isinstance(default_perm, str) and default_perm else "project-edit"
        prof_cfg = perms.get(profile)
        if isinstance(prof_cfg, dict):
            if "danger-full-access" in str(prof_cfg.get("extends", "")):
                return f"Incompatible Codex config: profile `{profile}` uses danger-full-access."
    return None


def codex_deny_patterns(policy: Dict[str, Any]) -> List[str]:
    pats: List[str] = []
    for name in policy["filenames"]:
        pats.append(name)
        pats.append(f"**/{name}")
    for f in policy["files"]:
        pats.append(f)
    for d in policy["dirs"]:
        pats.append(d)
    return dedup_preserve(pats)


def _find_toml_key_span(blk_lines: Sequence[str], target_key: str) -> Optional[Tuple[int, int]]:
    in_ml: Optional[str] = None
    idx = 0
    while idx < len(blk_lines):
        raw_line = blk_lines[idx]
        ml_before = in_ml
        in_ml = _scan_toml_line_multiline(raw_line, in_ml)
        if ml_before is None:
            m_kv = TOML_KV_RE.match(raw_line)
            if m_kv and _toml_unquote_key(m_kv.group(1)) == target_key:
                start = idx
                idx += 1
                while idx < len(blk_lines) and in_ml is not None:
                    in_ml = _scan_toml_line_multiline(blk_lines[idx], in_ml)
                    idx += 1
                return start, idx
        idx += 1
    return None


def merge_codex_config_toml(
    existing_text: Optional[str],
    policy: Optional[Dict[str, Any]],
    developer_instructions: Optional[str] = None,
    remove_managed_dev_instructions: bool = False,
) -> Tuple[Optional[bytes], Optional[str]]:
    patterns = codex_deny_patterns(policy) if policy is not None else []
    if existing_text is None:
        if policy is None and developer_instructions is None:
            return None, None
        lines: List[str] = []
        if developer_instructions is not None:
            lines.append(_format_toml_string_assignment("developer_instructions", developer_instructions))
        if policy is not None:
            if lines:
                lines.append("")
            lines.extend(
                [
                    'default_permissions = "project-edit"',
                    "",
                    "[permissions.project-edit]",
                    'extends = ":workspace"',
                    "",
                    "[permissions.project-edit.filesystem]",
                    "glob_scan_max_depth = 6",
                    "",
                    '[permissions.project-edit.filesystem.":workspace_roots"]',
                ]
            )
            for pat in patterns:
                lines.append(f'{json.dumps(pat)} = "deny"')
        rendered = "\n".join(lines) + "\n"
        _, err = parse_toml(rendered)
        if err:
            return None, f"Generated invalid Codex TOML: {err}"
        return rendered.encode("utf-8"), None

    data, err = parse_toml(existing_text)
    if err or data is None:
        return None, f"Unparseable `.codex/config.toml`: {err}"
    if policy is not None:
        posture_err = check_codex_posture(data)
        if posture_err:
            return None, posture_err

    # Split TOML into (header_parts_or_None, lines) blocks, ignoring `[...]` inside multiline strings.
    blocks: List[Tuple[Optional[Tuple[str, ...]], List[str]]] = []
    cur_header: Optional[Tuple[str, ...]] = None
    cur_lines: List[str] = []
    in_ml: Optional[str] = None
    for raw_line in existing_text.splitlines(keepends=True):
        m_hdr = TOML_HEADER_RE.match(raw_line) if in_ml is None else None
        in_ml = _scan_toml_line_multiline(raw_line, in_ml)
        if m_hdr:
            blocks.append((cur_header, cur_lines))
            cur_header = tuple(_toml_key_parts(m_hdr.group(1)))
            cur_lines = [raw_line]
        else:
            cur_lines.append(raw_line)
    blocks.append((cur_header, cur_lines))

    def find_block(target: Optional[Tuple[str, ...]]) -> Optional[int]:
        for idx, (hdr, _) in enumerate(blocks):
            if hdr == target:
                return idx
        return None

    def append_lines_to_block(idx: int, new_lines: Sequence[str]) -> None:
        blk = blocks[idx][1]
        insert_at = len(blk)
        while insert_at > 0 and blk[insert_at - 1].strip() == "":
            insert_at -= 1
        if insert_at > 0 and not blk[insert_at - 1].endswith("\n"):
            blk[insert_at - 1] += "\n"
        for offset, ln in enumerate(new_lines):
            blk.insert(insert_at + offset, ln if ln.endswith("\n") else ln + "\n")

    def add_section(hdr: Tuple[str, ...], header_str: str, body_lines: Sequence[str]) -> None:
        if blocks and blocks[-1][1]:
            last_blk = blocks[-1][1]
            if not last_blk[-1].endswith("\n"):
                last_blk[-1] += "\n"
            if last_blk[-1].strip() != "":
                last_blk.append("\n")
        lines_out = [header_str + "\n"] + [ln if ln.endswith("\n") else ln + "\n" for ln in body_lines]
        blocks.append((hdr, lines_out))

    # 0. Manage top-level developer_instructions
    if developer_instructions is not None:
        assign_lines = [ln + "\n" for ln in _format_toml_string_assignment("developer_instructions", developer_instructions).splitlines()]
        top_idx = find_block(None)
        if top_idx is None:
            blocks.insert(0, (None, assign_lines + ["\n"]))
        else:
            top_blk = blocks[top_idx][1]
            span = _find_toml_key_span(top_blk, "developer_instructions")
            if span is not None:
                top_blk[span[0] : span[1]] = assign_lines
            else:
                has_non_empty = any(ln.strip() for ln in top_blk)
                to_add = ([""] if has_non_empty else []) + [ln.rstrip("\n") for ln in assign_lines]
                append_lines_to_block(top_idx, to_add)
    elif remove_managed_dev_instructions:
        top_idx = find_block(None)
        if top_idx is not None:
            top_blk = blocks[top_idx][1]
            span = _find_toml_key_span(top_blk, "developer_instructions")
            if span is not None:
                end_rm = span[1]
                if end_rm < len(top_blk) and top_blk[end_rm].strip() == "":
                    end_rm += 1
                del top_blk[span[0] : end_rm]

    if policy is not None:
        profile = data.get("default_permissions")
        if not isinstance(profile, str) or not profile.strip():
            profile = "project-edit"
        prof_key = _toml_format_key(profile)

        # 1. Ensure top-level default_permissions
        if not isinstance(data.get("default_permissions"), str) or not data.get("default_permissions"):
            top_idx = find_block(None)
            if top_idx is not None:
                append_lines_to_block(top_idx, [f"default_permissions = {json.dumps(profile)}"])
            else:
                blocks.insert(0, (None, [f"default_permissions = {json.dumps(profile)}\n", "\n"]))

        # 2. Ensure [permissions.<profile>]
        prof_hdr = ("permissions", profile)
        if find_block(prof_hdr) is None and not isinstance((data.get("permissions") or {}).get(profile), dict):
            add_section(prof_hdr, f"[permissions.{prof_key}]", ['extends = ":workspace"'])

        # 3. Ensure [permissions.<profile>.filesystem] glob_scan_max_depth >= 6
        fs_hdr = ("permissions", profile, "filesystem")
        fs_data = ((data.get("permissions") or {}).get(profile) or {}).get("filesystem")
        existing_depth = fs_data.get("glob_scan_max_depth") if isinstance(fs_data, dict) else None
        need_depth = not (isinstance(existing_depth, int) and existing_depth >= 6)
        fs_idx = find_block(fs_hdr)
        if fs_idx is None:
            if need_depth:
                add_section(fs_hdr, f"[permissions.{prof_key}.filesystem]", ["glob_scan_max_depth = 6"])
        elif need_depth:
            replaced = False
            for i, ln in enumerate(blocks[fs_idx][1]):
                m_kv = TOML_KV_RE.match(ln)
                if m_kv and _toml_unquote_key(m_kv.group(1)) == "glob_scan_max_depth":
                    blocks[fs_idx][1][i] = "glob_scan_max_depth = 6\n"
                    replaced = True
                    break
            if not replaced:
                append_lines_to_block(fs_idx, ["glob_scan_max_depth = 6"])

        # 4. Ensure [permissions.<profile>.filesystem.":workspace_roots"] deny entries
        ws_hdr = ("permissions", profile, "filesystem", ":workspace_roots")
        ws_data = fs_data.get(":workspace_roots") if isinstance(fs_data, dict) else None
        existing_ws = ws_data if isinstance(ws_data, dict) else {}
        missing_pats = [pat for pat in patterns if existing_ws.get(pat) != "deny"]

        ws_idx = find_block(ws_hdr)
        if ws_idx is None:
            if missing_pats or not existing_ws:
                add_section(
                    ws_hdr,
                    f'[permissions.{prof_key}.filesystem.":workspace_roots"]',
                    [f'{json.dumps(pat)} = "deny"' for pat in patterns if pat not in existing_ws],
                )
        elif missing_pats:
            to_append: List[str] = []
            for pat in missing_pats:
                if pat in existing_ws:
                    return None, f"Incompatible Codex config: protected target `{pat}` has non-deny rule `{existing_ws[pat]}`."
                to_append.append(f'{json.dumps(pat)} = "deny"')
            if to_append:
                append_lines_to_block(ws_idx, to_append)

    rendered = "".join("".join(blk) for _, blk in blocks)
    if not rendered.strip():
        return b"", None
    if not rendered.endswith("\n"):
        rendered += "\n"
    _, check_err = parse_toml(rendered)
    if check_err:
        return None, f"Merged `.codex/config.toml` failed TOML validation: {check_err}"
    return rendered.encode("utf-8"), None


# ---------------------------------------------------------------------------
# Ignore files (.gitignore, .cursorignore, .worktreeinclude)
# ---------------------------------------------------------------------------


LEGACY_WHOLE_AGENT_DIR_IGNORES = {".agent", ".agent/", "/.agent", "/.agent/"}


def _ignore_entry_present(existing_lines: Sequence[str], entry: str) -> bool:
    anchored = entry.startswith("/")
    norm_target = entry.lstrip("/")
    for raw in existing_lines:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s == entry:
            return True
        # An unanchored rule (e.g. `.worktrees/`) is a superset of an anchored rule (`/.worktrees/`),
        # whereas an anchored rule (`/.env`) is narrower than a bare filename (`.env`).
        if anchored and s == norm_target:
            return True
    return False


def has_whole_agent_dir_gitignore(existing_text: Optional[str]) -> bool:
    if not existing_text:
        return False
    return any(ln.strip() in LEGACY_WHOLE_AGENT_DIR_IGNORES for ln in existing_text.splitlines())


def narrow_whole_agent_dir_gitignore(
    existing_text: Optional[str],
    replacement_entry: Optional[str],
) -> Tuple[Optional[str], bool]:
    """Replace legacy whole-dir `.agent/` ignore lines so `.agent/rules/` stays Git-trackable."""
    if not existing_text:
        return existing_text, False
    raw_lines = existing_text.splitlines()
    inserted = _ignore_entry_present(raw_lines, replacement_entry) if replacement_entry else True
    changed = False
    out_lines: List[str] = []
    for ln in raw_lines:
        if ln.strip() in LEGACY_WHOLE_AGENT_DIR_IGNORES:
            changed = True
            if replacement_entry and not inserted:
                out_lines.append(replacement_entry)
                inserted = True
            continue
        out_lines.append(ln)
    if not changed:
        return existing_text, False
    rendered = "\n".join(out_lines)
    if existing_text.endswith("\n") or rendered:
        rendered += "\n"
    return rendered, True


def merge_ignore_file(existing_text: Optional[str], entries: Sequence[str]) -> Tuple[bytes, List[str]]:
    base = existing_text or ""
    lines = base.splitlines()
    added: List[str] = []
    for entry in dedup_preserve(list(entries)):
        if not _ignore_entry_present(lines, entry):
            added.append(entry)
    if not added:
        return base.encode("utf-8"), []
    out = base
    if out and not out.endswith("\n"):
        out += "\n"
    out += "\n".join(added) + "\n"
    return out.encode("utf-8"), added


def merge_worktreeinclude(existing_text: Optional[str]) -> Tuple[bytes, bool]:
    base = existing_text or ""
    lines = base.splitlines()
    entry_idx: Optional[int] = None
    for idx, line in enumerate(lines):
        if line.strip() == WORKTREE_INCLUDE_ENTRY:
            entry_idx = idx
            break
    if entry_idx is not None:
        if entry_idx > 0 and lines[entry_idx - 1].strip() == WORKTREE_INCLUDE_COMMENT:
            return base.encode("utf-8"), False
        lines.insert(entry_idx, WORKTREE_INCLUDE_COMMENT)
        return ("\n".join(lines) + "\n").encode("utf-8"), True
    out = base
    if out and not out.endswith("\n"):
        out += "\n"
    out += f"{WORKTREE_INCLUDE_COMMENT}\n{WORKTREE_INCLUDE_ENTRY}\n"
    return out.encode("utf-8"), True


def merge_cursor_worktrees_json(existing_path: Path) -> Tuple[Optional[bytes], bool, Optional[str]]:
    data, err = load_json_file(existing_path)
    if err:
        return None, False, err
    if data is None:
        obj: Dict[str, Any] = {"setup-worktree-unix": [CURSOR_WORKTREE_CMD]}
        return format_json(obj), True, None
    if not isinstance(data, dict):
        return None, False, f"{existing_path} must be a JSON object"
    obj = json.loads(json.dumps(data))
    key = "setup-worktree-unix"
    cur = obj.get(key)
    if cur is None:
        obj[key] = [CURSOR_WORKTREE_CMD]
        return format_json(obj), True, None
    if isinstance(cur, list):
        if CURSOR_WORKTREE_CMD in cur and LEGACY_CURSOR_WORKTREE_CMD not in cur:
            return format_json(obj), False, None
        new_list: List[Any] = []
        inserted = False
        for item in cur:
            if item in (CURSOR_WORKTREE_CMD, LEGACY_CURSOR_WORKTREE_CMD):
                if not inserted:
                    new_list.append(CURSOR_WORKTREE_CMD)
                    inserted = True
            else:
                new_list.append(item)
        if not inserted:
            new_list.append(CURSOR_WORKTREE_CMD)
        obj[key] = new_list
        return format_json(obj), True, None
    if isinstance(cur, str):
        if cur == CURSOR_WORKTREE_CMD:
            return format_json(obj), False, None
        if cur == LEGACY_CURSOR_WORKTREE_CMD:
            obj[key] = [CURSOR_WORKTREE_CMD]
            return format_json(obj), True, None
        if CURSOR_WORKTREE_CMD in cur:
            return format_json(obj), False, None
        obj[key] = [cur, CURSOR_WORKTREE_CMD]
        return format_json(obj), True, None
    return None, False, f"`{key}` in {existing_path} has unsupported type"


# ---------------------------------------------------------------------------
# JSON config & hook mergers (Claude, Codex, Cursor, Antigravity)
# ---------------------------------------------------------------------------


def _merge_pretool_hook_list(existing: Any, canonical_entry: Dict[str, Any], marker: str) -> List[Any]:
    """Replace only matching hook entries containing `marker`, keeping all unrelated hooks."""
    items = list(existing) if isinstance(existing, list) else []
    result: List[Any] = []
    inserted = False

    for entry in items:
        if not isinstance(entry, dict):
            result.append(entry)
            continue
        sub_hooks = entry.get("hooks")
        if not isinstance(sub_hooks, list):
            result.append(entry)
            continue
        kept_sub = [
            h
            for h in sub_hooks
            if not (isinstance(h, dict) and marker in str(h.get("command", "")))
        ]
        had_marker = len(kept_sub) != len(sub_hooks)
        if had_marker and not kept_sub:
            if not inserted:
                result.append(canonical_entry)
                inserted = True
            continue
        if had_marker:
            new_entry = dict(entry)
            new_entry["hooks"] = kept_sub
            result.append(new_entry)
        else:
            result.append(entry)

    if not inserted:
        result.append(canonical_entry)
    return result


def _merge_cursor_hook_bucket(existing: Any, canonical_entry: Dict[str, Any], marker: str) -> List[Any]:
    items = list(existing) if isinstance(existing, list) else []
    result: List[Any] = []
    inserted = False
    for entry in items:
        if isinstance(entry, dict) and marker in str(entry.get("command", "")):
            if not inserted:
                result.append(canonical_entry)
                inserted = True
            continue
        result.append(entry)
    if not inserted:
        result.append(canonical_entry)
    return result


def claude_deny_entries(policy: Dict[str, Any]) -> List[str]:
    entries: List[str] = []
    for name in policy["filenames"]:
        for tool in ("Read", "Grep", "Glob"):
            entries.append(f"{tool}({name})")
    for f in policy["files"]:
        for tool in ("Read", "Grep", "Glob"):
            entries.append(f"{tool}(/{f})")
    for d in policy["dirs"]:
        for tool in ("Read", "Grep", "Glob"):
            entries.append(f"{tool}(/{d}/**)")
    return dedup_preserve(entries)


def cursor_cli_deny_entries(policy: Dict[str, Any]) -> List[str]:
    entries: List[str] = []
    for name in policy["filenames"]:
        entries.append(f"Read({name})")
        entries.append(f"Read(**/{name})")
    for f in policy["files"]:
        entries.append(f"Read({f})")
    for d in policy["dirs"]:
        entries.append(f"Read({d}/**)")
    return dedup_preserve(entries)


def ignore_entries_from_policy(policy: Dict[str, Any]) -> List[str]:
    entries: List[str] = []
    for name in policy["filenames"]:
        entries.append(name)
    for f in policy["files"]:
        entries.append(f"/{f}")
    for d in policy["dirs"]:
        entries.append(f"/{d}/")
    return dedup_preserve(entries)


def canonical_claude_hook(scope: str) -> Dict[str, Any]:
    cmd = (
        'python3 "${CLAUDE_PROJECT_DIR}/.agents/hooks/sensitive-guard.py" --agent claude'
        if scope == "project"
        else 'python3 "$HOME/.agents/hooks/sensitive-guard.py" --agent claude --scope global'
    )
    return {
        "matcher": ".*",
        "hooks": [{"type": "command", "command": cmd, "timeout": 10}],
    }


def canonical_codex_hook(scope: str) -> Dict[str, Any]:
    cmd = (
        "python3 .agents/hooks/sensitive-guard.py --agent codex"
        if scope == "project"
        else 'python3 "$HOME/.agents/hooks/sensitive-guard.py" --agent codex --scope global'
    )
    return {
        "matcher": ".*",
        "hooks": [{"type": "command", "command": cmd, "timeout": 10}],
    }


def canonical_cursor_guard_hook(scope: str) -> Dict[str, Any]:
    cmd = (
        "python3 .agents/hooks/sensitive-guard.py --agent cursor"
        if scope == "project"
        else 'python3 "$HOME/.agents/hooks/sensitive-guard.py" --agent cursor --scope global'
    )
    return {"command": cmd, "timeout": 10, "failClosed": True}


def canonical_antigravity_hook(scope: str) -> Dict[str, Any]:
    cmd = (
        "python3 ./hooks/sensitive-guard.py --agent antigravity"
        if scope == "project"
        else 'python3 "$HOME/.agents/hooks/sensitive-guard.py" --agent antigravity --scope global'
    )
    return {
        "PreToolUse": [
            {
                "matcher": "*",
                "hooks": [{"type": "command", "command": cmd, "timeout": 10}],
            }
        ]
    }


def merge_claude_settings(
    path: Path,
    policy: Optional[Dict[str, Any]],
    scope: str = "project",
) -> Tuple[Optional[bytes], Optional[str]]:
    data, err = load_json_file(path)
    if err:
        return None, err
    if data is None:
        obj: Dict[str, Any] = {}
    elif isinstance(data, dict):
        obj = json.loads(json.dumps(data))
    else:
        return None, f"{path} must be a JSON object"

    if scope == "project" and policy is not None:
        perms = obj.setdefault("permissions", {})
        if not isinstance(perms, dict):
            return None, f"`permissions` in {path} must be an object"
        deny = perms.get("deny", [])
        if not isinstance(deny, list):
            return None, f"`permissions.deny` in {path} must be a list"
        perms["deny"] = dedup_preserve(list(deny) + claude_deny_entries(policy))

    hooks = obj.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return None, f"`hooks` in {path} must be an object"
    hooks["PreToolUse"] = _merge_pretool_hook_list(
        hooks.get("PreToolUse"), canonical_claude_hook(scope), "sensitive-guard.py"
    )
    return format_json(obj), None


def merge_codex_hooks(path: Path, scope: str = "project") -> Tuple[Optional[bytes], Optional[str]]:
    data, err = load_json_file(path)
    if err:
        return None, err
    if data is None:
        obj: Dict[str, Any] = {}
    elif isinstance(data, dict):
        obj = json.loads(json.dumps(data))
    else:
        return None, f"{path} must be a JSON object"

    hooks = obj.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return None, f"`hooks` in {path} must be an object"
    hooks["PreToolUse"] = _merge_pretool_hook_list(
        hooks.get("PreToolUse"), canonical_codex_hook(scope), "sensitive-guard.py"
    )
    return format_json(obj), None


def merge_cursor_cli_json(path: Path, policy: Dict[str, Any]) -> Tuple[Optional[bytes], Optional[str]]:
    data, err = load_json_file(path)
    if err:
        return None, err
    if data is None:
        obj: Dict[str, Any] = {}
    elif isinstance(data, dict):
        obj = json.loads(json.dumps(data))
    else:
        return None, f"{path} must be a JSON object"

    perms = obj.setdefault("permissions", {})
    if not isinstance(perms, dict):
        return None, f"`permissions` in {path} must be an object"
    if "allow" not in perms:
        perms["allow"] = []
    elif not isinstance(perms["allow"], list):
        return None, f"`permissions.allow` in {path} must be a list"
    deny = perms.get("deny", [])
    if not isinstance(deny, list):
        return None, f"`permissions.deny` in {path} must be a list"
    perms["deny"] = dedup_preserve(list(deny) + cursor_cli_deny_entries(policy))
    return format_json(obj), None


def merge_cursor_hooks_json(
    path: Path,
    include_model_policy: bool,
    include_sensitive_guard: bool,
    scope: str = "project",
    catalog: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[bytes], Optional[str]]:
    data, err = load_json_file(path)
    if err:
        return None, err
    if data is None:
        obj: Dict[str, Any] = {"version": 1, "hooks": {}}
    elif isinstance(data, dict):
        obj = json.loads(json.dumps(data))
    else:
        return None, f"{path} must be a JSON object"

    obj.setdefault("version", 1)
    hooks = obj.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        return None, f"`hooks` in {path} must be an object"

    if include_model_policy and scope == "project":
        src_rel = (catalog or load_catalog())["adapters"]["cursor_model_policy"]["cursor_hook_merge"]
        src_data = json.loads((SKILL_DIR / src_rel).read_text(encoding="utf-8"))
        sub_entry = src_data["hooks"]["subagentStart"][0]
        hooks["subagentStart"] = _merge_cursor_hook_bucket(
            hooks.get("subagentStart"), sub_entry, "enforce-subagent-model.sh"
        )

    if include_sensitive_guard:
        guard_entry = canonical_cursor_guard_hook(scope)
        for bucket in ("beforeReadFile", "beforeShellExecution", "beforeMCPExecution", "preToolUse"):
            hooks[bucket] = _merge_cursor_hook_bucket(hooks.get(bucket), guard_entry, "sensitive-guard.py")

    return format_json(obj), None


def merge_antigravity_hooks(path: Path, scope: str = "project") -> Tuple[Optional[bytes], Optional[str]]:
    data, err = load_json_file(path)
    if err:
        return None, err
    if data is None:
        obj: Dict[str, Any] = {}
    elif isinstance(data, dict):
        obj = json.loads(json.dumps(data))
    else:
        return None, f"{path} must be a JSON object"

    obj["sensitive-access-guard"] = canonical_antigravity_hook(scope)
    return format_json(obj), None


# ---------------------------------------------------------------------------
# Legacy sensitive-access detection & synthesis
# ---------------------------------------------------------------------------


def _classify_legacy_pattern(raw: str, filenames: List[str], files: List[str], dirs: List[str]) -> None:
    s = raw.strip()
    if not s or s.startswith("!"):
        return
    if s.startswith("**/"):
        tail = s[3:]
        if "/" not in tail and not any(ch in GLOB_META_CHARS for ch in tail):
            filenames.append(tail)
        return
    if s.endswith("/**"):
        d = s[:-3].lstrip("/").rstrip("/")
        if d and not any(ch in GLOB_META_CHARS for ch in d) and ".." not in d.split("/"):
            dirs.append(d)
        return
    if s.endswith("/"):
        d = s.lstrip("/").rstrip("/")
        if d and not any(ch in GLOB_META_CHARS for ch in d) and ".." not in d.split("/"):
            dirs.append(d)
        return
    if any(ch in GLOB_META_CHARS for ch in s):
        return
    if "/" not in s:
        filenames.append(s)
        return
    f = s.lstrip("/")
    if f and ".." not in f.split("/"):
        files.append(f)


def detect_sensitive_state(
    root: Path,
    installed_conventions: Sequence[str],
    catalog: Dict[str, Any],
) -> Dict[str, Any]:
    policy_path = root / ".agents" / "sensitive-access.json"
    if policy_path.is_file():
        data, err = load_json_file(policy_path)
        if err or not isinstance(data, dict):
            return {
                "mode": "policy_error",
                "error": err or f"{policy_path} must be a JSON object",
                "policy": None,
                "legacy_sources": [],
            }
        try:
            norm = normalize_policy(data)
        except ValueError as exc:
            return {"mode": "policy_error", "error": str(exc), "policy": None, "legacy_sources": []}
        return {"mode": "policy", "policy": norm, "legacy_sources": []}

    filenames: List[str] = []
    files: List[str] = []
    dirs: List[str] = []
    branches: List[str] = []
    sources: List[str] = []

    # 1. .claude/settings.json
    claude_data, _ = load_json_file(root / ".claude" / "settings.json")
    if isinstance(claude_data, dict):
        deny = (claude_data.get("permissions") or {}).get("deny")
        if isinstance(deny, list):
            before = len(filenames) + len(files) + len(dirs)
            for item in deny:
                m = re.fullmatch(r"(?:Read|Grep|Glob)\((.+)\)", str(item).strip())
                if m:
                    _classify_legacy_pattern(m.group(1), filenames, files, dirs)
            if len(filenames) + len(files) + len(dirs) > before:
                sources.append(".claude/settings.json")

    # 2. .cursor/cli.json
    cursor_cli_data, _ = load_json_file(root / ".cursor" / "cli.json")
    if isinstance(cursor_cli_data, dict):
        deny = (cursor_cli_data.get("permissions") or {}).get("deny")
        if isinstance(deny, list):
            before = len(filenames) + len(files) + len(dirs)
            for item in deny:
                m = re.fullmatch(r"Read\((.+)\)", str(item).strip())
                if m:
                    _classify_legacy_pattern(m.group(1), filenames, files, dirs)
            if len(filenames) + len(files) + len(dirs) > before:
                sources.append(".cursor/cli.json")

    # 3. .cursorignore
    cursorignore = root / ".cursorignore"
    if cursorignore.is_file():
        before = len(filenames) + len(files) + len(dirs)
        for line in cursorignore.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                _classify_legacy_pattern(s, filenames, files, dirs)
        if len(filenames) + len(files) + len(dirs) > before:
            sources.append(".cursorignore")

    # 4. .codex/config.toml
    codex_toml = root / ".codex" / "config.toml"
    if codex_toml.is_file():
        cdata, cerr = parse_toml(codex_toml.read_text(encoding="utf-8", errors="replace"))
        if not cerr and isinstance(cdata, dict):
            perms = cdata.get("permissions")
            if isinstance(perms, dict):
                before = len(filenames) + len(files) + len(dirs)
                for prof_val in perms.values():
                    if not isinstance(prof_val, dict):
                        continue
                    ws = (prof_val.get("filesystem") or {}).get(":workspace_roots")
                    if isinstance(ws, dict):
                        for pat, action in ws.items():
                            if action == "deny":
                                _classify_legacy_pattern(str(pat), filenames, files, dirs)
                if len(filenames) + len(files) + len(dirs) > before:
                    sources.append(".codex/config.toml")

    # 5. .gitignore (only trigger standalone when all 4 default .env* filenames exist to avoid false positives on generic .gitignore templates)
    gitignore = root / ".gitignore"
    defaults = catalog["sensitive_defaults"]["filenames"]
    if gitignore.is_file():
        gi_lines = [ln.strip() for ln in gitignore.read_text(encoding="utf-8", errors="replace").splitlines()]
        matched_defaults = [d for d in defaults if d in gi_lines]
        if sources and matched_defaults:
            filenames.extend(matched_defaults)
            sources.append(".gitignore")
        elif not sources and len(matched_defaults) == len(defaults):
            filenames.extend(matched_defaults)
            sources.append(".gitignore")

    if not sources:
        return {"mode": "none", "policy": None, "legacy_sources": []}

    if "devops" in installed_conventions:
        dirs.extend(catalog["sensitive_defaults"]["devops_dirs"])
        branches.extend(catalog["sensitive_defaults"]["devops_branches"])

    synthesized = normalize_policy(
        {"filenames": filenames, "files": files, "dirs": dirs, "branches": branches}
    )
    return {"mode": "legacy", "policy": synthesized, "legacy_sources": sources}


def inspect_global_shim(home: Path) -> Dict[str, Any]:
    guard_dst = home / ".agents" / "hooks" / "sensitive-guard.py"
    asset_bytes = GUARD_ASSET_PATH.read_bytes()
    guard_ok = guard_dst.is_file() and guard_dst.read_bytes() == asset_bytes and is_executable(guard_dst)

    targets = [
        ("claude", home / ".claude" / "settings.json", merge_claude_settings(home / ".claude" / "settings.json", None, "global")),
        ("codex", home / ".codex" / "hooks.json", merge_codex_hooks(home / ".codex" / "hooks.json", "global")),
        ("cursor", home / ".cursor" / "hooks.json", merge_cursor_hooks_json(home / ".cursor" / "hooks.json", False, True, "global")),
        ("antigravity", home / ".gemini" / "config" / "hooks.json", merge_antigravity_hooks(home / ".gemini" / "config" / "hooks.json", "global")),
    ]
    details: Dict[str, str] = {"guard_script": "up_to_date" if guard_ok else ("outdated" if guard_dst.is_file() else "missing")}
    present_count = 1 if guard_dst.is_file() else 0
    up_to_date_count = 1 if guard_ok else 0

    for name, path, (expected_bytes, err) in targets:
        if err:
            details[name] = f"error: {err}"
            present_count += 1
        elif not path.is_file():
            details[name] = "missing"
        else:
            raw = path.read_bytes()
            if expected_bytes is not None and raw == expected_bytes:
                details[name] = "up_to_date"
                present_count += 1
                up_to_date_count += 1
            elif b"sensitive-guard.py" in raw:
                details[name] = "outdated"
                present_count += 1
            else:
                details[name] = "missing"

    total = 1 + len(targets)
    if up_to_date_count == total:
        status = "up_to_date"
    elif present_count == 0:
        status = "missing"
    elif present_count == total:
        status = "outdated"
    else:
        status = "partial"
    return {"status": status, "details": details}


# ---------------------------------------------------------------------------
# Skills-lock & project hints
# ---------------------------------------------------------------------------


def load_skills_lock(root: Path) -> Optional[Dict[str, Any]]:
    p = root / "skills-lock.json"
    if not p.is_file():
        return None
    data, err = load_json_file(p)
    if err or not isinstance(data, dict):
        return None
    return data


def compute_convention_hints(root: Path, catalog: Dict[str, Any], lock_data: Optional[Dict[str, Any]]) -> Dict[str, List[str]]:
    skills_map = lock_data.get("skills") if isinstance(lock_data, dict) and isinstance(lock_data.get("skills"), dict) else {}
    skill_names = set(skills_map.keys())
    skill_sources = {
        str(v.get("source", "")).lower()
        for v in skills_map.values()
        if isinstance(v, dict) and v.get("source")
    }

    hints: Dict[str, List[str]] = {}
    for conv in catalog["conventions"]:
        cfg = conv.get("hints")
        if not isinstance(cfg, dict):
            continue
        reasons: List[str] = []
        for rel in cfg.get("paths", []):
            if (root / rel).exists():
                reasons.append(f"path `{rel}` exists")
        for sk in cfg.get("skills", []):
            if sk in skill_names:
                reasons.append(f"skill `{sk}` in skills-lock.json")
        for pref in cfg.get("skill_prefixes", []):
            matched = sorted(s for s in skill_names if s.startswith(pref))
            if matched:
                reasons.append(f"skills `{matched[0]}...` in skills-lock.json")
        for src in cfg.get("sources", []):
            if src.lower() in skill_sources:
                reasons.append(f"source `{src}` in skills-lock.json")
        if reasons:
            hints[conv["id"]] = reasons
    return hints


def list_superpowers_files(bundle_cfg: Dict[str, str]) -> List[Tuple[Path, str]]:
    src_dir = SKILL_DIR / bundle_cfg["source_dir"]
    prefix = bundle_cfg["prefix"]
    target_dir = bundle_cfg["target_dir"]
    if not src_dir.is_dir():
        return []
    out: List[Tuple[Path, str]] = []
    for p in sorted(src_dir.iterdir()):
        if p.is_file() and p.name.startswith(prefix):
            out.append((p, f"{target_dir}/{p.name}"))
    return out


# ---------------------------------------------------------------------------
# INSPECT command
# ---------------------------------------------------------------------------


def inspect_project_rules_state(root: Path, catalog: Dict[str, Any]) -> Dict[str, Any]:
    installed_adapters: List[str] = []
    installed_base_agents: List[str] = []
    source_texts: List[str] = []

    for aid, acfg in catalog["adapters"].items():
        grp = acfg.get("group")
        if grp == "agent":
            fmt = acfg.get("conventions_format")
            rel_target = acfg["conventions_target"]
            dst = root / rel_target
            if fmt == "codex_toml":
                if dst.is_file():
                    cdata, cerr = parse_toml(dst.read_text(encoding="utf-8", errors="replace"))
                    dev_inst = cdata.get("developer_instructions") if (not cerr and isinstance(cdata, dict)) else None
                    if isinstance(dev_inst, str) and is_managed_conventions_text(dev_inst, catalog):
                        installed_adapters.append(aid)
                        installed_base_agents.append(aid)
                        source_texts.append(dev_inst)
            else:
                has_extra_files = any((root / f["target"]).is_file() for f in acfg.get("files", []))
                if dst.is_file() or has_extra_files:
                    installed_adapters.append(aid)
                    installed_base_agents.append(aid)
                    if dst.is_file():
                        source_texts.append(dst.read_text(encoding="utf-8", errors="replace"))
        else:
            if any((root / f["target"]).is_file() for f in acfg.get("files", [])):
                installed_adapters.append(aid)

    claude_local_path = root / "CLAUDE.local.md"
    has_claude_local = claude_local_path.is_file()
    has_claude_md = (root / "CLAUDE.md").is_file()
    has_root_gemini = (root / "GEMINI.md").is_file()
    legacy_ag_gemini_path = root / LEGACY_ANTIGRAVITY_GEMINI_REL
    has_legacy_ag_gemini = legacy_ag_gemini_path.is_file()
    legacy_ag_gemini_txt = (
        legacy_ag_gemini_path.read_text(encoding="utf-8", errors="replace") if has_legacy_ag_gemini else ""
    )
    legacy_ag_is_managed = has_legacy_ag_gemini and (
        is_managed_conventions_text(legacy_ag_gemini_txt, catalog)
        or "# Antigravity Conventions" in legacy_ag_gemini_txt
    )
    if legacy_ag_is_managed and "antigravity" not in installed_adapters:
        installed_adapters.append("antigravity")
        installed_base_agents.append("antigravity")
        source_texts.append(legacy_ag_gemini_txt)

    agents_md_path = root / "AGENTS.md"
    has_agents_md = agents_md_path.is_file()
    agents_md_is_stub = has_agents_md and is_legacy_agents_stub(
        agents_md_path.read_text(encoding="utf-8", errors="replace")
    )

    matched_union: Set[str] = set()
    custom_sections: List[Tuple[str, str]] = []
    seen_custom_headings: Set[str] = set()

    parse_inputs = list(source_texts)
    if legacy_ag_is_managed and legacy_ag_gemini_txt not in source_texts:
        parse_inputs.append(legacy_ag_gemini_txt)
    if has_claude_local:
        parse_inputs.append(claude_local_path.read_text(encoding="utf-8", errors="replace"))

    for idx, txt in enumerate(parse_inputs):
        m_ids, c_secs = parse_conventions_text(txt, catalog)
        # Only take convention IDs from legacy fallback files when no live agent convention target is installed yet.
        if idx < len(source_texts) or not source_texts:
            matched_union.update(m_ids)
        for h, body in c_secs:
            if h not in seen_custom_headings:
                seen_custom_headings.add(h)
                custom_sections.append((h, body))

    installed_convs = [c["id"] for c in catalog["conventions"] if c["id"] in matched_union]
    initialized = bool(installed_base_agents) or has_claude_local

    legacy_skillsw_path = root / LEGACY_SKILLSW_REL
    has_legacy_skillsw = legacy_skillsw_path.is_file() and not legacy_skillsw_path.is_symlink()
    legacy_skillsw_managed = has_legacy_skillsw and is_legacy_skillsw_script(
        legacy_skillsw_path.read_text(encoding="utf-8", errors="replace")
    )

    legacy_files: List[str] = []
    if has_claude_local:
        legacy_files.append("CLAUDE.local.md")
    if has_claude_md and (has_claude_local or agents_md_is_stub or bool(installed_base_agents)):
        legacy_files.append("CLAUDE.md")
    if agents_md_is_stub:
        legacy_files.append("AGENTS.md")
    if has_root_gemini:
        legacy_files.append("GEMINI.md")
    if has_legacy_ag_gemini and (legacy_ag_is_managed or "antigravity" in installed_adapters):
        legacy_files.append(LEGACY_ANTIGRAVITY_GEMINI_REL)
    if has_legacy_skillsw:
        legacy_files.append(LEGACY_SKILLSW_REL)

    return {
        "initialized": initialized,
        "installed_adapters": installed_adapters,
        "installed_base_agents": installed_base_agents,
        "installed_convs": installed_convs,
        "custom_sections": custom_sections,
        "has_agents_md": has_agents_md and not agents_md_is_stub,
        "legacy_root_docs": {
            "needs_migration": bool(legacy_files),
            "files": legacy_files,
            "has_claude_local": has_claude_local,
            "has_claude_md": has_claude_md,
            "has_root_gemini": has_root_gemini,
            "has_legacy_agent_gemini": has_legacy_ag_gemini,
            "has_legacy_skillsw": has_legacy_skillsw,
            "legacy_skillsw_managed": legacy_skillsw_managed,
            "agents_md_is_stub": agents_md_is_stub,
        },
    }


def is_project_initialized(root: Path, catalog: Dict[str, Any]) -> bool:
    return bool(inspect_project_rules_state(root, catalog)["initialized"])


def do_inspect(root: Path, is_git: bool, home: Path, catalog: Dict[str, Any]) -> Dict[str, Any]:
    rules_state = inspect_project_rules_state(root, catalog)
    installed_convs = rules_state["installed_convs"]
    custom_sections = rules_state["custom_sections"]
    installed_adapters = rules_state["installed_adapters"]
    legacy_root_docs = rules_state["legacy_root_docs"]

    # Installed superpowers bundles
    installed_sp: List[str] = []
    for tool, bcfg in catalog["superpowers_bundles"].items():
        tdir = root / bcfg["target_dir"]
        if tdir.is_dir() and any(p.name.startswith(bcfg["prefix"]) for p in tdir.iterdir() if p.is_file()):
            installed_sp.append(tool)

    main_root = resolve_main_root(root, is_git)
    is_main_checkout = root.resolve() == main_root
    isolated_ws = is_isolated_skills_workspace(root, is_git, installed_convs, catalog)

    quick_worktrees: Dict[str, Any] = {}
    if is_main_checkout:
        all_wts = list_all_worktrees(root, is_git)
        wt_by_branch = {w["branch"]: Path(str(w["abs_path"])).resolve() for w in all_wts if w.get("branch") and w.get("abs_path")}
        for mode_id, pcfg in (catalog.get("quick_presets") or {}).items():
            br = pcfg["branch"]
            wt_dir = wt_by_branch.get(br) or (root / pcfg["worktree"])
            wt_exists = wt_dir.is_dir() and wt_dir.resolve() != root.resolve()
            wt_rules = inspect_project_rules_state(wt_dir, catalog) if wt_exists else None
            wt_init = bool(wt_rules and wt_rules["initialized"])
            legacy_hits: List[str] = []
            if wt_exists:
                wt_legacy_candidates = list(pcfg.get("legacy_remove_paths") or []) + (
                    wt_rules["legacy_root_docs"]["files"] if wt_rules else []
                )
                for lp in dedup_preserve(wt_legacy_candidates):
                    if (wt_dir / lp).is_file():
                        try:
                            rel_lp = (wt_dir / lp).resolve().relative_to(root.resolve()).as_posix()
                        except ValueError:
                            rel_lp = f"{wt_dir}/{lp}"
                        legacy_hits.append(rel_lp)
            quick_worktrees[mode_id] = {
                "branch": br,
                "worktree": pcfg["worktree"],
                "resolved_path": str(wt_dir) if wt_exists else str(root / pcfg["worktree"]),
                "worktree_exists": wt_exists,
                "initialized": wt_init,
                "legacy_files": legacy_hits,
            }
    proto_wt_exists = bool((quick_worktrees.get("prototype") or {}).get("worktree_exists", False))

    sensitive_state = detect_sensitive_state(root, installed_convs, catalog)
    global_shim = inspect_global_shim(home)
    lock_data = load_skills_lock(root)
    tool_dirs = [d for d in TOOL_DIRS if (root / d).is_dir()]
    worktrees = list_worktrees(root, is_git)
    conv_hints = compute_convention_hints(root, catalog, lock_data)

    # Compute drift of currently installed assets
    drift: List[Dict[str, str]] = []
    for lf in legacy_root_docs["files"]:
        drift.append({"path": lf, "status": "legacy_migration_needed"})

    if rules_state["initialized"] and rules_state["has_agents_md"] and not legacy_root_docs["has_claude_md"]:
        agents_p = root / "AGENTS.md"
        agents_txt = agents_p.read_text(encoding="utf-8", errors="replace")
        exp_agents_b = merge_agents_md_directive(
            agents_txt,
            rules_state["installed_base_agents"] or base_agent_adapter_ids(catalog),
            catalog,
        )
        if agents_p.read_bytes() != exp_agents_b:
            drift.append({"path": "AGENTS.md", "status": "outdated"})

    expected_conv_md = (
        assemble_conventions_markdown(installed_convs, catalog, custom_sections) if installed_convs else None
    )

    for aid in installed_adapters:
        acfg = catalog["adapters"][aid]
        if acfg.get("group") == "agent" and acfg.get("conventions_format") != "codex_toml":
            rel_t = acfg["conventions_target"]
            dst = root / rel_t
            exp_b = render_agent_conventions(aid, installed_convs or ["core"], catalog, custom_sections)
            if not dst.is_file():
                drift.append({"path": rel_t, "status": "missing"})
            elif dst.read_bytes() != exp_b:
                drift.append({"path": rel_t, "status": "outdated"})

        for f in acfg.get("files", []):
            dst = root / f["target"]
            src = SKILL_DIR / f["source"]
            if not dst.is_file():
                drift.append({"path": f["target"], "status": "missing"})
            elif dst.read_bytes() != src.read_bytes() or (f.get("executable") and not is_executable(dst)):
                drift.append({"path": f["target"], "status": "outdated"})
        if aid == "cursor_model_policy":
            ch_path = root / ".cursor" / "hooks.json"
            merged, err = merge_cursor_hooks_json(
                ch_path,
                include_model_policy=True,
                include_sensitive_guard=(sensitive_state["mode"] in ("policy", "legacy")),
                scope="project",
                catalog=catalog,
            )
            if err:
                drift.append({"path": ".cursor/hooks.json", "status": f"error: {err}"})
            elif merged is not None and (not ch_path.is_file() or ch_path.read_bytes() != merged):
                drift.append({"path": ".cursor/hooks.json", "status": "outdated"})

    for tool in installed_sp:
        for src, rel_dst in list_superpowers_files(catalog["superpowers_bundles"][tool]):
            dst = root / rel_dst
            if not dst.is_file():
                drift.append({"path": rel_dst, "status": "missing"})
            elif dst.read_bytes() != src.read_bytes():
                drift.append({"path": rel_dst, "status": "outdated"})

    want_codex_check = ("codex" in installed_adapters) or (sensitive_state["mode"] == "policy")
    if want_codex_check:
        codex_pol = sensitive_state["policy"] if sensitive_state["mode"] == "policy" else None
        codex_dev = (
            (expected_conv_md or assemble_conventions_markdown(["core"], catalog, custom_sections))
            if "codex" in installed_adapters
            else None
        )
        codex_toml_p = root / ".codex" / "config.toml"
        existing_ct = codex_toml_p.read_text(encoding="utf-8") if codex_toml_p.is_file() else None
        exp_ct, ct_err = merge_codex_config_toml(existing_ct, codex_pol, developer_instructions=codex_dev)
        if ct_err:
            drift.append({"path": ".codex/config.toml", "status": f"error: {ct_err}"})
        elif not codex_toml_p.is_file():
            drift.append({"path": ".codex/config.toml", "status": "missing"})
        elif exp_ct is not None and codex_toml_p.read_bytes() != exp_ct:
            drift.append({"path": ".codex/config.toml", "status": "outdated"})

    if sensitive_state["mode"] == "policy":
        pol = sensitive_state["policy"]
        guard_dst = root / ".agents" / "hooks" / "sensitive-guard.py"
        if not guard_dst.is_file():
            drift.append({"path": ".agents/hooks/sensitive-guard.py", "status": "missing"})
        elif guard_dst.read_bytes() != GUARD_ASSET_PATH.read_bytes() or not is_executable(guard_dst):
            drift.append({"path": ".agents/hooks/sensitive-guard.py", "status": "outdated"})

        # Check Layer 1 & Layer 2 config drift read-only
        layer_checks = [
            (".claude/settings.json", root / ".claude" / "settings.json", merge_claude_settings(root / ".claude" / "settings.json", pol, "project")),
            (".codex/hooks.json", root / ".codex" / "hooks.json", merge_codex_hooks(root / ".codex" / "hooks.json", "project")),
            (".cursor/cli.json", root / ".cursor" / "cli.json", merge_cursor_cli_json(root / ".cursor" / "cli.json", pol)),
            (".agents/hooks.json", root / ".agents" / "hooks.json", merge_antigravity_hooks(root / ".agents" / "hooks.json", "project")),
        ]
        if "cursor_model_policy" not in installed_adapters:
            layer_checks.append(
                (".cursor/hooks.json", root / ".cursor" / "hooks.json", merge_cursor_hooks_json(root / ".cursor" / "hooks.json", False, True, "project", catalog))
            )
        for disp, dst_p, (exp_bytes, err) in layer_checks:
            if err:
                drift.append({"path": disp, "status": f"error: {err}"})
            elif not dst_p.is_file():
                drift.append({"path": disp, "status": "missing"})
            elif exp_bytes is not None and dst_p.read_bytes() != exp_bytes:
                drift.append({"path": disp, "status": "outdated"})
        ci_p = root / ".cursorignore"
        ci_txt = ci_p.read_text(encoding="utf-8") if ci_p.is_file() else None
        _, ci_added = merge_ignore_file(ci_txt, ignore_entries_from_policy(pol))
        if not ci_p.is_file() or ci_added:
            drift.append({"path": ".cursorignore", "status": "missing" if not ci_p.is_file() else "outdated"})
    elif sensitive_state["mode"] == "legacy":
        drift.append({"path": ".agents/sensitive-access.json", "status": "legacy_migration_needed"})

    gi_raw_text = (root / ".gitignore").read_text(encoding="utf-8", errors="replace") if (root / ".gitignore").is_file() else ""
    if ("antigravity" in installed_adapters or legacy_root_docs["has_root_gemini"]) and has_whole_agent_dir_gitignore(gi_raw_text):
        drift.append({"path": ".gitignore", "status": "legacy_agent_dir_ignored"})

    # Check skills-lock sync gaps
    skills_lock_missing: List[str] = []
    if lock_data is not None:
        gi_lines = gi_raw_text.splitlines()
        for td in tool_dirs:
            entry = f"/{td}/skills/"
            if not _ignore_entry_present(gi_lines, entry) and not _ignore_entry_present(gi_lines, f"/{td}/"):
                skills_lock_missing.append(f".gitignore missing `{entry}`")
        if not isolated_ws and (
            _ignore_entry_present(gi_lines, "/.agents/skills/") or _ignore_entry_present(gi_lines, "/.agents/")
        ):
            wti_path = root / ".worktreeinclude"
            wti_text = wti_path.read_text(encoding="utf-8", errors="replace") if wti_path.is_file() else None
            _, wti_changed = merge_worktreeinclude(wti_text)
            if wti_changed:
                skills_lock_missing.append(".worktreeinclude missing `/.agents/skills/` block")
            if ".cursor" in tool_dirs:
                _, cw_changed, cw_err = merge_cursor_worktrees_json(root / ".cursor" / "worktrees.json")
                if cw_changed or cw_err:
                    skills_lock_missing.append(".cursor/worktrees.json missing or outdated skills copy command")

    # Build actionable suggestions for interactive `update`
    suggestions: List[Dict[str, Any]] = []
    if legacy_root_docs["needs_migration"]:
        lfiles = legacy_root_docs["files"]
        if lfiles == [LEGACY_SKILLSW_REL]:
            if legacy_root_docs["legacy_skillsw_managed"]:
                legacy_summary = "Remove legacy root `skillsw` wrapper script."
            else:
                legacy_summary = (
                    "Inspect unrecognized root `skillsw` file "
                    "(remove manually or pass `skillsw` in `remove_paths` if obsolete)."
                )
        elif LEGACY_SKILLSW_REL in lfiles:
            legacy_summary = (
                f"Migrate legacy files ({', '.join(lfiles)}) "
                "to per-agent rules, a single root `AGENTS.md`, and remove legacy `skillsw`."
            )
        else:
            legacy_summary = (
                f"Migrate legacy rule files ({', '.join(lfiles)}) "
                "to per-agent rules and a single root `AGENTS.md`."
            )
        suggestions.append(
            {
                "kind": "migrate_legacy_root_docs",
                "files": lfiles,
                "summary": legacy_summary,
            }
        )
    if drift:
        suggestions.append(
            {
                "kind": "refresh_outdated",
                "summary": f"{len(drift)} installed item(s) differ from current assets and can be refreshed.",
                "items": drift,
            }
        )
    for cid, reasons in conv_hints.items():
        if cid not in installed_convs:
            suggestions.append(
                {
                    "kind": "add_convention",
                    "id": cid,
                    "summary": f"Add `{cid}` convention ({'; '.join(reasons)}).",
                }
            )
    if "superpowers" in installed_convs:
        for tool in ("claude", "codex", "cursor"):
            if f".{tool}" in tool_dirs and tool not in installed_sp:
                suggestions.append(
                    {
                        "kind": "add_superpowers_bundle",
                        "tool": tool,
                        "summary": f"Install Superpowers subagents for `{tool}` (`.{tool}/` exists).",
                    }
                )
    proto_qw = quick_worktrees.get("prototype") or {}
    if "prototype" in installed_convs and proto_qw.get("worktree_exists") and (
        not proto_qw.get("initialized") or proto_qw.get("legacy_files")
    ):
        suggestions.append(
            {
                "kind": "init_quick_prototype",
                "worktree": proto_qw.get("worktree"),
                "legacy_files": proto_qw.get("legacy_files", []),
                "summary": "Run `setup-rules prototype` to initialize/migrate `proto` worktree conventions and clean legacy files.",
            }
        )
    if sensitive_state["mode"] == "legacy":
        suggestions.append(
            {
                "kind": "migrate_sensitive",
                "summary": f"Upgrade legacy sensitive denies ({', '.join(sensitive_state['legacy_sources'])}) to `.agents/sensitive-access.json` + Layer 2 hooks.",
            }
        )
    if sensitive_state["mode"] in ("policy", "legacy") and global_shim["status"] != "up_to_date":
        suggestions.append(
            {
                "kind": "global_shim",
                "summary": f"Install/refresh user-global `~/` hook shim (currently `{global_shim['status']}`).",
            }
        )
    if sensitive_state["mode"] == "policy" and "devops" in installed_convs:
        pol = sensitive_state["policy"]
        missing_dev = []
        for d in catalog["sensitive_defaults"]["devops_dirs"]:
            if d not in pol["dirs"]:
                missing_dev.append(f"dir `{d}`")
        for b in catalog["sensitive_defaults"]["devops_branches"]:
            if b not in pol["branches"]:
                missing_dev.append(f"branch `{b}`")
        if missing_dev:
            suggestions.append(
                {
                    "kind": "sensitive_devops_targets",
                    "summary": f"DevOps is installed; consider adding {', '.join(missing_dev)} to sensitive-access policy.",
                }
            )
    if skills_lock_missing:
        suggestions.append(
            {
                "kind": "git_skills_sync",
                "summary": "Sync Git/worktree skills-lock rules: " + "; ".join(skills_lock_missing),
            }
        )

    return {
        "project_root": str(root),
        "is_git_repo": is_git,
        "initialized": rules_state["initialized"],
        "has_agents_md": rules_state["has_agents_md"],
        "legacy_root_docs": legacy_root_docs,
        "has_skills_lock": lock_data is not None,
        "proto_worktree_exists": proto_wt_exists,
        "isolated_skills_workspace": isolated_ws,
        "quick_worktrees": quick_worktrees,
        "tool_dirs": tool_dirs,
        "worktrees": worktrees,
        "catalog": {
            "conventions": [
                {
                    "id": c["id"],
                    "name": c["name"],
                    "group": c["group"],
                    "required": c["required"],
                    "summary": c["summary"],
                }
                for c in catalog["conventions"]
            ],
            "adapters": {
                k: {
                    "label": v["label"],
                    "group": v.get("group", "extra"),
                    "parent_adapter": v.get("parent_adapter"),
                }
                for k, v in catalog["adapters"].items()
            },
            "superpowers_bundles": list(catalog["superpowers_bundles"].keys()),
            "quick_presets": list((catalog.get("quick_presets") or {}).keys()),
            "sensitive_defaults": catalog["sensitive_defaults"],
        },
        "installed": {
            "conventions": installed_convs,
            "custom_h2_sections": [h for h, _ in custom_sections],
            "adapters": installed_adapters,
            "superpowers_bundles": installed_sp,
            "sensitive": sensitive_state,
            "global_shim": global_shim,
        },
        "drift": drift,
        "hints": {
            "conventions": conv_hints,
            "skills_lock_missing": skills_lock_missing,
        },
        "suggestions": suggestions,
    }


# ---------------------------------------------------------------------------
# PLAN & APPLY engine
# ---------------------------------------------------------------------------


def build_plan(
    root: Path,
    is_git: bool,
    home: Path,
    catalog: Dict[str, Any],
    cfg: Dict[str, Any],
    tolerant: bool = False,
) -> Dict[str, Any]:
    """Compute exact file operations, conflicts, git ops, and warnings without mutating disk."""
    errors: List[str] = []
    skipped_errors: List[Dict[str, str]] = []
    warnings: List[str] = []

    def record_error(target: str, msg: str) -> None:
        if tolerant:
            skipped_errors.append({"path": target, "error": msg})
        else:
            errors.append(f"{target}: {msg}")

    valid_conv_ids = {c["id"] for c in catalog["conventions"]}
    req_convs = list(cfg.get("conventions", ["core"]))
    for cid in req_convs:
        if cid not in valid_conv_ids:
            errors.append(f"Unknown convention id: `{cid}`")
    conventions = [c["id"] for c in catalog["conventions"] if c["id"] in (set(req_convs) | {"core"})]

    valid_adapters = set(catalog["adapters"].keys())
    base_agents = base_agent_adapter_ids(catalog)
    adapters = dedup_preserve(list(cfg.get("adapters", [])))
    for aid in adapters:
        if aid not in valid_adapters:
            errors.append(f"Unknown adapter id: `{aid}`")
    if not any(aid in base_agents for aid in adapters):
        errors.append(
            f"Select at least one base agent adapter ({', '.join(f'`{a}`' for a in base_agents)}) so conventions have a target."
        )

    sp_bundles = dedup_preserve(list(cfg.get("superpowers_bundles", [])))
    if sp_bundles and "superpowers" not in conventions:
        errors.append("`superpowers_bundles` requires `superpowers` convention to be selected.")
    for tool in sp_bundles:
        if tool not in catalog["superpowers_bundles"]:
            errors.append(f"Unknown superpowers bundle tool: `{tool}`")

    preserve_custom = bool(cfg.get("preserve_custom_sections", False))
    ensure_root_docs = bool(cfg.get("ensure_root_docs", True))
    migrate_legacy_root = bool(cfg.get("migrate_legacy_root", True))

    raw_remove_paths = dedup_preserve(list(cfg.get("remove_paths") or []))
    validated_remove_paths: List[Tuple[str, Path]] = []
    explicit_remove_set: Set[str] = set()
    for rel_rm in raw_remove_paths:
        try:
            clean_rm = normalize_rel_path(rel_rm, "files")
        except ValueError as exc:
            errors.append(f"Invalid remove_paths entry `{rel_rm}`: {exc}")
            continue
        dst_rm = (root / clean_rm).resolve()
        try:
            dst_rm.relative_to(root.resolve())
        except ValueError:
            errors.append(f"remove_paths escapes project root: `{rel_rm}`")
            continue
        validated_remove_paths.append((clean_rm, dst_rm))
        explicit_remove_set.add(clean_rm)

    # Parse sensitive configuration
    sens_cfg = cfg.get("sensitive") or {}
    sens_enabled = bool(sens_cfg.get("enabled", False))
    global_shim_enabled = bool(sens_cfg.get("global_shim", False)) if sens_enabled else False
    policy: Optional[Dict[str, Any]] = None
    worktree_branch_offers: List[Dict[str, str]] = []

    if sens_enabled:
        s_defaults = catalog["sensitive_defaults"]
        raw_filenames = sens_cfg.get("filenames")
        if raw_filenames is None:
            raw_filenames = list(s_defaults["filenames"])
        raw_files = list(sens_cfg.get("files") or [])
        raw_dirs = sens_cfg.get("dirs")
        if raw_dirs is None:
            raw_dirs = list(s_defaults["devops_dirs"]) if "devops" in conventions else []
        raw_branches = sens_cfg.get("branches")
        if raw_branches is None:
            raw_branches = list(s_defaults["devops_branches"]) if "devops" in conventions else []
        try:
            policy = normalize_policy(
                {
                    "filenames": raw_filenames,
                    "files": raw_files,
                    "dirs": raw_dirs,
                    "branches": raw_branches,
                }
            )
        except ValueError as exc:
            errors.append(str(exc))

    # Worktree branch offers & Git exposure warnings
    worktrees = list_worktrees(root, is_git)
    if policy is not None:
        wt_by_rel = {w["rel_path"]: w["branch"] for w in worktrees if w.get("rel_path")}
        for d in policy["dirs"]:
            br = wt_by_rel.get(d)
            if br and br not in policy["branches"]:
                worktree_branch_offers.append({"dir": d, "branch": br})
        warnings.extend(check_protected_git_exposure(root, is_git, policy))

    # File operation registry: (scope, rel_or_abs_key) -> dict
    # Each op: {path, abs_path, scope, action, content, executable, detail}
    ops: List[Dict[str, Any]] = []
    conflicts: List[str] = []

    def plan_static_copy(rel_target: str, src_path: Path, executable: bool = False, always_replace: bool = False) -> None:
        dst = root / rel_target
        data = src_path.read_bytes()
        if not dst.exists():
            ops.append(
                {
                    "path": rel_target,
                    "abs_path": str(dst),
                    "scope": "project",
                    "action": "create",
                    "content": data,
                    "executable": executable,
                    "detail": f"copy from {src_path.relative_to(SKILL_DIR).as_posix()}",
                }
            )
        elif dst.read_bytes() == data and (not executable or is_executable(dst)):
            ops.append(
                {
                    "path": rel_target,
                    "abs_path": str(dst),
                    "scope": "project",
                    "action": "unchanged",
                    "content": None,
                    "executable": executable,
                    "detail": "identical to asset",
                }
            )
        else:
            action = "update" if always_replace else "conflict"
            if action == "conflict":
                conflicts.append(rel_target)
            ops.append(
                {
                    "path": rel_target,
                    "abs_path": str(dst),
                    "scope": "project",
                    "action": action,
                    "content": data,
                    "executable": executable,
                    "detail": "differs from current asset",
                }
            )

    def plan_merged_write(display_path: str, dst: Path, scope: str, new_bytes: bytes, detail: str) -> None:
        if not dst.exists():
            ops.append(
                {
                    "path": display_path,
                    "abs_path": str(dst),
                    "scope": scope,
                    "action": "create",
                    "content": new_bytes,
                    "executable": False,
                    "detail": detail,
                }
            )
        elif dst.read_bytes() == new_bytes:
            ops.append(
                {
                    "path": display_path,
                    "abs_path": str(dst),
                    "scope": scope,
                    "action": "unchanged",
                    "content": None,
                    "executable": False,
                    "detail": "already up to date",
                }
            )
        else:
            ops.append(
                {
                    "path": display_path,
                    "abs_path": str(dst),
                    "scope": scope,
                    "action": "merge",
                    "content": new_bytes,
                    "executable": False,
                    "detail": detail,
                }
            )

    planned_delete_paths: Set[str] = set()

    def plan_delete(rel_target: str, dst: Path, detail: str, is_conflict: bool = False) -> None:
        if rel_target in planned_delete_paths:
            return
        planned_delete_paths.add(rel_target)
        if is_conflict:
            conflicts.append(rel_target)
        ops.append(
            {
                "path": rel_target,
                "abs_path": str(dst),
                "scope": "project",
                "action": "delete",
                "content": None,
                "executable": False,
                "detail": detail,
            }
        )

    # 1. Per-agent convention rules (claude, cursor, antigravity; codex handled in single-pass .codex/config.toml)
    existing_rules_state = inspect_project_rules_state(root, catalog)
    kept_custom: List[Tuple[str, str]] = (
        list(existing_rules_state["custom_sections"]) if preserve_custom else []
    )
    conv_md = assemble_conventions_markdown(conventions, catalog, kept_custom)

    for aid in adapters:
        acfg = catalog["adapters"].get(aid) or {}
        if acfg.get("group") != "agent" or acfg.get("conventions_format") == "codex_toml":
            continue
        rel_target = acfg["conventions_target"]
        c_dst = root / rel_target
        c_bytes = render_agent_conventions(aid, conventions, catalog, kept_custom)
        if not c_dst.exists():
            ops.append(
                {
                    "path": rel_target,
                    "abs_path": str(c_dst),
                    "scope": "project",
                    "action": "create",
                    "content": c_bytes,
                    "executable": False,
                    "detail": f"assemble {', '.join(conventions)} for {aid}",
                }
            )
        elif c_dst.read_bytes() == c_bytes:
            ops.append(
                {
                    "path": rel_target,
                    "abs_path": str(c_dst),
                    "scope": "project",
                    "action": "unchanged",
                    "content": None,
                    "executable": False,
                    "detail": "identical to assembled conventions",
                }
            )
        else:
            existing_txt = c_dst.read_text(encoding="utf-8", errors="replace")
            if is_managed_conventions_text(existing_txt, catalog):
                ops.append(
                    {
                        "path": rel_target,
                        "abs_path": str(c_dst),
                        "scope": "project",
                        "action": "update",
                        "content": c_bytes,
                        "executable": False,
                        "detail": f"rebuild {', '.join(conventions)} for {aid}",
                    }
                )
            elif tolerant:
                record_error(rel_target, f"Existing `{rel_target}` has unmanaged content; skipped overwriting.")
            else:
                conflicts.append(rel_target)
                ops.append(
                    {
                        "path": rel_target,
                        "abs_path": str(c_dst),
                        "scope": "project",
                        "action": "conflict",
                        "content": c_bytes,
                        "executable": False,
                        "detail": "differs from unmanaged existing file",
                    }
                )

    # 2. Extra adapters & subagents
    for aid in adapters:
        acfg = catalog["adapters"].get(aid) or {}
        for f in acfg.get("files", []):
            plan_static_copy(f["target"], SKILL_DIR / f["source"], executable=bool(f.get("executable", False)))

    for tool in sp_bundles:
        for src, rel_dst in list_superpowers_files(catalog["superpowers_bundles"][tool]):
            plan_static_copy(rel_dst, src, executable=False)

    # 3. Single-pass .cursor/hooks.json (cursor_model_policy + sensitive_guard)
    has_cursor_model = "cursor_model_policy" in adapters
    if has_cursor_model or (sens_enabled and policy is not None):
        ch_path = root / ".cursor" / "hooks.json"
        ch_bytes, ch_err = merge_cursor_hooks_json(
            ch_path,
            include_model_policy=has_cursor_model,
            include_sensitive_guard=bool(sens_enabled and policy is not None),
            scope="project",
            catalog=catalog,
        )
        if ch_err:
            record_error(".cursor/hooks.json", ch_err)
        elif ch_bytes is not None:
            parts = []
            if has_cursor_model:
                parts.append("subagentStart")
            if sens_enabled:
                parts.append("sensitive-guard")
            plan_merged_write(".cursor/hooks.json", ch_path, "project", ch_bytes, f"merge {' + '.join(parts)}")

    # 4. Single-pass .codex/config.toml (codex conventions + Layer 1 sensitive denies)
    want_codex_convs = "codex" in adapters
    had_managed_codex_convs = "codex" in existing_rules_state["installed_base_agents"]
    codex_toml_path = root / ".codex" / "config.toml"
    existing_toml = codex_toml_path.read_text(encoding="utf-8") if codex_toml_path.is_file() else None
    has_unmanaged_codex_dev = False
    if want_codex_convs and existing_toml is not None:
        parsed_ct, ct_parse_err = parse_toml(existing_toml)
        if not ct_parse_err and isinstance(parsed_ct, dict) and "developer_instructions" in parsed_ct:
            raw_di = parsed_ct.get("developer_instructions")
            if not (isinstance(raw_di, str) and is_managed_conventions_text(raw_di, catalog)):
                has_unmanaged_codex_dev = True

    if want_codex_convs or (sens_enabled and policy is not None) or had_managed_codex_convs:
        effective_dev_inst: Optional[str] = conv_md if want_codex_convs else None
        if has_unmanaged_codex_dev and tolerant:
            record_error(
                ".codex/config.toml",
                "Existing `.codex/config.toml` has unmanaged `developer_instructions`; skipped overwriting `developer_instructions`.",
            )
            effective_dev_inst = None

        if effective_dev_inst is not None or (sens_enabled and policy is not None) or (not want_codex_convs and had_managed_codex_convs):
            codex_bytes, codex_err = merge_codex_config_toml(
                existing_toml,
                policy if (sens_enabled and policy is not None) else None,
                developer_instructions=effective_dev_inst,
                remove_managed_dev_instructions=(not want_codex_convs and had_managed_codex_convs),
            )
            if codex_err:
                record_error(".codex/config.toml", codex_err)
            elif codex_bytes == b"":
                if codex_toml_path.is_file():
                    plan_delete(".codex/config.toml", codex_toml_path, "remove empty .codex/config.toml after deselecting codex")
            elif codex_bytes is not None:
                c_parts = []
                if effective_dev_inst is not None:
                    c_parts.append("developer_instructions")
                elif not want_codex_convs and had_managed_codex_convs:
                    c_parts.append("strip developer_instructions")
                if sens_enabled and policy is not None:
                    c_parts.append("Codex Layer 1 denies")
                c_detail = f"merge {' + '.join(c_parts)}"
                if has_unmanaged_codex_dev and not tolerant:
                    conflicts.append(".codex/config.toml")
                    ops.append(
                        {
                            "path": ".codex/config.toml",
                            "abs_path": str(codex_toml_path),
                            "scope": "project",
                            "action": "conflict",
                            "content": codex_bytes,
                            "executable": False,
                            "detail": f"{c_detail} (overwrites unmanaged developer_instructions)",
                        }
                    )
                else:
                    plan_merged_write(".codex/config.toml", codex_toml_path, "project", codex_bytes, c_detail)

    # 5. Sensitive-access policy, remaining Layer 1 & Layer 2 (project + optional global shim)
    gitignore_entries: List[str] = []
    if sens_enabled and policy is not None:
        # Policy manifest
        pol_path = root / ".agents" / "sensitive-access.json"
        plan_merged_write(
            ".agents/sensitive-access.json",
            pol_path,
            "project",
            format_json(policy),
            "write sensitive-access policy manifest",
        )
        # Project guard script
        plan_static_copy(".agents/hooks/sensitive-guard.py", GUARD_ASSET_PATH, executable=True)

        # Claude settings.json (Layer 1 + Layer 2 in single pass)
        cl_settings = root / ".claude" / "settings.json"
        cs_bytes, cs_err = merge_claude_settings(cl_settings, policy, "project")
        if cs_err:
            record_error(".claude/settings.json", cs_err)
        elif cs_bytes is not None:
            plan_merged_write(".claude/settings.json", cl_settings, "project", cs_bytes, "merge Claude Layer 1 denies + Layer 2 hook")

        # Cursor .cursorignore & .cursor/cli.json (Layer 1)
        ci_path = root / ".cursorignore"
        ci_existing = ci_path.read_text(encoding="utf-8") if ci_path.is_file() else None
        ci_bytes, _ = merge_ignore_file(ci_existing, ignore_entries_from_policy(policy))
        plan_merged_write(".cursorignore", ci_path, "project", ci_bytes, "merge Cursor Layer 1 ignores")

        ccli_path = root / ".cursor" / "cli.json"
        ccli_bytes, ccli_err = merge_cursor_cli_json(ccli_path, policy)
        if ccli_err:
            record_error(".cursor/cli.json", ccli_err)
        elif ccli_bytes is not None:
            plan_merged_write(".cursor/cli.json", ccli_path, "project", ccli_bytes, "merge Cursor CLI Layer 1 denies")

        # Codex hooks.json (Layer 2)
        ch_codex = root / ".codex" / "hooks.json"
        cc_bytes, cc_err = merge_codex_hooks(ch_codex, "project")
        if cc_err:
            record_error(".codex/hooks.json", cc_err)
        elif cc_bytes is not None:
            plan_merged_write(".codex/hooks.json", ch_codex, "project", cc_bytes, "merge Codex Layer 2 hook")

        # Antigravity .agents/hooks.json (Layer 2)
        ag_hooks = root / ".agents" / "hooks.json"
        ag_bytes, ag_err = merge_antigravity_hooks(ag_hooks, "project")
        if ag_err:
            record_error(".agents/hooks.json", ag_err)
        elif ag_bytes is not None:
            plan_merged_write(".agents/hooks.json", ag_hooks, "project", ag_bytes, "merge Antigravity Layer 2 hook")

        # Antigravity Layer 1 entries queued for single-pass .gitignore merge
        gitignore_entries.extend(ignore_entries_from_policy(policy))

        # User-global shim
        if global_shim_enabled:
            g_guard = home / ".agents" / "hooks" / "sensitive-guard.py"
            g_asset = GUARD_ASSET_PATH.read_bytes()
            if not g_guard.exists():
                ops.append(
                    {
                        "path": "~/.agents/hooks/sensitive-guard.py",
                        "abs_path": str(g_guard),
                        "scope": "global",
                        "action": "create",
                        "content": g_asset,
                        "executable": True,
                        "detail": "install user-global sensitive-guard shim",
                    }
                )
            elif g_guard.read_bytes() == g_asset and is_executable(g_guard):
                ops.append(
                    {
                        "path": "~/.agents/hooks/sensitive-guard.py",
                        "abs_path": str(g_guard),
                        "scope": "global",
                        "action": "unchanged",
                        "content": None,
                        "executable": True,
                        "detail": "identical to asset",
                    }
                )
            else:
                ops.append(
                    {
                        "path": "~/.agents/hooks/sensitive-guard.py",
                        "abs_path": str(g_guard),
                        "scope": "global",
                        "action": "update",
                        "content": g_asset,
                        "executable": True,
                        "detail": "refresh user-global sensitive-guard shim",
                    }
                )

            global_merges = [
                ("~/.claude/settings.json", home / ".claude" / "settings.json", merge_claude_settings(home / ".claude" / "settings.json", None, "global")),
                ("~/.codex/hooks.json", home / ".codex" / "hooks.json", merge_codex_hooks(home / ".codex" / "hooks.json", "global")),
                ("~/.cursor/hooks.json", home / ".cursor" / "hooks.json", merge_cursor_hooks_json(home / ".cursor" / "hooks.json", False, True, "global")),
                ("~/.gemini/config/hooks.json", home / ".gemini" / "config" / "hooks.json", merge_antigravity_hooks(home / ".gemini" / "config" / "hooks.json", "global")),
            ]
            for disp, dst_p, (m_bytes, m_err) in global_merges:
                if m_err:
                    record_error(disp, m_err)
                elif m_bytes is not None:
                    plan_merged_write(disp, dst_p, "global", m_bytes, "merge global --scope global hook shim")

    # 5. Git tracking & skills-lock sync
    isolate_skills = bool(cfg.get("isolate_worktree_skills", False)) or is_isolated_skills_workspace(
        root, is_git, conventions, catalog
    )
    gt_cfg = cfg.get("git_tracking") or {"mode": "default"}
    gt_mode = gt_cfg.get("mode", "default")
    planned_project_dirs: Set[str] = {d for d in TOOL_DIRS if (root / d).is_dir()}
    for op in ops:
        if op["scope"] == "project":
            top = op["path"].split("/", 1)[0]
            if top in TOOL_DIRS:
                planned_project_dirs.add(top)
    applicable_dirs = [d for d in TOOL_DIRS if d in planned_project_dirs]

    git_plan: Dict[str, Any] = {
        "mode": gt_mode,
        "applicable_dirs": applicable_dirs,
        "ignore_additions": [],
        "untrack_paths": [],
        "dirty_untrack_warnings": [],
        "track_skills_lock": False,
        "skills_ignored": False,
        "isolate_worktree_skills": isolate_skills,
    }

    declined_dirs: List[str] = []
    if gt_mode == "default":
        skill_dirs = list(applicable_dirs)
        if isolate_skills:
            for must_d in (".agents", ".claude"):
                if must_d not in skill_dirs:
                    skill_dirs.append(must_d)
        for d in skill_dirs:
            gitignore_entries.append(f"/{d}/skills/")
            declined_dirs.append(f"{d}/skills")
        if not isolate_skills and ("prototype" in conventions or "devops" in conventions):
            gitignore_entries.append("/.worktrees/")
    elif gt_mode == "custom":
        per_dir = gt_cfg.get("per_dir") or {}
        custom_dirs = list(applicable_dirs)
        if isolate_skills:
            for must_d in (".agents", ".claude"):
                if must_d not in custom_dirs:
                    custom_dirs.append(must_d)
        for d in custom_dirs:
            choice = per_dir.get(d, "ignore_skills")
            if choice == "ignore_skills":
                gitignore_entries.append(f"/{d}/skills/")
                declined_dirs.append(f"{d}/skills")
            elif choice == "ignore_all":
                gitignore_entries.append(f"/{d}/")
                declined_dirs.append(d)
            elif choice == "track_all":
                pass
            else:
                errors.append(f"Invalid git_tracking choice `{choice}` for `{d}`")
        ignore_wt = gt_cfg.get("ignore_worktrees")
        if ignore_wt is True or (ignore_wt is None and not isolate_skills and ("prototype" in conventions or "devops" in conventions)):
            gitignore_entries.append("/.worktrees/")
    elif gt_mode != "skip":
        errors.append(f"Unknown git_tracking mode: `{gt_mode}`")

    # Single-pass .gitignore merge (including narrowing legacy whole-dir `.agent/` when `.agent/rules/` is managed)
    gi_path = root / ".gitignore"
    gi_existing = gi_path.read_text(encoding="utf-8") if gi_path.is_file() else None
    gi_working = gi_existing
    gi_narrowed = False
    if "antigravity" in adapters and has_whole_agent_dir_gitignore(gi_working):
        if gt_mode == "default" or gt_mode == "skip":
            gi_working, gi_narrowed = narrow_whole_agent_dir_gitignore(gi_working, "/.agent/skills/")
        elif gt_mode == "custom":
            ag_choice = (gt_cfg.get("per_dir") or {}).get(".agent", "ignore_skills")
            if ag_choice == "ignore_skills":
                gi_working, gi_narrowed = narrow_whole_agent_dir_gitignore(gi_working, "/.agent/skills/")
            elif ag_choice == "track_all":
                gi_working, gi_narrowed = narrow_whole_agent_dir_gitignore(gi_working, None)

    if gitignore_entries or gi_narrowed:
        gi_bytes, gi_added = merge_ignore_file(gi_working, gitignore_entries)
        git_plan["ignore_additions"] = gi_added
        gi_detail = "narrow legacy .agent/ ignore + merge ignore entries" if (gi_narrowed and gitignore_entries) else (
            "narrow legacy .agent/ ignore to /.agent/skills/" if gi_narrowed else "merge ignore entries"
        )
        plan_merged_write(".gitignore", gi_path, "project", gi_bytes, gi_detail)
        gi_final_lines = gi_bytes.decode("utf-8").splitlines()
    else:
        gi_final_lines = (gi_existing or "").splitlines()

    # Check tracked files under declined dirs & unmanaged active changes
    if is_git and declined_dirs:
        for rel_d in declined_dirs:
            rc, ls_out, _ = run_git(root, ["ls-files", "--", rel_d])
            if rc == 0 and ls_out.strip():
                git_plan["untrack_paths"].append(rel_d)
                rc_s, st_out, _ = run_git(root, ["status", "--porcelain", "--", rel_d])
                if rc_s == 0 and st_out.strip():
                    git_plan["dirty_untrack_warnings"].append(
                        f"Declined directory `{rel_d}` has uncommitted tracked edits; inspect before untracking."
                    )

    # Skills-lock integration when skills-lock.json exists and skills end up ignored
    skills_ignored = _ignore_entry_present(gi_final_lines, "/.agents/skills/") or _ignore_entry_present(
        gi_final_lines, "/.agents/"
    )
    git_plan["skills_ignored"] = skills_ignored
    if gt_mode != "skip" and (root / "skills-lock.json").is_file() and skills_ignored:
        if is_git:
            rc_sl, sl_out, _ = run_git(root, ["ls-files", "--", "skills-lock.json"])
            if rc_sl == 0 and not sl_out.strip():
                git_plan["track_skills_lock"] = True
        if not isolate_skills:
            wti_path = root / ".worktreeinclude"
            wti_existing = wti_path.read_text(encoding="utf-8") if wti_path.is_file() else None
            wti_bytes, _ = merge_worktreeinclude(wti_existing)
            plan_merged_write(".worktreeinclude", wti_path, "project", wti_bytes, "sync /.agents/skills/ worktreeinclude block")

            if ".cursor" in applicable_dirs:
                cw_path = root / ".cursor" / "worktrees.json"
                cw_bytes, _, cw_err = merge_cursor_worktrees_json(cw_path)
                if cw_err:
                    record_error(".cursor/worktrees.json", cw_err)
                elif cw_bytes is not None:
                    plan_merged_write(
                        ".cursor/worktrees.json",
                        cw_path,
                        "project",
                        cw_bytes,
                        "sync setup-worktree-unix skills copy command",
                    )

    # 7. Ensure single root AGENTS.md (`# Project Conventions` + rules-first directive) & migrate legacy root files
    agents_p = root / "AGENTS.md"
    claude_md_p = root / "CLAUDE.md"
    claude_local_p = root / "CLAUDE.local.md"
    root_gemini_p = root / "GEMINI.md"

    legacy_info = existing_rules_state["legacy_root_docs"]
    agents_is_stub = legacy_info["agents_md_is_stub"]

    if migrate_legacy_root and claude_md_p.is_file() and (
        legacy_info["has_claude_local"]
        or legacy_info["has_root_gemini"]
        or agents_is_stub
        or existing_rules_state["initialized"]
    ):
        claude_md_txt = claude_md_p.read_text(encoding="utf-8", errors="replace")
        migrated_agents_bytes = merge_agents_md_directive(claude_md_txt, adapters, catalog)
        if not agents_p.exists():
            ops.append(
                {
                    "path": "AGENTS.md",
                    "abs_path": str(agents_p),
                    "scope": "project",
                    "action": "create",
                    "content": migrated_agents_bytes,
                    "executable": False,
                    "detail": "migrate CLAUDE.md project conventions to AGENTS.md with agent rules directive",
                }
            )
            plan_delete("CLAUDE.md", claude_md_p, "migrated to AGENTS.md")
        elif agents_is_stub:
            if agents_p.read_bytes() != migrated_agents_bytes:
                ops.append(
                    {
                        "path": "AGENTS.md",
                        "abs_path": str(agents_p),
                        "scope": "project",
                        "action": "update",
                        "content": migrated_agents_bytes,
                        "executable": False,
                        "detail": "promote CLAUDE.md project conventions over legacy @CLAUDE* stub",
                    }
                )
            plan_delete("CLAUDE.md", claude_md_p, "migrated to AGENTS.md")
        else:
            agents_txt = agents_p.read_text(encoding="utf-8", errors="replace")
            agents_body = strip_agents_md_directive(agents_txt).strip()
            claude_body = strip_agents_md_directive(claude_md_txt).strip()
            if agents_body == claude_body or claude_body in ("", "# Project Conventions"):
                plan_delete("CLAUDE.md", claude_md_p, "redundant with AGENTS.md")
                if "AGENTS.md" not in explicit_remove_set:
                    plan_merged_write(
                        "AGENTS.md",
                        agents_p,
                        "project",
                        merge_agents_md_directive(agents_txt, adapters, catalog),
                        "sync active agent rules directive",
                    )
            elif "CLAUDE.md" in explicit_remove_set:
                if "AGENTS.md" not in explicit_remove_set:
                    plan_merged_write(
                        "AGENTS.md",
                        agents_p,
                        "project",
                        merge_agents_md_directive(agents_txt, adapters, catalog),
                        "sync active agent rules directive",
                    )
            else:
                record_error(
                    "AGENTS.md",
                    "Both `CLAUDE.md` and non-stub `AGENTS.md` exist with different contents; merge into `AGENTS.md` manually and pass `CLAUDE.md` in `remove_paths`.",
                )
    else:
        if migrate_legacy_root and agents_is_stub:
            ops.append(
                {
                    "path": "AGENTS.md",
                    "abs_path": str(agents_p),
                    "scope": "project",
                    "action": "update",
                    "content": merge_agents_md_directive(None, adapters, catalog),
                    "executable": False,
                    "detail": "replace legacy @CLAUDE* stub with # Project Conventions + agent rules directive",
                }
            )
        elif agents_p.exists() and not agents_is_stub:
            if "AGENTS.md" not in explicit_remove_set:
                agents_txt = agents_p.read_text(encoding="utf-8", errors="replace")
                plan_merged_write(
                    "AGENTS.md",
                    agents_p,
                    "project",
                    merge_agents_md_directive(agents_txt, adapters, catalog),
                    "sync active agent rules directive",
                )
        elif (ensure_root_docs or (migrate_legacy_root and legacy_info["has_claude_local"])) and not agents_p.exists():
            ops.append(
                {
                    "path": "AGENTS.md",
                    "abs_path": str(agents_p),
                    "scope": "project",
                    "action": "create",
                    "content": merge_agents_md_directive(None, adapters, catalog),
                    "executable": False,
                    "detail": "bootstrap project conventions doc with agent rules directive",
                }
            )

    if migrate_legacy_root and claude_local_p.is_file():
        plan_delete("CLAUDE.local.md", claude_local_p, "migrated to agent adapter rules")

    stock_ag_body = _stock_antigravity_conventions_body(catalog)

    if migrate_legacy_root and root_gemini_p.is_file() and "GEMINI.md" not in explicit_remove_set:
        gemini_txt = root_gemini_p.read_text(encoding="utf-8", errors="replace")
        if _strip_leading_frontmatter(gemini_txt).strip() == stock_ag_body:
            plan_delete("GEMINI.md", root_gemini_p, "migrated to .agent/rules/antigravity.md")
        elif "# Antigravity Conventions" in gemini_txt:
            plan_delete(
                "GEMINI.md",
                root_gemini_p,
                "migrated modified root GEMINI.md to .agent/rules/antigravity.md",
                is_conflict=(not tolerant),
            )
        else:
            record_error(
                "GEMINI.md",
                "Root `GEMINI.md` has custom content without `# Antigravity Conventions`; merge manually and pass `GEMINI.md` in `remove_paths`.",
            )

    agent_gemini_p = root / LEGACY_ANTIGRAVITY_GEMINI_REL
    if (
        migrate_legacy_root
        and agent_gemini_p.is_file()
        and LEGACY_ANTIGRAVITY_GEMINI_REL not in explicit_remove_set
    ):
        ag_txt = agent_gemini_p.read_text(encoding="utf-8", errors="replace")
        ag_managed = is_managed_conventions_text(ag_txt, catalog)
        ag_h1_block = _extract_h1_block(ag_txt, "# Antigravity Conventions")
        ag_only_stock = _strip_leading_frontmatter(ag_txt).strip() == stock_ag_body
        ag_targets = {
            catalog["adapters"]["antigravity"]["conventions_target"],
            *(f["target"] for f in catalog["adapters"]["antigravity"].get("files", [])),
        }
        ag_explicitly_removed = ("antigravity" not in adapters) and bool(ag_targets & explicit_remove_set)
        if not ag_managed and ag_h1_block is None:
            if "antigravity" in adapters:
                record_error(
                    LEGACY_ANTIGRAVITY_GEMINI_REL,
                    f"`{LEGACY_ANTIGRAVITY_GEMINI_REL}` has custom content without `# Agent Conventions` or `# Antigravity Conventions`; merge manually and pass `{LEGACY_ANTIGRAVITY_GEMINI_REL}` in `remove_paths`.",
                )
        else:
            _, ag_custom_secs = parse_conventions_text(ag_txt, catalog)
            ag_h1_is_stock = (ag_h1_block is None) or (ag_h1_block == stock_ag_body)
            custom_preserved = (not ag_custom_secs) or (
                preserve_custom and any(aid in base_agents for aid in adapters)
            )
            ag_rules_retained = (ag_h1_block is None) or ("antigravity" in adapters) or ag_explicitly_removed
            if (ag_managed or ag_only_stock) and ag_h1_is_stock and custom_preserved and ag_rules_retained:
                plan_delete(LEGACY_ANTIGRAVITY_GEMINI_REL, agent_gemini_p, "migrated to .agent/rules/")
            else:
                plan_delete(
                    LEGACY_ANTIGRAVITY_GEMINI_REL,
                    agent_gemini_p,
                    "migrated modified .agent/GEMINI.md to .agent/rules/",
                    is_conflict=(not tolerant),
                )

    skillsw_p = root / LEGACY_SKILLSW_REL
    if (
        migrate_legacy_root
        and skillsw_p.is_file()
        and not skillsw_p.is_symlink()
        and LEGACY_SKILLSW_REL not in explicit_remove_set
    ):
        skillsw_txt = skillsw_p.read_text(encoding="utf-8", errors="replace")
        if is_legacy_skillsw_script(skillsw_txt):
            plan_delete(LEGACY_SKILLSW_REL, skillsw_p, "remove legacy root skillsw wrapper")
        else:
            record_error(
                LEGACY_SKILLSW_REL,
                "Root `skillsw` does not match a known setup-rules or skills-wrapper script; remove manually or pass `skillsw` in `remove_paths`.",
            )

    # 8. Explicit removals (interactive `update` / `quick-*`, confirmed by user)
    for clean_rm, dst_rm in validated_remove_paths:
        if dst_rm.is_file():
            plan_delete(clean_rm, dst_rm, "remove unselected item")

    ext_settings: List[str] = []
    if sens_enabled:
        ext_settings.append("Antigravity desktop/IDE: enable project Strict Mode and project read denial")
        ext_settings.append("Codex: trust project so `.codex/config.toml` and `.codex/hooks.json` activate in new sessions")
    elif "codex" in adapters:
        ext_settings.append("Codex: trust project so `.codex/config.toml` (`developer_instructions`) activates in new sessions")

    return {
        "ok": len(errors) == 0,
        "project_root": str(root),
        "conventions": conventions,
        "kept_custom_h2_sections": [h for h, _ in kept_custom],
        "adapters": adapters,
        "superpowers_bundles": sp_bundles,
        "errors": errors,
        "skipped_errors": skipped_errors,
        "warnings": warnings,
        "worktree_branch_offers": worktree_branch_offers,
        "conflicts": conflicts,
        "ops": ops,
        "git": git_plan,
        "sensitive": {
            "enabled": sens_enabled,
            "policy": policy,
            "global_shim": global_shim_enabled,
            "external_settings": ext_settings,
        },
    }


def serialize_plan_public(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Strip raw bytes from plan ops for clean JSON output."""
    return {
        k: (
            [
                {
                    "path": op["path"],
                    "scope": op["scope"],
                    "action": op["action"],
                    "executable": op["executable"],
                    "detail": op["detail"],
                }
                for op in v
            ]
            if k == "ops"
            else v
        )
        for k, v in plan.items()
    }


# ---------------------------------------------------------------------------
# Built-in validation & smoke tests (original Step 16)
# ---------------------------------------------------------------------------


def validate_changes(
    root: Path,
    is_git: bool,
    written_ops: Sequence[Dict[str, Any]],
    policy: Optional[Dict[str, Any]],
    global_shim_enabled: bool,
    home: Path,
) -> Dict[str, Any]:
    json_checked: List[str] = []
    toml_checked: List[str] = []
    guard_checked: List[str] = []
    failures: List[str] = []

    for op in written_ops:
        if op["action"] == "delete":
            continue
        p = Path(op["abs_path"])
        if p.suffix == ".json":
            _, err = load_json_file(p)
            if err:
                failures.append(err)
            else:
                json_checked.append(op["path"])
        elif p.suffix == ".toml":
            _, err = parse_toml(p.read_text(encoding="utf-8"))
            if err:
                failures.append(f"Invalid TOML in {op['path']}: {err}")
            else:
                toml_checked.append(op["path"])

    guard_paths: List[Tuple[str, Path]] = []
    proj_guard = root / ".agents" / "hooks" / "sensitive-guard.py"
    if policy is not None and proj_guard.is_file():
        guard_paths.append((".agents/hooks/sensitive-guard.py", proj_guard))
    if global_shim_enabled:
        glob_guard = home / ".agents" / "hooks" / "sensitive-guard.py"
        if glob_guard.is_file():
            guard_paths.append(("~/.agents/hooks/sensitive-guard.py", glob_guard))

    # Compile in memory (equivalent to py_compile without creating __pycache__)
    for label, gp in guard_paths:
        try:
            src = gp.read_text(encoding="utf-8")
            compile(src, str(gp), "exec")
            guard_checked.append(label)
        except Exception as exc:
            failures.append(f"Syntax check failed for {label}: {exc}")

    # git check-ignore (metadata/pattern matching only; never reads protected files)
    ignore_results: Dict[str, Any] = {"tested": 0, "unmatched": []}
    if is_git and policy is not None:
        probes = list(policy["filenames"]) + list(policy["files"]) + [f"{d}/probe.txt" for d in policy["dirs"]]
        ignore_results["tested"] = len(probes)
        for probe in probes:
            rc, _, _ = run_git(root, ["check-ignore", "--no-index", "-q", "--", probe])
            if rc != 0:
                ignore_results["unmatched"].append(probe)
        if ignore_results["unmatched"]:
            failures.append(f"git check-ignore did not match: {', '.join(ignore_results['unmatched'])}")

    # Synthetic stdin JSON smoke tests on sensitive-guard.py (never touches real secrets)
    smoke_results: List[Dict[str, Any]] = []
    if policy is not None and proj_guard.is_file():
        deny_payload: Optional[Dict[str, Any]] = None
        if policy["filenames"]:
            deny_payload = {"tool_name": "Read", "tool_input": {"file_path": policy["filenames"][0]}, "cwd": str(root)}
        elif policy["files"]:
            deny_payload = {"tool_name": "Read", "tool_input": {"file_path": policy["files"][0]}, "cwd": str(root)}
        elif policy["dirs"]:
            deny_payload = {"tool_name": "Read", "tool_input": {"file_path": f"{policy['dirs'][0]}/probe.txt"}, "cwd": str(root)}
        elif policy["branches"]:
            deny_payload = {
                "tool_name": "Bash",
                "tool_input": {"command": f"git show {policy['branches'][0]}:README.md"},
                "cwd": str(root),
            }

        allow_payload = {"tool_name": "Read", "tool_input": {"file_path": "README.md"}, "cwd": str(root)}
        agents_expect = {
            "claude": (0, lambda out: (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"),
            "codex": (2, lambda out: (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"),
            "cursor": (2, lambda out: out.get("permission") == "deny"),
            "antigravity": (0, lambda out: out.get("decision") == "deny"),
        }

        def run_guard(guard_file: Path, agent: str, payload: Dict[str, Any]) -> Tuple[int, str]:
            proc = subprocess.run(
                [sys.executable, "-B", str(guard_file), "--agent", agent],
                input=json.dumps(payload),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=10,
                check=False,
            )
            return proc.returncode, proc.stdout.strip()

        # Allow smoke check (claude)
        rc_a, out_a = run_guard(proj_guard, "claude", allow_payload)
        allow_ok = rc_a == 0 and ("deny" not in out_a)
        smoke_results.append({"case": "allow:claude", "passed": allow_ok})
        if not allow_ok:
            failures.append(f"sensitive-guard allow smoke test failed (rc={rc_a}, out={out_a})")

        # Deny smoke checks across all 4 agents
        if deny_payload is not None:
            for agent, (exp_rc, pred) in agents_expect.items():
                payload_for_agent = deny_payload
                if agent == "antigravity":
                    payload_for_agent = {
                        "toolCall": {"name": deny_payload["tool_name"], "args": deny_payload["tool_input"]},
                        "cwd": str(root),
                    }
                rc_d, out_d = run_guard(proj_guard, agent, payload_for_agent)
                try:
                    parsed = json.loads(out_d) if out_d else {}
                except ValueError:
                    parsed = {}
                passed = rc_d == exp_rc and pred(parsed)
                smoke_results.append({"case": f"deny:{agent}", "passed": passed})
                if not passed:
                    failures.append(f"sensitive-guard deny smoke test failed for {agent} (rc={rc_d}, out={out_d})")

    return {
        "ok": len(failures) == 0,
        "json_checked": json_checked,
        "toml_checked": toml_checked,
        "guard_syntax_checked": guard_checked,
        "git_check_ignore": ignore_results,
        "smoke_tests": smoke_results,
        "failures": failures,
    }


def execute_plan(
    root: Path,
    is_git: bool,
    home: Path,
    plan: Dict[str, Any],
    overwrite: bool = False,
    overwrite_paths: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    if not plan["ok"]:
        return {"ok": False, "errors": plan["errors"], "conflicts": plan["conflicts"]}

    allowed_overwrites = overwrite_paths or set()
    unresolved = [c for c in plan["conflicts"] if not overwrite and c not in allowed_overwrites]
    if unresolved:
        return {
            "ok": False,
            "errors": ["Existing files differ from assets; confirm conflicts and re-run with --overwrite or --overwrite-paths."],
            "conflicts": unresolved,
        }

    written: List[Dict[str, Any]] = []
    unchanged: List[str] = []
    deleted: List[str] = []

    for op in plan["ops"]:
        action = op["action"]
        if action == "unchanged":
            unchanged.append(op["path"])
            continue
        dst = Path(op["abs_path"])
        if action == "delete":
            if dst.is_file():
                dst.unlink()
                deleted.append(op["path"])
                parent = dst.parent
                while parent != root and parent.is_dir():
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent
            continue
        write_bytes(dst, op["content"], executable=bool(op["executable"]))
        written.append(op)

    git_applied: Dict[str, Any] = {"untracked": [], "staged_skills_lock": False}
    if is_git:
        for rel_d in plan["git"]["untrack_paths"]:
            rc, _, err = run_git(root, ["rm", "-r", "--cached", "--", rel_d])
            if rc == 0:
                git_applied["untracked"].append(rel_d)
            else:
                plan["warnings"].append(f"Failed to untrack `{rel_d}`: {err.strip()}")
        if plan["git"]["track_skills_lock"]:
            rc, _, err = run_git(root, ["add", "--", "skills-lock.json"])
            if rc == 0:
                git_applied["staged_skills_lock"] = True
            else:
                plan["warnings"].append(f"Failed to stage `skills-lock.json`: {err.strip()}")

    sens = plan["sensitive"]
    validation = validate_changes(
        root=root,
        is_git=is_git,
        written_ops=written,
        policy=sens["policy"] if sens["enabled"] else None,
        global_shim_enabled=sens["global_shim"],
        home=home,
    )

    return {
        "ok": validation["ok"],
        "project_root": str(root),
        "written": [{"path": op["path"], "scope": op["scope"], "action": op["action"]} for op in written],
        "unchanged": unchanged,
        "deleted": deleted,
        "skipped_errors": plan["skipped_errors"],
        "kept_custom_h2_sections": plan["kept_custom_h2_sections"],
        "git_applied": git_applied,
        "skills_ignored": plan["git"]["skills_ignored"],
        "sensitive": sens,
        "validation": validation,
        "warnings": plan["warnings"],
        "limitations": SENSITIVE_LIMITATIONS if sens["enabled"] else [],
    }


# ---------------------------------------------------------------------------
# AUTO-UPDATE command (non-interactive silent refresh)
# ---------------------------------------------------------------------------


def do_auto_update(
    root: Path,
    is_git: bool,
    home: Path,
    catalog: Dict[str, Any],
    cascade_worktrees: bool = True,
) -> Dict[str, Any]:
    state = do_inspect(root, is_git, home, catalog)
    if not state["initialized"]:
        return {
            "ok": False,
            "errors": ["Project has no installed setup-rules conventions. Run `/setup-rules` to initialize this project first."],
        }

    inst = state["installed"]
    sens = inst["sensitive"]
    legacy_docs = state["legacy_root_docs"]
    isolated_ws = bool(state.get("isolated_skills_workspace", False))

    sens_cfg: Dict[str, Any] = {"enabled": False}
    migrated_legacy = False
    skipped_pre: List[Dict[str, str]] = []

    if sens["mode"] == "policy":
        pol = sens["policy"]
        sens_cfg = {
            "enabled": True,
            "filenames": pol["filenames"],
            "files": pol["files"],
            "dirs": pol["dirs"],
            "branches": pol["branches"],
            "global_shim": True,
        }
    elif sens["mode"] == "legacy":
        pol = sens["policy"]
        migrated_legacy = True
        sens_cfg = {
            "enabled": True,
            "filenames": pol["filenames"],
            "files": pol["files"],
            "dirs": pol["dirs"],
            "branches": pol["branches"],
            "global_shim": True,
        }
    elif sens["mode"] == "policy_error":
        skipped_pre.append({"path": ".agents/sensitive-access.json", "error": sens["error"]})

    base_agents = base_agent_adapter_ids(catalog)
    adapters_for_update = list(inst["adapters"])
    if legacy_docs["has_claude_local"] or not any(a in base_agents for a in adapters_for_update):
        adapters_for_update = dedup_preserve(list(base_agents) + adapters_for_update)

    gi_lines = (
        (root / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines()
        if (root / ".gitignore").is_file()
        else []
    )
    already_ignoring_skills = _ignore_entry_present(gi_lines, "/.agents/skills/") or _ignore_entry_present(
        gi_lines, "/.agents/"
    )
    gt_mode_for_auto = (
        "default"
        if (legacy_docs["has_claude_local"] and state["has_skills_lock"] and already_ignoring_skills)
        else "skip"
    )

    cfg = {
        "conventions": inst["conventions"] or ["core"],
        "preserve_custom_sections": True,
        "adapters": adapters_for_update,
        "superpowers_bundles": inst["superpowers_bundles"] if "superpowers" in inst["conventions"] else [],
        "sensitive": sens_cfg,
        "git_tracking": {"mode": gt_mode_for_auto},
        "isolate_worktree_skills": isolated_ws,
        "ensure_root_docs": False,
        "migrate_legacy_root": True,
    }

    plan = build_plan(root, is_git, home, catalog, cfg, tolerant=True)
    has_cw_op = any(op["path"] == ".cursor/worktrees.json" for op in plan["ops"])
    if not isolated_ws and not has_cw_op and (root / ".cursor" / "worktrees.json").is_file():
        cw_path = root / ".cursor" / "worktrees.json"
        cw_bytes, cw_changed, cw_err = merge_cursor_worktrees_json(cw_path)
        if cw_err:
            skipped_pre.append({"path": ".cursor/worktrees.json", "error": cw_err})
        elif cw_changed and cw_bytes is not None:
            plan["ops"].append(
                {
                    "path": ".cursor/worktrees.json",
                    "abs_path": str(cw_path),
                    "scope": "project",
                    "action": "merge",
                    "content": cw_bytes,
                    "executable": False,
                    "detail": "upgrade setup-worktree-unix to exclude proto/play",
                }
            )

    plan["skipped_errors"] = skipped_pre + plan["skipped_errors"]
    report = execute_plan(root, is_git, home, plan, overwrite=True)
    if isolated_ws:
        (root / ".claude" / "skills").mkdir(parents=True, exist_ok=True)
    report["migrated_legacy_sensitive"] = migrated_legacy
    skipped_paths = {e["path"] for e in plan["skipped_errors"]}
    report["migrated_legacy_root_docs"] = any(f not in skipped_paths for f in legacy_docs["files"])

    worktree_updates: Dict[str, Any] = {}
    if cascade_worktrees and is_git and root.resolve() == resolve_main_root(root, is_git):
        for mode_id, qw in (state.get("quick_worktrees") or {}).items():
            if qw.get("worktree_exists") and qw.get("initialized"):
                wt_p = Path(str(qw["resolved_path"])).resolve()
                if wt_p != root.resolve():
                    wt_res = do_auto_update(wt_p, True, home, catalog, cascade_worktrees=False)
                    worktree_updates[mode_id] = wt_res
                    if not wt_res.get("ok"):
                        report["ok"] = False
    if worktree_updates:
        report["worktree_updates"] = worktree_updates
    return report


# ---------------------------------------------------------------------------
# PROTOTYPE / SHOWCASE worktree preset engine
# ---------------------------------------------------------------------------

QUICK_STAGE_ROOT_FILES = {
    "CLAUDE.local.md",
    "CLAUDE.md",
    "AGENTS.md",
    "GEMINI.md",
    LEGACY_SKILLSW_REL,
    "skills-lock.json",
    ".gitignore",
    ".cursorignore",
    ".worktreeinclude",
}


def _is_protected_stage_path(rel_path: str, policy: Optional[Dict[str, Any]]) -> bool:
    if not policy:
        return False
    base = os.path.basename(rel_path)
    if base in policy.get("filenames", []):
        return True
    if rel_path in policy.get("files", []):
        return True
    for d in policy.get("dirs", []):
        if rel_path == d or rel_path.startswith(d + "/"):
            return True
    return False


def _stage_ref_config_snapshot(
    main_root: Path,
    ref: str,
    stage_dir: Path,
    policy: Optional[Dict[str, Any]],
    extra_rel_paths: Sequence[str],
) -> None:
    rc, out, _ = run_git(main_root, ["ls-tree", "-r", ref])
    if rc != 0 or not out:
        return
    extra_set = set(extra_rel_paths)
    for line in out.splitlines():
        if "\t" not in line:
            continue
        meta, rel = line.split("\t", 1)
        parts = meta.split()
        if len(parts) < 2:
            continue
        mode_str, obj_type = parts[0], parts[1]
        if obj_type != "blob" or mode_str == "120000":
            continue
        if _is_protected_stage_path(rel, policy):
            continue
        top = rel.split("/", 1)[0]
        is_candidate = (
            rel in QUICK_STAGE_ROOT_FILES
            or rel in extra_set
            or (top in TOOL_DIRS and not rel.startswith(f"{top}/skills/"))
        )
        if not is_candidate:
            continue
        try:
            proc = subprocess.run(
                ["git", "-C", str(main_root), "show", f"{ref}:{rel}"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode == 0:
            write_bytes(stage_dir / rel, proc.stdout, executable=(mode_str == "100755"))


def parse_adapters_arg(raw: Optional[str]) -> Optional[List[str]]:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() == "none":
        return []
    return dedup_preserve([x.strip() for x in cleaned.split(",") if x.strip()])


def inspect_quick_target(
    root: Path,
    is_git: bool,
    home: Path,
    catalog: Dict[str, Any],
    mode: str,
    adapters_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    presets = catalog.get("quick_presets") or {}
    if mode not in presets:
        return {"ok": False, "errors": [f"Unknown quick preset mode `{mode}`."]}
    if not is_git:
        return {"ok": False, "errors": [f"`setup-rules {mode}` requires a Git repository (`git init` first)."]}

    preset = presets[mode]
    branch = str(preset["branch"])
    wt_rel = str(preset["worktree"])

    all_wts = list_all_worktrees(root, is_git)
    main_root = resolve_main_root(root, is_git)
    cur_branch = current_git_branch(root, is_git)
    has_commits = repo_has_commits(main_root, True)

    worktree_action: str
    target_root: Path
    source_ref: Optional[str] = None

    if cur_branch == branch:
        worktree_action = "in_place"
        target_root = root.resolve()
    else:
        matched_wt = next((w for w in all_wts if w.get("branch") == branch and w.get("abs_path")), None)
        if matched_wt is not None:
            worktree_action = "reuse_worktree"
            target_root = Path(str(matched_wt["abs_path"])).resolve()
        else:
            target_root = (main_root / wt_rel).resolve()
            colliding_wt = next(
                (w for w in all_wts if w.get("abs_path") and Path(str(w["abs_path"])).resolve() == target_root),
                None,
            )
            if colliding_wt is not None:
                return {
                    "ok": False,
                    "errors": [
                        f"Worktree `{wt_rel}` already exists on branch `{colliding_wt.get('branch')}` (expected `{branch}`)."
                    ],
                }
            if target_root.exists() and (not target_root.is_dir() or any(target_root.iterdir())):
                return {
                    "ok": False,
                    "errors": [
                        f"Target path `{wt_rel}` already exists and is non-empty, but is not a `{branch}` worktree."
                    ],
                }
            if git_ref_exists(main_root, f"refs/heads/{branch}"):
                worktree_action = "attach_local_branch"
                source_ref = f"refs/heads/{branch}"
            elif git_ref_exists(main_root, f"refs/remotes/origin/{branch}"):
                worktree_action = "attach_remote_branch"
                source_ref = f"refs/remotes/origin/{branch}"
            else:
                worktree_action = "create_branch"
                source_ref = None

    needs_base_choice = worktree_action == "create_branch" and has_commits
    default_base = "orphan" if (worktree_action == "create_branch" and not has_commits) else None

    main_state = do_inspect(main_root, True, home, catalog)
    target_state = (
        do_inspect(target_root, True, home, catalog)
        if target_root.is_dir() and worktree_action in ("in_place", "reuse_worktree")
        else None
    )

    base_agents = base_agent_adapter_ids(catalog)
    if adapters_override is not None:
        adapters = list(adapters_override)
    else:
        target_ad = target_state["installed"]["adapters"] if target_state else []
        adapters = dedup_preserve(list(target_ad) + list(main_state["installed"]["adapters"]))
        if main_state["legacy_root_docs"]["has_claude_local"] or not any(a in base_agents for a in adapters):
            adapters = dedup_preserve(list(base_agents) + adapters)

    target_sens = target_state["installed"]["sensitive"] if target_state else {"mode": "none", "policy": None}
    main_sens = main_state["installed"]["sensitive"]
    if target_sens["mode"] in ("policy", "legacy") and target_sens["policy"] is not None:
        tpol = target_sens["policy"]
        sens_cfg: Dict[str, Any] = {
            "enabled": True,
            "filenames": tpol["filenames"],
            "files": tpol["files"],
            "dirs": tpol["dirs"],
            "branches": [b for b in tpol["branches"] if b != branch],
            "global_shim": True,
        }
    elif main_sens["mode"] in ("policy", "legacy") and main_sens["policy"] is not None:
        mpol = main_sens["policy"]
        sens_cfg = {
            "enabled": True,
            "filenames": mpol["filenames"],
            "files": [],
            "dirs": [],
            "branches": [b for b in mpol["branches"] if b != branch],
            "global_shim": True,
        }
    else:
        sens_cfg = {
            "enabled": True,
            "filenames": list(catalog["sensitive_defaults"]["filenames"]),
            "files": [],
            "dirs": [],
            "branches": [],
            "global_shim": True,
        }

    return {
        "ok": True,
        "mode": mode,
        "branch": branch,
        "worktree_rel": wt_rel,
        "main_root": str(main_root),
        "current_root": str(root.resolve()),
        "current_branch": cur_branch,
        "target_root": str(target_root),
        "worktree_action": worktree_action,
        "source_ref": source_ref,
        "has_commits": has_commits,
        "needs_base_choice": needs_base_choice,
        "base_options": ["orphan", "head"] if needs_base_choice else (["orphan"] if default_base else []),
        "default_base": default_base,
        "preset_conventions": list(preset["conventions"]),
        "inherited": {
            "adapters": adapters,
            "sensitive": sens_cfg,
            "global_shim_status": main_state["installed"]["global_shim"],
        },
    }


def _compute_quick_remove_paths(base_dir: Path, preset: Dict[str, Any]) -> List[str]:
    candidates = list(preset.get("legacy_remove_paths") or []) + [".worktreeinclude"]
    out: List[str] = []
    for rel in dedup_preserve(candidates):
        if (base_dir / rel).is_file():
            out.append(rel)
    return out


def build_quick_plan(
    root: Path,
    is_git: bool,
    home: Path,
    catalog: Dict[str, Any],
    mode: str,
    base_arg: Optional[str] = None,
    adapters_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    info = inspect_quick_target(root, is_git, home, catalog, mode, adapters_override=adapters_override)
    if not info.get("ok"):
        return info

    preset = catalog["quick_presets"][mode]
    branch = info["branch"]
    main_root = Path(info["main_root"])
    target_root = Path(info["target_root"])
    wt_action = info["worktree_action"]

    effective_base: Optional[str] = None
    if wt_action == "create_branch":
        if base_arg in ("orphan", "head"):
            if base_arg == "head" and not info["has_commits"]:
                return {
                    "ok": False,
                    "errors": ["Repository has no commits yet (`HEAD` is unborn); pass `--base orphan`."],
                }
            effective_base = base_arg
        elif not info["has_commits"]:
            effective_base = "orphan"
        else:
            return {
                "ok": False,
                "needs_base_choice": True,
                "base_options": ["orphan", "head"],
                "errors": [
                    f"Branch `{branch}` does not exist yet; ask user whether to base `{branch}` on `--orphan` or current `HEAD`, then pass `--base orphan` or `--base head`."
                ],
            }

    if wt_action in ("attach_local_branch", "attach_remote_branch"):
        ref_for_stage: Optional[str] = info["source_ref"]
    elif wt_action == "create_branch" and effective_base == "head":
        ref_for_stage = "HEAD"
    else:
        ref_for_stage = None

    # Main checkout adjustments (never modifies or removes main .worktreeinclude)
    main_repo_ops: List[Dict[str, Any]] = []
    if target_root != main_root:
        is_nested_under_main = False
        try:
            target_root.relative_to(main_root)
            is_nested_under_main = True
        except ValueError:
            is_nested_under_main = False
        if is_nested_under_main:
            m_gi = main_root / ".gitignore"
            m_gi_existing = m_gi.read_text(encoding="utf-8") if m_gi.is_file() else None
            m_gi_bytes, m_gi_added = merge_ignore_file(m_gi_existing, ["/.worktrees/"])
            if m_gi_added:
                main_repo_ops.append(
                    {
                        "path": ".gitignore",
                        "abs_path": str(m_gi),
                        "scope": "main_repo",
                        "action": "merge" if m_gi.exists() else "create",
                        "content": m_gi_bytes,
                        "executable": False,
                        "detail": "ignore /.worktrees/ in main checkout",
                    }
                )
    m_cw = main_root / ".cursor" / "worktrees.json"
    if m_cw.is_file() and target_root != main_root:
        cw_bytes, cw_changed, cw_err = merge_cursor_worktrees_json(m_cw)
        if cw_err:
            return {"ok": False, "errors": [f"Main checkout `.cursor/worktrees.json`: {cw_err}"]}
        if cw_changed and cw_bytes is not None:
            main_repo_ops.append(
                {
                    "path": ".cursor/worktrees.json",
                    "abs_path": str(m_cw),
                    "scope": "main_repo",
                    "action": "merge",
                    "content": cw_bytes,
                    "executable": False,
                    "detail": "exclude proto/play from Cursor worktree skills copy",
                }
            )

    sens_cfg = info["inherited"]["sensitive"]
    base_cfg: Dict[str, Any] = {
        "conventions": list(preset["conventions"]),
        "preserve_custom_sections": True,
        "adapters": list(info["inherited"]["adapters"]),
        "superpowers_bundles": [],
        "sensitive": sens_cfg,
        "git_tracking": {"mode": "default"},
        "isolate_worktree_skills": True,
        "ensure_root_docs": True,
        "remove_paths": [],
    }

    if wt_action in ("in_place", "reuse_worktree") and target_root.is_dir():
        base_cfg["remove_paths"] = _compute_quick_remove_paths(target_root, preset)
        was_initialized = is_project_initialized(target_root, catalog)
        t_plan = build_plan(target_root, True, home, catalog, base_cfg, tolerant=False)
        has_unowned_agents_skills = (
            (target_root / ".agents" / "skills").exists() and not (target_root / "skills-lock.json").is_file()
        )
        claude_skills_dir_exists = (target_root / ".claude" / "skills").is_dir()
    else:
        with tempfile.TemporaryDirectory() as td:
            stage_dir = Path(td).resolve()
            if ref_for_stage is not None:
                norm_pol = normalize_policy(sens_cfg) if sens_cfg.get("enabled") else None
                _stage_ref_config_snapshot(
                    main_root,
                    ref_for_stage,
                    stage_dir,
                    norm_pol,
                    list(preset.get("legacy_remove_paths") or []),
                )
            base_cfg["remove_paths"] = _compute_quick_remove_paths(stage_dir, preset)
            was_initialized = is_project_initialized(stage_dir, catalog)
            t_plan = build_plan(stage_dir, False, home, catalog, base_cfg, tolerant=False)
            t_plan["project_root"] = str(target_root)
            for op in t_plan["ops"]:
                if op["scope"] == "project":
                    op["abs_path"] = str(target_root / op["path"])
        has_unowned_agents_skills = False
        claude_skills_dir_exists = False

    commit_verb = "更新" if was_initialized else "初始化"
    return {
        "ok": t_plan["ok"],
        "mode": mode,
        "branch": branch,
        "main_root": str(main_root),
        "target_root": str(target_root),
        "worktree": {
            "action": wt_action,
            "base": effective_base,
            "source_ref": ref_for_stage,
            "path": str(target_root),
            "branch": branch,
        },
        "main_repo_ops": main_repo_ops,
        "skills_isolation": {
            "ensure_claude_skills_dir": ".claude/skills",
            "claude_skills_dir_action": "unchanged" if claude_skills_dir_exists else "create",
            "prune_unowned_agents_skills": has_unowned_agents_skills,
            "main_worktreeinclude_untouched": True,
        },
        "auto_commit": {
            "enabled": True,
            "branch": branch,
            "message": f"chore(rules): {commit_verb} {branch} 工作树规范",
        },
        "conventions": t_plan["conventions"],
        "kept_custom_h2_sections": t_plan["kept_custom_h2_sections"],
        "adapters": t_plan["adapters"],
        "errors": t_plan["errors"],
        "warnings": t_plan["warnings"],
        "conflicts": t_plan["conflicts"],
        "ops": t_plan["ops"],
        "git": t_plan["git"],
        "sensitive": t_plan["sensitive"],
    }


def serialize_quick_plan_public(qplan: Dict[str, Any]) -> Dict[str, Any]:
    out = serialize_plan_public(qplan)
    if "main_repo_ops" in out and isinstance(out["main_repo_ops"], list):
        out["main_repo_ops"] = [
            {
                "path": op["path"],
                "scope": op["scope"],
                "action": op["action"],
                "executable": op["executable"],
                "detail": op["detail"],
            }
            for op in out["main_repo_ops"]
        ]
    return out


def create_orphan_worktree(main_root: Path, target_root: Path, branch: str) -> None:
    target_root.parent.mkdir(parents=True, exist_ok=True)
    try:
        t_proc = subprocess.run(
            ["git", "-C", str(main_root), "mktree"],
            input="",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=True,
        )
        empty_tree = t_proc.stdout.strip()
        c_proc = subprocess.run(
            [
                "git",
                "-C",
                str(main_root),
                "-c",
                "user.name=setup-rules",
                "-c",
                "user.email=setup-rules@local",
                "commit-tree",
                empty_tree,
                "-m",
                "bootstrap",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=True,
        )
        boot_commit = c_proc.stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Failed to prepare empty tree for `{branch}` worktree: {exc}") from exc

    run_git(main_root, ["worktree", "add", "-q", "--detach", str(target_root), boot_commit], check=True)
    run_git(target_root, ["checkout", "-q", "--orphan", branch], check=True)


def auto_commit_quick_changes(
    target_root: Path,
    branch: str,
    message: str,
    real_plan: Dict[str, Any],
    apply_res: Dict[str, Any],
) -> Dict[str, Any]:
    candidate_paths: List[str] = []
    for op in real_plan["ops"]:
        if op["scope"] != "project" or op["action"] == "unchanged":
            continue
        rel_p = op["path"]
        if op["action"] == "delete":
            run_git(target_root, ["rm", "-f", "--ignore-unmatch", "--", rel_p])
            candidate_paths.append(rel_p)
        else:
            rc_ig, _, _ = run_git(target_root, ["check-ignore", "-q", "--", rel_p])
            if rc_ig != 0:
                rc_add, _, add_err = run_git(target_root, ["add", "--", rel_p])
                if rc_add == 0:
                    candidate_paths.append(rel_p)
                else:
                    apply_res["warnings"].append(f"Failed to stage `{rel_p}`: {add_err.strip()}")
            else:
                apply_res["warnings"].append(f"Skipped staging `{rel_p}` because it matches a gitignore rule.")

    for rel_d in apply_res.get("git_applied", {}).get("untracked", []):
        candidate_paths.append(rel_d)
    if apply_res.get("git_applied", {}).get("staged_skills_lock"):
        candidate_paths.append("skills-lock.json")

    changed_paths: List[str] = []
    for rel_p in dedup_preserve(candidate_paths):
        rc_diff, _, _ = run_git(target_root, ["diff", "--cached", "--quiet", "--", rel_p])
        if rc_diff == 1:
            changed_paths.append(rel_p)

    if not changed_paths:
        return {"committed": False, "branch": branch, "reason": "no_changes", "paths": []}

    rc_c, _, c_err = run_git(target_root, ["commit", "-m", message, "--", *changed_paths])
    if rc_c != 0:
        return {
            "committed": False,
            "branch": branch,
            "error": c_err.strip() or "git commit failed",
            "paths": changed_paths,
        }
    _, sha_out, _ = run_git(target_root, ["rev-parse", "--short", "HEAD"])
    return {
        "committed": True,
        "branch": branch,
        "commit": sha_out.strip(),
        "message": message,
        "paths": changed_paths,
    }


def execute_quick_apply(
    root: Path,
    is_git: bool,
    home: Path,
    catalog: Dict[str, Any],
    mode: str,
    base_arg: Optional[str] = None,
    adapters_override: Optional[List[str]] = None,
    overwrite: bool = False,
    overwrite_paths: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    qplan = build_quick_plan(
        root,
        is_git,
        home,
        catalog,
        mode,
        base_arg=base_arg,
        adapters_override=adapters_override,
    )
    if not qplan.get("ok"):
        return {
            "ok": False,
            "errors": qplan.get("errors", []),
            "needs_base_choice": qplan.get("needs_base_choice", False),
            "conflicts": qplan.get("conflicts", []),
        }

    allowed_overwrites = overwrite_paths or set()
    unresolved = [c for c in qplan["conflicts"] if not overwrite and c not in allowed_overwrites]
    if unresolved:
        return {
            "ok": False,
            "errors": [
                "Existing files in target worktree differ from assets; confirm conflicts and re-run with --overwrite or --overwrite-paths."
            ],
            "conflicts": unresolved,
        }

    main_root = Path(qplan["main_root"])
    target_root = Path(qplan["target_root"])
    branch = qplan["branch"]
    wt_info = qplan["worktree"]
    wt_action = wt_info["action"]

    main_repo_written: List[Dict[str, str]] = []
    for mop in qplan["main_repo_ops"]:
        write_bytes(Path(mop["abs_path"]), mop["content"], executable=bool(mop["executable"]))
        main_repo_written.append({"path": mop["path"], "action": mop["action"]})

    try:
        if wt_action == "attach_local_branch":
            target_root.parent.mkdir(parents=True, exist_ok=True)
            run_git(main_root, ["worktree", "add", str(target_root), branch], check=True)
        elif wt_action == "attach_remote_branch":
            target_root.parent.mkdir(parents=True, exist_ok=True)
            run_git(
                main_root,
                ["worktree", "add", "--track", "-b", branch, str(target_root), f"origin/{branch}"],
                check=True,
            )
        elif wt_action == "create_branch":
            if wt_info["base"] == "head":
                target_root.parent.mkdir(parents=True, exist_ok=True)
                run_git(main_root, ["worktree", "add", "-b", branch, str(target_root), "HEAD"], check=True)
            else:
                create_orphan_worktree(main_root, target_root, branch)
    except RuntimeError as exc:
        return {"ok": False, "errors": [str(exc)], "main_repo_written": main_repo_written}

    preset = catalog["quick_presets"][mode]
    real_cfg = {
        "conventions": qplan["conventions"],
        "preserve_custom_sections": True,
        "adapters": qplan["adapters"],
        "superpowers_bundles": [],
        "sensitive": {
            "enabled": qplan["sensitive"]["enabled"],
            "filenames": (qplan["sensitive"]["policy"] or {}).get("filenames", []),
            "files": (qplan["sensitive"]["policy"] or {}).get("files", []),
            "dirs": (qplan["sensitive"]["policy"] or {}).get("dirs", []),
            "branches": (qplan["sensitive"]["policy"] or {}).get("branches", []),
            "global_shim": qplan["sensitive"]["global_shim"],
        },
        "git_tracking": {"mode": "default"},
        "isolate_worktree_skills": True,
        "ensure_root_docs": True,
        "remove_paths": _compute_quick_remove_paths(target_root, preset),
    }
    real_plan = build_plan(target_root, True, home, catalog, real_cfg, tolerant=False)
    apply_res = execute_plan(
        target_root,
        True,
        home,
        real_plan,
        overwrite=overwrite,
        overwrite_paths=allowed_overwrites,
    )

    claude_skills_dir = target_root / ".claude" / "skills"
    created_claude_skills_dir = not claude_skills_dir.is_dir()
    claude_skills_dir.mkdir(parents=True, exist_ok=True)

    pruned_agents_skills = False
    unowned_skills = target_root / ".agents" / "skills"
    if (unowned_skills.exists() or unowned_skills.is_symlink()) and not (target_root / "skills-lock.json").is_file():
        if unowned_skills.is_symlink() or unowned_skills.is_file():
            unowned_skills.unlink()
        else:
            shutil.rmtree(unowned_skills)
        pruned_agents_skills = True

    commit_report: Dict[str, Any] = {"committed": False, "branch": branch, "reason": "skipped_due_to_validation_failure"}
    if apply_res.get("ok"):
        commit_report = auto_commit_quick_changes(
            target_root,
            branch,
            qplan["auto_commit"]["message"],
            real_plan,
            apply_res,
        )
        if commit_report.get("error"):
            apply_res["ok"] = False
            apply_res.setdefault("errors", []).append(f"Auto-commit on `{branch}` failed: {commit_report['error']}")

    apply_res["mode"] = mode
    apply_res["branch"] = branch
    apply_res["main_root"] = str(main_root)
    apply_res["target_root"] = str(target_root)
    apply_res["worktree"] = wt_info
    apply_res["main_repo_written"] = main_repo_written
    apply_res["skills_isolation"] = {
        "claude_skills_dir": ".claude/skills",
        "created_claude_skills_dir": created_claude_skills_dir,
        "pruned_unowned_agents_skills": pruned_agents_skills,
        "main_worktreeinclude_untouched": True,
    }
    apply_res["auto_commit"] = commit_report
    return apply_res


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def read_config_arg(args: argparse.Namespace) -> Dict[str, Any]:
    if args.config_stdin:
        raw = sys.stdin.read()
    elif args.config:
        raw = Path(args.config).read_text(encoding="utf-8")
    else:
        raise ValueError("Provide either --config <file> or --config-stdin")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Config payload must be a JSON object")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic helper for setup-rules skill")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name in ("inspect", "plan", "apply", "auto-update", "quick-inspect", "quick-plan", "quick-apply"):
        sp = sub.add_parser(name)
        sp.add_argument("--root", default=None, help="Project root path (default: git root or cwd)")
        sp.add_argument("--home", default=None, help="Override home dir for user-global shim (default: ~)")
        if name in ("plan", "apply"):
            sp.add_argument("--config", default=None, help="Path to JSON config file")
            sp.add_argument("--config-stdin", action="store_true", help="Read JSON config from stdin")
        if name in ("quick-inspect", "quick-plan", "quick-apply"):
            sp.add_argument("--mode", required=True, choices=("prototype", "showcase"), help="Worktree preset mode")
            sp.add_argument(
                "--adapters",
                default=None,
                help="Optional comma-separated adapter override; defaults to inheriting main checkout's (or all 4 base agents)",
            )
        if name in ("quick-plan", "quick-apply"):
            sp.add_argument(
                "--base",
                default=None,
                choices=("orphan", "head"),
                help="Base when creating a new target branch (`orphan` empty branch or current `head`)",
            )
        if name in ("apply", "quick-apply"):
            sp.add_argument("--overwrite", action="store_true", help="Allow overwriting differing existing files")
            sp.add_argument("--overwrite-paths", default="", help="Comma-separated paths approved for overwrite")

    args = parser.parse_args()
    catalog = load_catalog()
    root, is_git = resolve_project_root(args.root)
    home = resolve_home(args.home)

    if args.cmd == "inspect":
        result = do_inspect(root, is_git, home, catalog)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    if args.cmd == "auto-update":
        result = do_auto_update(root, is_git, home, catalog)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)

    if args.cmd == "quick-inspect":
        ad_ov = parse_adapters_arg(args.adapters)
        result = inspect_quick_target(root, is_git, home, catalog, args.mode, adapters_override=ad_ov)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)

    if args.cmd == "quick-plan":
        ad_ov = parse_adapters_arg(args.adapters)
        qplan = build_quick_plan(root, is_git, home, catalog, args.mode, base_arg=args.base, adapters_override=ad_ov)
        pub = serialize_quick_plan_public(qplan)
        print(json.dumps(pub, indent=2, ensure_ascii=False))
        sys.exit(0 if pub.get("ok") else 1)

    if args.cmd == "quick-apply":
        ad_ov = parse_adapters_arg(args.adapters)
        ow_paths = {p.strip() for p in args.overwrite_paths.split(",") if p.strip()}
        result = execute_quick_apply(
            root,
            is_git,
            home,
            catalog,
            args.mode,
            base_arg=args.base,
            adapters_override=ad_ov,
            overwrite=args.overwrite,
            overwrite_paths=ow_paths,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)

    try:
        cfg = read_config_arg(args)
    except Exception as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2, ensure_ascii=False))
        sys.exit(1)

    plan = build_plan(root, is_git, home, catalog, cfg, tolerant=False)

    if args.cmd == "plan":
        pub = serialize_plan_public(plan)
        print(json.dumps(pub, indent=2, ensure_ascii=False))
        sys.exit(0 if pub.get("ok") else 1)

    if args.cmd == "apply":
        ow_paths = {p.strip() for p in args.overwrite_paths.split(",") if p.strip()}
        result = execute_plan(root, is_git, home, plan, overwrite=args.overwrite, overwrite_paths=ow_paths)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)


if __name__ == "__main__":
    main()
