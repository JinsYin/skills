#!/usr/bin/env python3
"""Deterministic semantic and formatting cleanup for markitdown Markdown output.

Runs before markdownlint-cli2 --fix. Uses Python stdlib only.
All passes are conservative, idempotent, and skip fenced code blocks.

Usage:
  postprocess.py <file.md> [--source <src>] [--source-ext <ext>]
                 [--assets-dir <dir>] [--assets-rel <rel>] [--no-images]
"""

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import unicodedata
import zipfile
from urllib.parse import quote, unquote


FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^[ ]{0,3}#{1,6}\s")
LIST_ITEM_RE = re.compile(r"^\s*([-*+]|\d+[.)])\s")
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
HR_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")

TOC_HEADING_RE = re.compile(
    r"^[ ]{0,3}(?:#{1,6}\s+)?(目\s*录|目\s*錄|table of contents|contents)\s*$",
    re.IGNORECASE,
)
TOC_LEADER_RE = re.compile(
    r"[ \t]*(?:\.{2,}|…+|·{2,}|-{3,}|—+|–+|\t+|[ ]{3,})[ \t]*([0-9]+|[ivxlcdm]+)\s*$",
    re.IGNORECASE,
)
TOC_NUMBERED_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+|第[一二三四五六七八九十百千万\d]+[章节条款部分篇]|"
    r"[一二三四五六七八九十]+、|chapter\s+\d+|appendix\s+[a-z\d]+)",
    re.IGNORECASE,
)

# Full base64 image in Markdown: ![alt](data:image/png;base64,... "title")
MD_DATA_IMG_RE = re.compile(
    r'!\[((?:\\.|[^\]\n])*)\]\(data:image/([a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+?)(?:\s+"([^"]*)")?\)'
)
# Truncated data URI emitted by markitdown without --keep-data-uris
MD_TRUNC_DATA_IMG_RE = re.compile(
    r'!\[((?:\\.|[^\]\n])*)\]\(data:image/[^)\s]*\.\.\.(?:\s+"([^"]*)")?\)'
)
# Inline HTML <img> with data:image
HTML_DATA_IMG_RE = re.compile(
    r'<img\b([^>]*?)\bsrc=["\'](data:image/[^"\']+)["\']([^>]*)>',
    re.IGNORECASE,
)
HTML_ALT_ATTR_RE = re.compile(r'\balt=["\']([^"\']*)["\']', re.IGNORECASE)
# Generic Markdown image link (used for EPUB zip extraction & PPTX --no-images cleanup)
MD_IMG_LINK_RE = re.compile(
    r'!\[((?:\\.|[^\]\n])*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)'
)

MIME_EXT_MAP = {
    "png": "png",
    "jpeg": "jpg",
    "jpg": "jpg",
    "gif": "gif",
    "webp": "webp",
    "bmp": "bmp",
    "svg+xml": "svg",
    "tiff": "tiff",
    "x-emf": "emf",
    "emf": "emf",
    "x-wmf": "wmf",
    "wmf": "wmf",
}

GENERIC_ALT_RE = re.compile(r"^(?:image|img|picture|图形|图片)?\s*\d*$", re.IGNORECASE)

# Bullets from PDF/Word fonts (Wingdings, Symbol, Unicode geometric shapes)
TOP_BULLET_RE = re.compile(
    r"^([ \t]*)[•●■◆➢➣➤\uf0b7\uf0d8\uf06c\uf0fc\uf076]\s*(.+)$"
)
SUB_BULLET_RE = re.compile(
    r"^([ \t]*)[◦○▪▫□◇‣⁃\uf0a7\uf0a8]\s*(.+)$"
)

# Protected spans inside a single Markdown line (never unescaped or CJK-spaced inside)
PROTECTED_SPAN_RE = re.compile(
    r"(`+[^`]*?`+)"                  # inline code
    r"|(\$\$[^$]+\$\$|\$[^$\n]+\$)"  # LaTeX math
    r"|(\]\([^)\n]+\))"              # Markdown link/image target
    r"|(<(?:https?://|mailto:)[^>\s]+>)"  # autolink
    r"|(https?://[^\s<>)\]]+)"       # bare URL
    r"|(<[a-zA-Z/][^>\n]*>)"         # HTML tag
)

REF_DEF_RE = re.compile(r"^[ ]{0,3}\[[^\]]+\]:\s+\S+")

CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
CJK_END_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]$")
CJK_START_RE = re.compile(r"^[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")

SENTENCE_END_RE = re.compile(r"[。！？：.!?;；]$")
NEW_BLOCK_START_RE = re.compile(
    r"^(?:"
    r"第[一二三四五六七八九十百千万\d]+[章节条款部分篇]|"
    r"[一二三四五六七八九十]+、|"
    r"[（(][一二三四五六七八九十\d]+[）)]|"
    r"\d+\.\d+|"
    r"(?:图|表|附[录件]|注)\s*[\d：:]|"
    r"(?:Figure|Table|Chapter|Section|Appendix|Note)\s*[\dA-Z:.]"
    r")",
    re.IGNORECASE,
)


