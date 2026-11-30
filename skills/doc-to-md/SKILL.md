---
name: doc-to-md
description: "Convert documents (PDF, DOCX, PPTX, XLSX, HTML, EPUB, RTF, ODT, images, audio) or folders to faithful, clean Markdown with extracted images. Use when converting or extracting non-Markdown files to `.md` (e.g. 'convert PDF/Word/Excel/PPT to md', '把文档转成 Markdown'). Not for editing existing Markdown, authoring new docs, or scraping web URLs."
---

# doc-to-md

Convert documents to **faithful, clean** Markdown beside source (`<stem>.md`, images in `<stem>_assets/`), or under `-o <dir>` if requested.

Run `$SKILL_DIR/scripts/convert.sh` first (`SKILL_DIR` = dir of this `SKILL.md`): extracts embedded images before reading `.md`, cleans converter noise, guards against data loss, prints `STATS` and `LINT_SUMMARY`.

## Workflow

### 1. Convert (overwrite-safe first)

```bash
"$SKILL_DIR/scripts/convert.sh" [-r] [-o <dir>] [--no-images] <file_or_dir>...
```

- Requires `markitdown` on `PATH`; if missing, tell user to run `pip install 'markitdown[all]'` and stop.
- **Exit `3` (`EXISTS` / `COLLISION`)**: list conflicting paths, ask user; rerun `--force` on approved files only, or resolve filename collisions (e.g. `a.pdf` + `a.docx`).
- **Exit `2`**: report failed inputs truthfully; continue with succeeded files. **Exit `4`**: report no convertible inputs.
- **`EMPTY_OR_SCANNED` (stderr)**: scanned/image-only PDF — transcribe visually in Step 2.

Done when every convertible target is generated, confirmed skipped, or reported failed.

### 2. Inspect source and refine (default)

Skip if user asks for raw/fast output or nothing converted. For > ~10 files, ask first (refine all / key files / keep raw). For long files (`STATS` `lines > 800` or > 20 pages), refine chunk by chunk (section or page range).

**Inspect source ground truth:**

- **PDF / images**: view directly (page chunks for long PDFs).
  - On `EMPTY_OR_SCANNED`: read pages visually (or render via `pdftoppm` if needed), transcribe verbatim; if visual reading unavailable, stop and report OCR required.
  - `markitdown` omits PDF images: extract meaningful diagrams/charts/screenshots seen in visual review into `<stem>_assets/` (e.g. via `pdfimages` or page crop if available) and add relative links unless `--no-images` requested; skip decorative logos/borders.
- **DOCX / XLSX / PPTX / EPUB**: run `"$SKILL_DIR/scripts/convert.sh" --inspect <src>` for XML structure (heading styles, merged cells, sheet previews, slide titles). Add `--render` when `--inspect` reports `merges=` / `merged=` or complex layout needs visual check via `soffice`, then delete printed temp dir. Fall back to `.md`-only refinement only if neither works, and disclose source unchecked.
- **HTML / CSV / JSON / XML / TXT**: read source text directly.

**Refinement rules:**

- **Verbatim content**: preserve every author word, caption, footnote (normalize only layout, Markdown syntax, and Chinese typography below — never paraphrase, summarize, or invent text). Unsure whether noise or body → keep it.
- **Headings, code, images, noise**: restore `H1 → H2 → H3 → H4` hierarchy, convert bold-as-heading, fix multi-column reading order, tag code fences (`text` for plain output), replace generic alt text (`img-001`) with figure captions, strip layout chrome (repeated headers/footers, page numbers, watermarks).
- **Tables & heavy damage**: rebuild broken/merged tables (minimal HTML `<table>` only when complex `colspan`/`rowspan` cannot fit GFM). Rewrite heavily mangled sections cleanly, then verify section and table counts against source.
- **Chinese typography** (Chinese paragraphs only, by paragraph primary language):
  - **Spacing**: half-width space between CJK and Latin/digits/inline code; keep tight pairs closed (`3ms`, `8GB`), omit space in fixed Chinese ordinals (`第3章`), no space adjacent to full-width punctuation.
  - **Punctuation**: full-width (`，。！？：（）《》、`, use `、` not `/` for Chinese enumeration); keep half-width in English sentences, code, inline code, paths, URLs, commands, and fixed slash terms (`CI/CD`, `HTTP/2`, `read/write`).

Done when every heading, table, figure, and paragraph in source maps 1-to-1 to `.md` with verbatim wording.

### 3. Lint gate

```bash
"$SKILL_DIR/scripts/convert.sh" --lint-only <generated .md files>
```

Tidies formatting in place without reconverting. Fix every structural warning (`MD001`, `MD026`, `MD028`, `MD033`, `MD036`, `MD037`, `MD038`, `MD040`, `MD045`, `MD055`, `MD056`, `MD058`) and rerun until `LINT_CLEAN`. Leave warning only when fixing distorts source content, and note why.

Done when `LINT_CLEAN` or every residual warning is justified as source-preserving.

### 4. Report

List generated `.md` paths and `_assets/` dirs, one sentence on structural/typography fixes, any skipped source check, and any unresolved lint warnings or failed/scanned files.
