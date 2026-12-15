#!/usr/bin/env python3
"""Unified sensitive-access PreToolUse guard for Claude Code, Codex, Cursor, and Antigravity.

Reads project policy from `<main-repo>/.agents/sensitive-access.json` (resolved via
`git rev-parse --git-common-dir` so worktrees inherit the main checkout's policy, falling
back to the current worktree's `.agents/sensitive-access.json` when main has none) and
blocks file, search, patch, MCP, shell, and git branch read attempts against protected
targets. Fails closed on malformed input or broken policy files.
"""

import argparse
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from typing import Any, Dict, List, Optional, Set, Tuple

POLICY_REL_PATH = os.path.join(".agents", "sensitive-access.json")
GUARD_REL_PATH = os.path.join(".agents", "hooks", "sensitive-guard.py")
GIT_TIMEOUT_SECONDS = 2.0

SHELL_TOOLS = {
    "bash",
    "shell",
    "run_command",
    "shell_command",
    "exec_command",
    "terminal",
    "command",
}

PATH_KEYS = {
    "file_path",
    "filepath",
    "path",
    "paths",
    "target_file",
    "targetfile",
    "absolute_path",
    "absolutepath",
    "directory_path",
    "directorypath",
    "search_path",
    "searchpath",
    "search_directory",
    "searchdirectory",
    "notebook_path",
    "file",
    "files",
    "source",
    "destination",
    "dest",
    "src",
    "cwd",
    "workdir",
    "working_directory",
    "target",
}

GLOB_KEYS = {
    "glob",
    "globs",
    "include",
    "includes",
    "filter",
}

PATH_GLOB_TOOLS = {
    "glob",
    "find_by_name",
    "find_files",
    "list_dir",
}

METADATA_KEYS = {
    "conversationid",
    "conversation_id",
    "session_id",
    "transcriptpath",
    "transcript_path",
    "artifactdirectorypath",
    "workspacepaths",
    "workspace_roots",
    "modelname",
    "model",
    "lastuserinput",
    "hookeventname",
    "hook_event_name",
    "cwd",
    "stepidx",
    "turn_id",
    "tool_use_id",
    "content",
}

GIT_GLOBAL_VALUE_OPTS = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--config-env",
    "--super-prefix",
}

GIT_BRANCH_SUBCMDS = {
    "show",
    "diff",
    "log",
    "ls-tree",
    "grep",
    "archive",
    "blame",
    "format-patch",
    "cherry-pick",
    "bundle",
    "rev-list",
    "checkout",
    "switch",
    "restore",
    "merge",
    "rebase",
    "worktree",
    "rev-parse",
    "merge-base",
    "range-diff",
    "shortlog",
}

GIT_ALL_CONTENT_SUBCMDS = {
    "grep",
    "show",
    "bundle",
    "archive",
    "diff",
    "format-patch",
}

GIT_LOG_CONTENT_FLAGS = {
    "-p",
    "--patch",
    "-u",
    "--raw",
    "--stat",
    "--numstat",
    "--shortstat",
    "--dirstat",
    "--summary",
    "--name-only",
    "--name-status",
    "-S",
    "-G",
    "--pickaxe-all",
    "--word-diff",
    "--full-diff",
    "-m",
    "-c",
    "--cc",
}

CMD_WRAPPERS = {"command", "env", "sudo", "time", "nohup", "nice", "builtin"}
INLINE_CODE_FLAGS = {"-c", "-e", "-E", "--eval"}
REDIR_PREFIX_RE = re.compile(r"^(?:[0-9]+|&)?(?:>>|<<|<>|[<>])")
PATCH_FILE_RE = re.compile(
    r"^\*\*\*\s+(?:Add|Update|Delete)\s+File:\s*(.+?)\s*$|^\*\*\*\s+Move\s+to:\s*(.+?)\s*$"
)
EMBEDDED_PATH_RE = re.compile(r"[A-Za-z0-9_./~:@*?\[\]-]+")
GLOB_META_CHARS = set("*?[")


def emit_pass(agent: str) -> None:
    if agent == "cursor":
        sys.stdout.write(json.dumps({"permission": "allow"}) + "\n")
    elif agent == "antigravity":
        sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
    sys.exit(0)