def iter_fenced_flags(lines):
    """Return per-line booleans indicating whether each line is inside/on a code fence."""
    flags = []
    fence_char = None
    fence_len = 0
    for ln in lines:
        if fence_char is None:
            m = FENCE_OPEN_RE.match(ln)
            if m:
                marker = m.group(1)
                # CommonMark: backtick info string cannot contain backticks
                rest = ln[m.end():]
                if marker[0] == "`" and "`" in rest:
                    flags.append(False)
                else:
                    fence_char = marker[0]
                    fence_len = len(marker)
                    flags.append(True)
            else:
                flags.append(False)
        else:
            flags.append(True)
            stripped = ln.lstrip(" ")
            indent = len(ln) - len(stripped)
            if indent <= 3 and stripped.startswith(fence_char * fence_len):
                tail = stripped.lstrip(fence_char)
                if tail.strip() == "":
                    fence_char = None
                    fence_len = 0
    return flags


def display_width(text):
    """Estimate terminal/visual width (CJK/Fullwidth = 2, others = 1)."""
    w = 0
    for ch in text:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def normalize_chars(text):
    """Normalize line endings, form feeds, invisible chars, and non-breaking spaces."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]

    lines = text.split("\n")
    flags = iter_fenced_flags(lines)
    out = []
    for ln, in_fence in zip(lines, flags):
        if in_fence:
            out.append(ln)
            continue
        # Form feed (PDF page break) -> clean blank-line separation
        if "\x0c" in ln:
            parts = ln.split("\x0c")
            for idx, part in enumerate(parts):
                cleaned = _clean_line_chars(part)
                if idx > 0:
                    out.append("")
                out.append(cleaned)
        else:
            out.append(_clean_line_chars(ln))
    return out


def _clean_line_chars(ln):
    ln = re.sub(r"[\u200b\u200c\u200d\ufeff\u00ad]", "", ln)
    ln = re.sub(r"[\u00a0\u2002-\u200a]", " ", ln)
    # Strip Chinese Word full-width paragraph indents
    ln = re.sub(r"^\u3000+", "", ln)
    return ln.rstrip(" \t")


def _meaningful_alt(alt):
    cleaned = re.sub(r"\s+", " ", alt).strip()
    if not cleaned or GENERIC_ALT_RE.match(cleaned):
        return ""
    return cleaned


def _omitted_placeholder(alt):
    m_alt = _meaningful_alt(alt)
    return f"[Image: {m_alt}]" if m_alt else ""


def process_images(lines, *, assets_dir, assets_rel, md_path, source_path, source_ext, no_images):
    """Extract embedded data:image URIs (and EPUB images) to assets_dir, or strip broken tags."""
    flags = iter_fenced_flags(lines)
    seen_hashes = {}
    counter = [0]
    encoded_rel = quote(assets_rel, safe="/") if assets_rel else ""

    def save_blob(blob, ext):
        digest = hashlib.sha256(blob).hexdigest()
        if digest in seen_hashes:
            fname = seen_hashes[digest]
            return f"{encoded_rel}/{fname}", os.path.splitext(fname)[0]
        counter[0] += 1
        fname = f"img-{counter[0]:03d}.{ext}"
        os.makedirs(assets_dir, exist_ok=True)
        with open(os.path.join(assets_dir, fname), "wb") as img_f:
            img_f.write(blob)
        seen_hashes[digest] = fname
        return f"{encoded_rel}/{fname}", os.path.splitext(fname)[0]

    def replace_md_data(m):
        alt, subtype, b64_data, title = m.group(1), m.group(2), m.group(3), m.group(4)
        if no_images or not assets_dir:
            return _omitted_placeholder(alt)
        try:
            blob = base64.b64decode(re.sub(r"\s+", "", b64_data), validate=False)
        except Exception:
            return _omitted_placeholder(alt)
        if not blob:
            return _omitted_placeholder(alt)
        ext = MIME_EXT_MAP.get(subtype.lower(), "bin")
        rel_link, stem = save_blob(blob, ext)
        alt_out = _meaningful_alt(alt) or stem
        title_part = f' "{title}"' if title else ""
        return f"![{alt_out}]({rel_link}{title_part})"

    def replace_trunc_data(m):
        return _omitted_placeholder(m.group(1))

    def replace_html_img(m):
        before, src, after = m.group(1), m.group(2), m.group(3)
        attrs = before + " " + after
        alt_m = HTML_ALT_ATTR_RE.search(attrs)
        alt = alt_m.group(1) if alt_m else ""
        if no_images or not assets_dir or ";base64," not in src or src.endswith("..."):
            return _omitted_placeholder(alt)
        header, payload = src.split(";base64,", 1)
        subtype = header.split("/", 1)[1] if "/" in header else "png"
        try:
            blob = base64.b64decode(re.sub(r"\s+", "", payload), validate=False)
        except Exception:
            return _omitted_placeholder(alt)
        if not blob:
            return _omitted_placeholder(alt)
        ext = MIME_EXT_MAP.get(subtype.lower(), "bin")
        rel_link, stem = save_blob(blob, ext)
        alt_out = _meaningful_alt(alt) or stem
        return f"![{alt_out}]({rel_link})"

    # Optional EPUB zip index
    epub_zf = None
    epub_names = {}
    epub_basenames = {}
    if source_ext == "epub" and source_path and os.path.isfile(source_path) and not no_images and assets_dir:
        try:
            epub_zf = zipfile.ZipFile(source_path, "r")
            for name in epub_zf.namelist():
                norm = name.lstrip("/")
                epub_names[norm] = name
                base = os.path.basename(norm)
                epub_basenames.setdefault(base, []).append(name)
        except Exception:
            epub_zf = None

    md_dir = os.path.dirname(os.path.abspath(md_path))

    def replace_other_img(m):
        alt, target, title = m.group(1), m.group(2), m.group(3)
        if target.startswith(("http://", "https://", "data:")):
            return m.group(0)
        if encoded_rel and target.startswith(encoded_rel + "/"):
            return m.group(0)
        if epub_zf is not None:
            clean_target = unquote(target).lstrip("./")
            while clean_target.startswith("../"):
                clean_target = clean_target[3:]
            member = epub_names.get(clean_target)
            if member is None:
                # Match suffix in zip paths (e.g., OEBPS/images/foo.png)
                for norm, orig in epub_names.items():
                    if norm.endswith("/" + clean_target):
                        member = orig
                        break
            if member is None:
                cands = epub_basenames.get(os.path.basename(clean_target), [])
                if len(cands) == 1:
                    member = cands[0]
            if member is not None:
                try:
                    blob = epub_zf.read(member)
                except Exception:
                    blob = b""
                if blob:
                    ext = os.path.splitext(member)[1].lstrip(".").lower() or "png"
                    rel_link, stem = save_blob(blob, ext)
                    alt_out = _meaningful_alt(alt) or stem
                    title_part = f' "{title}"' if title else ""
                    return f"![{alt_out}]({rel_link}{title_part})"
        if source_ext == "pptx" and no_images and "/" not in target:
            if not os.path.exists(os.path.join(md_dir, target)):
                return _omitted_placeholder(alt)
        return m.group(0)

    out = []
    try:
        for ln, in_fence in zip(lines, flags):
            if in_fence:
                out.append(ln)
                continue
            if "data:image/" in ln:
                ln = MD_DATA_IMG_RE.sub(replace_md_data, ln)
                ln = MD_TRUNC_DATA_IMG_RE.sub(replace_trunc_data, ln)
                ln = HTML_DATA_IMG_RE.sub(replace_html_img, ln)
            if (epub_zf is not None or (source_ext == "pptx" and no_images)) and "![" in ln:
                ln = MD_IMG_LINK_RE.sub(replace_other_img, ln)
            out.append(ln)
    finally:
        if epub_zf is not None:
            epub_zf.close()
    return out


def _transform_unprotected(line, fn):
    """Apply fn(segment) only to parts of line outside code spans, URLs, math, and HTML tags."""
    if REF_DEF_RE.match(line):
        return line
    parts = []
    pos = 0
    for m in PROTECTED_SPAN_RE.finditer(line):
        if m.start() > pos:
            parts.append(fn(line[pos:m.start()]))
        parts.append(m.group(0))
        pos = m.end()
    if pos < len(line):
        parts.append(fn(line[pos:]))
    return "".join(parts)


def _unescape_segment(seg, is_line_start):
    # Intraword underscores (e.g., foo\_bar -> foo_bar)
    prev = None
    while prev != seg:
        prev = seg
        seg = re.sub(r"(?<=[A-Za-z0-9])\\_(?=[A-Za-z0-9])", "_", seg)
    # Version/section dots (1\.1 -> 1.1)
    seg = re.sub(r"(?<=\d)\\\.(?=\d)", ".", seg)
    if is_line_start:
        # Preserve leading list/heading escapes ("1\. ", "\- ", "\# ") at start of line
        m_lead = re.match(r"^(\s*(?:\d+\\\.|\\-|\\#)(?=\s|$))(.*)$", seg)
        if m_lead:
            prefix, rest = m_lead.group(1), m_lead.group(2)
            seg = prefix + rest.replace(r"\.", ".").replace(r"\-", "-").replace(r"\#", "#")
        else:
            seg = seg.replace(r"\.", ".").replace(r"\-", "-").replace(r"\#", "#")
    else:
        seg = seg.replace(r"\.", ".").replace(r"\-", "-").replace(r"\#", "#")
    seg = re.sub(r"\\([()&+])", r"\1", seg)
    seg = re.sub(r"\\!(?!\[)", "!", seg)
    # Unescape brackets when not forming a Markdown link/image
    seg = re.sub(r"\\\[([^\[\]\n]*?)\\\](?!\s*[\(\[])", r"[\1]", seg)
    return seg


def _fix_emphasis_segment(seg):
    # Empty bold markers (****)
    seg = re.sub(r"(?<!\*)\*{4}(?!\*)", "", seg)
    # Merge adjacent bold runs split by Word XML (**foo****bar** -> **foobar**)
    prev = None
    while prev != seg:
        prev = seg
        seg = re.sub(r"\*\*([^*\n]+?)\*\*\*\*([^*\n]+?)\*\*", r"**\1\2**", seg)
    # Move stray inner spaces outside **...** (CommonMark fails to render ** text **)
    seg = re.sub(r"\*\*[ \t]+([^*\n]+?)[ \t]+\*\*", r" **\1** ", seg)
    seg = re.sub(r"\*\*[ \t]+([^*\n]+?)\*\*", r" **\1**", seg)
    seg = re.sub(r"\*\*([^*\n]+?)[ \t]+\*\*", r"**\1** ", seg)
    return seg


def clean_artifacts(lines, *, source_ext):
    """Strip Word anchors, styling tags, markdownify over-escaping, broken bold, and PPTX comments."""
    flags = iter_fenced_flags(lines)
    out = []
    i = 0
    n = len(lines)

    while i < n:
        ln = lines[i]
        if flags[i]:
            out.append(ln)
            i += 1
            continue

        # PPTX slide marker normalization
        if source_ext == "pptx":
            m_slide = re.match(r"^\s*<!--\s*Slide number:\s*(\d+)\s*-->\s*$", ln)
            if m_slide:
                slide_num = int(m_slide.group(1))
                if slide_num > 1:
                    out.extend(["", "---", ""])
                # Look ahead for slide title heading (# Title)
                j = i + 1
                while j < n and lines[j].strip() == "":
                    j += 1
                if j < n and not flags[j] and re.match(r"^#\s+(.+)$", lines[j]):
                    title = re.match(r"^#\s+(.+)$", lines[j]).group(1).strip()
                    out.append(f"## Slide {slide_num}: {title}")
                    i = j + 1
                else:
                    out.append(f"## Slide {slide_num}")
                    i += 1
                continue
            if re.match(r"^###\s+Notes:\s*$", ln):
                out.append("### Notes")
                i += 1
                continue

        # Strip empty Word bookmarks/anchors & empty style tags
        ln = re.sub(r'<a\b[^>]*(?:\bid|\bname)=[^>]*>\s*</a>', "", ln, flags=re.IGNORECASE)
        ln = re.sub(r"<(?:span|div|font|p)\b[^>]*>\s*</(?:span|div|font|p)>", "", ln, flags=re.IGNORECASE)
        prev = None
        while prev != ln:
            prev = ln
            ln = re.sub(
                r"<(?:span|font)\b[^>]*>([^<]*)</(?:span|font)>",
                r"\1",
                ln,
                flags=re.IGNORECASE,
            )

        # Outside tables: expand <br> runs into line/paragraph breaks
        if not TABLE_ROW_RE.match(ln) and re.search(r"<br\s*/?>", ln, flags=re.IGNORECASE):
            ln = re.sub(r"(?:\s*<br\s*/?>\s*){2,}", "\n\n", ln, flags=re.IGNORECASE)
            ln = re.sub(r"\s*<br\s*/?>\s*", "\n", ln, flags=re.IGNORECASE)
            for sub in ln.split("\n"):
                out.append(_clean_inline_markdown(sub))
            i += 1
            continue

        out.append(_clean_inline_markdown(ln))
        i += 1
    return out


def _collapse_tracked_cjk(seg):
    # Collapse PDF tracked/justified CJK single spaces (3+ isolated CJK chars: "第 一 章" -> "第一章")
    return re.sub(
        r"(?<![\u4e00-\u9fff])[\u4e00-\u9fff](?:[ ][\u4e00-\u9fff]){2,}(?![\u4e00-\u9fff])",
        lambda m: m.group(0).replace(" ", ""),
        seg,
    )


def _clean_inline_markdown(ln):
    if not ln or HR_RE.match(ln):
        return ln
    m_orig = re.match(r"^([ \t]*)(.*)$", ln)
    orig_lead, orig_body = (m_orig.group(1), m_orig.group(2)) if m_orig else ("", ln)
    # Track first segment so line-start syntax stays protected
    first = [True]

    def _apply(seg):
        is_start = first[0]
        first[0] = False
        seg = _unescape_segment(seg, is_start)
        seg = _fix_emphasis_segment(seg)
        if CJK_CHAR_RE.search(seg):
            seg = _collapse_tracked_cjk(seg)
        return seg

    cleaned_body = _transform_unprotected(orig_body, _apply)
    if not TABLE_ROW_RE.match(ln):
        cleaned_body = re.sub(r"[ ]{2,}", " ", cleaned_body).strip()
    return orig_lead + cleaned_body


def normalize_bullets(lines):
    """Convert PDF/Word private-use and Unicode bullet glyphs into Markdown list items."""
    flags = iter_fenced_flags(lines)
    out = []
    prev_was_list = False
    for ln, in_fence in zip(lines, flags):
        if in_fence:
            out.append(ln)
            prev_was_list = False
            continue
        m_top = TOP_BULLET_RE.match(ln)
        if m_top:
            out.append(f"{m_top.group(1)}- {m_top.group(2).strip()}")
            prev_was_list = True
            continue
        m_sub = SUB_BULLET_RE.match(ln)
        if m_sub:
            indent = m_sub.group(1)
            if not indent and prev_was_list:
                indent = "  "
            out.append(f"{indent}- {m_sub.group(2).strip()}")
            prev_was_list = True
            continue
        if LIST_ITEM_RE.match(ln):
            prev_was_list = True
        elif ln.strip() == "":
            pass
        else:
            prev_was_list = False
        out.append(ln)
    return out


def _is_plain_prose(ln):
    s = ln.strip()
    if not s:
        return False
    if ln.startswith("    ") or ln.startswith("\t"):
        return False
    if HEADING_RE.match(ln) or LIST_ITEM_RE.match(ln) or TABLE_ROW_RE.match(ln) or HR_RE.match(ln):
        return False
    if s.startswith((">", "![", "<", "```", "~~~")):
        return False
    return True


def unwrap_lines(lines, *, source_ext):
    """Rejoin English hyphenated line breaks and (for PDFs) hard-wrapped prose lines."""
    flags = iter_fenced_flags(lines)
    out = []
    i = 0
    n = len(lines)

    while i < n:
        ln = lines[i]
        if flags[i] or not _is_plain_prose(ln):
            out.append(ln)
            i += 1
            continue

        buf = ln
        while i + 1 < n and not flags[i + 1] and _is_plain_prose(lines[i + 1]):
            cur_s = buf.rstrip()
            nxt_s = lines[i + 1].strip()
            # Rule 1 (all formats): English word hyphenated across line end
            if re.search(r"[A-Za-z]{2,}-$", cur_s) and re.match(r"^[a-z]{2,}", nxt_s):
                buf = cur_s[:-1] + nxt_s
                i += 1
                continue
            # Rule 2 (PDF only): conservative hard-wrap join
            if (
                source_ext == "pdf"
                and display_width(cur_s.strip()) >= 36
                and not SENTENCE_END_RE.search(cur_s)
                and not NEW_BLOCK_START_RE.match(nxt_s)
                and not TOC_LEADER_RE.search(cur_s)
                and not TOC_LEADER_RE.search(nxt_s)
            ):
                sep = "" if (CJK_END_RE.search(cur_s) and CJK_START_RE.match(nxt_s)) else " "
                buf = cur_s + sep + nxt_s
                i += 1
                continue
            break

        out.append(buf)
        i += 1
    return out


def _split_table_cells(line):
    """Split a Markdown table row into cells, respecting escaped pipes and inline code."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    cells = []
    cur = []
    in_code = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and not in_code:
            cur.append(s[i : i + 2])
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            cur.append(ch)
            i += 1
            continue
        if ch == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _is_sep_row(cells):
    return bool(cells) and all(re.match(r"^:?-+:?$", c) for c in cells)


