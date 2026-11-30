#!/usr/bin/env bash
#
# doc-to-md: Deterministic conversion, image extraction, cleanup, lint, and
# source structure inspection.
#
# Usage:
#   convert.sh [--force] [--no-lint] [--no-images] [-r|--recursive] [-o|--out-dir <dir>] <file_or_dir>...
#   convert.sh --lint-only [-r|--recursive] <file.md|dir>...
#   convert.sh --inspect [--render] <source_file>...
#
# Exit codes:
#   0  All inputs processed cleanly (residual lint warnings are printed)
#   2  Conversion/inspection failed or markitdown missing
#   3  Target .md already exists (without --force) or output filename collision
#   4  No processable inputs

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LINT_CONFIG="${SCRIPT_DIR}/../assets/markdownlint.jsonc"

FORCE=0
DO_LINT=1
DO_IMAGES=1
LINT_ONLY=0
INSPECT=0
RENDER=0
RECURSIVE=0
OUT_DIR=""
INPUTS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force)          FORCE=1; shift ;;
    --no-lint)        DO_LINT=0; shift ;;
    --no-images)      DO_IMAGES=0; shift ;;
    --lint-only)      LINT_ONLY=1; shift ;;
    --inspect)        INSPECT=1; shift ;;
    --render)         RENDER=1; shift ;;
    -r|--recursive)   RECURSIVE=1; shift ;;
    -o|--out-dir)
      if [[ $# -lt 2 ]]; then
        echo "ERROR: $1 requires a directory argument." >&2
        exit 4
      fi
      OUT_DIR="$2"
      shift 2
      ;;
    --) shift; while [[ $# -gt 0 ]]; do INPUTS+=("$1"); shift; done ;;
    -*) echo "ERROR: Unknown option: $1" >&2; exit 4 ;;
    *)  INPUTS+=("$1"); shift ;;
  esac
done

# Run markdownlint-cli2 --fix using literal paths (":path" disables globbing/negation).
# Prints residual warnings plus a compact LINT_CLEAN or LINT_SUMMARY line.
run_lint() {
  local cmd=()
  if command -v markdownlint-cli2 >/dev/null 2>&1; then
    cmd=(markdownlint-cli2)
  elif command -v npx >/dev/null 2>&1; then
    cmd=(npx --yes markdownlint-cli2)
  else
    echo "WARN: neither markdownlint-cli2 nor npx found; skipping lint." >&2
    return 2
  fi

  local targets=() f
  for f in "$@"; do
    targets+=(":$f")
  done

  local tmp_err rc summary
  tmp_err="$(mktemp "${TMPDIR:-/tmp}/doc-to-md-lint.XXXXXX")"
  "${cmd[@]}" --fix --config "$LINT_CONFIG" "${targets[@]}" >/dev/null 2>"$tmp_err"
  rc=$?

  if [[ $rc -eq 0 ]]; then
    rm -f "$tmp_err"
    echo "LINT_CLEAN"
    return 0
  fi

  cat "$tmp_err" >&2
  if command -v python3 >/dev/null 2>&1; then
    summary="$(python3 -B - "$tmp_err" <<'PY'
import collections, re, sys
counts = collections.Counter()
with open(sys.argv[1], encoding="utf-8", errors="replace") as fh:
    for line in fh:
        m = re.search(r"\b(MD\d{3})\b", line)
        if m:
            counts[m.group(1)] += 1
if counts:
    print(" ".join(f"{k}:{v}" for k, v in counts.most_common()))
PY
)"
    [[ -n "$summary" ]] && echo "LINT_SUMMARY	$summary" >&2
  fi
  rm -f "$tmp_err"
  return $rc
}

