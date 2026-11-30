#!/usr/bin/env python3
"""Zero-dependency structural inspector for Office (DOCX/XLSX/PPTX) and EPUB sources.

Gives an agent ground-truth structure (real heading styles, merged cells, sheet
dimensions, slide titles, TOC/spine) directly from the ZIP/XML archive without
requiring ad-hoc XML scripts. Uses Python stdlib only.

Usage:
  inspect_source.py <source_file> [--max-tables N] [--max-rows N]
"""

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile


W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _text_of(elem):
    return "".join(elem.itertext()).strip()


def _collapse(text, limit=90):
    s = re.sub(r"\s+", " ", text).strip()
    return (s[: limit - 1] + "…") if len(s) > limit else s


def inspect_docx(path, max_tables=20, max_rows=5):
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            print("ERROR: missing word/document.xml", file=sys.stderr)
            return 1

        # Map styleId -> (name, outlineLvl) from styles.xml when available
        style_map = {}
        if "word/styles.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("word/styles.xml"))
            for st in sroot.findall(f".//{W_NS}style"):
                sid = st.attrib.get(f"{W_NS}styleId", "")
                name_el = st.find(f"{W_NS}name")
                sname = name_el.attrib.get(f"{W_NS}val", sid) if name_el is not None else sid
                lvl = None
                ppr = st.find(f"{W_NS}pPr")
                if ppr is not None:
                    ol = ppr.find(f"{W_NS}outlineLvl")
                    if ol is not None and f"{W_NS}val" in ol.attrib:
                        try:
                            lvl = int(ol.attrib[f"{W_NS}val"]) + 1
                        except ValueError:
                            pass
                if lvl is None:
                    m = re.match(r"^(?:heading|标题|title)\s*(\d)?$", sname, re.IGNORECASE)
                    if m:
                        lvl = int(m.group(1)) if m.group(1) else 1
                style_map[sid] = (sname, lvl)

        doc_root = ET.fromstring(zf.read("word/document.xml"))
        body = doc_root.find(f"{W_NS}body")
        if body is None:
            print("EMPTY_DOCX")
            return 0

        headings = []
        tables = []
        para_count = 0
        media_files = [n for n in zf.namelist() if n.startswith("word/media/")]

        for child in body:
            tag = child.tag
            if tag == f"{W_NS}p":
                txt = _collapse(_text_of(child))
                if not txt:
                    continue
                para_count += 1
                ppr = child.find(f"{W_NS}pPr")
                lvl = None
                sname = ""
                if ppr is not None:
                    ol = ppr.find(f"{W_NS}outlineLvl")
                    if ol is not None and f"{W_NS}val" in ol.attrib:
                        try:
                            lvl = int(ol.attrib[f"{W_NS}val"]) + 1
                        except ValueError:
                            pass
                    ps = ppr.find(f"{W_NS}pStyle")
                    if ps is not None:
                        sid = ps.attrib.get(f"{W_NS}val", "")
                        sname, slvl = style_map.get(sid, (sid, None))
                        if lvl is None:
                            lvl = slvl
                if lvl is not None and 1 <= lvl <= 6:
                    headings.append((lvl, sname, txt))
            elif tag == f"{W_NS}tbl":
                rows_info = []
                merges = []
                tr_list = child.findall(f"{W_NS}tr")
                max_cols = 0
                for r_idx, tr in enumerate(tr_list):
                    row_cells = []
                    col_cursor = 0
                    for tc in tr.findall(f"{W_NS}tc"):
                        tcpr = tc.find(f"{W_NS}tcPr")
                        span = 1
                        vmerge = None
                        if tcpr is not None:
                            gs = tcpr.find(f"{W_NS}gridSpan")
                            if gs is not None and f"{W_NS}val" in gs.attrib:
                                try:
                                    span = int(gs.attrib[f"{W_NS}val"])
                                except ValueError:
                                    span = 1
                            vm = tcpr.find(f"{W_NS}vMerge")
                            if vm is not None:
                                vmerge = vm.attrib.get(f"{W_NS}val", "continue")
                        cell_txt = _collapse(_text_of(tc), 35)
                        if span > 1:
                            merges.append(f"r{r_idx+1}c{col_cursor+1}:colspan={span}")
                        if vmerge is not None:
                            merges.append(f"r{r_idx+1}c{col_cursor+1}:vMerge={vmerge}")
                        row_cells.append(cell_txt)
                        col_cursor += span
                    max_cols = max(max_cols, col_cursor)
                    if r_idx < max_rows:
                        rows_info.append(row_cells)
                tables.append((len(tr_list), max_cols, merges, rows_info))

        print(f"FORMAT: docx | paragraphs={para_count} headings={len(headings)} tables={len(tables)} media={len(media_files)}")
        if headings:
            print("HEADINGS:")
            for lvl, sname, txt in headings:
                print(f"  H{lvl} [{sname}] {txt}")
        else:
            print("HEADINGS: none (document uses manual styling instead of Heading styles)")

        if tables:
            print("TABLES:")
            for idx, (nrows, ncols, merges, preview) in enumerate(tables[:max_tables], 1):
                merge_note = f" merges=[{', '.join(merges[:8])}{'…' if len(merges) > 8 else ''}]" if merges else ""
                print(f"  Table {idx}: {nrows}x{ncols}{merge_note}")
                for r in preview:
                    print(f"    | {' | '.join(r)} |")
            if len(tables) > max_tables:
                print(f"  ... ({len(tables) - max_tables} more tables)")
    return 0