def _norm_sep_cell(cell):
    left = cell.startswith(":")
    right = cell.endswith(":")
    if left and right:
        return ":---:"
    if left:
        return ":---"
    if right:
        return "---:"
    return "---"


def _clean_table_cell(cell, *, is_xlsx, is_header):
    cell = re.sub(r"\s*<br\s*/?>\s*", "<br>", cell, flags=re.IGNORECASE)
    cell = re.sub(r"(?:<br>){2,}", "<br>", cell)
    cell = re.sub(r"^(?:<br>)+|(?:<br>)+$", "", cell).strip()
    if is_xlsx:
        if cell == "NaN":
            cell = ""
        if is_header and re.match(r"^Unnamed:\s*\d+$", cell):
            cell = ""
    return cell


def normalize_tables(lines, *, source_ext):
    """Normalize GFM pipe tables: drop empty rows, clean Excel NaN/Unnamed, align column counts."""
    flags = iter_fenced_flags(lines)
    is_xlsx = source_ext in ("xlsx", "xls")
    out = []
    i = 0
    n = len(lines)

    while i < n:
        if flags[i] or not TABLE_ROW_RE.match(lines[i]):
            out.append(lines[i])
            i += 1
            continue

        # Collect contiguous table block
        j = i
        raw_rows = []
        while j < n and not flags[j] and TABLE_ROW_RE.match(lines[j]):
            raw_rows.append(_split_table_cells(lines[j]))
            j += 1

        # Clean cells and identify separator row
        cleaned_rows = []
        sep_idx = None
        for idx, row in enumerate(raw_rows):
            if _is_sep_row(row):
                if sep_idx is None:
                    sep_idx = len(cleaned_rows)
                cleaned_rows.append(row)
                continue
            is_header = idx == 0
            c_row = [_clean_table_cell(c, is_xlsx=is_xlsx, is_header=is_header) for c in row]
            # Keep empty header row temporarily if separator follows (may promote first data row)
            if all(c == "" for c in c_row) and not (idx == 0 and len(raw_rows) > 1 and _is_sep_row(raw_rows[1])):
                continue
            cleaned_rows.append(c_row)

        if not cleaned_rows:
            i = j
            continue

        # If header row is all empty (common in DOCX without tblHeader & XLSX with blank row 1),
        # promote first data row to header; drop table if no non-empty rows remain.
        if sep_idx == 1 and all(c == "" for c in cleaned_rows[0]):
            if len(cleaned_rows) > 2:
                cleaned_rows[0] = cleaned_rows.pop(2)
            else:
                i = j
                continue

        # Pad all rows to consistent column count
        max_cols = max(len(r) for r in cleaned_rows)
        norm_rows = []
        for idx, row in enumerate(cleaned_rows):
            if idx == sep_idx:
                r = [_norm_sep_cell(c) for c in row]
                r.extend(["---"] * (max_cols - len(r)))
            else:
                r = list(row) + [""] * (max_cols - len(row))
            norm_rows.append(r)

        # For XLSX: drop columns empty across all non-separator rows
        if is_xlsx and norm_rows:
            non_sep = [r for idx, r in enumerate(norm_rows) if idx != sep_idx]
            if non_sep:
                keep_cols = [c for c in range(max_cols) if any(r[c] != "" for r in non_sep)]
                if keep_cols and len(keep_cols) < max_cols:
                    norm_rows = [[r[c] for c in keep_cols] for r in norm_rows]
                elif not keep_cols:
                    i = j
                    continue

        # Ensure blank line before/after table block
        if out and out[-1].strip() != "":
            out.append("")
        for r in norm_rows:
            out.append("| " + " | ".join(r) + " |")
        if j < n and lines[j].strip() != "":
            out.append("")
        i = j

    return out


