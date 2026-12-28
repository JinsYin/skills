
## Prototype

### Authoring & Assets

- Store prototypes (`products/prototype/`), UI design (`products/design/`), and functional specs (`products/fspec/`) in `.worktrees/proto` on `proto` branch only; downstream skills read `.worktrees/proto/products/` directly, `master` tracks no `products/`. Missing proto worktree → run `setup-rules prototype` to init `.worktrees/proto` on `proto` branch and commit rules.
- Obey `ui-ux-best-practices`; let layout explain—omit redundant secondary labels and descriptions.
- Implement requested prototype changes without re-asking; on `proto` branch (or during prototype authoring), commit each conversational change separately, plus after `write-fspec` or `stitch-extract-design-md`.
- Alongside root `CHANGELOG.md`, consolidate prototype changes under `## [Unreleased]` in `products/prototype/CHANGELOG.md` per Keep a Changelog (multi-line: prefix `**<Line>**：`); `fspec` cuts to `## [V<n>] - <date>` (`[<Line> V<n>]`) when `V<n>` goes active.
- `stitch-extract-design-md` extracts `DESIGN.md` from `products/prototype/` into `products/design/`, except `restyle` apps (`.design-to-code/progress.md`): author new looks directly in `DESIGN.md` (never re-extract); prototype carries structure only.
- Save product image drafts in `products/design/drafts/` as English kebab-case `<lowercased-project-name>-<name>.png` (`-v2`, `-v3`… per revision; never overwrite). Final logo: `assets/logo/logo.png` (`logo-v2.png`, `-v3`…); final favicon: single 64x64 `assets/icon/favicon.ico` + unscaled `assets/icon/favicon.png`.

### Pipeline & Code Constraints

- New page, or look `DESIGN.md` lacks: prototype in `.worktrees/proto` → `write-fspec` → `re-spec` (if feature spec exists) → `DESIGN.md` → `design-to-code`; other UI changes go straight into code, leaving prototype and `fspec` untouched until backfilled.
- Backfill via `backfill-prototype`: add everything landed frontend shows and prototype lacks in one pass, then run chain above. Backfill before any new page or look so one `fspec` V records both.
- Plans swap data implementations, wire APIs, and add guards (hide/disable existing elements) only—never touch classes, variants, tokens, layout, or copy.
- `<app>/scripts/visual-freeze.sh` (`<app>` = repo root or monorepo frontend dir) MUST pass on every plan branch; visual need found mid-plan stops task and routes to prototype chain above.
- Page may ship on mock until backend ready; going live replaces `src/api/` forwarder and deletes mock twin in same task.
- Commit after `backfill-prototype` or `design-to-code`, then invoke `self-improve`.