def emit_deny(agent: str, reason: str) -> None:
    if agent == "claude":
        payload = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
        sys.stdout.write(json.dumps(payload) + "\n")
        sys.exit(0)
    if agent == "codex":
        payload = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
        sys.stdout.write(json.dumps(payload) + "\n")
        sys.stderr.write(reason + "\n")
        sys.exit(2)
    if agent == "cursor":
        payload = {
            "permission": "deny",
            "agentMessage": reason,
            "userMessage": reason,
        }
        sys.stdout.write(json.dumps(payload) + "\n")
        sys.exit(2)
    if agent == "antigravity":
        payload = {"decision": "deny", "reason": reason}
        sys.stdout.write(json.dumps(payload) + "\n")
        sys.exit(0)
    sys.stderr.write(reason + "\n")
    sys.exit(2)


def run_git(cwd: str, args: List[str]) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", "-C", cwd] + args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def realpath_from(base: str, raw: str) -> str:
    expanded = os.path.expanduser(raw)
    if os.path.isabs(expanded):
        return os.path.realpath(expanded)
    return os.path.realpath(os.path.join(base, expanded))


def is_under(path_real: str, dir_real: str) -> bool:
    return path_real == dir_real or path_real.startswith(dir_real + os.sep)


def has_glob_meta(value: str) -> bool:
    return any(ch in GLOB_META_CHARS for ch in value)