def _is_substantial_json(parsed, line_count):
    """Avoid fencing standalone citations like [1], [1, 2], {} or []."""
    if isinstance(parsed, dict):
        return len(parsed) > 0
    if isinstance(parsed, list):
        if any(isinstance(item, dict) for item in parsed):
            return True
        return line_count >= 2 and len(parsed) >= 2
    return False


def fence_json_blocks(lines):
    """Wrap bare, valid JSON objects/arrays in ```json fences (string-aware bracket tracking)."""
    flags = iter_fenced_flags(lines)
    out = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not flags[i] and stripped[:1] in "{[":
            depth = 0
            in_str = False
            escape = False
            j = i
            block_end = None
            while j < n and not flags[j]:
                for ch in lines[j]:
                    if in_str:
                        if escape:
                            escape = False
                        elif ch == "\\":
                            escape = True
                        elif ch == '"':
                            in_str = False
                    else:
                        if ch == '"':
                            in_str = True
                        elif ch in "{[":
                            depth += 1
                        elif ch in "}]":
                            depth -= 1
                if not in_str and depth <= 0:
                    if depth == 0:
                        candidate = "\n".join(lines[i : j + 1]).strip()
                        try:
                            parsed = json.loads(candidate)
                            if _is_substantial_json(parsed, j - i + 1):
                                block_end = j
                        except ValueError:
                            block_end = None
                    break
                j += 1

            if block_end is not None:
                if out and out[-1].strip() != "":
                    out.append("")
                out.append("```json")
                out.extend(lines[i : block_end + 1])
                out.append("```")
                if block_end + 1 < n and lines[block_end + 1].strip() != "":
                    out.append("")
                i = block_end + 1
                continue

        out.append(line)
        i += 1
    return out