# ── --inspect mode: dump Office/EPUB XML structure (+ optional soffice PDF) ──
if [[ $INSPECT -eq 1 ]]; then
  if [[ ${#INPUTS[@]} -eq 0 ]]; then
    echo "ERROR: --inspect requires at least one source file." >&2
    exit 4
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is required for --inspect." >&2
    exit 2
  fi
  INSPECT_EXIT=0
  for src in "${INPUTS[@]}"; do
    if [[ ! -f "$src" ]]; then
      echo "WARN: file not found: $src" >&2
      INSPECT_EXIT=2
      continue
    fi
    echo "=== INSPECT: $src ==="
    python3 -B "${SCRIPT_DIR}/inspect_source.py" "$src" || INSPECT_EXIT=2
    if [[ $RENDER -eq 1 ]]; then
      if command -v soffice >/dev/null 2>&1; then
        render_dir="$(mktemp -d "${TMPDIR:-/tmp}/doc-to-md-render.XXXXXX")"
        if soffice "-env:UserInstallation=file://${render_dir}/_profile" --headless --convert-to pdf --outdir "$render_dir" "$src" >/dev/null 2>&1; then
          pdf_out="$(find "$render_dir" -maxdepth 1 -type f -name '*.pdf' | head -n 1)"
          if [[ -n "$pdf_out" ]]; then
            echo "RENDERED_PDF	$pdf_out	(clean up dir: $render_dir)"
          else
            rm -rf "$render_dir"
            echo "WARN: soffice produced no PDF for $src" >&2
          fi
        else
          rm -rf "$render_dir"
          echo "WARN: soffice failed to render $src" >&2
        fi
      else
        echo "WARN: soffice not found; skipping --render (XML structure above still valid)." >&2
      fi
    fi
  done
  exit $INSPECT_EXIT
fi

# ── --lint-only mode: tidy existing .md files without reconverting ───────────
if [[ $LINT_ONLY -eq 1 ]]; then
  MD_FILES=()
  for item in "${INPUTS[@]:-}"; do
    [[ -z "$item" ]] && continue
    if [[ -d "$item" ]]; then
      if [[ $RECURSIVE -eq 1 ]]; then
        while IFS= read -r f; do MD_FILES+=("$f"); done \
          < <(find "$item" -type f -iname '*.md' | sort)
      else
        while IFS= read -r f; do MD_FILES+=("$f"); done \
          < <(find "$item" -maxdepth 1 -type f -iname '*.md' | sort)
      fi
    elif [[ -f "$item" ]]; then
      ext_lc="$(printf '%s' "${item##*.}" | tr '[:upper:]' '[:lower:]')"
      if [[ "$item" == *.* && "$ext_lc" == "md" ]]; then
        MD_FILES+=("$item")
      else
        echo "WARN: skipping non-.md file: $item" >&2
      fi
    else
      echo "WARN: skipping missing path: $item" >&2
    fi
  done

  if [[ ${#MD_FILES[@]} -eq 0 ]]; then
    echo "ERROR: no .md files to lint." >&2
    exit 4
  fi

  run_lint "${MD_FILES[@]}" || true
  exit 0
fi

# ── Conversion mode ──────────────────────────────────────────────────────────
if ! command -v markitdown >/dev/null 2>&1; then
  echo "ERROR: markitdown not found on PATH. Install with: pip install 'markitdown[all]'" >&2
  exit 2
fi

# Supported convertible extensions (excludes .md to prevent self-conversion loops)
SUPPORTED_EXT="pdf docx pptx xlsx xls html htm csv json xml epub msg zip rtf odt txt png jpg jpeg gif bmp tiff webp mp3 wav m4a"

is_supported() {
  local base ext
  base="$(basename "$1")"
  [[ "$base" != *.* || "$base" == .* ]] && return 1
  ext="$(printf '%s' "${base##*.}" | tr '[:upper:]' '[:lower:]')"
  local e
  for e in $SUPPORTED_EXT; do [[ "$ext" == "$e" ]] && return 0; done
  return 1
}

FILES=()
BASES=()
for item in "${INPUTS[@]:-}"; do
  [[ -z "$item" ]] && continue
  if [[ -d "$item" ]]; then
    clean_dir="${item%/}"
    [[ -z "$clean_dir" ]] && clean_dir="/"
    if [[ $RECURSIVE -eq 1 ]]; then
      while IFS= read -r f; do
        if is_supported "$f"; then
          FILES+=("$f")
          BASES+=("$clean_dir")
        fi
      done < <(find "$clean_dir" -type f | sort)
    else
      while IFS= read -r f; do
        if is_supported "$f"; then
          FILES+=("$f")
          BASES+=("$clean_dir")
        fi
      done < <(find "$clean_dir" -maxdepth 1 -type f | sort)
    fi
  elif [[ -f "$item" ]]; then
    base="$(basename "$item")"
    ext_lc=""
    if [[ "$base" == *.* && "$base" != .* ]]; then
      ext_lc="$(printf '%s' "${base##*.}" | tr '[:upper:]' '[:lower:]')"
    fi
    if [[ "$ext_lc" == "md" ]]; then
      echo "INFO: skipping Markdown file: $item" >&2
      continue
    fi
    FILES+=("$item")
    BASES+=("")
  else
    echo "WARN: skipping missing path: $item" >&2
  fi
done

if [[ ${#FILES[@]} -eq 0 ]]; then
  echo "ERROR: no convertible input files found." >&2
  exit 4
fi

EXIT=0
CONVERTED=()
SEEN_OUTS=()

derive_out_path() {
  local src="$1" root_base="$2"
  local src_dir base stem target_dir rel_dir
  src_dir="$(dirname "$src")"
  base="$(basename "$src")"
  if [[ "$base" == *.* && "$base" != .* ]]; then
    stem="${base%.*}"
  else
    stem="$base"
  fi

  if [[ -n "$OUT_DIR" ]]; then
    local clean_out="${OUT_DIR%/}"
    if [[ -n "$root_base" && $RECURSIVE -eq 1 ]]; then
      rel_dir="${src_dir#"$root_base"}"
      rel_dir="${rel_dir#/}"
      if [[ -n "$rel_dir" ]]; then
        target_dir="${clean_out}/${rel_dir}"
      else
        target_dir="$clean_out"
      fi
    else
      target_dir="$clean_out"
    fi
  else
    target_dir="$src_dir"
  fi

  printf '%s\t%s\t%s' "$target_dir" "$stem" "${target_dir}/${stem}.md"
}

is_seen_out() {
  local candidate="$1" s
  for s in "${SEEN_OUTS[@]:-}"; do
    [[ "$s" == "$candidate" ]] && return 0
  done
  return 1
}

for idx in "${!FILES[@]}"; do
  src="${FILES[$idx]}"
  root_base="${BASES[$idx]}"
  base="$(basename "$src")"
  ext_lc=""
  if [[ "$base" == *.* && "$base" != .* ]]; then
    ext_lc="$(printf '%s' "${base##*.}" | tr '[:upper:]' '[:lower:]')"
  fi

  IFS=$'\t' read -r target_dir stem out <<<"$(derive_out_path "$src" "$root_base")"

  if is_seen_out "$out"; then
    echo "COLLISION	$src	$out" >&2
    echo "WARN: output filename collision (multiple sources map to $out); skipping $src" >&2
    [[ $EXIT -eq 0 ]] && EXIT=3
    continue
  fi
  SEEN_OUTS+=("$out")

  if [[ -e "$out" && $FORCE -ne 1 ]]; then
    echo "EXISTS	$out" >&2
    echo "WARN: target exists: $out — confirm with user, then rerun with --force." >&2
    [[ $EXIT -eq 0 ]] && EXIT=3
    continue
  fi

  mkdir -p "$target_dir"

  echo "Converting: $src -> $out"
  if [[ $DO_IMAGES -eq 1 ]]; then
    markitdown --keep-data-uris "$src" -o "$out"
  else
    markitdown "$src" -o "$out"
  fi
  if [[ $? -ne 0 ]]; then
    echo "ERROR: markitdown failed: $src" >&2
    rm -f "$out" 2>/dev/null
    EXIT=2
    continue
  fi

  if command -v python3 >/dev/null 2>&1; then
    pp_args=(
      -B "${SCRIPT_DIR}/postprocess.py" "$out"
      --source "$src"
      --source-ext "$ext_lc"
      --assets-dir "${target_dir}/${stem}_assets"
      --assets-rel "${stem}_assets"
      --print-stats
    )
    if [[ $DO_IMAGES -eq 0 ]]; then
      pp_args+=(--no-images)
    fi
    if ! python3 "${pp_args[@]}"; then
      echo "WARN: postprocess.py failed (kept raw conversion): $out" >&2
    fi
  else
    echo "WARN: python3 not found; skipping deterministic cleanup." >&2
  fi

  non_ws_chars="$(tr -d '[:space:]' < "$out" | wc -c | tr -d ' ')"
  src_bytes="$(wc -c < "$src" | tr -d ' ')"
  if [[ "$non_ws_chars" -eq 0 || ( "$ext_lc" == "pdf" && "$src_bytes" -gt 10240 && "$non_ws_chars" -lt 20 ) ]]; then
    echo "EMPTY_OR_SCANNED	$src	$out" >&2
    echo "WARN: output has almost no text ($non_ws_chars chars) — likely a scanned/image-only document: $src" >&2
  fi

  if [[ -d "${target_dir}/${stem}_assets" ]]; then
    img_count="$(find "${target_dir}/${stem}_assets" -maxdepth 1 -type f | wc -l | tr -d ' ')"
    echo "ASSETS	${target_dir}/${stem}_assets	images=$img_count"
  fi

  CONVERTED+=("$out")
done

if [[ $DO_LINT -eq 1 && ${#CONVERTED[@]} -gt 0 ]]; then
  run_lint "${CONVERTED[@]}" || true
fi

exit $EXIT