def _col_letters_to_idx(ref):
    m = re.match(r"^([A-Z]+)", ref or "")
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def inspect_xlsx(path, max_rows=8):
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        if "xl/workbook.xml" not in names:
            print("ERROR: missing xl/workbook.xml", file=sys.stderr)
            return 1

        # Load shared strings
        shared = []
        if "xl/sharedStrings.xml" in names:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall(f"{S_NS}si"):
                shared.append("".join(si.itertext()))

        # Map r:id -> target path
        rel_map = {}
        if "xl/_rels/workbook.xml.rels" in names:
            rroot = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            for rel in rroot:
                rid = rel.attrib.get("Id")
                tgt = rel.attrib.get("Target", "")
                if rid:
                    norm_tgt = tgt.lstrip("/")
                    rel_map[rid] = norm_tgt if norm_tgt.startswith("xl/") else f"xl/{norm_tgt}"

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        sheets = wb_root.findall(f".//{S_NS}sheet")
        print(f"FORMAT: xlsx | sheets={len(sheets)}")

        for sh in sheets:
            sname = sh.attrib.get("name", "Sheet")
            rid = sh.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id", "")
            spath = rel_map.get(rid, "")
            if spath not in names:
                print(f"  Sheet '{sname}': (worksheet xml not found)")
                continue
            sroot = ET.fromstring(zf.read(spath))
            merges = [mc.attrib.get("ref", "") for mc in sroot.findall(f".//{S_NS}mergeCell") if mc.attrib.get("ref")]
            rows = sroot.findall(f".//{S_NS}sheetData/{S_NS}row")
            merge_note = f" merged=[{', '.join(merges[:10])}{'…' if len(merges) > 10 else ''}]" if merges else ""
            print(f"  Sheet '{sname}': rows={len(rows)}{merge_note}")
            shown = 0
            for row in rows:
                if shown >= max_rows:
                    break
                cells = {}
                max_c = -1
                for c in row.findall(f"{S_NS}c"):
                    ref = c.attrib.get("r", "")
                    ci = _col_letters_to_idx(ref)
                    ctype = c.attrib.get("t", "")
                    val = ""
                    if ctype == "inlineStr":
                        val = _text_of(c)
                    else:
                        v_el = c.find(f"{S_NS}v")
                        if v_el is not None and v_el.text is not None:
                            if ctype == "s":
                                try:
                                    val = shared[int(v_el.text)]
                                except (ValueError, IndexError):
                                    val = v_el.text
                            else:
                                val = v_el.text
                    val = _collapse(val, 30)
                    if val != "":
                        cells[ci] = val
                        max_c = max(max_c, ci)
                if max_c >= 0:
                    vals = [cells.get(i, "") for i in range(min(max_c + 1, 12))]
                    rnum = row.attrib.get("r", "?")
                    print(f"    r{rnum}: | {' | '.join(vals)} |")
                    shown += 1
    return 0