def _has_toc_signal(stripped):
    if TOC_LEADER_RE.search(stripped):
        return True
    if LIST_ITEM_RE.match(stripped):
        return True
    if TOC_NUMBERED_RE.match(stripped) and len(stripped) <= 90:
        return True
    return False


def _is_toc_stop_line(line):
    stripped = line.strip()
    if HEADING_RE.match(line) or TABLE_ROW_RE.match(line) or HR_RE.match(line):
        return True
    if len(stripped) > 100:
        return True
    if SENTENCE_END_RE.search(stripped) and not TOC_LEADER_RE.search(stripped):
        return True
    return False


def reformat_toc(lines):
    """Turn TOC entries after a Contents/目录 heading into a Markdown list without eating body text."""
    flags = iter_fenced_flags(lines)
    out = []
    i = 0
    n = len(lines)

    while i < n:
        if not flags[i] and TOC_HEADING_RE.match(lines[i]):
            j = i + 1
            raw_block = []
            signal_count = 0
            non_signal_streak = 0
            while j < n and not flags[j]:
                ln = lines[j]
                stripped = ln.strip()
                if stripped == "":
                    raw_block.append((j, ln, "blank"))
                    j += 1
                    continue
                if _is_toc_stop_line(ln):
                    break
                if _has_toc_signal(stripped):
                    signal_count += 1
                    non_signal_streak = 0
                    raw_block.append((j, ln, "toc"))
                else:
                    non_signal_streak += 1
                    if signal_count > 0 and non_signal_streak >= 2:
                        # Roll back trailing non-TOC lines so body text stays untouched
                        while raw_block and raw_block[-1][2] != "toc":
                            raw_block.pop()
                        j = raw_block[-1][0] + 1 if raw_block else i + 1
                        break
                    if len(stripped) <= 80:
                        raw_block.append((j, ln, "short"))
                    else:
                        break
                j += 1

            # Trim trailing blanks/non-toc lines
            while raw_block and raw_block[-1][2] == "blank":
                raw_block.pop()
            if raw_block:
                end_idx = raw_block[-1][0] + 1
            else:
                end_idx = i + 1

            if signal_count >= 2:
                # Promote bare TOC line to H2 if it had no # prefix, and collapse "目 录" -> "目录"
                toc_head = re.sub(r"目\s+([录錄])", r"目\1", lines[i].strip())
                if not HEADING_RE.match(lines[i]):
                    toc_head = f"## {toc_head}"
                out.append(toc_head)
                out.append("")
                for _, ln, kind in raw_block:
                    if kind == "blank":
                        continue
                    stripped = ln.strip()
                    if LIST_ITEM_RE.match(ln):
                        entry = TOC_LEADER_RE.sub(r" \1", ln)
                        out.append(entry)
                    else:
                        entry = TOC_LEADER_RE.sub(r" \1", stripped)
                        entry = re.sub(r"\s{2,}", " ", entry).strip()
                        out.append(f"- {entry}")
                out.append("")
                i = end_idx
                continue

        out.append(lines[i])
        i += 1
    return out