def split_compound_shell(command: str) -> List[str]:
    """Split a shell command on unquoted `;`, `&&`, `||`, `|`, `&`, and newlines."""
    segments: List[str] = []
    buf: List[str] = []
    quote: Optional[str] = None
    escaped = False
    i = 0
    n = len(command)
    while i < n:
        ch = command[i]
        if escaped:
            buf.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\" and quote != "'":
            buf.append(ch)
            escaped = True
            i += 1
            continue
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in (";", "\n"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 1
            continue
        if ch in ("&", "|"):
            # Keep redirection operators like `2>&1` or `&>` attached to the current segment.
            prev_ch = command[i - 1] if i > 0 else ""
            next_ch = command[i + 1] if i + 1 < n else ""
            if ch == "&" and (prev_ch in (">", "<") or next_ch == ">"):
                buf.append(ch)
                i += 1
                continue
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            if next_ch == ch:
                i += 2
            else:
                i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def extract_subshells(command: str) -> List[str]:
    """Extract balanced `$(...)` and backtick command substitutions."""
    results: List[str] = []
    n = len(command)
    i = 0
    in_single = False
    while i < n:
        ch = command[i]
        if ch == "'" and (i == 0 or command[i - 1] != "\\"):
            in_single = not in_single
            i += 1
            continue
        if in_single:
            i += 1
            continue
        if ch == "$" and i + 1 < n and command[i + 1] == "(":
            depth = 1
            start = i + 2
            j = start
            while j < n and depth > 0:
                if command[j] == "(":
                    depth += 1
                elif command[j] == ")":
                    depth -= 1
                j += 1
            if depth == 0:
                inner = command[start : j - 1].strip()
                if inner:
                    results.append(inner)
                i = j
                continue
        if ch == "`" and (i == 0 or command[i - 1] != "\\"):
            end = command.find("`", i + 1)
            if end != -1:
                inner = command[i + 1 : end].strip()
                if inner:
                    results.append(inner)
                i = end + 1
                continue
        i += 1
    return results


def extract_cwd(payload: Dict[str, Any]) -> str:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return cwd.strip()
    for key in ("workspacePaths", "workspace_roots"):
        roots = payload.get(key)
        if isinstance(roots, list) and roots and isinstance(roots[0], str) and roots[0].strip():
            return roots[0].strip()
    return os.getcwd()


def resolve_repo_roots(cwd: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (main_root, current_toplevel, git_common_dir) for cwd."""
    common_raw = run_git(cwd, ["rev-parse", "--git-common-dir"])
    top_raw = run_git(cwd, ["rev-parse", "--show-toplevel"])
    if not common_raw:
        return None, None, None
    common_dir = realpath_from(cwd, common_raw.strip())
    toplevel = realpath_from(cwd, top_raw.strip()) if top_raw else None
    if os.path.basename(common_dir) == ".git":
        main_root = os.path.dirname(common_dir)
    else:
        main_root = toplevel
    return main_root, toplevel, common_dir


def project_hook_installed(toplevel: str, agent: str) -> bool:
    """Check whether toplevel already wires the project-level guard for this agent."""
    # Codex skips untrusted project hooks; keep global shim active so untrusted repos stay guarded.
    if agent == "codex":
        return False
    guard_script = os.path.join(toplevel, GUARD_REL_PATH)
    if not os.path.isfile(guard_script):
        return False
    cfg_map = {
        "claude": os.path.join(toplevel, ".claude", "settings.json"),
        "cursor": os.path.join(toplevel, ".cursor", "hooks.json"),
        "antigravity": os.path.join(toplevel, ".agents", "hooks.json"),
    }
    cfg_path = cfg_map.get(agent)
    if not cfg_path or not os.path.isfile(cfg_path):
        return False
    try:
        with open(cfg_path, "r", encoding="utf-8") as fh:
            raw = fh.read()
        json.loads(raw)
    except (OSError, ValueError):
        return False
    return "sensitive-guard.py" in raw


def normalize_rel_path(raw: str, kind: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"Empty entry in policy `{kind}`")
    cleaned = raw.strip().replace("\\", "/")
    if cleaned.startswith("/") or cleaned.startswith("~") or re.match(r"^[A-Za-z]:/", cleaned):
        raise ValueError(f"Absolute path not allowed in `{kind}`: {raw}")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = cleaned.rstrip("/")
    parts = [p for p in cleaned.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"Invalid relative path in `{kind}`: {raw}")
    if kind == "filenames" and (len(parts) != 1 or has_glob_meta(parts[0])):
        raise ValueError(f"Invalid bare filename in `filenames`: {raw}")
    return "/".join(parts)


def load_policy(policy_path: str) -> Dict[str, List[str]]:
    with open(policy_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Policy must be a JSON object with `version: 1`")
    parsed: Dict[str, List[str]] = {}
    for key in ("filenames", "files", "dirs", "branches"):
        val = data.get(key, [])
        if not isinstance(val, list):
            raise ValueError(f"Policy field `{key}` must be a list")
        items: List[str] = []
        for entry in val:
            if key == "branches":
                if not isinstance(entry, str) or not entry.strip():
                    raise ValueError("Empty branch entry in policy `branches`")
                branch = entry.strip()
                if branch.startswith("refs/heads/"):
                    branch = branch[len("refs/heads/"):]
                items.append(branch)
            else:
                items.append(normalize_rel_path(entry, key))
        parsed[key] = items
    return parsed


def parse_worktrees(main_root: str) -> List[Tuple[str, Optional[str]]]:
    out = run_git(main_root, ["worktree", "list", "--porcelain"])
    if not out:
        return []
    records: List[Tuple[str, Optional[str]]] = []
    wt_path: Optional[str] = None
    wt_branch: Optional[str] = None
    for line in out.splitlines() + [""]:
        if not line.strip():
            if wt_path:
                records.append((os.path.realpath(wt_path), wt_branch))
            wt_path = None
            wt_branch = None
            continue
        if line.startswith("worktree "):
            wt_path = line[len("worktree "):].strip()
        elif line.startswith("branch refs/heads/"):
            wt_branch = line[len("branch refs/heads/"):].strip()
    return records


class PolicyContext:
    def __init__(self, main_root: str, common_dir: Optional[str], policy: Dict[str, List[str]]) -> None:
        self.main_root = os.path.realpath(main_root)
        self.common_dir = os.path.realpath(common_dir) if common_dir else None
        self.filenames: Set[str] = set(policy["filenames"])
        self.files_abs: Set[str] = {realpath_from(self.main_root, f) for f in policy["files"]}
        self.dirs_abs: Set[str] = {realpath_from(self.main_root, d) for d in policy["dirs"]}
        self.dirs_rel: Set[str] = set(policy["dirs"])
        self.branches: Set[str] = set(policy["branches"])
        self.meta_dirs: Set[str] = set()
        self.remotes: Set[str] = {"origin", "upstream"}

        if self.common_dir:
            self._expand_git_context()

    def _expand_git_context(self) -> None:
        remotes_out = run_git(self.main_root, ["remote"])
        if remotes_out:
            for line in remotes_out.splitlines():
                if line.strip():
                    self.remotes.add(line.strip())

        for wt_real, wt_branch in parse_worktrees(self.main_root):
            dir_hit = any(is_under(wt_real, d) for d in self.dirs_abs)
            branch_hit = bool(wt_branch and wt_branch in self.branches)
            if dir_hit or branch_hit:
                self.dirs_abs.add(wt_real)
                if is_under(wt_real, self.main_root) and wt_real != self.main_root:
                    self.dirs_rel.add(os.path.relpath(wt_real, self.main_root).replace("\\", "/"))
                if wt_branch:
                    self.branches.add(wt_branch)
                if wt_real != self.main_root and os.path.isdir(wt_real):
                    wt_git_dir = run_git(wt_real, ["rev-parse", "--git-dir"])
                    if wt_git_dir:
                        self.meta_dirs.add(realpath_from(wt_real, wt_git_dir.strip()))

    def check_cwd_and_branch(self, cwd: str) -> Optional[str]:
        cwd_real = os.path.realpath(cwd)
        for d in self.dirs_abs:
            if is_under(cwd_real, d):
                return f"Blocked: working directory is inside protected path `{self._display(d)}`"
        for m in self.meta_dirs:
            if is_under(cwd_real, m):
                return "Blocked: working directory is inside protected git worktree metadata"
        if self.branches:
            cur = run_git(cwd, ["symbolic-ref", "--quiet", "--short", "HEAD"])
            if cur and cur.strip() in self.branches:
                return f"Blocked: active git branch `{cur.strip()}` is protected by sensitive-access policy"
        return None

    def _display(self, abs_path: str) -> str:
        if is_under(abs_path, self.main_root) and abs_path != self.main_root:
            return os.path.relpath(abs_path, self.main_root)
        return abs_path

    def _matches_filename_pattern(self, base: str) -> Optional[str]:
        if base in self.filenames:
            return base
        if not has_glob_meta(base):
            return None
        for fn in self.filenames:
            # Dotfiles only match shell globs that start with a literal dot.
            if fn.startswith(".") and not base.startswith("."):
                continue
            if not fn.startswith(".") and base in ("*", "**", "*.*"):
                continue
            if fnmatch.fnmatchcase(fn, base):
                return fn
        return None

    def _seg_matches(self, seg: str, pat: str) -> bool:
        if pat == "**":
            return True
        if seg.startswith(".") and not pat.startswith("."):
            return False
        return fnmatch.fnmatchcase(seg, pat)

    def _glob_targets_dir(self, pat_parts: List[str], dir_parts: List[str]) -> bool:
        """Return True if a path glob explicitly targets dir_parts or files inside it."""
        if not pat_parts or not dir_parts:
            return False
        # Require at least one concrete/dot-prefixed segment to avoid blocking bare `**` or `*`.
        if all(p in ("*", "**") for p in pat_parts):
            return False

        def match(pi: int, di: int, anchored_match: bool) -> bool:
            if di == len(dir_parts):
                return anchored_match
            if pi == len(pat_parts):
                return False
            pat = pat_parts[pi]
            if pat == "**":
                # Match zero or more segments without counting `**` itself as an anchored hit.
                if match(pi + 1, di, anchored_match):
                    return True
                return match(pi, di + 1, anchored_match)
            if self._seg_matches(dir_parts[di], pat):
                is_specific = pat != "*"
                return match(pi + 1, di + 1, anchored_match or is_specific)
            return False

        return match(0, 0, False)

    def _matches_dir_glob(self, norm_slashes: str, base_cwd: str) -> Optional[str]:
        if not has_glob_meta(norm_slashes):
            return None
        parts = [p for p in norm_slashes.rstrip("/").split("/") if p]
        fixed_parts: List[str] = []
        glob_tail: List[str] = []
        for idx, part in enumerate(parts):
            if has_glob_meta(part):
                glob_tail = parts[idx:]
                break
            fixed_parts.append(part)

        # Normalize fixed prefix relative to base_cwd so `../../.worktrees/dep*` still matches.
        if fixed_parts:
            pref_raw = "/".join(fixed_parts)
            if norm_slashes.startswith("/") and not pref_raw.startswith("/"):
                pref_raw = "/" + pref_raw
            pref_real = realpath_from(base_cwd, pref_raw)
            for d in self.dirs_abs:
                if is_under(pref_real, d):
                    return self._display(d)
            if is_under(pref_real, self.main_root):
                rel_pref = (
                    ""
                    if pref_real == self.main_root
                    else os.path.relpath(pref_real, self.main_root).replace("\\", "/")
                )
                candidate_parts = [p for p in rel_pref.split("/") if p] + glob_tail
            else:
                candidate_parts = [p for p in pref_real.split("/") if p] + glob_tail
        else:
            candidate_parts = glob_tail

        for d_rel in self.dirs_rel:
            dir_parts = [p for p in d_rel.split("/") if p]
            if self._glob_targets_dir(candidate_parts, dir_parts):
                return d_rel
        for d_abs in self.dirs_abs:
            abs_parts = [p for p in d_abs.split("/") if p]
            if self._glob_targets_dir(candidate_parts, abs_parts):
                return self._display(d_abs)
        return None

    def check_path(self, raw: str, base_cwd: str) -> Optional[str]:
        if not isinstance(raw, str) or not raw.strip():
            return None
        token = raw.strip().strip("'\"")
        if not token or token in (".", "..", "/"):
            return None
        norm_slashes = token.replace("\\", "/")
        base = os.path.basename(norm_slashes.rstrip("/"))

        fn_hit = self._matches_filename_pattern(base)
        if fn_hit:
            return f"Blocked: access to protected sensitive file `{fn_hit}`"

        if has_glob_meta(norm_slashes):
            dir_glob_hit = self._matches_dir_glob(norm_slashes, base_cwd)
            if dir_glob_hit:
                return f"Blocked: glob `{token}` targets protected directory `{dir_glob_hit}`"
            return None

        resolved = realpath_from(base_cwd, token)
        if resolved in self.files_abs:
            return f"Blocked: access to protected file `{self._display(resolved)}`"
        for d in self.dirs_abs:
            if is_under(resolved, d):
                return f"Blocked: access to protected directory `{self._display(d)}`"
        for m in self.meta_dirs:
            if is_under(resolved, m):
                return "Blocked: access to protected git worktree metadata"
        git_internal_hit = self._check_git_internal_path(resolved)
        if git_internal_hit:
            return git_internal_hit
        return None

    def _check_git_internal_path(self, resolved: str) -> Optional[str]:
        if not self.common_dir or not self.branches:
            return None
        if not is_under(resolved, self.common_dir):
            return None
        rel = os.path.relpath(resolved, self.common_dir).replace("\\", "/")
        if rel == "objects" or rel.startswith("objects/") or rel == "packed-refs":
            return f"Blocked: direct access to `{rel}` can bypass branch protection"
        for branch in self.branches:
            ref_paths = (
                f"refs/heads/{branch}",
                f"logs/refs/heads/{branch}",
            )
            if rel in ref_paths or (
                rel.endswith(f"/{branch}")
                and (rel.startswith("refs/remotes/") or rel.startswith("logs/refs/remotes/"))
            ):
                return f"Blocked: direct access to git ref metadata for protected branch `{branch}`"
        return None

    def check_branch_token(self, token: str) -> Optional[str]:
        if not self.branches or not token:
            return None
        cleaned = token.strip().strip("'\"")
        if not cleaned or cleaned.startswith("-"):
            return None
        range_parts = re.split(r"\.\.\.|\.\.", cleaned)
        for part in range_parts:
            if not part:
                continue
            rev_side = part.split(":", 1)[0]
            rev_base = re.split(r"[~^@]", rev_side.lstrip("^"), maxsplit=1)[0]
            if not rev_base:
                continue
            for branch in self.branches:
                if rev_base == branch or rev_base == f"refs/heads/{branch}":
                    return f"Blocked: git access to protected branch `{branch}`"
                if re.fullmatch(rf"refs/remotes/[^/]+/{re.escape(branch)}", rev_base):
                    return f"Blocked: git access to protected branch `{branch}`"
                if "/" in rev_base:
                    remote_name, tail = rev_base.split("/", 1)
                    if remote_name in self.remotes and tail == branch:
                        return f"Blocked: git access to protected branch `{branch}`"
        return None

    def check_git_tokens(self, tokens: List[str], sim_cwd: str) -> Optional[str]:
        if not tokens:
            return None
        idx = 1  # tokens[0] is git
        git_cwd = sim_cwd
        while idx < len(tokens):
            tok = tokens[idx]
            if tok in GIT_GLOBAL_VALUE_OPTS:
                if idx + 1 < len(tokens):
                    val = tokens[idx + 1]
                    if tok in ("-C", "--work-tree", "--git-dir"):
                        hit = self.check_path(val, git_cwd)
                        if hit:
                            return hit
                        if tok == "-C":
                            git_cwd = realpath_from(git_cwd, val)
                    idx += 2
                    continue
                break
            matched_eq = False
            for opt in GIT_GLOBAL_VALUE_OPTS:
                if tok.startswith(opt + "="):
                    val = tok.split("=", 1)[1]
                    if opt in ("-C", "--work-tree", "--git-dir"):
                        hit = self.check_path(val, git_cwd)
                        if hit:
                            return hit
                        if opt == "-C":
                            git_cwd = realpath_from(git_cwd, val)
                    matched_eq = True
                    break
            if matched_eq:
                idx += 1
                continue
            if tok.startswith("-"):
                idx += 1
                continue
            break

        if idx >= len(tokens):
            return None
        subcmd = tokens[idx]
        rest = tokens[idx + 1 :]

        if subcmd == "cat-file" and self.branches:
            return "Blocked: `git cat-file` can bypass branch protection"

        if subcmd not in GIT_BRANCH_SUBCMDS:
            return None

        rev_args: List[str] = []
        pathspec_args: List[str] = []
        seen_sep = False
        for arg in rest:
            if arg == "--" and not seen_sep:
                seen_sep = True
                continue
            if seen_sep:
                pathspec_args.append(arg)
            else:
                rev_args.append(arg)

        for p_arg in pathspec_args:
            hit = self.check_path(p_arg, git_cwd)
            if hit:
                return hit

        has_all_scope = False
        has_log_content_flag = False
        skip_next = False
        for i, arg in enumerate(rev_args):
            if skip_next:
                skip_next = False
                continue
            if arg in ("-b", "-B", "-c", "-C", "--source", "--from") and subcmd in (
                "checkout",
                "switch",
                "restore",
                "worktree",
            ):
                if i + 1 < len(rev_args):
                    hit = self.check_branch_token(rev_args[i + 1])
                    if hit:
                        return hit
                    skip_next = True
                continue
            if (
                arg in ("--all", "--branches", "--remotes", "--glob")
                or arg.startswith(("--branches=", "--remotes=", "--glob="))
            ):
                has_all_scope = True
                continue
            if subcmd == "log" and (
                arg in GIT_LOG_CONTENT_FLAGS
                or arg.startswith(("-S", "-G", "--patch=", "--stat=", "--word-diff="))
            ):
                has_log_content_flag = True
                continue
            if arg.startswith("-"):
                if "=" in arg:
                    rhs = arg.split("=", 1)[1]
                    hit = self.check_branch_token(rhs) or self.check_path(rhs, git_cwd)
                    if hit:
                        return hit
                continue

            branch_hit = self.check_branch_token(arg)
            if branch_hit:
                return branch_hit
            # Inspect the path side of `<rev>:<path>` (e.g. `HEAD:.env`).
            if ":" in arg and not arg.startswith(("/", "./", "../")):
                _, colon_path = arg.split(":", 1)
                if colon_path:
                    colon_hit = self.check_path(colon_path, git_cwd)
                    if colon_hit:
                        return colon_hit
            path_hit = self.check_path(arg, git_cwd)
            if path_hit:
                return path_hit

        if has_all_scope and self.branches:
            if subcmd in GIT_ALL_CONTENT_SUBCMDS:
                return f"Blocked: `git {subcmd}` across all branches can expose protected branches"
            if subcmd == "log" and has_log_content_flag:
                return "Blocked: `git log` with all-branch scope and diff/content flags can expose protected branches"

        return None

    def _split_tokens(self, segment: str) -> List[str]:
        try:
            return shlex.split(segment, posix=True)
        except ValueError:
            return re.findall(r"[^\s'\"`]+", segment)

    def _check_inline_code(self, code: str, sim_cwd: str, depth: int) -> Optional[str]:
        if depth < 3 and re.search(r"\bgit\b", code):
            git_hit = self.check_shell_command(code, sim_cwd, depth=depth + 1)
            if git_hit:
                return git_hit
        for m in EMBEDDED_PATH_RE.finditer(code):
            frag = m.group(0)
            hit = self.check_path(frag, sim_cwd)
            if hit:
                return hit
            if ":" in frag:
                hit = self.check_branch_token(frag)
                if hit:
                    return hit
                _, rhs = frag.split(":", 1)
                if rhs:
                    hit = self.check_path(rhs, sim_cwd)
                    if hit:
                        return hit
        return None

    def _check_segment_tokens(
        self, tokens: List[str], sim_cwd: str, depth: int = 0
    ) -> Tuple[Optional[str], str]:
        if not tokens:
            return None, sim_cwd

        start = 0
        while start < len(tokens):
            tok = tokens[start]
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
                rhs = tok.split("=", 1)[1]
                hit = self.check_path(rhs, sim_cwd)
                if hit:
                    return hit, sim_cwd
                start += 1
                continue
            if os.path.basename(tok) in CMD_WRAPPERS:
                start += 1
                continue
            break

        cmd_tokens = tokens[start:]
        if not cmd_tokens:
            return None, sim_cwd

        cmd_name = os.path.basename(cmd_tokens[0])

        if cmd_name in ("cd", "pushd") and len(cmd_tokens) >= 2:
            target = cmd_tokens[1]
            if target != "-":
                hit = self.check_path(target, sim_cwd)
                if hit:
                    return hit, sim_cwd
                return None, realpath_from(sim_cwd, target)

        if cmd_name == "git":
            git_hit = self.check_git_tokens(cmd_tokens, sim_cwd)
            if git_hit:
                return git_hit, sim_cwd

        for idx, tok in enumerate(cmd_tokens):
            if tok in INLINE_CODE_FLAGS and idx + 1 < len(cmd_tokens):
                code_hit = self._check_inline_code(cmd_tokens[idx + 1], sim_cwd, depth)
                if code_hit:
                    return code_hit, sim_cwd
            cleaned = REDIR_PREFIX_RE.sub("", tok)
            if not cleaned:
                continue
            candidates = [cleaned]
            if "=" in cleaned:
                candidates.append(cleaned.split("=", 1)[1])
            for cand in candidates:
                if not cand or cand.startswith("-"):
                    continue
                hit = self.check_path(cand, sim_cwd)
                if hit:
                    return hit, sim_cwd

        return None, sim_cwd

    def check_shell_command(self, command: str, base_cwd: str, depth: int = 0) -> Optional[str]:
        if not isinstance(command, str) or not command.strip() or depth > 3:
            return None

        for inner in extract_subshells(command):
            hit = self.check_shell_command(inner, base_cwd, depth=depth + 1)
            if hit:
                return hit

        sim_cwd = base_cwd
        for seg in split_compound_shell(command):
            tokens = self._split_tokens(seg)
            hit, sim_cwd = self._check_segment_tokens(tokens, sim_cwd, depth=depth)
            if hit:
                return hit
        return None

    def check_patch_text(self, text: str, base_cwd: str) -> Optional[str]:
        if not isinstance(text, str):
            return None
        for line in text.splitlines():
            m = PATCH_FILE_RE.match(line)
            if m:
                path_val = m.group(1) or m.group(2)
                hit = self.check_path(path_val, base_cwd)
                if hit:
                    return hit
            elif line.startswith(("+++ ", "--- ")):
                raw = line[4:].strip().split("\t", 1)[0]
                if raw.startswith(("a/", "b/")):
                    raw = raw[2:]
                if raw != "/dev/null":
                    hit = self.check_path(raw, base_cwd)
                    if hit:
                        return hit
        return None

    def check_generic_value(self, value: Any, base_cwd: str, is_mcp: bool = False) -> Optional[str]:
        if isinstance(value, str):
            hit = self.check_path(value, base_cwd)
            if hit:
                return hit
            if is_mcp:
                for tok in re.findall(r"[^\s'\"]+", value):
                    hit = self.check_path(tok, base_cwd) or self.check_branch_token(tok)
                    if hit:
                        return hit
            return None
        if isinstance(value, list):
            for item in value:
                hit = self.check_generic_value(item, base_cwd, is_mcp=is_mcp)
                if hit:
                    return hit
            return None
        if isinstance(value, dict):
            for k, v in value.items():
                if str(k).lower() in METADATA_KEYS:
                    continue
                hit = self.check_generic_value(v, base_cwd, is_mcp=is_mcp)
                if hit:
                    return hit
        return None

    def inspect_tool_call(self, payload: Dict[str, Any], agent: str, cwd: str) -> Optional[str]:
        event = str(payload.get("hook_event_name") or payload.get("hookEventName") or "")

        if agent == "cursor":
            if event == "beforeReadFile" or ("file_path" in payload and "tool_name" not in payload):
                return self.check_path(str(payload.get("file_path") or ""), cwd)
            if event == "beforeShellExecution" or ("command" in payload and "tool_name" not in payload):
                return self.check_shell_command(str(payload.get("command") or ""), cwd)
            if event == "beforeMCPExecution":
                args = payload.get("tool_input") or payload.get("arguments") or payload
                return self.check_generic_value(args, cwd, is_mcp=True)

        if agent == "antigravity":
            tc = payload.get("toolCall")
            if isinstance(tc, dict):
                tool_name = str(tc.get("name") or "")
                tool_input = tc.get("args") if isinstance(tc.get("args"), dict) else {}
            else:
                tool_name = str(payload.get("tool_name") or "")
                tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        else:
            tool_name = str(payload.get("tool_name") or "")
            raw_input = payload.get("tool_input")
            tool_input = raw_input if isinstance(raw_input, dict) else {"value": raw_input}

        t_lower = tool_name.lower()

        effective_cwd = cwd
        for wd_key in ("cwd", "Cwd", "workdir", "working_directory"):
            wd_val = tool_input.get(wd_key)
            if isinstance(wd_val, str) and wd_val.strip():
                hit = self.check_path(wd_val, cwd)
                if hit:
                    return hit
                effective_cwd = realpath_from(cwd, wd_val)

        if t_lower in SHELL_TOOLS:
            cmd = (
                tool_input.get("command")
                or tool_input.get("CommandLine")
                or tool_input.get("cmd")
                or payload.get("command")
                or ""
            )
            return self.check_shell_command(str(cmd), effective_cwd)

        if t_lower == "apply_patch":
            patch_str = (
                tool_input.get("command")
                or tool_input.get("patch")
                or tool_input.get("input")
                or tool_input.get("value")
                or ""
            )
            return self.check_patch_text(str(patch_str), effective_cwd)

        for key, val in tool_input.items():
            k_lower = str(key).lower()
            if k_lower in PATH_KEYS:
                hit = self.check_generic_value(val, effective_cwd, is_mcp=False)
                if hit:
                    return hit
            elif k_lower in GLOB_KEYS or (k_lower == "pattern" and t_lower in PATH_GLOB_TOOLS):
                hit = self.check_generic_value(val, effective_cwd, is_mcp=False)
                if hit:
                    return hit

        if t_lower.startswith("mcp") or (
            t_lower
            and t_lower not in PATH_GLOB_TOOLS
            and not any(k.lower() in PATH_KEYS for k in tool_input)
        ):
            return self.check_generic_value(tool_input, effective_cwd, is_mcp=t_lower.startswith("mcp"))

        return None


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--agent", required=True)
    parser.add_argument("--scope", default="project", choices=("project", "global"))
    try:
        args, _ = parser.parse_known_args()
    except SystemExit:
        emit_deny("unknown", "Blocked: invalid sensitive-guard CLI arguments")
        return

    agent = args.agent.lower()
    if agent not in ("claude", "codex", "cursor", "antigravity"):
        emit_deny("unknown", f"Blocked: unsupported agent `{args.agent}`")

    try:
        raw_stdin = sys.stdin.read()
        if not raw_stdin.strip():
            emit_deny(agent, "Blocked: empty hook payload (fail-closed)")
        payload = json.loads(raw_stdin)
        if not isinstance(payload, dict):
            emit_deny(agent, "Blocked: hook payload must be a JSON object (fail-closed)")

        cwd = extract_cwd(payload)
        main_root, toplevel, common_dir = resolve_repo_roots(cwd)

        if not main_root:
            candidate_roots: List[str] = []
            for key in ("workspacePaths", "workspace_roots"):
                roots = payload.get(key)
                if isinstance(roots, list):
                    candidate_roots.extend(r for r in roots if isinstance(r, str) and r.strip())
            candidate_roots.append(cwd)
            for root in candidate_roots:
                if os.path.isfile(os.path.join(root, POLICY_REL_PATH)):
                    main_root = os.path.realpath(root)
                    break

        if not main_root:
            emit_pass(agent)

        policy_root = main_root
        policy_path = os.path.join(main_root, POLICY_REL_PATH)
        if not os.path.isfile(policy_path) and toplevel and toplevel != main_root:
            alt_policy = os.path.join(toplevel, POLICY_REL_PATH)
            if os.path.isfile(alt_policy):
                policy_root = toplevel
                policy_path = alt_policy
        if not os.path.isfile(policy_path):
            emit_pass(agent)

        if args.scope == "global" and toplevel and project_hook_installed(toplevel, agent):
            emit_pass(agent)

        policy = load_policy(policy_path)
        ctx = PolicyContext(policy_root, common_dir, policy)

        cwd_hit = ctx.check_cwd_and_branch(cwd)
        if cwd_hit:
            emit_deny(agent, cwd_hit)

        tool_hit = ctx.inspect_tool_call(payload, agent, cwd)
        if tool_hit:
            emit_deny(agent, tool_hit)

        emit_pass(agent)
    except Exception as exc:
        emit_deny(agent, f"Blocked: sensitive-guard error ({exc})")


if __name__ == "__main__":
    main()