def inspect_pptx(path):
    with zipfile.ZipFile(path, "r") as zf:
        slides = sorted(
            [n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
            key=lambda s: int(re.search(r"slide(\d+)\.xml$", s).group(1)),
        )
        media = [n for n in zf.namelist() if n.startswith("ppt/media/")]
        notes = {
            int(re.search(r"notesSlide(\d+)\.xml$", n).group(1))
            for n in zf.namelist()
            if re.match(r"^ppt/notesSlides/notesSlide\d+\.xml$", n)
        }
        print(f"FORMAT: pptx | slides={len(slides)} media={len(media)}")
        for idx, sp in enumerate(slides, 1):
            root = ET.fromstring(zf.read(sp))
            title = ""
            for sp_el in root.findall(f".//{P_NS}sp"):
                ph = sp_el.find(f".//{P_NS}ph")
                if ph is not None and ph.attrib.get("type", "") in ("title", "ctrTitle"):
                    title = _collapse(_text_of(sp_el), 70)
                    break
            tbls = root.findall(f".//{A_NS}tbl")
            tbl_info = []
            for t in tbls:
                trs = t.findall(f"{A_NS}tr")
                ncols = len(trs[0].findall(f"{A_NS}tc")) if trs else 0
                tbl_info.append(f"{len(trs)}x{ncols}")
            extras = []
            if tbl_info:
                extras.append(f"tables={','.join(tbl_info)}")
            if idx in notes:
                extras.append("notes")
            extra_s = f" ({'; '.join(extras)})" if extras else ""
            print(f"  Slide {idx}: {title or '(untitled)'}{extra_s}")
    return 0


def inspect_epub(path):
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        imgs = [n for n in names if os.path.splitext(n)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")]
        docs = [n for n in names if os.path.splitext(n)[1].lower() in (".xhtml", ".html", ".htm")]
        print(f"FORMAT: epub | chapters={len(docs)} images={len(imgs)}")
        for d in docs[:30]:
            print(f"  {d}")
        if len(docs) > 30:
            print(f"  ... ({len(docs) - 30} more)")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Inspect Office/EPUB document structure via stdlib XML.")
    p.add_argument("source", help="Path to source document (.docx/.xlsx/.pptx/.epub).")
    p.add_argument("--max-tables", type=int, default=20)
    p.add_argument("--max-rows", type=int, default=6)
    args = p.parse_args(argv)

    if not os.path.isfile(args.source):
        print(f"ERROR: file not found: {args.source}", file=sys.stderr)
        return 1

    ext = os.path.splitext(args.source)[1].lstrip(".").lower()
    try:
        if ext == "docx":
            return inspect_docx(args.source, max_tables=args.max_tables, max_rows=args.max_rows)
        if ext == "xlsx":
            return inspect_xlsx(args.source, max_rows=args.max_rows)
        if ext == "pptx":
            return inspect_pptx(args.source)
        if ext == "epub":
            return inspect_epub(args.source)
        print(f"INFO: XML inspector supports .docx/.xlsx/.pptx/.epub (got .{ext}); inspect directly.", file=sys.stderr)
        return 0
    except zipfile.BadZipFile:
        print(f"ERROR: not a valid ZIP/Office archive: {args.source}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