def _space_cjk_segment(seg):
    # Unambiguous Chinese full-width punctuation: parentheses containing CJK
    seg = re.sub(
        r"\(([^()\n]*[\u4e00-\u9fff][^()\n]*)\)",
        lambda m: f"（{m.group(1).strip()}）",
        seg,
    )
    # Half-width punctuation immediately following CJK char or Chinese closing bracket
    punct_map = {",": "，", ";": "；", ":": "：", "?": "？", "!": "！"}
    seg = re.sub(
        r"(?<=[\u4e00-\u9fff）》」】”])([,;:])(?!//)",
        lambda m: punct_map[m.group(1)],
        seg,
    )
    seg = re.sub(r"(?<=[\u4e00-\u9fff）》」】”])\?", "？", seg)
    seg = re.sub(r"(?<=[\u4e00-\u9fff）》」】”])!(?!\[)", "！", seg)
    # Sentence-ending half-width period directly after CJK (not ellipsis .. or file.ext)
    seg = re.sub(r"(?<=[\u4e00-\u9fff])\.(?=$|\s|[\u4e00-\u9fff])", "。", seg)
    # Remove stray spaces adjacent to full-width punctuation
    seg = re.sub(r"[ \t]+([，。！？：；、）》」】])", r"\1", seg)
    seg = re.sub(r"([（《「【])[ \t]+", r"\1", seg)
    seg = re.sub(r"([，。！？：；、])[ \t]+(?=[\u4e00-\u9fffA-Za-z0-9`])", r"\1", seg)
    # Space between CJK and ASCII letter/digit
    seg = re.sub(r"([\u4e00-\u9fff])([A-Za-z0-9])", r"\1 \2", seg)
    seg = re.sub(r"([A-Za-z0-9])([\u4e00-\u9fff])", r"\1 \2", seg)
    # Restore Chinese ordinal exception per doc-style (e.g., 第3章, 第12条)
    seg = re.sub(r"第 (\d+) ([章节条款回步项册卷篇节])", r"第\1\2", seg)
    return seg


def clean_heading_punctuation(lines):
    """Strip trailing colon/comma/semicolon/period on ATX headings (prevents MD026)."""
    flags = iter_fenced_flags(lines)
    out = []
    for ln, in_fence in zip(lines, flags):
        if not in_fence and HEADING_RE.match(ln):
            m = re.match(r"^([ ]{0,3}#{1,6}\s+)(.+?)\s*$", ln)
            if m:
                prefix, title = m.group(1), m.group(2)
                # Preserve ellipsis (...) and question/exclamation headings
                if not title.endswith("..."):
                    title = re.sub(r"(?<!\.)[:：;；,，。\.]+$", "", title).strip()
                ln = prefix + title
        out.append(ln)
    return out


def apply_cjk_typography(lines):
    """Apply tracked-space collapse, unambiguous Chinese punctuation, and CJK spacing."""
    if not any(CJK_CHAR_RE.search(ln) for ln in lines):
        return lines
    flags = iter_fenced_flags(lines)
    out = []
    for ln, in_fence in zip(lines, flags):
        if in_fence or not CJK_CHAR_RE.search(ln):
            out.append(ln)
            continue
        # Preserve table pipe spacing cleanly while transforming cell text
        spaced = _transform_unprotected(ln, _space_cjk_segment)
        # Add space between CJK and inline code backticks (outside fenced code)
        if "`" in spaced and not REF_DEF_RE.match(spaced):
            spaced = re.sub(r"([\u4e00-\u9fff])(`[^`\n]+`)", r"\1 \2", spaced)
            spaced = re.sub(r"(`[^`\n]+`)([\u4e00-\u9fff])", r"\1 \2", spaced)
        out.append(spaced)
    return out


def compute_stats(lines):
    """Return concise structural triage counts (outside code fences)."""
    flags = iter_fenced_flags(lines)
    headings = 0
    tables = 0
    images = 0
    in_table = False
    for ln, in_fence in zip(lines, flags):
        if in_fence:
            in_table = False
            continue
        if HEADING_RE.match(ln):
            headings += 1
        if TABLE_ROW_RE.match(ln):
            if not in_table:
                tables += 1
                in_table = True
        else:
            in_table = False
        images += len(MD_IMG_LINK_RE.findall(ln))
    return {
        "lines": len(lines),
        "headings": headings,
        "tables": tables,
        "images": images,
    }


def normalize_spacing(lines):
    """Collapse consecutive blank lines (outside code fences) and trim leading/trailing blanks."""
    flags = iter_fenced_flags(lines)
    out = []
    blank_run = 0
    for ln, in_fence in zip(lines, flags):
        if in_fence:
            blank_run = 0
            out.append(ln)
            continue
        if ln.strip() == "":
            blank_run += 1
            if blank_run == 1:
                out.append("")
        else:
            blank_run = 0
            out.append(ln)

    while out and out[0].strip() == "":
        out.pop(0)
    while out and out[-1].strip() == "":
        out.pop()
    return out


def postprocess_text(
    text,
    *,
    md_path="output.md",
    source_path=None,
    source_ext="",
    assets_dir=None,
    assets_rel=None,
    no_images=False,
):
    ext = (source_ext or "").lstrip(".").lower()
    lines = normalize_chars(text)
    lines = process_images(
        lines,
        assets_dir=assets_dir,
        assets_rel=assets_rel,
        md_path=md_path,
        source_path=source_path,
        source_ext=ext,
        no_images=no_images,
    )
    lines = clean_artifacts(lines, source_ext=ext)
    lines = normalize_bullets(lines)
    lines = unwrap_lines(lines, source_ext=ext)
    lines = normalize_tables(lines, source_ext=ext)
    lines = fence_json_blocks(lines)
    lines = reformat_toc(lines)
    lines = apply_cjk_typography(lines)
    lines = clean_heading_punctuation(lines)
    lines = normalize_spacing(lines)
    return ("\n".join(lines) + "\n") if lines else ""


def parse_args(argv):
    p = argparse.ArgumentParser(description="Clean up markitdown Markdown output.")
    p.add_argument("file", help="Path to Markdown file (modified in place).")
    p.add_argument("--source", default=None, help="Path to original source document.")
    p.add_argument("--source-ext", default="", help="Lowercase extension of source document.")
    p.add_argument("--assets-dir", default=None, help="Directory to write extracted images.")
    p.add_argument("--assets-rel", default=None, help="Relative path prefix for image links.")
    p.add_argument("--no-images", action="store_true", help="Strip data:image tags without extracting.")
    p.add_argument("--print-stats", action="store_true", help="Print structural triage stats to stdout.")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    with open(args.file, encoding="utf-8") as f:
        text = f.read()

    source_ext = args.source_ext
    if not source_ext and args.source:
        source_ext = os.path.splitext(args.source)[1].lstrip(".").lower()

    result = postprocess_text(
        text,
        md_path=args.file,
        source_path=args.source,
        source_ext=source_ext,
        assets_dir=args.assets_dir,
        assets_rel=args.assets_rel,
        no_images=args.no_images,
    )

    with open(args.file, "w", encoding="utf-8") as f:
        f.write(result)

    if args.print_stats:
        st = compute_stats(result.splitlines())
        print(
            f"STATS\t{args.file}\tlines={st['lines']} headings={st['headings']} "
            f"tables={st['tables']} images={st['images']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
